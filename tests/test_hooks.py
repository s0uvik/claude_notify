from __future__ import annotations

from claude_notify import hooks


def test_tool_failed_detection() -> None:
    assert hooks._tool_failed({"tool_response": {"error": "boom"}}) is True
    assert hooks._tool_failed({"tool_response": {"is_error": True}}) is True
    assert hooks._tool_failed({"tool_response": {"status": "failed"}}) is True
    assert hooks._tool_failed({"tool_response": {"exit_code": 1}}) is True
    assert hooks._tool_failed({"tool_response": "Error: nope"}) is True
    assert hooks._tool_failed({"error": "top-level"}) is True


def test_tool_succeeded_no_fire() -> None:
    assert hooks._tool_failed({"tool_response": {"exit_code": 0}}) is False
    assert hooks._tool_failed({"tool_response": {"status": "ok"}}) is False
    assert hooks._tool_failed({"tool_response": "all good"}) is False
    assert hooks._tool_failed({}) is False


def test_project_name() -> None:
    assert hooks._project_name({"cwd": "/home/u/projects/myapp"}) == "myapp"
    assert hooks._project_name({"cwd": "C:\\dev\\thing\\"}) == "thing"
    assert hooks._project_name({}) == ""


def test_dispatch_unknown_event_returns_zero(monkeypatch) -> None:
    monkeypatch.setattr(hooks.sys, "stdin", _FakeStdin(""))
    assert hooks.dispatch("totally-unknown") == 0


class _FakeStdin:
    def __init__(self, data: str) -> None:
        self._data = data

    def read(self) -> str:
        return self._data
