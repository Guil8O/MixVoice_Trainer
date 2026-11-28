from __future__ import annotations

from typing import Any

import librosa
import numpy as np
from scipy.signal import lfilter

from app.config import SR, TIME_STEP

# Vowel formant frequencies (F1, F2, F3) in Hz and bandwidths (B1, B2, B3)
VOWEL_FORMANTS: dict[str, tuple[tuple[float, float, float], tuple[float, float, float]]] = {
    "a": ((800.0, 1200.0, 2500.0), (80.0, 100.0, 140.0)),
    "e": ((500.0, 1850.0, 2550.0), (70.0, 100.0, 140.0)),
    "i": ((300.0, 2300.0, 3000.0), (60.0, 110.0, 150.0)),
    "o": ((480.0, 880.0, 2400.0), (70.0, 90.0, 140.0)),
    "u": ((350.0, 800.0, 2400.0), (65.0, 85.0, 140.0)),
    "ng": ((280.0, 1100.0, 2200.0), (90.0, 130.0, 180.0)),
    "nay": ((650.0, 1950.0, 2750.0), (75.0, 105.0, 140.0)),
    "mum": ((550.0, 1050.0, 2450.0), (80.0, 110.0, 150.0)),
}


def _resonator_coeffs(freq: float, bw: float, sr: int) -> tuple[np.ndarray, np.ndarray]:
    """2nd-order digital resonator filter."""
    r = np.exp(-np.pi * bw / sr)
    theta = 2.0 * np.pi * freq / sr
    a = np.array([1.0, -2.0 * r * np.cos(theta), r * r], dtype=np.float64)
    b = np.array([1.0 - 2.0 * r * np.cos(theta) + r * r], dtype=np.float64)
    return b, a


def _spectral_tilt_filter(y: np.ndarray, sr: int, tilt_alpha: float) -> np.ndarray:
    """Simple 1-pole lowpass/tilt filter to control H1 vs higher harmonic roll-off."""
    if abs(tilt_alpha) < 1e-4:
        return y
    b = np.array([1.0 - tilt_alpha], dtype=np.float64)
    a = np.array([1.0, -tilt_alpha], dtype=np.float64)
    return lfilter(b, a, y)


def _peaking_boost(y: np.ndarray, sr: int, center_hz: float, gain_db: float, q: float = 2.5) -> np.ndarray:
    """Apply a peaking EQ filter (used for singer's formant ~3kHz)."""
    if abs(gain_db) < 0.1:
        return y
    A = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * np.pi * center_hz / sr
    alpha = np.sin(w0) / (2.0 * q)
    cos_w0 = np.cos(w0)
    b0 = 1.0 + alpha * A
    b1 = -2.0 * cos_w0
    b2 = 1.0 - alpha * A
    a0 = 1.0 + alpha / A
    a1 = -2.0 * cos_w0
    a2 = 1.0 - alpha / A
    b = np.array([b0 / a0, b1 / a0, b2 / a0], dtype=np.float64)
    a = np.array([1.0, a1 / a0, a2 / a0], dtype=np.float64)
    return lfilter(b, a, y)


