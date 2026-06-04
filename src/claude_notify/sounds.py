"""Sound manager — plays per-category audio cues, cross-platform.

Strategy: use the most reliable native player on each OS. Volume control is
best-effort because not every backend exposes it:

* macOS   -> ``afplay -v <0..1>``           (volume supported)
* Linux   -> ``paplay``/``ffplay``/``aplay`` (paplay/ffplay support volume)
* Windows -> ``winsound.PlaySound``          (no volume; system volume applies)

Playback is fire-and-forget and fully guarded: a missing player or asset must
never raise into a hook handler.
"""

from __future__ import annotations

import logging
import platform
import shutil
import subprocess
from pathlib import Path

from .config import Config


class SoundManager:
    """Plays sound assets for notification categories."""

    def __init__(self, config: Config, logger: logging.Logger) -> None:
        self.config = config
        self.log = logger
        self.system = platform.system()  # 'Windows' | 'Darwin' | 'Linux'

    # ----- public API --------------------------------------------------------

    def play(self, category: str, block: bool = False) -> bool:
        """Play the sound for a category. Returns True if playback was started.

        ``block=True`` waits for playback to finish — used by ``test`` so that
        firing several categories in a row does not let each cue cut off the
        previous one. Hooks leave it False (fire-and-forget).
        """
        if not (self.config.enabled and self.config.sound_enabled):
            self.log.debug("sound disabled; skipping %s", category)
            return False

        sound_file = self.config.event(category).sound_path(category)
        if not sound_file.exists():
            self.log.warning("sound asset missing: %s", sound_file)
            return False

        volume = self.config.volume
        try:
            if self.system == "Darwin":
                return self._play_macos(sound_file, volume, block)
            if self.system == "Windows":
                return self._play_windows(sound_file, block)
            return self._play_linux(sound_file, volume, block)
        except Exception:  # noqa: BLE001 — never let audio crash a hook
            self.log.exception("sound playback failed for %s", category)
            return False

    # ----- platform backends -------------------------------------------------

    def _play_macos(self, path: Path, volume: float, block: bool) -> bool:
        self._spawn(["afplay", "-v", f"{volume:.3f}", str(path)], block)
        return True

    def _play_windows(self, path: Path, block: bool) -> bool:
        # winsound is stdlib on Windows. SND_ASYNC returns immediately but a new
        # call interrupts the previous; SND_SYNC blocks until the cue finishes.
        import winsound

        flags = winsound.SND_FILENAME | winsound.SND_NODEFAULT
        flags |= winsound.SND_SYNC if block else winsound.SND_ASYNC  # type: ignore[attr-defined]
        winsound.PlaySound(str(path), flags)
        return True

    def _play_linux(self, path: Path, volume: float, block: bool) -> bool:
        if shutil.which("paplay"):
            # PulseAudio volume is 0..65536.
            vol = str(int(max(0.0, min(1.0, volume)) * 65536))
            self._spawn(["paplay", f"--volume={vol}", str(path)], block)
            return True
        if shutil.which("ffplay"):
            self._spawn(
                ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet",
                 "-volume", str(int(volume * 100)), str(path)],
                block,
            )
            return True
        if shutil.which("aplay"):
            self._spawn(["aplay", "-q", str(path)], block)  # no volume control
            return True
        self.log.warning("no Linux audio player found (paplay/ffplay/aplay)")
        return False

    # ----- helpers -----------------------------------------------------------

    def _spawn(self, cmd: list[str], block: bool) -> None:
        """Launch an audio player. Blocking when ``block`` else fire-and-forget."""
        self.log.debug("running audio player (block=%s): %s", block, " ".join(cmd))
        if block:
            subprocess.run(
                cmd,
                check=False,
                timeout=30,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
            )
        else:
            subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
            )
