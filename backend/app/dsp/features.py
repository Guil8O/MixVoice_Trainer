from __future__ import annotations

import base64
from typing import Any

import librosa
import numpy as np
import parselmouth
from parselmouth.praat import call

from app.config import SR, THRESHOLDS, TIME_STEP


def _sample_praat_series(
    times_target: np.ndarray,
    praat_times: np.ndarray,
    praat_vals: np.ndarray,
    invalid_le: float | None = None,
) -> np.ndarray:
    """Snap/nearest-sample Praat frame values onto the uniform 10ms target grid."""
    out = np.full(len(times_target), np.nan, dtype=np.float64)
    if len(praat_times) == 0:
        return out
    idx = np.searchsorted(praat_times, times_target)
    idx_left = np.clip(idx - 1, 0, len(praat_times) - 1)
    idx_right = np.clip(idx, 0, len(praat_times) - 1)
    dist_left = np.abs(times_target - praat_times[idx_left])
    dist_right = np.abs(praat_times[idx_right] - times_target)
    nearest = np.where(dist_left <= dist_right, idx_left, idx_right)
    min_dist = np.minimum(dist_left, dist_right)
    vals = praat_vals[nearest].astype(np.float64)
    valid = np.isfinite(vals) & (min_dist <= TIME_STEP * 1.6)
    if invalid_le is not None:
        valid &= vals > invalid_le
    out[valid] = vals[valid]
    return out


def _compute_h1h2(
    y: np.ndarray,
    sr: int,
    t: np.ndarray,
    f0: np.ndarray,
) -> np.ndarray:
    """Vectorized H1-H2 (dB difference between fundamental and 2nd harmonic peaks)."""
    n_frames = len(t)
    h1h2 = np.full(n_frames, np.nan, dtype=np.float64)
    if len(y) < 256 or n_frames == 0:
        return h1h2

    win_len = min(len(y), max(512, int(0.04 * sr)))  # ~40 ms window
    n_fft = 4096
    half_win = win_len // 2
    y_pad = np.pad(y.astype(np.float64), (half_win, half_win), mode="constant")
    centers = np.clip(np.round(t * sr).astype(int) + half_win, half_win, len(y_pad) - half_win)

    # Frame matrix (n_frames, win_len)
    offsets = np.arange(-half_win, win_len - half_win)
    frames = y_pad[centers[:, None] + offsets[None, :]]
    frames = frames * np.hanning(win_len)[None, :]
    spec = np.abs(np.fft.rfft(frames, n=n_fft, axis=1)) + 1e-12
    spec_db = 20.0 * np.log10(spec)
    freqs = np.fft.rfftfreq(n_fft, d=1.0 / sr)

    voiced = np.isfinite(f0) & (f0 >= 50.0) & (2.0 * f0 < sr * 0.48)
    if not np.any(voiced):
        return h1h2

    v_idx = np.where(voiced)[0]
    v_f0 = f0[v_idx]

    # Search ±10% around f0 and 2*f0
    h1_lo = np.clip(np.floor(v_f0 * 0.90 / (sr / n_fft)).astype(int), 1, len(freqs) - 2)
    h1_hi = np.clip(np.ceil(v_f0 * 1.10 / (sr / n_fft)).astype(int) + 1, h1_lo + 1, len(freqs))
    h2_lo = np.clip(np.floor(2.0 * v_f0 * 0.90 / (sr / n_fft)).astype(int), 1, len(freqs) - 2)
    h2_hi = np.clip(np.ceil(2.0 * v_f0 * 1.10 / (sr / n_fft)).astype(int) + 1, h2_lo + 1, len(freqs))

    for k, fi in enumerate(v_idx):
        p1 = np.max(spec_db[fi, h1_lo[k] : h1_hi[k]])
        p2 = np.max(spec_db[fi, h2_lo[k] : h2_hi[k]])
        h1h2[fi] = float(p1 - p2)

    return h1h2


