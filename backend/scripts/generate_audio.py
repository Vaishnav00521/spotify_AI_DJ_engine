import argparse
import json
import zlib
from pathlib import Path

import numpy as np
import soundfile as sf

from app.ai_dj.camelot import is_minor, root_pitch_class

SR = 22_050
ROOT = Path(__file__).resolve().parent.parent
CATALOGUE = ROOT / "data" / "tracks.json"
MEDIA = ROOT / "media" / "tracks"


def _pitch_hz(pitch_class: int, octave_midi_base: int = 48) -> float:
    midi = octave_midi_base + pitch_class
    return 440.0 * 2 ** ((midi - 69) / 12)


def _kick(length: int = int(0.18 * SR)) -> np.ndarray:
    t = np.arange(length) / SR
    freq = 55 + 95 * np.exp(-t / 0.025)
    phase = 2 * np.pi * np.cumsum(freq) / SR
    return np.sin(phase) * np.exp(-t / 0.06)


def _click(length: int = int(0.03 * SR)) -> np.ndarray:
    t = np.arange(length) / SR
    return np.sin(2 * np.pi * 2400 * t) * np.exp(-t / 0.004)


def _hat(rng: np.random.Generator, length: int = int(0.04 * SR)) -> np.ndarray:
    t = np.arange(length) / SR
    noise = rng.standard_normal(length)
    return np.diff(noise, prepend=0) * np.exp(-t / 0.008)


def _drone(key: str, n: int) -> np.ndarray:
    t = np.arange(n) / SR
    root = root_pitch_class(key)
    third = 3 if is_minor(key) else 4
    out = np.zeros(n)
    for semitones, level in ((0, 1.0), (7, 0.7), (third, 0.55)):
        f = _pitch_hz((root + semitones) % 12)
        out += level * (np.sin(2 * np.pi * f * t) + 0.3 * np.sin(2 * np.pi * 2 * f * t))
    return out / np.max(np.abs(out)) * (1 + 0.15 * np.sin(2 * np.pi * 0.2 * t))


def synth(track: dict) -> np.ndarray:
    seconds, bpm, energy = track["durationSeconds"], float(track["bpm"]), float(track["energy"])
    n = int(seconds * SR)
    rng = np.random.default_rng(zlib.crc32(track["id"].encode()))
    beat = 60.0 / bpm

    drums = np.zeros(n)
    kick, click = _kick(), _click()
    for i in range(int(seconds / beat)):
        start = int(round(i * beat * SR))
        accent = 1.0 if i % 4 == 0 else 0.8
        for sound, gain in ((kick, 1.0), (click, 0.45)):
            end = min(n, start + len(sound))
            drums[start:end] += accent * gain * sound[: end - start]
    if energy >= 0.45:
        hat = _hat(rng)
        for i in range(int(seconds / beat)):
            start = int(round((i + 0.5) * beat * SR))
            end = min(n, start + len(hat))
            drums[start:end] += (0.12 + 0.2 * energy) * hat[: end - start]

    t = np.arange(n) / SR
    bar = 4 * beat
    section = 0.85 + 0.15 * np.sin(2 * np.pi * t / (8 * bar))
    level = (0.3 + 0.7 * energy) * section
    audio = level * drums + (0.10 + 0.08 * (1 - energy)) * _drone(track["camelotKey"], n)

    fade = int(min(4, seconds / 4) * SR)
    audio[-fade:] *= np.linspace(1, 0, fade)
    peak = np.max(np.abs(audio))
    return (audio / peak * 0.8).astype(np.float32) if peak else audio.astype(np.float32)


def write_ogg(path: Path, audio: np.ndarray) -> None:
    with sf.SoundFile(path, "w", SR, 1, format="OGG", subtype="VORBIS") as out:
        for start in range(0, len(audio), 4096):
            out.write(audio[start : start + 4096])


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate the synthetic audio tracks.")
    parser.add_argument("--force", action="store_true", help="overwrite existing files")
    parser.add_argument("--only", nargs="*", help="track ids to generate")
    args = parser.parse_args()

    tracks = json.loads(CATALOGUE.read_text(encoding="utf-8"))["tracks"]
    MEDIA.mkdir(parents=True, exist_ok=True)
    made = skipped = 0
    for track in tracks:
        if args.only and track["id"] not in args.only:
            continue
        path = MEDIA / f"{track['id']}.ogg"
        if path.exists() and not args.force:
            skipped += 1
            continue
        write_ogg(path, synth(track))
        made += 1
    total = sum(p.stat().st_size for p in MEDIA.glob("*.ogg"))
    print(f"generated {made}, skipped {skipped} existing; {total / 1e6:.1f} MB in {MEDIA}")


if __name__ == "__main__":
    main()
