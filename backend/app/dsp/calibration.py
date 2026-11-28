from __future__ import annotations

from typing import Any

import numpy as np
from scipy.signal import stft

from app.config import SR, THRESHOLDS
from app.dsp.preprocess import highpass, loudness_lufs
from app.i18n import tr

# 1/3-octave center frequencies (Hz) from 100 Hz to 6300 Hz
EQ_BAND_CENTERS = [
    100.0, 125.0, 160.0, 200.0, 250.0, 315.0, 400.0, 500.0, 630.0,
    800.0, 1000.0, 1250.0, 1600.0, 2000.0, 2500.0, 3150.0, 4000.0, 5000.0, 6300.0,
]

# Approximate Byrne (1994) Long-Term Average Speech Spectrum (relative dB)
LTASS_TARGET_DB = np.array([
    -17.0, -11.0, -5.0, -1.0, 1.0, 2.0, 2.0, 1.0, -1.0,
    -4.0, -7.0, -9.5, -12.5, -15.0, -17.5, -19.5, -23.0, -27.0, -31.0,
], dtype=np.float64)


def analyze_noise(y: np.ndarray, sr: int = SR) -> dict[str, Any]:
    """Measure noise floor (dBFS) and spectral profile from a 3s silent clip."""
    y32 = np.asarray(y, dtype=np.float32)
    if len(y32) < 64:
        return {"noise_floor_db": -70.0, "noise_profile": {"freqs": [], "mag": []}}

    rms = float(np.sqrt(np.mean(y32.astype(np.float64) ** 2) + 1e-12))
    noise_floor_db = float(20.0 * np.log10(rms))

    nperseg = min(1024, len(y32))
    noverlap = nperseg // 2
    freqs, _, Zxx = stft(y32.astype(np.float64), fs=sr, nperseg=nperseg, noverlap=noverlap)
    med_mag = np.median(np.abs(Zxx), axis=1)

    return {
        "noise_floor_db": round(noise_floor_db, 2),
        "noise_profile": {
            "freqs": freqs.tolist(),
            "mag": med_mag.tolist(),
        },
    }


def estimate_rt60(y: np.ndarray, sr: int, noise_floor_db: float) -> float:
    """Estimate room RT60 from speech/syllable decay tails."""
    y_hp = highpass(y, sr, cutoff=100.0)
    win = max(64, int(0.03 * sr))
    hop = max(32, int(0.01 * sr))
    if len(y_hp) < win * 4:
        return 0.25

    n_frames = (len(y_hp) - win) // hop + 1
    idx = np.arange(n_frames)[:, None] * hop + np.arange(win)[None, :]
    rms = np.sqrt(np.mean(y_hp[idx].astype(np.float64) ** 2, axis=1) + 1e-12)
    env_db = 20.0 * np.log10(rms)
    # 50 ms smoothing to suppress speckle in reverberant tails
    if len(env_db) >= 7:
        env_db = np.convolve(env_db, np.ones(5) / 5.0, mode="same")

    dt = hop / sr
    slopes_db_per_s: list[float] = []
    peak_thresh = max(noise_floor_db + 12.0, float(np.max(env_db)) - 20.0)
    floor_thresh = noise_floor_db + 4.0

    # 1. Check final decay tail after the last active speech peak
    active_indices = np.where(env_db >= peak_thresh)[0]
    if len(active_indices) > 0:
        last_act = int(active_indices[-1])
        if len(env_db) - last_act >= 6:
            j = last_act + 1
            while j < len(env_db) - 1 and env_db[j] > floor_thresh:
                j += 1
            seg = env_db[last_act : j + 1]
            if len(seg) >= 6 and float(seg[0] - np.min(seg)) >= 8.0:
                t_seg = np.arange(len(seg)) * dt
                slope = float(np.polyfit(t_seg, seg, 1)[0])
                if slope < -10.0:
                    slopes_db_per_s.append(-slope)

    # 2. Check mid-utterance syllable decay tails
    i = 2
    while i < len(env_db) - 6:
        if env_db[i] >= env_db[i - 1] and env_db[i] > env_db[i + 1] + 0.3 and env_db[i] > peak_thresh:
            start_i = i
            j = i + 1
            while j < len(env_db) - 1:
                if env_db[j] <= floor_thresh or (env_db[j] - env_db[j - 1] > 4.0):
                    break
                j += 1
            end_i = j
            drop_db = float(env_db[start_i] - np.min(env_db[start_i : end_i + 1]))
            dur = (end_i - start_i) * dt
            if dur >= 0.08 and drop_db >= 8.0:
                seg = env_db[start_i : end_i + 1]
                t_seg = np.arange(len(seg)) * dt
                slope = float(np.polyfit(t_seg, seg, 1)[0])
                if slope < -10.0:
                    pred = slope * t_seg + np.mean(seg - slope * t_seg)
                    ss_res = float(np.sum((seg - pred) ** 2))
                    ss_tot = float(np.sum((seg - np.mean(seg)) ** 2) + 1e-9)
                    if 1.0 - ss_res / ss_tot >= 0.55:
                        slopes_db_per_s.append(-slope)
            i = max(i + 1, end_i)
        else:
            i += 1

    if not slopes_db_per_s:
        return 0.25

    median_slope = float(np.median(slopes_db_per_s))
    rt60 = float(np.clip(60.0 / max(median_slope, 10.0), 0.10, 3.0))
    return round(rt60, 2)