def extract(y: np.ndarray, sr: int = SR, include_spectrogram: bool = True) -> dict[str, Any]:
    """Extract 10ms frame-aligned acoustic features and summary spectral views."""
    y32 = np.asarray(y, dtype=np.float32)
    duration = float(len(y32) / sr)
    n_frames = max(1, int(np.floor(duration / TIME_STEP)))
    t = np.arange(n_frames, dtype=np.float64) * TIME_STEP

    snd = parselmouth.Sound(y32.astype(np.float64), sampling_frequency=sr)

    # F0 via Praat autocorrelation
    pitch = snd.to_pitch_ac(
        time_step=TIME_STEP,
        pitch_floor=THRESHOLDS["pitch_floor"],
        pitch_ceiling=THRESHOLDS["pitch_ceiling"],
    )
    pitch_times = pitch.xs()
    pitch_vals = pitch.selected_array["frequency"]
    f0 = _sample_praat_series(t, pitch_times, pitch_vals, invalid_le=0.0)

    # HNR via Praat cross-correlation
    harm = snd.to_harmonicity_cc(time_step=TIME_STEP, minimum_pitch=60.0)
    hnr_raw = _sample_praat_series(t, harm.xs(), harm.values[0], invalid_le=-150.0)
    hnr = np.clip(hnr_raw, -10.0, 45.0)
    hnr[~np.isfinite(f0)] = np.nan

    # Formants F1, F2
    formant = snd.to_formant_burg(
        time_step=TIME_STEP,
        max_number_of_formants=5,
        maximum_formant=5500.0,
    )
    f_times = np.array([formant.get_time_from_frame_number(i + 1) for i in range(formant.get_number_of_frames())])
    f1_vals = np.array(
        [formant.get_value_at_time(1, float(ft)) for ft in f_times],
        dtype=np.float64,
    )
    f2_vals = np.array(
        [formant.get_value_at_time(2, float(ft)) for ft in f_times],
        dtype=np.float64,
    )
    f1 = _sample_praat_series(t, f_times, f1_vals, invalid_le=0.0)
    f2 = _sample_praat_series(t, f_times, f2_vals, invalid_le=0.0)

    # Frame loudness dBFS (25 ms window)
    win_l = max(64, int(0.025 * sr))
    half_l = win_l // 2
    y_pad = np.pad(y32.astype(np.float64), (half_l, half_l), mode="constant")
    centers = np.clip(np.round(t * sr).astype(int) + half_l, half_l, len(y_pad) - half_l)
    offsets_l = np.arange(-half_l, win_l - half_l)
    l_frames = y_pad[centers[:, None] + offsets_l[None, :]]
    rms = np.sqrt(np.mean(l_frames**2, axis=1) + 1e-12)
    loudness_db = 20.0 * np.log10(rms)

    # H1 - H2
    h1h2 = _compute_h1h2(y32, sr, t, f0)

    # Singer's Formant Ratio (2.5-4kHz / 50-5000Hz) via vectorized STFT
    n_fft_sfr = 1024
    hop_sfr = max(1, int(round(sr * TIME_STEP)))
    S = np.abs(librosa.stft(y32, n_fft=n_fft_sfr, hop_length=hop_sfr, center=True)) ** 2
    sfr_freqs = librosa.fft_frequencies(sr=sr, n_fft=n_fft_sfr)
    band_sf = (sfr_freqs >= 2500.0) & (sfr_freqs <= 4000.0)
    band_tot = (sfr_freqs >= 50.0) & (sfr_freqs <= 5000.0)
    e_sf = np.sum(S[band_sf, :], axis=0)
    e_tot = np.sum(S[band_tot, :], axis=0) + 1e-12
    sfr_raw = e_sf / e_tot
    stft_times = librosa.frames_to_time(np.arange(S.shape[1]), sr=sr, hop_length=hop_sfr)
    sfr = np.interp(t, stft_times, sfr_raw)
    sfr_db = 10.0 * np.log10(np.clip(sfr, 1e-9, None))

    # Jitter and Shimmer via Praat
    jitter_local = 0.0
    shimmer_local = 0.0
    try:
        if np.sum(np.isfinite(f0)) >= 5:
            pp = call(snd, "To PointProcess (periodic, cc)", THRESHOLDS["pitch_floor"], THRESHOLDS["pitch_ceiling"])
            j_val = call(pp, "Get jitter (local)", 0.0, 0.0, 0.0001, 0.02, 1.3)
            s_val = call([snd, pp], "Get shimmer (local)", 0.0, 0.0, 0.0001, 0.02, 1.3, 1.6)
            if np.isfinite(j_val):
                jitter_local = float(j_val)
            if np.isfinite(s_val):
                shimmer_local = float(s_val)
    except Exception:
        pass

    # Waveform peaks (up to 1000 bins)
    n_bins = min(1000, max(10, len(y32)))
    chunks = np.array_split(y32, n_bins)
    wf_min = np.array([float(np.min(c)) for c in chunks], dtype=np.float32)
    wf_max = np.array([float(np.max(c)) for c in chunks], dtype=np.float32)

    # Mel spectrogram uint8 base64 (128 bands, max 600 frames)
    spec_info = {"data": "", "n_mels": 128, "n_frames": 0, "duration": duration}
    if include_spectrogram and len(y32) >= 256:
        mel = librosa.feature.melspectrogram(
            y=y32, sr=sr, n_mels=128, n_fft=1024, hop_length=hop_sfr, fmin=50.0, fmax=min(8000.0, sr * 0.49)
        )
        mel_db = librosa.power_to_db(mel, ref=np.max)
        if mel_db.shape[1] > 600:
            step_idx = np.linspace(0, mel_db.shape[1] - 1, 600).astype(int)
            mel_db = mel_db[:, step_idx]
        # Map [-80, 0] dB to [0, 255]
        mel_u8 = np.clip((mel_db + 80.0) / 80.0 * 255.0, 0.0, 255.0).astype(np.uint8)
        spec_info = {
            "data": base64.b64encode(mel_u8.tobytes()).decode("ascii"),
            "n_mels": int(mel_u8.shape[0]),
            "n_frames": int(mel_u8.shape[1]),
            "duration": duration,
        }

    return {
        "t": t,
        "f0": f0,
        "loudness_db": loudness_db,
        "hnr": hnr,
        "h1h2": h1h2,
        "f1": f1,
        "f2": f2,
        "sfr": sfr,
        "sfr_db": sfr_db,
        "jitter": jitter_local,
        "shimmer": shimmer_local,
        "duration": duration,
        "waveform": {"min": wf_min, "max": wf_max},
        "spectrogram": spec_info,
    }
