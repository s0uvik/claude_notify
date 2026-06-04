from __future__ import annotations

import json

import pytest

from claude_notify import installer, paths


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    """Redirect both the data dir and the Claude config dir into tmp."""
    monkeypatch.setenv("CLAUDE_NOTIFY_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    return tmp_path


def test_install_creates_everything(isolated) -> None:
    result = installer.install()
    assert paths.home_dir().exists()
    assert paths.config_path().exists()
    assert paths.claude_settings_path().exists()
    # All three sound assets copied.
    assert len(list(paths.sounds_dir().glob("*.wav"))) == 3
    assert any("Registered hooks" in s for s in result.steps)


def test_install_is_idempotent(isolated) -> None:
    installer.install()
    installer.install()
    settings = json.loads(paths.claude_settings_path().read_text())
    # Exactly one of each event group, single hook entry each.
    for event in ("Stop", "Notification", "PostToolUse"):
        groups = settings["hooks"][event]
        commands = [h["command"] for g in groups for h in g["hooks"]]
        ours = [c for c in commands if "claude-notify hook" in c]
        assert len(ours) == 1


def test_install_preserves_existing_hooks(isolated) -> None:
    settings_path = paths.claude_settings_path()
    settings_path.parent.mkdir(parents=True, exist_ok=True)
    settings_path.write_text(
        json.dumps(
            {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "other-tool"}]}]}}
        )
    )
    installer.install()
    settings = json.loads(settings_path.read_text())
    commands = [h["command"] for g in settings["hooks"]["Stop"] for h in g["hooks"]]
    assert "other-tool" in commands
    assert any("claude-notify hook" in c for c in commands)


def test_uninstall_removes_only_ours(isolated) -> None:
    settings_path = paths.claude_settings_path()
    settings_path.parent.mkdir(parents=True, exist_ok=True)
    settings_path.write_text(
        json.dumps(
            {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "other-tool"}]}]}}
        )
    )
    installer.install()
    installer.uninstall()
    settings = json.loads(settings_path.read_text())
    commands = [h["command"] for g in settings["hooks"]["Stop"] for h in g["hooks"]]
    assert commands == ["other-tool"]


def test_uninstall_purge(isolated) -> None:
    installer.install()
    installer.uninstall(purge=True)
    assert not paths.home_dir().exists()
