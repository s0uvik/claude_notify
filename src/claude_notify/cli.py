"""Typer CLI for claude-notify.

Commands:
    install            Wire claude-notify into Claude Code.
    uninstall          Remove the hooks (and optionally purge data).
    hook <event>       Internal: invoked by Claude Code hooks (reads stdin).
    test [category]    Fire a sample notification + sound.
    status             Show current config and install state.
    config show/set    Inspect or change configuration.
    doctor             Diagnose the environment.
"""

from __future__ import annotations

import contextlib
import platform
import shutil
import sys

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from . import __version__
from .config import EVENTS, Config, load_config, save_config
from .hooks import dispatch
from .installer import install as run_install
from .installer import uninstall as run_uninstall
from .logging_setup import get_logger
from .notifier import Notifier
from .paths import claude_settings_path, config_path, home_dir, log_path, sounds_dir
from .sounds import SoundManager

app = typer.Typer(
    name="claude-notify",
    help="Desktop notifications and sounds for Claude Code.",
    no_args_is_help=True,
    add_completion=False,
)
config_app = typer.Typer(help="Inspect and edit configuration.", no_args_is_help=True)
app.add_typer(config_app, name="config")

def _force_utf8() -> None:
    """Make stdout/stderr UTF-8 so Rich glyphs never crash a legacy console.

    Windows' default cp1252 console raises UnicodeEncodeError on characters like
    ✓ or …. Reconfiguring with errors="replace" guarantees output never throws.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            with contextlib.suppress(ValueError, OSError):
                reconfigure(encoding="utf-8", errors="replace")


_force_utf8()
console = Console()
err_console = Console(stderr=True)


def _version_callback(value: bool) -> None:
    if value:
        console.print(f"claude-notify {__version__}")
        raise typer.Exit()


@app.callback()
def _main(
    version: bool = typer.Option(
        False, "--version", "-V", callback=_version_callback, is_eager=True,
        help="Show version and exit.",
    ),
) -> None:
    """Desktop notifications and sounds for Claude Code."""


# ----- install / uninstall ---------------------------------------------------


@app.command()
def install(
    force_sounds: bool = typer.Option(
        False, "--force-sounds", help="Overwrite existing sound assets."
    ),
) -> None:
    """Detect Claude Code, register hooks, and set up data + config."""
    result = run_install(force_sounds=force_sounds)
    for step in result.steps:
        console.print(f"  [green]✓[/green] {step}")
    for warning in result.warnings:
        console.print(f"  [yellow]![/yellow] {warning}")
    console.print(
        Panel.fit(
            "[bold green]claude-notify is installed.[/bold green]\n"
            "Restart any running Claude Code sessions to load the hooks.\n"
            "Try it now: [cyan]claude-notify test[/cyan]",
            border_style="green",
        )
    )


@app.command()
def uninstall(
    purge: bool = typer.Option(
        False, "--purge", help="Also delete ~/.claude-notify (config, sounds, logs)."
    ),
) -> None:
    """Remove claude-notify hooks from Claude Code."""
    result = run_uninstall(purge=purge)
    for step in result.steps:
        console.print(f"  [green]✓[/green] {step}")
    for warning in result.warnings:
        console.print(f"  [yellow]![/yellow] {warning}")
    console.print("[bold]claude-notify hooks removed.[/bold]")


# ----- hook entry point ------------------------------------------------------


@app.command(hidden=True)
def hook(event: str = typer.Argument(..., help="stop | notification | post-tool-use")) -> None:
    """Internal hook entry point. Reads a JSON payload from stdin."""
    raise typer.Exit(code=dispatch(event))


# ----- test ------------------------------------------------------------------


@app.command()
def test(
    category: str | None = typer.Argument(
        None, help="completion | approval | error (default: all)."
    ),
) -> None:
    """Fire a sample notification + sound to verify everything works."""
    cfg = load_config()
    log = get_logger(cfg.log_level)
    notifier = Notifier(cfg, log)
    sounds = SoundManager(cfg, log)

    categories = [category] if category else list(EVENTS)
    samples = {
        "completion": ("Claude finished", "This is a test completion notification."),
        "approval": ("Claude needs you", "This is a test approval notification."),
        "error": ("Tool failed", "This is a test error notification."),
    }
    for cat in categories:
        if cat not in EVENTS:
            err_console.print(f"[red]Unknown category:[/red] {cat}")
            raise typer.Exit(code=1)
        title, message = samples[cat]
        console.print(f"Firing [cyan]{cat}[/cyan] …")
        notifier.notify(title, message)
        sounds.play(cat, block=True)  # block so each cue plays in full, not cut off
    console.print(
        "[green]Done.[/green] If you saw/heard nothing, "
        "run [cyan]claude-notify doctor[/cyan]."
    )


# ----- status ----------------------------------------------------------------


@app.command()
def status() -> None:
    """Show current configuration and install state."""
    cfg = load_config()
    installed = _hooks_registered()

    table = Table(title="claude-notify status", show_header=False, box=None)
    table.add_column(style="bold")
    table.add_column()
    table.add_row("Version", __version__)
    table.add_row("Hooks registered", _yn(installed))
    table.add_row("Data dir", str(home_dir()))
    table.add_row("Config file", str(config_path()))
    table.add_row("Settings file", str(claude_settings_path()))
    table.add_row("", "")
    table.add_row("Master enabled", _yn(cfg.enabled))
    table.add_row("Notifications", _yn(cfg.notifications_enabled))
    table.add_row("Sound", _yn(cfg.sound_enabled))
    table.add_row("Volume", f"{cfg.volume:.2f}")
    table.add_row("Log level", cfg.log_level)
    for cat in EVENTS:
        ev = cfg.event(cat)
        table.add_row(f"  {cat}", f"{_yn(ev.enabled)}  sound={ev.sound or f'{cat}.wav'}")
    console.print(table)


# ----- config ----------------------------------------------------------------


@config_app.command("show")
def config_show() -> None:
    """Print the raw config file contents."""
    cfg = load_config()
    console.print(Panel(cfg.to_toml().strip(), title=str(config_path()), border_style="cyan"))


@config_app.command("path")
def config_path_cmd() -> None:
    """Print the path to the config file."""
    console.print(str(config_path()))


@config_app.command("set")
def config_set(
    key: str = typer.Argument(..., help="e.g. volume, sound_enabled, completion.enabled"),
    value: str = typer.Argument(..., help="New value (true/false, number, or text)."),
) -> None:
    """Set a configuration value. Supports dotted keys for per-event settings."""
    cfg = load_config()
    try:
        _apply_setting(cfg, key, value)
    except (KeyError, ValueError) as exc:
        err_console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=1) from exc
    save_config(cfg)
    console.print(f"[green]✓[/green] Set [cyan]{key}[/cyan] = {value}")


# ----- doctor ----------------------------------------------------------------


@app.command()
def doctor() -> None:
    """Diagnose the environment and surface common problems."""
    cfg = load_config()
    table = Table(title="claude-notify doctor", show_header=True, header_style="bold")
    table.add_column("Check")
    table.add_column("Result")

    table.add_row("Platform", platform.platform())
    table.add_row("Config file", _ok(config_path().exists()))
    table.add_row("Sounds dir", _ok(sounds_dir().exists()))
    missing = [c for c in EVENTS if not (sounds_dir() / f"{c}.wav").exists()]
    assets_detail = f"missing: {', '.join(missing)}" if missing else "all present"
    table.add_row("Sound assets", _ok(not missing, assets_detail))
    table.add_row("Hooks registered", _ok(_hooks_registered()))
    table.add_row("Log file", _ok(log_path().exists()))

    # Backend availability.
    table.add_row("plyer backend", _ok(_module_available("plyer")))
    system = platform.system()
    if system == "Linux":
        table.add_row("notify-send", _ok(bool(shutil.which("notify-send"))))
        players = [p for p in ("paplay", "ffplay", "aplay") if shutil.which(p)]
        table.add_row("audio player", _ok(bool(players), ", ".join(players) or "none found"))
    elif system == "Darwin":
        table.add_row("osascript", _ok(bool(shutil.which("osascript"))))
        table.add_row("afplay", _ok(bool(shutil.which("afplay"))))
    elif system == "Windows":
        table.add_row("powershell", _ok(bool(shutil.which("powershell"))))
        table.add_row("winsound", _ok(_module_available("winsound")))

    table.add_row("Master enabled", _ok(cfg.enabled))
    console.print(table)


# ----- helpers ---------------------------------------------------------------


def _apply_setting(cfg: Config, key: str, raw: str) -> None:
    """Mutate cfg for a dotted or flat key. Raises on unknown keys/values."""
    if "." in key:
        category, attr = key.split(".", 1)
        ev = cfg.event(category)  # raises KeyError if unknown
        if attr == "enabled":
            ev.enabled = _parse_bool(raw)
        elif attr == "sound":
            ev.sound = raw
        else:
            raise KeyError(f"unknown event attribute: {attr!r} (use enabled|sound)")
        return

    if key in {"enabled", "notifications_enabled", "sound_enabled"}:
        setattr(cfg, key, _parse_bool(raw))
    elif key == "volume":
        vol = float(raw)
        if not 0.0 <= vol <= 1.0:
            raise ValueError("volume must be between 0.0 and 1.0")
        cfg.volume = vol
    elif key == "log_level":
        level = raw.upper()
        if level not in {"DEBUG", "INFO", "WARNING", "ERROR"}:
            raise ValueError("log_level must be DEBUG|INFO|WARNING|ERROR")
        cfg.log_level = level
    else:
        raise KeyError(f"unknown config key: {key!r}")


def _parse_bool(raw: str) -> bool:
    low = raw.strip().lower()
    if low in {"true", "1", "yes", "on"}:
        return True
    if low in {"false", "0", "no", "off"}:
        return False
    raise ValueError(f"expected a boolean, got {raw!r}")


def _hooks_registered() -> bool:
    import json

    path = claude_settings_path()
    if not path.exists():
        return False
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    hooks = data.get("hooks", {})
    return any(
        "claude-notify hook" in h.get("command", "")
        for groups in hooks.values()
        if isinstance(groups, list)
        for g in groups
        if isinstance(g, dict)
        for h in g.get("hooks", [])
        if isinstance(h, dict)
    )


def _module_available(name: str) -> bool:
    import importlib.util

    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


def _yn(value: bool) -> str:
    return "[green]yes[/green]" if value else "[red]no[/red]"


def _ok(value: bool, detail: str = "") -> str:
    mark = "[green]OK[/green]" if value else "[red]MISSING[/red]"
    return f"{mark}  {detail}" if detail else mark


if __name__ == "__main__":
    app()
