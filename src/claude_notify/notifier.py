"""Notification manager — desktop notifications, cross-platform.

Backend order:

1. ``plyer`` (optional dependency) — clean cross-platform toast/notification.
2. Native OS commands as a fallback:
   * macOS   -> ``osascript`` display notification
   * Linux   -> ``notify-send``
   * Windows -> PowerShell toast via the WinRT notification API

Every path is guarded so a hook handler can never crash over a notification.
"""

from __future__ import annotations

import logging
import platform
import shutil
import subprocess
import tempfile
from pathlib import Path

from .config import Config

# App identity shown by the OS notification center.
_APP_NAME = "Claude Code"


class Notifier:
    """Sends desktop notifications for notification categories."""

    def __init__(self, config: Config, logger: logging.Logger) -> None:
        self.config = config
        self.log = logger
        self.system = platform.system()

    def notify(self, title: str, message: str) -> bool:
        """Show a desktop notification. Returns True if a backend accepted it."""
        if not (self.config.enabled and self.config.notifications_enabled):
            self.log.debug("notifications disabled; skipping %r", title)
            return False

        if self._notify_plyer(title, message):
            return True
        try:
            if self.system == "Darwin":
                return self._notify_macos(title, message)
            if self.system == "Windows":
                return self._notify_windows(title, message)
            return self._notify_linux(title, message)
        except Exception:  # noqa: BLE001 — never let a notification crash a hook
            self.log.exception("desktop notification failed: %r", title)
            return False

    # ----- backends ----------------------------------------------------------

    def _notify_plyer(self, title: str, message: str) -> bool:
        try:
            from plyer import notification
        except Exception:  # noqa: BLE001 — optional dependency absent
            return False
        try:
            notification.notify(
                title=title,
                message=message,
                app_name=_APP_NAME,
                timeout=8,
            )
            self.log.debug("notified via plyer: %r", title)
            return True
        except Exception:  # noqa: BLE001 — plyer can fail on headless/CI
            self.log.debug("plyer backend unavailable; falling back")
            return False

    def _notify_macos(self, title: str, message: str) -> bool:
        script = f'display notification {_q(message)} with title {_q(title)}'
        subprocess.run(["osascript", "-e", script], check=False, timeout=10)
        self.log.debug("notified via osascript: %r", title)
        return True

    def _notify_linux(self, title: str, message: str) -> bool:
        if not shutil.which("notify-send"):
            self.log.warning("notify-send not found; cannot show notification")
            return False
        subprocess.run(
            ["notify-send", "-a", _APP_NAME, title, message],
            check=False,
            timeout=10,
        )
        self.log.debug("notified via notify-send: %r", title)
        return True

    def _notify_windows(self, title: str, message: str) -> bool:
        # Build a WinRT toast through PowerShell. Works on stock Windows 10/11
        # without any extra modules installed.
        ps = _WINDOWS_TOAST_SCRIPT.format(
            app=_ps_quote(_APP_NAME),
            title=_ps_quote(title),
            message=_ps_quote(message),
        )
        tmp = Path(tempfile.gettempdir()) / "claude_notify_toast.ps1"
        tmp.write_text(ps, encoding="utf-8")
        subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive",
             "-ExecutionPolicy", "Bypass", "-File", str(tmp)],
            check=False,
            timeout=15,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self.log.debug("notified via PowerShell toast: %r", title)
        return True


def _q(text: str) -> str:
    """Quote a string for AppleScript."""
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _ps_quote(text: str) -> str:
    """Quote a string for a PowerShell single-quoted literal."""
    return "'" + text.replace("'", "''") + "'"


# PowerShell toast notification using the WinRT API. Kept as a template so the
# notifier stays declarative; values are escaped via _ps_quote before format.
# ruff: noqa: E501 — the WinRT type names below cannot be wrapped.
_WINDOWS_TOAST_SCRIPT = """
$ErrorActionPreference = 'Stop'
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
$template = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02)
$texts = $template.GetElementsByTagName('text')
$texts.Item(0).AppendChild($template.CreateTextNode({title})) | Out-Null
$texts.Item(1).AppendChild($template.CreateTextNode({message})) | Out-Null
$toast = [Windows.UI.Notifications.ToastNotification]::new($template)
$notifier = [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier({app})
$notifier.Show($toast)
"""
