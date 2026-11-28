import numpy as np
from scipy.signal import butter, fftconvolve, lfilter, sosfiltfilt

from app.config import SR
from app.dsp.calibration import analyze_noise, analyze_speech
from app.dsp.features import extract
from app.dsp.preprocess import apply_eq_curve, highpass
from app.references.synth import synthesize


def _make_speech_like():
    # Concatenate varied speaking vowels ("하나, 둘, 셋, 넷, 다섯") with realistic intonation
    parts = []
    for idx, vw in enumerate(["a", "u", "e", "i", "o"]):
        notes = [
            {"start": 0.05, "end": 0.22, "midi": 48 + idx},
            {"start": 0.23, "end": 0.42, "midi": 51 + idx},
        ]
        y_v, _, _ = synthesize(notes, vowel=vw, style="mix", sr=SR, seed=10 + idx, vibrato=False)
        parts.append(y_v)
        parts.append(np.zeros(int(0.20 * SR), dtype=np.float32))
    return np.concatenate(parts)


def test_calibration_clipping_warning():
    y = _make_speech_like()
    noise = analyze_noise(np.random.normal(0, 0.001, SR).astype(np.float32), SR)
    y_clip = np.clip(y * 3.0, -1.0, 1.0).astype(np.float32)
    res = analyze_speech(y_clip, noise, SR)
    assert "클리핑 감지" in res["warnings"]


def test_calibration_reverb_vs_dry():
    y = _make_speech_like()
    rng = np.random.default_rng(7)
    noise = analyze_noise(rng.normal(0, 0.0005, SR).astype(np.float32), SR)

    dry_res = analyze_speech(y, noise, SR)
    assert "방 울림 과다" not in dry_res["warnings"], f"Dry signal triggered reverb: {dry_res}"

    # Exponential decay noise IR with RT60 = 1.2s -> tau = 1.2 / 6.907755
    ir_len = int(1.5 * SR)
    t_ir = np.arange(ir_len) / SR
    tau = 1.2 / 6.907755
    ir = rng.normal(0, 1, size=ir_len) * np.exp(-t_ir / tau)
    ir[0] = 1.0
    ir = ir / np.sqrt(np.sum(ir**2))
    y_rev = fftconvolve(y, ir, mode="full")[: len(y) + int(0.8 * SR)].astype(np.float32)
    y_rev = y_rev / max(1.0, float(np.max(np.abs(y_rev))) / 0.8)

    rev_res = analyze_speech(y_rev, noise, SR)
    assert rev_res["rt60_sec"] > 0.6
    assert "방 울림 과다" in rev_res["warnings"], f"Reverb not flagged: {rev_res}"


def test_calibration_snr_warning():
    y = _make_speech_like() * 0.25
    rng = np.random.default_rng(11)
    # Mix noise at ~14dB SNR
    sig_rms = float(np.sqrt(np.mean(y**2)))
    noise_rms = sig_rms / (10.0 ** (14.0 / 20.0))
    noise_clip = rng.normal(0.0, noise_rms, size=SR * 2).astype(np.float32)
    noise = analyze_noise(noise_clip, SR)

    y_noisy = (y + rng.normal(0.0, noise_rms, size=len(y))).astype(np.float32)
    res = analyze_speech(y_noisy, noise, SR)
    assert res["snr_db"] < 20.0
    assert "배경 소음 높음" in res["warnings"]


def _peaking_eq(y, sr, center_hz, gain_db, q=1.5):
    A = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * np.pi * center_hz / sr
    alpha = np.sin(w0) / (2.0 * q)
    cos_w0 = np.cos(w0)
    b = np.array([1 + alpha * A, -2 * cos_w0, 1 - alpha * A])
    a = np.array([1 + alpha / A, -2 * cos_w0, 1 - alpha / A])
    return lfilter(b / a[0], a / a[0], y).astype(np.float32)


def test_calibration_two_mics_sfr_consistency():
    """Phone-like mic (300Hz HPF + 3kHz boost) vs flat mic after EQ calibration should match SFR within 15%."""
    speech_cal = _make_speech_like()
    sing_notes = [{"start": 0.1, "end": 1.2, "midi": 62}]
    sing_base, _, _ = synthesize(sing_notes, vowel="a", style="mix", sr=SR, vibrato=False)

    # Mic A: flat
    mic_a_cal = speech_cal.copy()
    mic_a_sing = sing_base.copy()

    # Mic B: realistic phone mic coloration (1st-order 260Hz rolloff + 3kHz +4.5dB presence boost)
    from scipy.signal import sosfilt
    sos_phone = butter(1, 260.0, btype="highpass", fs=SR, output="sos")
    mic_b_cal = _peaking_eq(sosfilt(sos_phone, speech_cal).astype(np.float32), SR, 3000.0, 4.5)
    mic_b_sing = _peaking_eq(sosfilt(sos_phone, sing_base).astype(np.float32), SR, 3000.0, 4.5)

    noise = analyze_noise(np.random.normal(0, 0.0005, SR).astype(np.float32), SR)
    cal_a = analyze_speech(mic_a_cal, noise, SR)
    cal_b = analyze_speech(mic_b_cal, noise, SR)

    comp_a = apply_eq_curve(highpass(mic_a_sing, SR, 80.0), SR, cal_a["eq_curve"]["band_centers"], cal_a["eq_curve"]["gains_db"])
    comp_b = apply_eq_curve(highpass(mic_b_sing, SR, 80.0), SR, cal_b["eq_curve"]["band_centers"], cal_b["eq_curve"]["gains_db"])

    sfr_a = float(np.median(extract(comp_a, SR, include_spectrogram=False)["sfr"]))
    sfr_b = float(np.median(extract(comp_b, SR, include_spectrogram=False)["sfr"]))
    rel_diff = abs(sfr_a - sfr_b) / max(sfr_a, sfr_b, 1e-6)
    assert rel_diff < 0.15, f"SFR deviation {rel_diff:.3f} (sfr_a={sfr_a:.4f}, sfr_b={sfr_b:.4f})"
