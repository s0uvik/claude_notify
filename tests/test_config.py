from __future__ import annotations

from claude_notify.config import Config, load_config, save_config


def test_defaults() -> None:
    cfg = Config()
    assert cfg.enabled is True
    assert 0.0 <= cfg.volume <= 1.0
    assert cfg.event("completion").enabled is True


def test_roundtrip(tmp_path) -> None:
    path = tmp_path / "config.toml"
    cfg = Config()
    cfg.volume = 0.33
    cfg.error.enabled = False
    cfg.completion.sound = "custom.wav"
    save_config(cfg, path)

    loaded = load_config(path)
    assert abs(loaded.volume - 0.33) < 1e-6
    assert loaded.error.enabled is False
    assert loaded.completion.sound == "custom.wav"


def test_load_missing_returns_defaults(tmp_path) -> None:
    cfg = load_config(tmp_path / "does-not-exist.toml")
    assert cfg.enabled is True


def test_volume_clamped(tmp_path) -> None:
    path = tmp_path / "c.toml"
    path.write_text("volume = 5.0\n", encoding="utf-8")
    assert load_config(path).volume == 1.0


def test_unknown_event_raises() -> None:
    try:
        Config().event("nope")
    except KeyError:
        return
    raise AssertionError("expected KeyError")
