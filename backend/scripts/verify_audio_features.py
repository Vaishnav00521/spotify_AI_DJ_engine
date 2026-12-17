import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import librosa
import numpy as np
import scipy.stats

from app.ai_dj.camelot import ALL_KEYS, is_minor, root_pitch_class

ROOT = Path(__file__).resolve().parent.parent
CATALOGUE = ROOT / "data" / "tracks.json"
MEDIA = ROOT / "media" / "tracks"
REPORT = ROOT.parent / "docs" / "evidence" / "audio_verification.txt"
TOLERANCE = 0.03


def classify_tempo(expected: float, measured: float) -> tuple[str, float]:
    options = {"same": expected, "half_time": expected / 2, "double_time": expected * 2}
    relation = min(options, key=lambda k: abs(measured - options[k]))
    return relation, abs(measured - options[relation]) / options[relation]


HOP = 128
FLAT_PRIOR = scipy.stats.uniform(30, 290)
MAJOR_PROFILE = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
MINOR_PROFILE = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
_KEY_BY_TONIC = {(root_pitch_class(k), is_minor(k)): k for k in ALL_KEYS}


def estimate_key(chroma_mean: np.ndarray) -> str:
    best, best_r = "", -2.0
    for tonic in range(12):
        for minor, profile in ((False, MAJOR_PROFILE), (True, MINOR_PROFILE)):
            r = float(np.corrcoef(chroma_mean, np.roll(profile, tonic))[0, 1])
            if r > best_r:
                best, best_r = _KEY_BY_TONIC[(tonic, minor)], r
    return best


def relative_of(code: str) -> str:
    return f"{code[:-1]}{'B' if code.endswith('A') else 'A'}"


def measure(path: Path) -> tuple[float, str]:
    y, sr = librosa.load(path, sr=None, mono=True)
    onset = librosa.onset.onset_strength(y=y, sr=sr, hop_length=HOP)
    tempo = librosa.feature.tempo(
        onset_envelope=onset, sr=sr, hop_length=HOP, prior=FLAT_PRIOR, max_tempo=320
    )
    harmonic = librosa.effects.harmonic(y, margin=4)
    chroma = librosa.feature.chroma_cqt(y=harmonic, sr=sr)
    return float(np.atleast_1d(tempo)[0]), estimate_key(chroma.mean(axis=1))


def main() -> int:
    tracks = json.loads(CATALOGUE.read_text(encoding="utf-8"))["tracks"]
    rows, missing = [], []
    for t in tracks:
        path = MEDIA / f"{t['id']}.ogg"
        if not path.exists():
            missing.append(t["id"])
            continue
        tempo, heard_key = measure(path)
        relation, err = classify_tempo(float(t["bpm"]), tempo)
        rows.append(
            {
                "id": t["id"],
                "bpm": t["bpm"],
                "measured": tempo,
                "relation": relation,
                "err": err,
                "tempo_ok": relation == "same" and err <= TOLERANCE,
                "tempo_ok_any": err <= TOLERANCE,
                "key": t["camelotKey"],
                "heard": heard_key,
                "key_ok": heard_key == t["camelotKey"],
                "key_relative": heard_key == relative_of(t["camelotKey"]),
            }
        )

    n = len(rows)
    same = sum(r["tempo_ok"] for r in rows)
    any_mult = sum(r["tempo_ok_any"] for r in rows)
    keys = sum(r["key_ok"] for r in rows)
    rel = sum(r["key_relative"] for r in rows)
    lines = [
        "Audio verification",
        f"Run at: {datetime.now(UTC).isoformat(timespec='seconds')}",
        f"librosa {librosa.__version__}; files checked: {n} of {len(tracks)}"
        + (f"; MISSING: {', '.join(missing)}" if missing else ""),
        f"Tempo tolerance: {TOLERANCE:.0%} of the catalogue BPM",
        "",
        f"Tempo within tolerance at the stated BPM:       {same}/{n}",
        f"Tempo within tolerance counting half/double:    {any_mult}/{n}",
        f"Key estimate equals the catalogue key:         {keys}/{n}",
        f"Key estimate is the relative major/minor:      {rel}/{n}",
        f"Key estimate exact or relative:                {keys + rel}/{n}",
        "",
        f"{'id':8} {'bpm':>5} {'measured':>9} {'reading':12} {'error':>7} {'tempo':6} "
        f"{'key':4} {'heard':5} {'result':8}",
    ]
    for r in rows:
        tempo_flag = "ok" if r["tempo_ok"] else ("x2/2" if r["tempo_ok_any"] else "FAIL")
        key_flag = "ok" if r["key_ok"] else ("relative" if r["key_relative"] else "FAIL")
        lines.append(
            f"{r['id']:8} {r['bpm']:>5} {r['measured']:>9.1f} {r['relation']:12} "
            f"{r['err']:>7.1%} {tempo_flag:6} {r['key']:4} {r['heard']:5} {key_flag:8}"
        )
    failed = [r["id"] for r in rows if not r["tempo_ok_any"]]
    lines += [
        "",
        f"Tempo failures (outside tolerance even allowing half/double): {failed or 'none'}",
    ]
    wrong = [r["id"] for r in rows if not (r["key_ok"] or r["key_relative"])]
    lines.append(f"Key estimate neither exact nor relative: {wrong or 'none'}")

    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(lines[:9]))
    print(f"\nfull report: {REPORT}")
    return 0 if not failed and not missing else 1


if __name__ == "__main__":
    sys.exit(main())