def _compute_eq_curve(y: np.ndarray, sr: int) -> tuple[dict[str, Any], float]:
    """Compute 1/3-octave LTAS compensation curve and low-frequency proximity ratio."""
    nperseg = min(2048, len(y))
    if nperseg < 256:
        return {"band_centers": EQ_BAND_CENTERS, "gains_db": [0.0] * len(EQ_BAND_CENTERS)}, 0.0

    freqs, _, Zxx = stft(y.astype(np.float64), fs=sr, nperseg=nperseg, noverlap=nperseg // 2)
    power = np.mean(np.abs(Zxx) ** 2, axis=1) + 1e-16

    # Proximity effect: ratio of 40-120 Hz energy vs 40-4000 Hz energy
    low_band = (freqs >= 40.0) & (freqs <= 120.0)
    ref_band = (freqs >= 40.0) & (freqs <= 4000.0)
    prox_ratio = float(np.sum(power[low_band]) / (np.sum(power[ref_band]) + 1e-16))

    measured_db = []
    for fc in EQ_BAND_CENTERS:
        lo = fc / (2.0 ** (1.0 / 6.0))
        hi = fc * (2.0 ** (1.0 / 6.0))
        mask = (freqs >= lo) & (freqs <= hi)
        if np.any(mask):
            band_pow = float(np.mean(power[mask]))
            measured_db.append(10.0 * np.log10(band_pow))
        else:
            measured_db.append(-80.0)

    measured = np.array(measured_db, dtype=np.float64)
    # Normalize both relative to mid-band (500Hz-2kHz) mean so low-cut / 3kHz mic bumps don't skew reference
    core_mask = (np.array(EQ_BAND_CENTERS) >= 500.0) & (np.array(EQ_BAND_CENTERS) <= 2000.0)
    measured_rel = measured - np.mean(measured[core_mask])
    target_rel = LTASS_TARGET_DB - np.mean(LTASS_TARGET_DB[core_mask])

    diff = target_rel - measured_rel
    diff_smooth = np.convolve(np.pad(diff, 1, mode="edge"), [0.05, 0.90, 0.05], mode="valid")
    gains_db = np.clip(diff_smooth, -6.0, 6.0)

    return {
        "band_centers": EQ_BAND_CENTERS,
        "gains_db": [round(float(g), 2) for g in gains_db],
    }, round(prox_ratio, 3)


def build_advice(
    speech_lufs: float,
    snr_db: float,
    clipping_ratio: float,
    rt60_sec: float,
    proximity_ratio: float,
) -> tuple[list[str], list[str]]:
    """Generate localized warnings and concrete calibration advice."""
    warnings: list[str] = []
    advice: list[str] = []

    if clipping_ratio > THRESHOLDS["clip_ratio_warn"]:
        warnings.append(tr("클리핑 감지", "Clipping Detected"))
        advice.append(
            tr(
                "클리핑: 마이크 게인을 낮추거나 입에서 주먹 하나 거리(15~20cm)로 떨어져 주세요.",
                "Clipping: Lower your mic gain or stay about a fist's distance (15–20 cm) from the microphone.",
            )
        )

    if speech_lufs < THRESHOLDS["low_input_lufs"]:
        warnings.append(tr("입력 레벨 낮음", "Low Input Level"))
        advice.append(
            tr(
                "입력이 너무 작습니다: 게인을 +6dB 올리거나 마이크에 15cm 가까이 다가오세요.",
                "Input level is too low: Raise mic gain by +6 dB or move within 15 cm of the mic.",
            )
        )

    if snr_db < THRESHOLDS["snr_warn_db"]:
        warnings.append(tr("배경 소음 높음", "High Background Noise"))
        advice.append(
            tr(
                "SNR 20dB 미만: 선풍기, 에어컨, 창문 소음을 끄고 조용한 공간에서 측정하세요.",
                "SNR below 20 dB: Turn off fans/AC, close windows, and measure in a quieter room.",
            )
        )

    if rt60_sec > THRESHOLDS["rt60_warn_sec"]:
        warnings.append(tr("방 울림 과다", "Excessive Room Reverb"))
        advice.append(
            tr(
                "방 울림 과다: 마이크 1m 이내에서 녹음하고 커튼, 이불, 옷장 근처에서 불러 울림을 줄이세요.",
                "Excessive room echo: Record within 1 m of the mic and sing near curtains, blankets, or a closet.",
            )
        )

    if proximity_ratio > THRESHOLDS["proximity_low_ratio_warn"]:
        warnings.append(tr("근접 효과(저음 과다)", "Proximity Effect (Excess Bass)"))
        advice.append(
            tr(
                "저음이 과도합니다: 마이크와 최소 15cm 거리를 유지하고 정면에서 약간 비켜서 노래하세요.",
                "Too much low-end buildup: Stay at least 15 cm from the mic and sing slightly off-axis.",
            )
        )

    if not warnings:
        advice.append(
            tr(
                "마이크 상태가 양호합니다. 현재 거리와 게인을 유지해 연습을 시작하세요.",
                "Microphone setup looks great. Keep your current distance and gain to start practicing.",
            )
        )

    return warnings, advice


def analyze_speech(
    y: np.ndarray,
    noise_analysis: dict[str, Any],
    sr: int = SR,
) -> dict[str, Any]:
    """Analyze calibration speech sample against measured noise floor."""
    y32 = np.asarray(y, dtype=np.float32)
    noise_floor_db = float(noise_analysis.get("noise_floor_db", -60.0))

    clipping_ratio = float(np.mean(np.abs(y32) >= THRESHOLDS["clip_level"])) if len(y32) > 0 else 0.0
    speech_lufs = loudness_lufs(y32, sr)

    # Active speech RMS dB (top 60% energy frames) for robust SNR
    win = max(64, int(0.025 * sr))
    if len(y32) >= win:
        n_frames = len(y32) // win
        frames = y32[: n_frames * win].reshape(n_frames, win)
        frame_rms_db = 20.0 * np.log10(np.sqrt(np.mean(frames.astype(np.float64) ** 2, axis=1) + 1e-12))
        active_db = float(np.percentile(frame_rms_db, 75))
    else:
        active_db = float(20.0 * np.log10(np.sqrt(np.mean(y32.astype(np.float64) ** 2) + 1e-12)))

    snr_db = float(active_db - noise_floor_db)
    rt60_sec = estimate_rt60(y32, sr, noise_floor_db)
    eq_curve, prox_ratio = _compute_eq_curve(y32, sr)

    warnings, advice = build_advice(speech_lufs, snr_db, clipping_ratio, rt60_sec, prox_ratio)

    return {
        "baseline_lufs": round(float(speech_lufs), 2),
        "noise_floor_db": round(noise_floor_db, 2),
        "snr_db": round(snr_db, 2),
        "clipping_ratio": round(clipping_ratio, 5),
        "rt60_sec": round(rt60_sec, 2),
        "proximity_low_ratio": prox_ratio,
        "eq_curve": eq_curve,
        "noise_profile": noise_analysis.get("noise_profile", {"freqs": [], "mag": []}),
        "warnings": warnings,
        "advice": advice,
    }
