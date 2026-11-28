from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

import librosa
import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfiltfilt

from app.config import SR


def is_demucs_available() -> bool:
    return shutil.which("demucs") is not None


def separate_vocals(
    y_stereo_or_mono: np.ndarray,
    sr: int,
    target_sr: int = SR,
) -> tuple[np.ndarray, int, str]:
    """Separate lead vocals from an audio mix.

    Uses local Demucs if installed; otherwise uses fast built-in DSP vocal isolation
    (center-channel STFT mask + HPSS harmonic separation + vocal bandpass).
    """
    arr = np.asarray(y_stereo_or_mono, dtype=np.float32)

    if is_demucs_available():
        try:
            with tempfile.TemporaryDirectory() as td:
                in_wav = Path(td) / "input.wav"
                out_dir = Path(td) / "out"
                sf.write(str(in_wav), arr, sr, subtype="PCM_16")
                cmd = [
                    "demucs",
                    "--two-stems=vocals",
                    "-n",
                    "htdemucs",
                    "-o",
                    str(out_dir),
                    str(in_wav),
                ]
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
                if proc.returncode == 0:
                    voc_files = list(out_dir.rglob("vocals.wav"))
                    if voc_files:
                        voc, v_sr = sf.read(str(voc_files[0]), dtype="float32", always_2d=True)
                        voc_m = np.mean(voc, axis=1).astype(np.float32)
                        if v_sr != target_sr:
                            voc_m = librosa.resample(voc_m, orig_sr=v_sr, target_sr=target_sr).astype(np.float32)
                        return voc_m, target_sr, "demucs_ai"
        except Exception:
            pass

    if arr.ndim == 2 and arr.shape[1] >= 2:
        left = arr[:, 0].astype(np.float64)
        right = arr[:, 1].astype(np.float64)
        mid = 0.5 * (left + right)
        side = 0.5 * (left - right)
        n_fft = 2048
        hop = 512
        M = librosa.stft(mid.astype(np.float32), n_fft=n_fft, hop_length=hop)
        S = librosa.stft(side.astype(np.float32), n_fft=n_fft, hop_length=hop)
        mag_m = np.abs(M)
        mag_s = np.abs(S)
        mask = np.clip((mag_m - 0.85 * mag_s) / (mag_m + 1e-8), 0.08, 1.0)
        y_center = librosa.istft(M * mask, hop_length=hop, length=len(mid)).astype(np.float32)
        method = "dsp_center_hpss"
    else:
        y_center = (arr[:, 0] if arr.ndim == 2 else arr).astype(np.float32)
        method = "dsp_hpss"

    if sr != target_sr:
        y_center = librosa.resample(y_center, orig_sr=sr, target_sr=target_sr).astype(np.float32)

    y_harm, _ = librosa.effects.hpss(y_center, margin=2.0)

    sos_hp = butter(4, 85.0, btype="highpass", fs=target_sr, output="sos")
    sos_lp = butter(4, min(6500.0, target_sr * 0.45), btype="lowpass", fs=target_sr, output="sos")
    y_voc = sosfiltfilt(sos_hp, y_harm.astype(np.float64))
    y_voc = sosfiltfilt(sos_lp, y_voc).astype(np.float32)

    peak = float(np.max(np.abs(y_voc))) if len(y_voc) else 0.0
    if peak > 1e-6:
        y_voc = y_voc / peak * 0.85

    return y_voc, target_sr, method
