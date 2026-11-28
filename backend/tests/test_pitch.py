import numpy as np
import pytest

from app.config import SR
from app.dsp.features import extract
from app.references.synth import synthesize


def test_pitch_sine_wave_accuracy():
    """Sine waves from 110Hz to 880Hz should be tracked within 15 cents."""
    freqs = [110.0, 220.0, 329.63, 440.0, 587.33, 880.0]
    dur = 0.6
    t = np.arange(int(dur * SR)) / SR
    errs = []
    for f in freqs:
        y = 0.5 * np.sin(2.0 * np.pi * f * t).astype(np.float32)
        feat = extract(y, SR, include_spectrogram=False)
        f0 = feat["f0"]
        # Use stable middle 70%
        mid = f0[int(len(f0) * 0.15) : int(len(f0) * 0.85)]
        valid = mid[np.isfinite(mid)]
        assert len(valid) > 10, f"Too few voiced frames for {f} Hz"
        cents = np.abs(1200.0 * np.log2(valid / f))
        errs.append(float(np.median(cents)))

    assert max(errs) < 15.0, f"Pitch errors too high: {errs}"


def test_pitch_synth_vocal_accuracy():
    """Synthesized vocal scale should have median F0 error < 15 cents on steady regions."""
    notes = [
        {"start": 0.1, "end": 0.6, "midi": 48},  # C3
        {"start": 0.65, "end": 1.15, "midi": 55},  # G3
        {"start": 1.2, "end": 1.7, "midi": 64},  # E4
        {"start": 1.75, "end": 2.25, "midi": 72},  # C5
    ]
    y, truth_f0, _ = synthesize(notes, vowel="a", style="mix", sr=SR, vibrato=False)
    feat = extract(y, SR, include_spectrogram=False)
    f0 = feat["f0"]
    n = min(len(f0), len(truth_f0))
    mask = np.isfinite(f0[:n]) & np.isfinite(truth_f0[:n])
    assert np.sum(mask) > 50
    cents = np.abs(1200.0 * np.log2(f0[:n][mask] / truth_f0[:n][mask]))
    med_err = float(np.median(cents))
    assert med_err < 15.0, f"Median F0 error on synth vocal was {med_err:.2f} cents"
