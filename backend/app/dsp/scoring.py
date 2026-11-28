from __future__ import annotations

from typing import Any

import numpy as np

from app.config import THRESHOLDS
from app.i18n import tr


def compute_scores(
    f0: np.ndarray,
    cents_err: np.ndarray,
    hnr: np.ndarray,
    h1h2: np.ndarray,
    sfr: np.ndarray,
    sfr_db: np.ndarray,
    jitter: float,
    shimmer: float,
    registers: list[str],
    segments: list[dict[str, Any]],
    events: list[dict[str, Any]],
    rel_lufs: float,
    timing_offset_ms: float,
    octave_offset: int,
    prev_attempt: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Compute overall summary metrics and comparison delta against previous attempt."""
    valid_ce = cents_err[np.isfinite(cents_err)]
    if len(valid_ce) > 0:
        pitch_acc = float(np.mean(np.abs(valid_ce) <= THRESHOLDS["cents_ok"]) * 100.0)
        mean_abs_cents = float(np.mean(np.abs(valid_ce)))
    else:
        pitch_acc = 0.0
        mean_abs_cents = 0.0

    stabs = [s["stability"] for s in segments if s["stability"] is not None]
    stability = float(np.mean(stabs)) if stabs else 0.0

    if segments:
        seg_scores = [s["score"] for s in segments]
        base_score = float(np.mean(seg_scores))
    else:
        base_score = pitch_acc

    severe_pen = sum(
        4.0 * e["severity"]
        for e in events
        if e["type"] in ("crack", "strain", "register_flip")
    )
    overall_score = round(float(np.clip(base_score - min(20.0, severe_pen), 0.0, 100.0)), 1)

    voiced_regs = [r for r in registers if r != "unvoiced"]
    reg_dist: dict[str, float] = {}
    if voiced_regs:
        for r in voiced_regs:
            reg_dist[r] = reg_dist.get(r, 0.0) + 1.0
        total_vr = float(len(voiced_regs))
        reg_dist = {k: round(v / total_vr, 3) for k, v in reg_dist.items()}

    hnr_mean = float(np.nanmean(hnr)) if np.any(np.isfinite(hnr)) else 0.0
    h1h2_mean = float(np.nanmean(h1h2)) if np.any(np.isfinite(h1h2)) else 0.0
    sfr_mean = float(np.nanmean(sfr)) if len(sfr) else 0.0
    sfr_db_mean = float(np.nanmean(sfr_db)) if len(sfr_db) else -30.0

    # Local 5-axis vocal subscores (0..100) for intuitive beginner diagnosis without external APIs
    crack_cnt = sum(1 for e in events if e["type"] == "crack")
    flip_cnt = sum(1 for e in events if e["type"] == "register_flip")
    strain_cnt = sum(1 for e in events if e["type"] == "strain")
    breathy_ratio = reg_dist.get("breathy", 0.0)
    sub_pitch = round(float(np.clip(pitch_acc, 0.0, 100.0)), 1)
    sub_stability = round(float(np.clip(100.0 - max(0.0, stability - 12.0) * 1.4, 0.0, 100.0)), 1)
    sub_closure = round(float(np.clip((hnr_mean / 22.0) * 100.0 - breathy_ratio * 45.0, 0.0, 100.0)), 1)
    sub_resonance = round(float(np.clip(35.0 + min(sfr_mean, 0.25) / 0.25 * 65.0, 0.0, 100.0)), 1)
    sub_mix = round(float(np.clip(100.0 - crack_cnt * 18.0 - flip_cnt * 12.0 - strain_cnt * 18.0, 0.0, 100.0)), 1)

    summary: dict[str, Any] = {
        "score": overall_score,
        "pitch_accuracy_pct": round(pitch_acc, 1),
        "mean_abs_cents": round(mean_abs_cents, 1),
        "stability": round(stability, 1),
        "relative_lufs": round(float(rel_lufs), 2),
        "sfr_mean": round(sfr_mean, 4),
        "sfr_db_mean": round(sfr_db_mean, 1),
        "hnr_mean": round(hnr_mean, 1),
        "h1h2_mean": round(h1h2_mean, 1),
        "jitter": round(float(jitter), 5),
        "shimmer": round(float(shimmer), 5),
        "register_distribution": reg_dist,
        "timing_offset_ms": round(float(timing_offset_ms), 1),
        "octave_offset": int(octave_offset),
        "subscores": {
            "pitch": sub_pitch,
            "stability": sub_stability,
            "closure": sub_closure,
            "resonance": sub_resonance,
            "mix_balance": sub_mix,
        },
    }

    comparison: dict[str, Any] | None = None
    if prev_attempt is not None:
        ps = prev_attempt.get("summary", {})
        deltas = {
            "score": round(overall_score - float(ps.get("score", overall_score)), 1),
            "pitch_accuracy_pct": round(pitch_acc - float(ps.get("pitch_accuracy_pct", pitch_acc)), 1),
            "mean_abs_cents": round(mean_abs_cents - float(ps.get("mean_abs_cents", mean_abs_cents)), 1),
            "stability": round(stability - float(ps.get("stability", stability)), 1),
            "relative_lufs": round(float(rel_lufs) - float(ps.get("relative_lufs", rel_lufs)), 2),
            "hnr_mean": round(hnr_mean - float(ps.get("hnr_mean", hnr_mean)), 1),
            "sfr_mean": round(sfr_mean - float(ps.get("sfr_mean", sfr_mean)), 4),
        }
        improved: list[str] = []
        regressed: list[str] = []

        if deltas["pitch_accuracy_pct"] >= 3.0:
            improved.append(
                tr(
                    f"음정 정확도 +{deltas['pitch_accuracy_pct']:.1f}%p 향상",
                    f"Pitch accuracy improved +{deltas['pitch_accuracy_pct']:.1f}%p",
                )
            )
        elif deltas["pitch_accuracy_pct"] <= -3.0:
            regressed.append(
                tr(
                    f"음정 정확도 {deltas['pitch_accuracy_pct']:.1f}%p 하락",
                    f"Pitch accuracy dropped {deltas['pitch_accuracy_pct']:.1f}%p",
                )
            )

        if deltas["mean_abs_cents"] <= -4.0:
            improved.append(
                tr(
                    f"평균 음정 오차 {abs(deltas['mean_abs_cents']):.1f} cents 감소",
                    f"Average pitch error reduced by {abs(deltas['mean_abs_cents']):.1f} cents",
                )
            )
        elif deltas["mean_abs_cents"] >= 4.0:
            regressed.append(
                tr(
                    f"평균 음정 오차 +{deltas['mean_abs_cents']:.1f} cents 증가",
                    f"Average pitch error increased +{deltas['mean_abs_cents']:.1f} cents",
                )
            )

        if deltas["stability"] <= -3.0:
            improved.append(tr("음정 안정성 개선", "Pitch stability improved"))
        elif deltas["stability"] >= 3.0:
            regressed.append(tr("음정 흔들림 증가", "Pitch wobble increased"))

        if deltas["hnr_mean"] >= 1.5:
            improved.append(tr("성대 접촉/음질(HNR) 선명해짐", "Vocal fold closure / clarity (HNR) improved"))
        elif deltas["hnr_mean"] <= -1.5:
            regressed.append(tr("성대 접촉(HNR) 다소 풀림", "Vocal fold closure (HNR) loosened slightly"))

        comparison = {
            "prev_attempt_id": prev_attempt["id"],
            "score_delta": deltas["score"],
            "deltas": deltas,
            "improved": improved,
            "regressed": regressed,
        }

    return summary, comparison
