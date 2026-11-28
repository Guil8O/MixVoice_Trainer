import numpy as np
from scipy.signal import resample

from app.config import SR, TIME_STEP
from app.dsp.align import align_sequences
from app.dsp.features import extract
from app.references.synth import synthesize


def _time_stretch_notes(notes, factor):
    return [
        {"start": n["start"] * factor, "end": n["end"] * factor, "midi": n["midi"]}
        for n in notes
    ]


def test_dtw_tempo_variations():
    """DTW aligns tempo x1.12 and x0.88 takes within median <100ms, max <150ms."""
    ref_notes = [
        {"start": 0.15, "end": 0.65, "midi": 55},
        {"start": 0.68, "end": 1.18, "midi": 59},
        {"start": 1.21, "end": 1.71, "midi": 62},
        {"start": 1.74, "end": 2.34, "midi": 67},
        {"start": 2.37, "end": 2.97, "midi": 62},
    ]
    y_ref, truth_f0, norm_notes = synthesize(ref_notes, vowel="a", style="mix", sr=SR, vibrato=False)
    ref_t = np.arange(len(truth_f0)) * TIME_STEP

    for factor in (1.12, 0.88):
        user_notes = _time_stretch_notes(ref_notes, factor)
        # Slightly detuned (+15 cents) and different vowel ("nay")
        detuned_notes = [
            {**n, "midi": n["midi"] + 0.15} for n in user_notes
        ]
        y_user, _, _ = synthesize(detuned_notes, vowel="nay", style="mix", sr=SR, seed=99, vibrato=False)
        u_feat = extract(y_user, SR, include_spectrogram=False)

        res = align_sequences(
            y_user=y_user,
            user_f0=u_feat["f0"],
            user_t=u_feat["t"],
            y_ref=y_ref,
            ref_f0=truth_f0,
            ref_t=ref_t,
            ref_notes=norm_notes,
            sr=SR,
        )

        errs_ms = [
            abs(pn["user_start"] - un["start"]) * 1000.0
            for pn, un in zip(res["projected_notes"], user_notes)
        ]
        assert np.median(errs_ms) < 100.0, f"Median onset err too high for factor {factor}: {errs_ms}"
        assert np.max(errs_ms) < 150.0, f"Max onset err too high for factor {factor}: {errs_ms}"
