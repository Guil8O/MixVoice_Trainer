from __future__ import annotations

import uuid
from typing import Any

import librosa
import numpy as np

from app import db
from app.audio_io import load_wav_file, save_wav, trim_silence
from app.coach.llm import generate_llm_coach
from app.coach.ollama import generate_ollama_coach
from app.coach.rules import generate_rule_coach
from app.config import SR, THRESHOLDS, TIME_STEP, get_data_dir
from app.dsp.align import align_sequences
from app.dsp.events import detect_events_and_segments
from app.dsp.features import extract
from app.dsp.preprocess import apply_eq_curve, highpass, loudness_lufs, normalize_lufs, spectral_gate
from app.dsp.scoring import compute_scores
from app.i18n import tr


def _nan_to_none(arr: np.ndarray | list[float], decimals: int = 2) -> list[float | None]:
    out: list[float | None] = []
    for v in arr:
        fv = float(v)
        if np.isfinite(fv):
            out.append(round(fv, decimals))
        else:
            out.append(None)
    return out


def _estimate_bleed_score(y_user: np.ndarray, y_ref: np.ndarray, sr: int = SR) -> float:
    """Estimate normalized cross-correlation (0..1) between recording and reference at 8kHz (0..500ms lag)."""
    if len(y_user) < int(0.4 * sr) or len(y_ref) < int(0.4 * sr):
        return 0.0
    sr_lo = 8000
    u8 = librosa.resample(highpass(y_user, sr, 120.0), orig_sr=sr, target_sr=sr_lo)
    r8 = librosa.resample(highpass(y_ref, sr, 120.0), orig_sr=sr, target_sr=sr_lo)

    n = min(len(u8), len(r8), sr_lo * 8)
    u8 = u8[:n] - np.mean(u8[:n])
    r8 = r8[:n] - np.mean(r8[:n])
    denom = float(np.linalg.norm(u8) * np.linalg.norm(r8))
    if denom < 1e-8:
        return 0.0

    # FFT cross-correlation for lags 0..500ms
    fft_len = 1 << int(np.ceil(np.log2(2 * n)))
    cc = np.fft.irfft(np.fft.rfft(u8, fft_len) * np.conj(np.fft.rfft(r8, fft_len)), fft_len)
    max_lag = min(int(0.5 * sr_lo), n - 1)
    # Also check negative lags slightly (-100ms..+500ms) for offset tolerance
    pos_lags = cc[: max_lag + 1]
    neg_lags = cc[-int(0.1 * sr_lo) :]
    peak = float(max(np.max(np.abs(pos_lags)), np.max(np.abs(neg_lags))))
    return round(float(np.clip(peak / denom, 0.0, 1.0)), 3)


