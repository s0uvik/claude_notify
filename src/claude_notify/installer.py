"""Installer — wires claude-notify into Claude Code.

``install`` performs, idempotently:

1. Detect Claude Code config dir (~/.claude, or CLAUDE_CONFIG_DIR).
2. Create ~/.claude-notify and copy bundled sound assets.
3. Write a default config.toml if none exists.
4. Register Stop / Notification / PostToolUse hooks in settings.json,
   merging with any existing hooks and never clobbering unrelated entries.

``uninstall`` reverses step 4 (and optionally removes data).
"""

from __future__ import annotations

import contextlib
import json
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .config import Config, save_config
from .paths import (
    claude_dir,
    claude_settings_path,
    config_path,
    home_dir,
    packaged_sounds_dir,
    sounds_dir,
)

# The hook events we register and the CLI command each invokes.
HOOK_EVENTS = {
    "Stop": "stop",
    "Notification": "notification",
    "PostToolUse": "post-tool-use",
}

# Marker so we can find and cleanly remove only our own hook entries.
HOOK_MARKER = "claude-notify hook"


@dataclass
class InstallResult:
    """Summary of what install/uninstall did, for Rich rendering by the CLI."""

    steps: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    settings_path: Path | None = None

    def step(self, msg: str) -> None:
        self.steps.append(msg)

    def warn(self, msg: str) -> None:
        self.warnings.append(msg)


def _hook_command() -> str:
    """The base command Claude Code should run for our hooks.

    Prefer the installed ``claude-notify`` entry point; fall back to invoking
    the module so it works even before the console script is on PATH.
    """
    if shutil.which("claude-notify"):
        return "claude-notify"
    return f'"{sys.executable}" -m claude_notify'


def install(force_sounds: bool = False) -> InstallResult:
    """Run the full install. Idempotent and safe to re-run."""
    result = InstallResult()

    # 1. Detect Claude Code.
    cdir = claude_dir()
    if cdir.exists():
        result.step(f"Detected Claude Code config at {cdir}")
    else:
        cdir.mkdir(parents=True, exist_ok=True)
        result.warn(f"Claude Code config dir not found; created {cdir}")

    # 2. Data dir + sound assets.
    home_dir().mkdir(parents=True, exist_ok=True)
    result.step(f"Created data directory {home_dir()}")
    copied = _copy_sounds(force=force_sounds)
    result.step(f"Copied {copied} sound asset(s) to {sounds_dir()}")

    # 3. Config file.
    if config_path().exists():
        result.step(f"Config already present at {config_path()}")
    else:
        save_config(Config())
        result.step(f"Wrote default config to {config_path()}")

    # 4. Register hooks.
    settings_path = claude_settings_path()
    result.settings_path = settings_path
    settings = _load_settings(settings_path)
    added, kept = _register_hooks(settings)
    _write_settings(settings_path, settings)
    if added:
        result.step(f"Registered hooks in {settings_path}: {', '.join(added)}")
    if kept:
        result.step(f"Hooks already present (left intact): {', '.join(kept)}")

    return result


def uninstall(purge: bool = False) -> InstallResult:
    """Remove our hook entries from settings.json. Optionally purge data dir."""
    result = InstallResult()
    settings_path = claude_settings_path()
    result.settings_path = settings_path

    if settings_path.exists():
        settings = _load_settings(settings_path)
        removed = _deregister_hooks(settings)
        _write_settings(settings_path, settings)
        result.step(
            f"Removed {removed} claude-notify hook entr(y/ies) from {settings_path}"
            if removed
            else "No claude-notify hooks found in settings.json"
        )
    else:
        result.warn("settings.json not found; nothing to deregister")

    if purge and home_dir().exists():
        shutil.rmtree(home_dir(), ignore_errors=True)
        result.step(f"Purged data directory {home_dir()}")

    return result


# ----- sound assets ----------------------------------------------------------


def _copy_sounds(force: bool) -> int:
    """Copy bundled WAV assets into the data dir. Returns count copied."""
    src = packaged_sounds_dir()
    dest = sounds_dir()
    dest.mkdir(parents=True, exist_ok=True)
    count = 0
    if not src.exists():
        return 0
    for wav in src.glob("*.wav"):
        target = dest / wav.name
        if target.exists() and not force:
            continue
        shutil.copy2(wav, target)
        count += 1
    return count


# ----- settings.json manipulation --------------------------------------------


def _load_settings(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8")) or {}
    except (OSError, json.JSONDecodeError):
        # Preserve a corrupt file rather than overwriting blindly.
        backup = path.with_suffix(".json.bak")
        with contextlib.suppress(OSError):
            shutil.copy2(path, backup)
        return {}


def _write_settings(path: Path, settings: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")


def _hook_entry(subcommand: str) -> dict[str, Any]:
    """Build a single Claude Code hook entry for our command."""
    return {
        "type": "command",
        "command": f"{_hook_command()} hook {subcommand}",
    }


def _register_hooks(settings: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Add our hooks to the settings dict in place. Returns (added, kept)."""
    hooks = settings.setdefault("hooks", {})
    added: list[str] = []
    kept: list[str] = []

    for event, subcommand in HOOK_EVENTS.items():
        groups = hooks.setdefault(event, [])
        if _has_our_hook(groups):
            kept.append(event)
            continue
        # PostToolUse uses a matcher; the others match implicitly.
        group: dict[str, Any] = {"hooks": [_hook_entry(subcommand)]}
        if event == "PostToolUse":
            group["matcher"] = "*"
        groups.append(group)
        added.append(event)

    return added, kept


def _deregister_hooks(settings: dict[str, Any]) -> int:
    """Remove only our hook entries. Returns number of command entries removed."""
    hooks = settings.get("hooks")
    if not isinstance(hooks, dict):
        return 0
    removed = 0
    for event in list(hooks.keys()):
        groups = hooks.get(event)
        if not isinstance(groups, list):
            continue
        new_groups: list[Any] = []
        for group in groups:
            inner = group.get("hooks", []) if isinstance(group, dict) else []
            kept_inner = [h for h in inner if not _is_our_hook(h)]
            removed += len(inner) - len(kept_inner)
            if kept_inner:
                group["hooks"] = kept_inner
                new_groups.append(group)
            elif not isinstance(group, dict) or "hooks" not in group:
                new_groups.append(group)
        if new_groups:
            hooks[event] = new_groups
        else:
            del hooks[event]
    if not hooks:
        settings.pop("hooks", None)
    return removed


def _has_our_hook(groups: list[Any]) -> bool:
    return any(
        isinstance(g, dict) and any(_is_our_hook(h) for h in g.get("hooks", []))
        for g in groups
    )


def _is_our_hook(hook: object) -> bool:
    return (
        isinstance(hook, dict)
        and isinstance(hook.get("command"), str)
        and HOOK_MARKER in hook["command"]
    )
