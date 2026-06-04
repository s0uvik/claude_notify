"""Hook handlers — the bridge between Claude Code hook events and notifications.

Claude Code invokes hooks as subprocesses, passing a JSON payload on stdin.
We map three hook events to three notification categories:

* ``Stop``         -> completion : Claude finished its turn.
* ``Notification`` -> approval   : Claude needs human input / permission.
* ``PostToolUse``  -> error      : a tool execution reported a failure.

Each handler is intentionally defensive: it logs, optionally notifies/plays a
sound, and always exits 0 so it never interrupts Claude Code.
"""

from __future__ import annotations

import json
import logging
import sys
from dataclasses import dataclass
from typing import Any

from .config import Config, load_config
from .logging_setup import get_logger
from .notifier import Notifier
from .sounds import SoundManager

# Map a hook-command subcommand name to its notification category.
EVENT_CATEGORY = {
    "stop": "completion",
    "notification": "approval",
    "post-tool-use": "error",
}


@dataclass
class HookContext:
    """Wraps a parsed hook payload plus the shared managers."""

    payload: dict[str, Any]
    config: Config
    log: logging.Logger
    notifier: Notifier
    sounds: SoundManager

    def fire(self, category: str, title: str, message: str) -> None:
        """Run a notification + sound for a category, respecting config toggles."""
        if not self.config.enabled:
            self.log.debug("master switch off; skipping %s", category)
            return
        if not self.config.event(category).enabled:
            self.log.debug("category %s disabled; skipping", category)
            return
        self.log.info("firing %s: %s", category, title)
        self.notifier.notify(title, message)
        self.sounds.play(category)


def read_payload() -> dict[str, Any]:
    """Read and parse the JSON hook payload from stdin. Tolerates empty input."""
    try:
        raw = sys.stdin.read()
    except Exception:  # noqa: BLE001
        return {}
    if not raw or not raw.strip():
        return {}
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


def build_context(payload: dict[str, Any]) -> HookContext:
    """Construct shared managers from current config + payload."""
    config = load_config()
    log = get_logger(config.log_level)
    return HookContext(
        payload=payload,
        config=config,
        log=log,
        notifier=Notifier(config, log),
        sounds=SoundManager(config, log),
    )


# ----- per-event handlers ----------------------------------------------------


def handle_stop(ctx: HookContext) -> None:
    """Claude finished responding -> completion notification."""
    project = _project_name(ctx.payload)
    title = "Claude finished"
    message = f"Task complete in {project}." if project else "Claude has finished the task."
    ctx.fire("completion", title, message)


def handle_notification(ctx: HookContext) -> None:
    """Claude needs human input/permission -> approval notification."""
    project = _project_name(ctx.payload)
    # Claude Code sends a human-readable string under "message".
    detail = str(ctx.payload.get("message") or "Claude needs your input.")
    title = "Claude needs you" + (f" — {project}" if project else "")
    ctx.fire("approval", title, detail)


def handle_post_tool_use(ctx: HookContext) -> None:
    """A tool ran -> fire the error category only when it actually failed."""
    if not _tool_failed(ctx.payload):
        ctx.log.debug("post-tool-use: no failure detected; skipping")
        return
    tool = str(ctx.payload.get("tool_name") or "A tool")
    project = _project_name(ctx.payload)
    title = "Tool failed" + (f" — {project}" if project else "")
    message = f"{tool} reported an error. Claude may need help."
    ctx.fire("error", title, message)


HANDLERS = {
    "stop": handle_stop,
    "notification": handle_notification,
    "post-tool-use": handle_post_tool_use,
}


def dispatch(event: str) -> int:
    """Entry point used by the CLI ``hook`` command. Always returns 0."""
    payload = read_payload()
    ctx = build_context(payload)
    handler = HANDLERS.get(event)
    if handler is None:
        ctx.log.warning("unknown hook event: %s", event)
        return 0
    try:
        handler(ctx)
    except Exception:  # noqa: BLE001 — a hook must never break Claude Code
        ctx.log.exception("hook handler %s crashed", event)
    return 0


# ----- payload helpers -------------------------------------------------------


def _project_name(payload: dict[str, Any]) -> str:
    """Best-effort short project name from the cwd in the payload."""
    cwd = payload.get("cwd")
    if isinstance(cwd, str) and cwd:
        return cwd.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]
    return ""


def _tool_failed(payload: dict[str, Any]) -> bool:
    """Heuristically decide whether a PostToolUse payload represents a failure.

    Claude Code's PostToolUse payload includes ``tool_response``. Failures show
    up in a few shapes depending on the tool, so we check the common ones.
    """
    response = payload.get("tool_response")

    # Explicit error flag on the payload.
    if payload.get("error"):
        return True

    if isinstance(response, dict):
        # Common explicit error markers.
        if response.get("error") or response.get("is_error") is True:
            return True
        status = str(response.get("status", "")).lower()
        if status in {"error", "failed", "failure"}:
            return True
        # Non-zero exit code from a command tool.
        code = response.get("exit_code") or response.get("returncode")
        if isinstance(code, int) and code != 0:
            return True

    return isinstance(response, str) and response.strip().lower().startswith("error")