def analyze_attempt(
    y_orig: np.ndarray,
    orig_sr: int,
    y_22k: np.ndarray,
    reference: dict[str, Any],
    guide_played: bool = False,
    ref_start_in_recording: float = 0.0,
    use_llm: bool = True,
) -> dict[str, Any]:
    """Run the complete 11-step vocal analysis pipeline and persist the attempt."""
    attempt_id = f"att_{uuid.uuid4().hex[:10]}"
    data_dir = get_data_dir()
    audio_path = data_dir / "audio" / "attempts" / f"{attempt_id}.wav"
    save_wav(audio_path, y_orig, orig_sr)

    profile = db.get_profile()
    mic_profile = db.get_active_mic_profile()
    prev_attempt = db.get_latest_attempt_for_ref(reference["id"])
    frequent_tags = db.get_frequent_problem_tags()

    # Load reference audio & data
    y_ref, _ = load_wav_file(reference["audio_path"], target_sr=SR)
    ref_data = reference["data"]
    ref_t = np.asarray(ref_data["t"], dtype=np.float64)
    ref_f0 = np.asarray([np.nan if v is None else float(v) for v in ref_data["f0"]], dtype=np.float64)
    ref_notes = ref_data.get("notes", [])

    # Step 2: Quality checks (clipping, SNR, bleed)
    clipping_ratio = float(np.mean(np.abs(y_22k) >= THRESHOLDS["clip_level"])) if len(y_22k) else 0.0
    noise_floor_db = float(mic_profile["noise_floor_db"]) if mic_profile else -55.0
    baseline_lufs = float(mic_profile["baseline_lufs"]) if mic_profile else -26.0

    # Active speech RMS dB for SNR
    win = max(64, int(0.025 * SR))
    if len(y_22k) >= win:
        nf = len(y_22k) // win
        fr = y_22k[: nf * win].reshape(nf, win)
        fr_db = 20.0 * np.log10(np.sqrt(np.mean(fr.astype(np.float64) ** 2, axis=1) + 1e-12))
        sig_db = float(np.percentile(fr_db, 75))
    else:
        sig_db = float(20.0 * np.log10(np.sqrt(np.mean(y_22k.astype(np.float64) ** 2) + 1e-12)))
    snr_db = float(sig_db - noise_floor_db)

    # Slice recording from ref_start_in_recording if guide was played
    y_work = y_22k
    if guide_played and ref_start_in_recording > 0.05:
        start_samp = int(round(ref_start_in_recording * SR))
        if start_samp < len(y_22k) - int(0.4 * SR):
            y_work = y_22k[start_samp:]

    bleed_score = _estimate_bleed_score(y_work, y_ref, SR) if guide_played else 0.0

    quality_warnings: list[str] = []
    if clipping_ratio > THRESHOLDS["clip_ratio_warn"]:
        quality_warnings.append(
            tr(
                "클리핑이 감지되었습니다. 마이크 게인을 낮추거나 조금 떨어져서 불러주세요.",
                "Audio clipping detected. Lower your microphone gain or step back slightly.",
            )
        )
    if snr_db < THRESHOLDS["snr_warn_db"]:
        quality_warnings.append(
            tr(
                f"배경 소음이 높습니다 (SNR {snr_db:.1f}dB). 주변 소음을 줄여 주세요.",
                f"High background noise (SNR {snr_db:.1f} dB). Please move to a quieter space.",
            )
        )
    if bleed_score > THRESHOLDS["bleed_corr_warn"]:
        quality_warnings.append(
            tr(
                "스피커 반주 누출이 의심됩니다. 정확한 분석을 위해 이어폰을 착용해 주세요.",
                "Speaker bleed detected. Please wear headphones for accurate vocal analysis.",
            )
        )

    # Step 3: Relative LUFS BEFORE normalization
    raw_lufs = loudness_lufs(y_work, SR)
    rel_lufs = float(raw_lufs - baseline_lufs)

    # Step 4: Preprocessing (80Hz HPF -> mic EQ -> conditional noise gate -> normalize)
    y_proc = highpass(y_work, SR, cutoff=80.0)
    if mic_profile and mic_profile.get("eq_curve"):
        eq = mic_profile["eq_curve"]
        y_proc = apply_eq_curve(y_proc, SR, eq.get("band_centers", []), eq.get("gains_db", []))
    if mic_profile and mic_profile.get("noise_profile") and snr_db < THRESHOLDS["snr_gate_threshold_db"]:
        y_proc = spectral_gate(y_proc, SR, mic_profile["noise_profile"])
    y_proc = normalize_lufs(y_proc, SR, target_lufs=-23.0)

    # Step 5: Trim leading/trailing silence
    y_trim, _, _ = trim_silence(y_proc, SR, top_db=35.0, margin_sec=0.05)

    # Step 6: Feature extraction
    feats = extract(y_trim, SR, include_spectrogram=True)

    # Step 7: DTW alignment
    aligned = align_sequences(
        y_user=y_trim,
        user_f0=feats["f0"],
        user_t=feats["t"],
        y_ref=y_ref,
        ref_f0=ref_f0,
        ref_t=ref_t,
        ref_notes=ref_notes,
        sr=SR,
    )

    # Step 8: Events & segments
    passaggio_midi = float(profile.get("passaggio_midi", 64.0))
    registers, states, events, segments = detect_events_and_segments(
        t=feats["t"],
        f0=feats["f0"],
        aligned_ref_t=aligned["aligned_ref_t"],
        aligned_ref_f0=aligned["aligned_ref_f0"],
        cents_err=aligned["cents_err"],
        loudness_db=feats["loudness_db"],
        hnr=feats["hnr"],
        h1h2=feats["h1h2"],
        sfr=feats["sfr"],
        projected_notes=aligned["projected_notes"],
        passaggio_midi=passaggio_midi,
        rel_lufs=rel_lufs,
    )

    # Step 9: Scoring & comparison
    summary, comparison = compute_scores(
        f0=feats["f0"],
        cents_err=aligned["cents_err"],
        hnr=feats["hnr"],
        h1h2=feats["h1h2"],
        sfr=feats["sfr"],
        sfr_db=feats["sfr_db"],
        jitter=feats["jitter"],
        shimmer=feats["shimmer"],
        registers=registers,
        segments=segments,
        events=events,
        rel_lufs=rel_lufs,
        timing_offset_ms=aligned["timing_offset_ms"],
        octave_offset=aligned["octave_offset"],
        prev_attempt=prev_attempt,
    )

    # Step 10: Coaching (Local precision engine / optional local Ollama / optional Gemini)
    coach = generate_rule_coach(
        summary=summary,
        events=events,
        segments=segments,
        profile=profile,
        frequent_tags=frequent_tags,
        comparison=comparison,
    )
    if use_llm:
        coach_mode = db.get_setting("coach_mode", "local_engine")
        if coach_mode == "ollama":
            ollama_model = db.get_setting("ollama_model", "")
            ollama_coach = generate_ollama_coach(
                summary=summary,
                events=events,
                segments=segments,
                profile=profile,
                rule_fallback=coach,
                model_name=ollama_model,
                frequent_tags=frequent_tags,
            )
            if ollama_coach is not None:
                coach = ollama_coach
        elif coach_mode == "gemini":
            llm_coach = generate_llm_coach(
                y_norm=y_trim,
                summary=summary,
                events=events,
                segments=segments,
                profile=profile,
                rule_fallback=coach,
                frequent_tags=frequent_tags,
            )
            if llm_coach is not None:
                coach = llm_coach

    # Build final JSON contract (all NaN -> None)
    analysis_json: dict[str, Any] = {
        "attempt_id": attempt_id,
        "reference_id": reference["id"],
        "reference_name": reference["name"],
        "duration": round(float(feats["duration"]), 3),
        "quality": {
            "snr_db": round(snr_db, 2),
            "clipping_ratio": round(clipping_ratio, 5),
            "bleed_score": bleed_score,
            "warnings": quality_warnings,
        },
        "frames": {
            "t": [round(float(x), 3) for x in feats["t"]],
            "f0": _nan_to_none(feats["f0"], 2),
            "ref_f0": _nan_to_none(aligned["aligned_ref_f0"], 2),
            "ref_t": [round(float(x), 3) for x in aligned["aligned_ref_t"]],
            "cents_err": _nan_to_none(aligned["cents_err"], 1),
            "loudness_db": _nan_to_none(feats["loudness_db"], 1),
            "hnr": _nan_to_none(feats["hnr"], 1),
            "h1h2": _nan_to_none(feats["h1h2"], 1),
            "sfr": _nan_to_none(feats["sfr"], 4),
            "register": registers,
            "state": states,
        },
        "waveform": {
            "min": [round(float(x), 4) for x in feats["waveform"]["min"]],
            "max": [round(float(x), 4) for x in feats["waveform"]["max"]],
        },
        "spectrogram": feats["spectrogram"],
        "segments": segments,
        "events": events,
        "summary": summary,
        "coach": coach,
        "comparison": comparison,
    }

    problem_tags = sorted({e["type"] for e in events} | {coach["problem"]["tag"]})
    db.save_attempt(
        attempt_id=attempt_id,
        reference_id=reference["id"],
        audio_path=str(audio_path),
        score=summary["score"],
        summary=summary,
        analysis=analysis_json,
        problem_tags=problem_tags,
    )

    return analysis_json
