"""Generate the bundled WAV sound assets.

Produces three short, distinct cues using only the stdlib so the repo ships
with working audio out of the box. Re-run after tweaking the tone tables.

    python scripts/gen_sounds.py
"""

from __future__ import annotations

import math
import struct
import wave
from pathlib import Path

SAMPLE_RATE = 44100
AMPLITUDE = 0.45  # headroom below clipping

OUT_DIR = Path(__file__).resolve().parent.parent / "src" / "claude_notify" / "assets" / "sounds"

# (frequency Hz, duration seconds) note sequences per category.
TONES: dict[str, list[tuple[float, float]]] = {
    # Pleasant ascending arpeggio — "done".
    "completion": [(523.25, 0.12), (659.25, 0.12), (783.99, 0.20)],
    # Gentle two-note "ding-dong" — "need you".
    "approval": [(659.25, 0.16), (493.88, 0.24)],
    # Low descending buzz — "error".
    "error": [(311.13, 0.18), (233.08, 0.28)],
}


def _envelope(i: int, total: int) -> float:
    """Short attack/long release envelope to avoid clicks."""
    attack = int(total * 0.05) or 1
    release = int(total * 0.30) or 1
    if i < attack:
        return i / attack
    if i > total - release:
        return max(0.0, (total - i) / release)
    return 1.0


def _render(notes: list[tuple[float, float]]) -> bytes:
    frames = bytearray()
    for freq, dur in notes:
        count = int(SAMPLE_RATE * dur)
        for i in range(count):
            t = i / SAMPLE_RATE
            env = _envelope(i, count)
            sample = AMPLITUDE * env * math.sin(2 * math.pi * freq * t)
            frames += struct.pack("<h", int(sample * 32767))
    return bytes(frames)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for name, notes in TONES.items():
        path = OUT_DIR / f"{name}.wav"
        with wave.open(str(path), "w") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(SAMPLE_RATE)
            wav.writeframes(_render(notes))
        print(f"wrote {path}")


if __name__ == "__main__":
    main()
