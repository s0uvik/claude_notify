"""Central location for all filesystem paths used by claude-notify.

Keeping path resolution in one module makes the layout easy to reason about
and trivial to override in tests via the CLAUDE_NOTIFY_HOME env var.
"""

from __future__ import annotations

import os
from pathlib import Path


def home_dir() -> Path:
    """Root data directory: ``~/.claude-notify`` (override with CLAUDE_NOTIFY_HOME)."""
    override = os.environ.get("CLAUDE_NOTIFY_HOME")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".claude-notify"


def config_path() -> Path:
    """Path to the TOML config file."""
    return home_dir() / "config.toml"


def sounds_dir() -> Path:
    """Directory holding installed sound assets."""
    return home_dir() / "sounds"


def log_path() -> Path:
    """Path to the rotating log file."""
    return home_dir() / "claude-notify.log"


def claude_dir() -> Path:
    """Claude Code's config directory: ``~/.claude`` (override with CLAUDE_CONFIG_DIR)."""
    override = os.environ.get("CLAUDE_CONFIG_DIR")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".claude"


def claude_settings_path() -> Path:
    """Path to Claude Code's user settings.json."""
    return claude_dir() / "settings.json"


def packaged_sounds_dir() -> Path:
    """Directory of sound assets bundled inside the installed package."""
    return Path(__file__).resolve().parent / "assets" / "sounds"
