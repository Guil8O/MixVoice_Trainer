import numpy as np

from app.config import SR, TIME_STEP
from app.dsp.align import align_sequences
from app.dsp.events import detect_events_and_segments
from app.dsp.features import extract
from app.references.synth import synthesize


def test_events_crack_detection_and_clean():
    ref_notes = [{"start": 0.1, "end": 1.6, "midi": 60}]
    y_ref, ref_f0, norm_notes = synthesize(ref_notes, vowel="a", style="mix", sr=SR, vibrato=False)
    ref_t = np.arange(len(ref_f0)) * TIME_STEP

    # Clean signal: 0 cracks
    u_clean = extract(y_ref, SR, include_spectrogram=False)
    al_clean = align_sequences(y_ref, u_clean["f0"], u_clean["t"], y_ref, ref_f0, ref_t, norm_notes, SR)
    _, _, ev_clean, _ = detect_events_and_segments(
        u_clean["t"], u_clean["f0"], al_clean["aligned_ref_t"], al_clean["aligned_ref_f0"],
        al_clean["cents_err"], u_clean["loudness_db"], u_clean["hnr"], u_clean["h1h2"],
        u_clean["sfr"], al_clean["projected_notes"], passaggio_midi=64.0, rel_lufs=0.0,
    )
    assert [e for e in ev_clean if e["type"] == "crack"] == []

    # Octave jump crack at 0.7..0.85s
    crack_notes = [
        {"start": 0.1, "end": 0.70, "midi": 60},
        {"start": 0.70, "end": 0.85, "midi": 72},  # +1200 cents jump
        {"start": 0.85, "end": 1.60, "midi": 60},
    ]
    y_crack, _, _ = synthesize(crack_notes, vowel="a", style="mix", sr=SR, vibrato=False)
    u_crack = extract(y_crack, SR, include_spectrogram=False)
    al_crack = align_sequences(y_crack, u_crack["f0"], u_crack["t"], y_ref, ref_f0, ref_t, norm_notes, SR)
    _, _, ev_crack, _ = detect_events_and_segments(
        u_crack["t"], u_crack["f0"], al_crack["aligned_ref_t"], al_crack["aligned_ref_f0"],
        al_crack["cents_err"], u_crack["loudness_db"], u_crack["hnr"], u_crack["h1h2"],
        u_crack["sfr"], al_crack["projected_notes"], passaggio_midi=64.0, rel_lufs=0.0,
    )
    cracks = [e for e in ev_crack if e["type"] == "crack"]
    assert len(cracks) >= 1
    assert any(abs(c["t_start"] - 0.70) <= 0.08 for c in cracks), f"Crack time mismatch: {cracks}"

    # 400 cents transient jump at 0.80..0.95s
    jump400_notes = [
        {"start": 0.1, "end": 0.80, "midi": 60},
        {"start": 0.80, "end": 0.95, "midi": 64},  # +400 cents jump
        {"start": 0.95, "end": 1.60, "midi": 60},
    ]
    y_400, _, _ = synthesize(jump400_notes, vowel="a", style="mix", sr=SR, vibrato=False)
    u_400 = extract(y_400, SR, include_spectrogram=False)
    al_400 = align_sequences(y_400, u_400["f0"], u_400["t"], y_ref, ref_f0, ref_t, norm_notes, SR)
    _, _, ev_400, _ = detect_events_and_segments(
        u_400["t"], u_400["f0"], al_400["aligned_ref_t"], al_400["aligned_ref_f0"],
        al_400["cents_err"], u_400["loudness_db"], u_400["hnr"], u_400["h1h2"],
        u_400["sfr"], al_400["projected_notes"], passaggio_midi=64.0, rel_lufs=0.0,
    )
    assert any(e["type"] == "crack" and abs(e["t_start"] - 0.80) <= 0.08 for e in ev_400)


def test_events_dropout_and_flat():
    ref_notes = [{"start": 0.1, "end": 1.5, "midi": 58}]
    y_ref, ref_f0, norm_notes = synthesize(ref_notes, vowel="a", style="mix", sr=SR, vibrato=False)
    ref_t = np.arange(len(ref_f0)) * TIME_STEP

    # Dropout: replace 90ms (0.70..0.79s) with unvoiced noise at moderate energy
    y_drop = y_ref.copy()
    s_i, e_i = int(0.70 * SR), int(0.79 * SR)
    rng = np.random.default_rng(1)
    y_drop[s_i:e_i] = rng.normal(0.0, 0.08, size=e_i - s_i).astype(np.float32)

    u_drop = extract(y_drop, SR, include_spectrogram=False)
    al_drop = align_sequences(y_drop, u_drop["f0"], u_drop["t"], y_ref, ref_f0, ref_t, norm_notes, SR)
    _, _, ev_drop, _ = detect_events_and_segments(
        u_drop["t"], u_drop["f0"], al_drop["aligned_ref_t"], al_drop["aligned_ref_f0"],
        al_drop["cents_err"], u_drop["loudness_db"], u_drop["hnr"], u_drop["h1h2"],
        u_drop["sfr"], al_drop["projected_notes"], passaggio_midi=64.0, rel_lufs=0.0,
    )
    assert any(e["type"] == "dropout" for e in ev_drop), f"Expected dropout in {ev_drop}"

    # Flat: steady -50 cents
    flat_notes = [{"start": 0.1, "end": 1.5, "midi": 57.5}]
    y_flat, _, _ = synthesize(flat_notes, vowel="a", style="mix", sr=SR, vibrato=False)
    u_flat = extract(y_flat, SR, include_spectrogram=False)
    al_flat = align_sequences(y_flat, u_flat["f0"], u_flat["t"], y_ref, ref_f0, ref_t, norm_notes, SR)
    _, _, ev_flat, seg_flat = detect_events_and_segments(
        u_flat["t"], u_flat["f0"], al_flat["aligned_ref_t"], al_flat["aligned_ref_f0"],
        al_flat["cents_err"], u_flat["loudness_db"], u_flat["hnr"], u_flat["h1h2"],
        u_flat["sfr"], al_flat["projected_notes"], passaggio_midi=64.0, rel_lufs=0.0,
    )
    assert seg_flat[0]["verdict"] == "flat"
    assert any(e["type"] == "flat" for e in ev_flat)