def synthesize(
    notes: list[dict[str, Any]],
    vowel: str = "a",
    style: str = "mix",
    sr: int = SR,
    seed: int = 42,
    vibrato: bool = True,
) -> tuple[np.ndarray, np.ndarray, list[dict[str, Any]]]:
    """Synthesize expressive vocal phrase with Rosenberg glottal pulse + formant resonators.

    Returns (audio_float32, truth_f0_10ms, normalized_notes).
    """
    rng = np.random.default_rng(seed)
    if not notes:
        return np.zeros(sr, dtype=np.float32), np.full(100, np.nan), []

    total_dur = max(float(n["end"]) for n in notes) + 0.15
    n_samples = int(round(total_dur * sr))
    t_samples = np.arange(n_samples, dtype=np.float64) / sr

    f0_samp = np.full(n_samples, np.nan, dtype=np.float64)
    env = np.zeros(n_samples, dtype=np.float64)

    sorted_notes = sorted(notes, key=lambda x: float(x["start"]))
    norm_notes: list[dict[str, Any]] = []

    for idx, note in enumerate(sorted_notes):
        s_t = float(note["start"])
        e_t = float(note["end"])
        midi = float(note["midi"])
        target_hz = float(librosa.midi_to_hz(midi))
        norm_notes.append(
            {
                "start": round(s_t, 3),
                "end": round(e_t, 3),
                "midi": round(midi, 2),
                "note_name": librosa.midi_to_note(int(round(midi)), octave=True, unicode=False),
            }
        )

        s_i = max(0, int(round(s_t * sr)))
        e_i = min(n_samples, int(round(e_t * sr)))
        if e_i <= s_i:
            continue

        seg_len = e_i - s_i
        seg_t = np.arange(seg_len, dtype=np.float64) / sr
        seg_f0 = np.full(seg_len, target_hz, dtype=np.float64)

        # Portamento 40ms from previous note if adjacent
        if idx > 0 and s_t - float(sorted_notes[idx - 1]["end"]) < 0.08:
            prev_hz = float(librosa.midi_to_hz(float(sorted_notes[idx - 1]["midi"])))
            glide_n = min(seg_len, int(0.04 * sr))
            if glide_n > 2:
                alpha_g = np.linspace(0.0, 1.0, glide_n)
                seg_f0[:glide_n] = prev_hz * ((target_hz / prev_hz) ** alpha_g)

        # Vibrato 5.5 Hz ±30 cents starting after 250ms
        if vibrato and seg_len > int(0.28 * sr):
            vib_start = int(0.25 * sr)
            vib_t = seg_t[vib_start:] - 0.25
            ramp = np.clip(vib_t / 0.15, 0.0, 1.0)
            cents_mod = 30.0 * ramp * np.sin(2.0 * np.pi * 5.5 * vib_t)
            seg_f0[vib_start:] *= 2.0 ** (cents_mod / 1200.0)

        f0_samp[s_i:e_i] = seg_f0

        # Smooth ADSR-like envelope
        att = min(seg_len // 3, int(0.025 * sr))
        rel = min(seg_len // 3, int(0.035 * sr))
        note_env = np.ones(seg_len, dtype=np.float64)
        if att > 1:
            note_env[:att] = np.linspace(0.0, 1.0, att)
        if rel > 1:
            note_env[-rel:] = np.linspace(1.0, 0.0, rel)
        env[s_i:e_i] = np.maximum(env[s_i:e_i], note_env)

    # Generate glottal source via phase integration
    voiced_mask = np.isfinite(f0_samp)
    f0_fill = np.where(voiced_mask, f0_samp, 150.0)
    # Subtle natural jitter (~0.25%)
    jitter_noise = rng.normal(0.0, 0.0025, size=n_samples)
    inst_freq = f0_fill * (1.0 + jitter_noise)
    phase = np.cumsum(inst_freq / sr) % 1.0

    # Style parameters: open quotient, spectral tilt, breathiness, 3kHz singer's formant boost
    style_l = style.lower()
    if style_l == "chest":
        oq, tilt, breath_amp, sf_boost = 0.42, 0.25, 0.02, 3.0
    elif style_l in ("head", "falsetto"):
        oq, tilt, breath_amp, sf_boost = 0.78, 0.88, 0.10, -2.0
    elif style_l == "belt":
        oq, tilt, breath_amp, sf_boost = 0.38, 0.15, 0.015, 10.0
    else:  # mix
        oq, tilt, breath_amp, sf_boost = 0.54, 0.55, 0.035, 8.0

    # Rosenberg glottal pulse (derivative-like smooth pulse for rich harmonics)
    tp = oq * 0.72
    tn = oq * 0.28
    glottal = np.zeros(n_samples, dtype=np.float64)
    m1 = phase < tp
    m2 = (phase >= tp) & (phase < tp + tn)
    glottal[m1] = 0.5 * (1.0 - np.cos(np.pi * phase[m1] / tp))
    glottal[m2] = np.cos(0.5 * np.pi * (phase[m2] - tp) / tn)
    # Differentiate pulse (lip radiation) to remove DC and brighten glottal spectrum
    source = np.diff(glottal, prepend=glottal[0])
    source = _spectral_tilt_filter(source, sr, tilt)

    # Add aspirated breath noise
    breath = rng.normal(0.0, 1.0, size=n_samples)
    source = source + breath_amp * np.std(source) * breath
    source = source * np.where(voiced_mask, env, 0.0)

    # Apply vowel formant resonators in parallel-plus-cascade blend for realistic 2.5-4kHz presence
    formants, bws = VOWEL_FORMANTS.get(vowel.lower(), VOWEL_FORMANTS["a"])
    out_cascade = source.copy()
    for f_hz, bw_hz in zip(formants, bws):
        if f_hz < sr * 0.45:
            b, a = _resonator_coeffs(f_hz, bw_hz, sr)
            out_cascade = lfilter(b, a, out_cascade)

    # Parallel F3 / singer's ring branch so 2.5-4kHz harmonics aren't overly attenuated by cascade rolloff
    b3, a3 = _resonator_coeffs(3100.0, 550.0, sr)
    ring_branch = lfilter(b3, a3, source)
    ring_weight = 0.05 if style_l in ("head", "falsetto") else (0.14 if style_l == "chest" else 0.24)
    out = out_cascade + ring_weight * ring_branch

    # Apply 3 kHz singer's formant shaping
    out = _peaking_boost(out, sr, center_hz=3000.0, gain_db=sf_boost, q=2.2)

    # Normalize amplitude cleanly to -18 dBFS peak ~ 0.65
    peak = np.max(np.abs(out))
    if peak > 1e-8:
        out = out / peak * 0.65

    # Ground-truth F0 on 10ms grid
    n_frames = max(1, int(np.floor(total_dur / TIME_STEP)))
    t_frames = np.arange(n_frames, dtype=np.float64) * TIME_STEP
    idx_frames = np.clip(np.round(t_frames * sr).astype(int), 0, n_samples - 1)
    truth_f0 = f0_samp[idx_frames]

    return out.astype(np.float32), truth_f0, norm_notes
