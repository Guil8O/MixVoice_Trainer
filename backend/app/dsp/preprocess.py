from __future__ import annotations

import numpy as np
import pyloudnorm as pyln
from scipy.signal import butter, sosfiltfilt, stft, istft

from app.config import SR, THRESHOLDS


def highpass(y: np.ndarray, sr: int = SR, cutoff: float = 80.0) -> np.ndarray:
    """Apply a 4th-order Butterworth high-pass filter."""
    if len(y) < 32 or cutoff <= 0 or cutoff >= sr * 0.45:
        return y.astype(np.float32)
    sos = butter(4, cutoff, btype="highpass", fs=sr, output="sos")
    return sosfiltfilt(sos, y.astype(np.float64)).astype(np.float32)


def apply_eq_curve(
    y: np.ndarray,
    sr: int,
    band_centers: list[float] | np.ndarray,
    gains_db: list[float] | np.ndarray,
) -> np.ndarray:
    """Apply smooth spectral EQ curve via STFT magnitude interpolation."""
    if len(y) < 512 or len(band_centers) == 0 or len(gains_db) == 0:
        return y.astype(np.float32)

    centers = np.asarray(band_centers, dtype=np.float64)
    gains = np.asarray(gains_db, dtype=np.float64)
    if np.allclose(gains, 0.0, atol=0.05):
        return y.astype(np.float32)

    nperseg = 1024
    noverlap = 768
    freqs, _, Zxx = stft(y.astype(np.float64), fs=sr, nperseg=nperseg, noverlap=noverlap)
    interp_db = np.interp(freqs, centers, gains, left=gains[0], right=gains[-1])
    gain_lin = (10.0 ** (interp_db / 20.0))[:, None]
    Zxx_eq = Zxx * gain_lin
    _, y_out = istft(Zxx_eq, fs=sr, nperseg=nperseg, noverlap=noverlap)
    if len(y_out) >= len(y):
        return y_out[: len(y)].astype(np.float32)
    padded = np.zeros(len(y), dtype=np.float32)
    padded[: len(y_out)] = y_out.astype(np.float32)
    return padded


def spectral_gate(
    y: np.ndarray,
    sr: int,
    noise_profile: dict | None,
    max_reduction_db: float | None = None,
) -> np.ndarray:
    """Soft spectral noise gate using measured noise spectrum profile."""
    if noise_profile is None or len(y) < 1024:
        return y.astype(np.float32)
    prof_freqs = np.asarray(noise_profile.get("freqs", []), dtype=np.float64)
    prof_mag = np.asarray(noise_profile.get("mag", []), dtype=np.float64)
    if len(prof_freqs) == 0 or len(prof_mag) == 0:
        return y.astype(np.float32)

    max_red_db = float(
        max_reduction_db if max_reduction_db is not None else THRESHOLDS["gate_max_reduction_db"]
    )
    min_gain = 10.0 ** (-max_red_db / 20.0)

    nperseg = 1024
    noverlap = 768
    freqs, _, Zxx = stft(y.astype(np.float64), fs=sr, nperseg=nperseg, noverlap=noverlap)
    noise_floor = np.interp(freqs, prof_freqs, prof_mag, left=prof_mag[0], right=prof_mag[-1])[:, None]
    mag = np.abs(Zxx)
    # Soft Wiener-like mask, gentle above 2x noise floor
    thresh = noise_floor * 1.8 + 1e-9
    ratio = np.clip((mag - noise_floor) / (thresh + 1e-9), 0.0, 1.0)
    gain = min_gain + (1.0 - min_gain) * ratio
    _, y_out = istft(Zxx * gain, fs=sr, nperseg=nperseg, noverlap=noverlap)
    if len(y_out) >= len(y):
        return y_out[: len(y)].astype(np.float32)
    padded = np.zeros(len(y), dtype=np.float32)
    padded[: len(y_out)] = y_out.astype(np.float32)
    return padded


def loudness_lufs(y: np.ndarray, sr: int = SR) -> float:
    """Compute integrated LUFS with RMS fallback for very short clips (<0.4s)."""
    y64 = np.asarray(y, dtype=np.float64)
    if len(y64) == 0 or np.max(np.abs(y64)) < 1e-8:
        return -70.0

    rms_db = float(20.0 * np.log10(np.sqrt(np.mean(y64**2)) + 1e-9) - 0.691)
    if len(y64) < int(0.45 * sr):
        return max(-70.0, rms_db)

    try:
        meter = pyln.Meter(sr)
        lufs = float(meter.integrated_loudness(y64))
        if not np.isfinite(lufs) or lufs < -70.0:
            return max(-70.0, rms_db)
        return lufs
    except Exception:
        return max(-70.0, rms_db)


def normalize_lufs(y: np.ndarray, sr: int = SR, target_lufs: float = -23.0) -> np.ndarray:
    """Normalize audio to target LUFS without hard clipping."""
    current = loudness_lufs(y, sr)
    if current <= -65.0:
        return y.astype(np.float32)
    gain_db = target_lufs - current
    gain = 10.0 ** (gain_db / 20.0)
    y_norm = y.astype(np.float64) * gain
    peak = np.max(np.abs(y_norm))
    if peak > 0.98:
        y_norm = y_norm * (0.98 / peak)
    return y_norm.astype(np.float32)
