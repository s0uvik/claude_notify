"""Configuration management for claude-notify.

Config is stored as TOML at ``~/.claude-notify/config.toml``. The model is a
set of plain dataclasses so it is easy to validate, serialize, and test.
Reading uses the stdlib ``tomllib``; writing is done with a tiny hand-rolled
serializer so we avoid an extra dependency for the write path.
"""

from __future__ import annotations

import tomllib
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .paths import config_path, sounds_dir

# The three notification event categories the tool understands.
EVENTS = ("completion", "approval", "error")


@dataclass
class EventConfig:
    """Per-event settings: whether it is enabled and which sound it plays."""

    enabled: bool = True
    sound: str = ""  # filename relative to the sounds dir; "" => category default

    def sound_path(self, category: str) -> Path:
        """Resolve the sound file for this event, falling back to the default."""
        filename = self.sound or f"{category}.wav"
        return sounds_dir() / filename


@dataclass
class Config:
    """Top-level configuration object."""

    # Master switch. When false, nothing is ever notified or played.
    enabled: bool = True

    # Desktop notification toggle and sound toggle (independent).
    notifications_enabled: bool = True
    sound_enabled: bool = True

    # Playback volume, 0.0 .. 1.0. Best-effort per platform.
    volume: float = 0.7

    # Logging verbosity: one of DEBUG, INFO, WARNING, ERROR.
    log_level: str = "INFO"

    # Per-event configuration.
    completion: EventConfig = field(default_factory=EventConfig)
    approval: EventConfig = field(default_factory=EventConfig)
    error: EventConfig = field(default_factory=EventConfig)

    def event(self, category: str) -> EventConfig:
        """Return the EventConfig for a category name."""
        if category not in EVENTS:
            raise KeyError(f"unknown event category: {category!r}")
        result: EventConfig = getattr(self, category)
        return result

    # ----- (de)serialization -------------------------------------------------

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Config:
        """Build a Config from a parsed TOML dict, ignoring unknown keys."""
        cfg = cls()
        for key in ("enabled", "notifications_enabled", "sound_enabled"):
            if key in data:
                cfg.__dict__[key] = bool(data[key])
        if "volume" in data:
            cfg.volume = _clamp_volume(data["volume"])
        if "log_level" in data:
            cfg.log_level = str(data["log_level"]).upper()
        for category in EVENTS:
            section = data.get(category, {})
            if isinstance(section, dict):
                setattr(
                    cfg,
                    category,
                    EventConfig(
                        enabled=bool(section.get("enabled", True)),
                        sound=str(section.get("sound", "")),
                    ),
                )
        return cfg

    def to_toml(self) -> str:
        """Serialize to a TOML string (kept dependency-free on the write path)."""
        lines = [
            "# claude-notify configuration",
            "# Master switch — disables everything when false.",
            f"enabled = {_b(self.enabled)}",
            f"notifications_enabled = {_b(self.notifications_enabled)}",
            f"sound_enabled = {_b(self.sound_enabled)}",
            f"volume = {self.volume:.2f}",
            f'log_level = "{self.log_level}"',
            "",
        ]
        for category in EVENTS:
            ev = self.event(category)
            lines += [
                f"[{category}]",
                f"enabled = {_b(ev.enabled)}",
                f'sound = "{ev.sound}"',
                "",
            ]
        return "\n".join(lines)

    def as_dict(self) -> dict[str, Any]:
        """Return a plain dict (useful for display/tests)."""
        return asdict(self)


def _b(value: bool) -> str:
    return "true" if value else "false"


def _clamp_volume(value: Any) -> float:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return 0.7
    return max(0.0, min(1.0, v))


def load_config(path: Path | None = None) -> Config:
    """Load config from disk, returning defaults if the file is missing/invalid."""
    target = path or config_path()
    if not target.exists():
        return Config()
    try:
        with target.open("rb") as fh:
            data = tomllib.load(fh)
    except (OSError, tomllib.TOMLDecodeError):
        return Config()
    return Config.from_dict(data)


def save_config(cfg: Config, path: Path | None = None) -> Path:
    """Write config to disk, creating parent directories as needed."""
    target = path or config_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(cfg.to_toml(), encoding="utf-8")
    return target
