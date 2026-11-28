from collections import Counter

import numpy as np

from app.config import SR
from app.dsp.events import classify_registers
from app.dsp.features import extract
from app.references.synth import synthesize


def test_register_classification_chest_vs_head():
    # Chest voice below passaggio (MIDI 52 < 64)
    y_chest, _, _ = synthesize([{"start": 0.1, "end": 1.3, "midi": 52}], vowel="a", style="chest", sr=SR, vibrato=False)
    f_chest = extract(y_chest, SR, include_spectrogram=False)
    regs_chest, _ = classify_registers(
        f_chest["f0"], f_chest["hnr"], f_chest["h1h2"], f_chest["sfr"],
        f_chest["loudness_db"], np.zeros_like(f_chest["f0"]), passaggio_midi=64.0, rel_lufs=0.0,
    )
    voiced_chest = [r for r in regs_chest if r != "unvoiced"]
    maj_chest = Counter(voiced_chest).most_common(1)[0][0]
    assert maj_chest == "chest", f"Expected chest, got {Counter(voiced_chest)} (h1h2 med={np.nanmedian(f_chest['h1h2']):.2f})"

    # Head voice (MIDI 69, soft head style)
    y_head, _, _ = synthesize([{"start": 0.1, "end": 1.3, "midi": 69}], vowel="u", style="head", sr=SR, vibrato=False)
    f_head = extract(y_head, SR, include_spectrogram=False)
    regs_head, _ = classify_registers(
        f_head["f0"], f_head["hnr"], f_head["h1h2"], f_head["sfr"],
        f_head["loudness_db"], np.zeros_like(f_head["f0"]), passaggio_midi=64.0, rel_lufs=-2.0,
    )
    voiced_head = [r for r in regs_head if r != "unvoiced"]
    maj_head = Counter(voiced_head).most_common(1)[0][0]
    assert maj_head == "head", f"Expected head, got {Counter(voiced_head)} (h1h2 med={np.nanmedian(f_head['h1h2']):.2f}, hnr med={np.nanmedian(f_head['hnr']):.2f}, sfr med={np.nanmedian(f_head['sfr']):.4f})"
