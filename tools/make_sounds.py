"""Create the bundled sounds from plain sine waves.

They are made from scratch, so no recording and no licence is involved.
Needs ffmpeg. Run: python3 tools/make_sounds.py
"""

import array
import math
from pathlib import Path
import subprocess

RATE = 44100
OUT = Path(__file__).parent.parent / "custom_components/zapny_talk_to_me/sounds"

# name: list of (start, frequency, length, loudness)
SOUNDS = {
    "beep": [(0.0, 1000, 0.18, 0.5)],
    "lift": [(0.0, 659.26, 1.6, 0.6)],
    "plane": [(0.0, 587.33, 1.1, 0.6), (0.55, 466.16, 1.8, 0.6)],
    "chime": [
        (0.0, 523.25, 0.9, 0.5),
        (0.22, 659.26, 0.9, 0.5),
        (0.44, 783.99, 1.6, 0.5),
    ],
    "urgent": [(i * 0.25 + (i // 3) * 0.35, 1318.5, 0.16, 0.6) for i in range(6)],
}
# Some speakers swallow the very beginning.
LEAD = 0.25


def make(notes, soft):
    total = LEAD + max(start + length for start, _, length, _ in notes) + 0.2
    samples = [0.0] * int(total * RATE)
    for start, frequency, length, loudness in notes:
        first = int((LEAD + start) * RATE)
        for i in range(int(length * RATE)):
            t = i / RATE
            rise = min(1.0, t / 0.008)
            fall = min(1.0, (length - t) / 0.02)
            shape = math.exp(-3.2 * t / length) if soft else 1.0
            wave = math.sin(2 * math.pi * frequency * t)
            wave += 0.25 * math.sin(4 * math.pi * frequency * t) * math.exp(-4 * t)
            samples[first + i] += wave * loudness * rise * fall * shape
    peak = max(abs(value) for value in samples)
    return array.array("h", (int(v / peak * 0.7 * 32767) for v in samples))


def main():
    OUT.mkdir(exist_ok=True)
    for name, notes in SOUNDS.items():
        pcm = make(notes, soft=name not in ("beep", "urgent"))
        subprocess.run(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-y",
                "-f",
                "s16le",
                "-ar",
                str(RATE),
                "-ac",
                "1",
                "-i",
                "-",
                "-b:a",
                "128k",
                "-map_metadata",
                "-1",
                str(OUT / f"{name}.mp3"),
            ],
            input=pcm.tobytes(),
            check=True,
        )


if __name__ == "__main__":
    main()
