from __future__ import annotations

import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.audio_io import load_wav_file
from app.config import SR
from app.dsp.events import classify_registers
from app.dsp.features import extract


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: python scripts/evaluate_vocalset.py <vocalset_root_dir>")
        return 1

    root = Path(sys.argv[1])
    if not root.exists():
        print(f"Path not found: {root}")
        return 1

    label_map = {
        "straight": "chest",
        "belt": "mix",
        "falsetto": "head",
    }

    confusion: dict[str, Counter] = defaultdict(Counter)
    total = 0
    correct = 0

    for wav_path in root.rglob("*.wav"):
        low_path = str(wav_path).lower()
        gt = None
        for key, target in label_map.items():
            if key in low_path:
                gt = target
                break
        if gt is None:
            continue

        y, sr = load_wav_file(wav_path, target_sr=SR)
        feats = extract(y, sr, include_spectrogram=False)
        regs, _ = classify_registers(
            feats["f0"], feats["hnr"], feats["h1h2"], feats["sfr"],
            feats["loudness_db"], np.zeros_like(feats["f0"]), passaggio_midi=64.0, rel_lufs=0.0,
        )
        voiced = [r for r in regs if r != "unvoiced"]
        if not voiced:
            continue
        pred = Counter(voiced).most_common(1)[0][0]
        confusion[gt][pred] += 1
        total += 1
        if pred == gt:
            correct += 1

    if total == 0:
        print("No matching VocalSet files found (straight/belt/falsetto).")
        return 0

    print(f"Evaluated {total} samples | Accuracy: {correct / total * 100:.1f}%")
    for gt, counts in confusion.items():
        print(f"  GT={gt}: {dict(counts)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
