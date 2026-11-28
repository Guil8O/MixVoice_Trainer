from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.coach.validator import CoachOutput, validate_coach_output
from app.i18n import get_lang, tr
from app.references.exercises import EXERCISES_BY_ID, exercise_text

KB_DIR = Path(__file__).resolve().parent
KB_PATH = KB_DIR / "knowledge_base.json"
KB_EN_PATH = KB_DIR / "knowledge_base_en.json"
_KB_CACHE: dict[str, dict[str, Any]] = {}


def load_kb(lang: str | None = None) -> dict[str, Any]:
    use_lang = "en" if (lang or get_lang()) == "en" else "ko"
    if use_lang not in _KB_CACHE:
        path = KB_EN_PATH if use_lang == "en" else KB_PATH
        with open(path, "r", encoding="utf-8") as f:
            _KB_CACHE[use_lang] = json.load(f)
    return _KB_CACHE[use_lang]


def collect_detected_tags(
    events: list[dict[str, Any]],
    segments: list[dict[str, Any]],
    summary: dict[str, Any],
    passaggio_midi: float,
) -> tuple[set[str], list[dict[str, Any]]]:
    """Collect all quantitatively supported problem tags and ranked candidate issues."""
    tags: set[str] = set()
    candidates: list[dict[str, Any]] = []

    for ev in events:
        etype = ev["type"]
        dur = max(0.05, float(ev["t_end"]) - float(ev["t_start"]))
        weight = float(ev["severity"]) * (0.5 + dur)
        # Boost critical issues (strain, crack, register_flip, rasp)
        if etype in ("strain", "crack", "register_flip", "rasp"):
            weight *= 1.5
        tags.add(etype)
        candidates.append(
            {
                "tag": etype,
                "weight": weight,
                "t_start": float(ev["t_start"]),
                "t_end": float(ev["t_end"]),
                "description": ev["description"],
            }
        )

    for seg in segments:
        verdict = seg.get("verdict")
        dur = max(0.1, float(seg["end"]) - float(seg["start"]))
        if verdict == "scooped":
            tags.add("scooped")
            candidates.append(
                {
                    "tag": "scooped",
                    "weight": 0.45 * dur,
                    "t_start": float(seg["start"]),
                    "t_end": float(seg["end"]),
                    "description": seg["detail"],
                }
            )
        elif verdict == "breathy":
            tags.add("breathy")
            candidates.append(
                {
                    "tag": "breathy",
                    "weight": 0.65 * dur,
                    "t_start": float(seg["start"]),
                    "t_end": float(seg["end"]),
                    "description": seg["detail"],
                }
            )
        elif verdict == "strained":
            tags.add("strain")
            candidates.append(
                {
                    "tag": "strain",
                    "weight": 1.1 * dur,
                    "t_start": float(seg["start"]),
                    "t_end": float(seg["end"]),
                    "description": seg["detail"],
                }
            )
        # Heavy chest above passaggio
        if float(seg.get("target_midi", 0)) > passaggio_midi + 1.0 and seg.get("dominant_register") == "chest":
            tags.add("heavy_chest_above_passaggio")
            candidates.append(
                {
                    "tag": "heavy_chest_above_passaggio",
                    "weight": 0.7 * dur,
                    "t_start": float(seg["start"]),
                    "t_end": float(seg["end"]),
                    "description": tr(
                        f"{seg['note_name']} 구간(브릿지 위)에서 무거운 흉성 비율이 높습니다.",
                        f"Heavy chest ratio remained high on {seg['note_name']} (above your bridge).",
                    ),
                }
            )

    if abs(int(summary.get("octave_offset", 0))) >= 12:
        tags.add("octave_error")
        t0 = float(segments[0]["start"]) if segments else 0.0
        t1 = float(segments[-1]["end"]) if segments else 1.0
        candidates.append(
            {
                "tag": "octave_error",
                "weight": 0.9,
                "t_start": t0,
                "t_end": t1,
                "description": tr(
                    f"전체 음정이 기준 대비 {summary['octave_offset']:+d} 반음(옥타브) 차이 납니다.",
                    f"Overall pitch is offset by {summary['octave_offset']:+d} semitones (octave shift) from the reference.",
                ),
            }
        )

    if float(summary.get("sfr_mean", 0.1)) < 0.04 and float(summary.get("score", 100)) < 85.0:
        tags.add("low_sfr")
        t0 = float(segments[0]["start"]) if segments else 0.0
        t1 = float(segments[0]["end"]) if segments else 1.0
        candidates.append(
            {
                "tag": "low_sfr",
                "weight": 0.35,
                "t_start": t0,
                "t_end": t1,
                "description": tr(
                    "전반적으로 2.5~4kHz 전방 공명(가수 포먼트) 에너지가 부족합니다.",
                    "Overall 2.5–4 kHz forward resonance (singer's formant) energy is low.",
                ),
            }
        )

    t_off = float(summary.get("timing_offset_ms", 0.0))
    if t_off > 150.0:
        tags.add("late")
        t0 = float(segments[0]["start"]) if segments else 0.0
        t1 = float(segments[0]["end"]) if segments else 0.5
        candidates.append(
            {
                "tag": "late",
                "weight": 0.4,
                "t_start": t0,
                "t_end": t1,
                "description": tr(
                    f"전체 시작 박자가 기준보다 약 {t_off:.0f}ms 늦습니다.",
                    f"Overall timing entered about {t_off:.0f} ms late compared to the reference.",
                ),
            }
        )
    elif t_off < -150.0:
        tags.add("early")
        t0 = float(segments[0]["start"]) if segments else 0.0
        t1 = float(segments[0]["end"]) if segments else 0.5
        candidates.append(
            {
                "tag": "early",
                "weight": 0.4,
                "t_start": t0,
                "t_end": t1,
                "description": tr(
                    f"전체 시작 박자가 기준보다 약 {abs(t_off):.0f}ms 빠릅니다.",
                    f"Overall timing entered about {abs(t_off):.0f} ms early compared to the reference.",
                ),
            }
        )

    if not candidates:
        tags.add("good_general")

    candidates.sort(key=lambda c: -c["weight"])
    return tags, candidates


def generate_rule_coach(
    summary: dict[str, Any],
    events: list[dict[str, Any]],
    segments: list[dict[str, Any]],
    profile: dict[str, Any],
    frequent_tags: list[dict[str, Any]] | None = None,
    comparison: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Generate deterministic, personalized, safety-guarded vocal coaching JSON."""
    kb = load_kb()
    passaggio_midi = float(profile.get("passaggio_midi", 64.0))
    voice_type = str(profile.get("voice_type", "tenor"))

    detected_tags, candidates = collect_detected_tags(events, segments, summary, passaggio_midi)

    REG_LOC = {
        "chest": tr("진성", "chest voice"),
        "mix": tr("믹스보이스", "mixed voice"),
        "head": tr("두성(가성)", "head voice / falsetto"),
        "breathy": tr("바람 섞인 소리", "breathy tone"),
        "pressed": tr("목 조임", "pressed tone"),
        "unvoiced": tr("무음", "unvoiced"),
    }
    VOICE_LOC = {
        "bass": tr("베이스(초저음)", "Bass"),
        "baritone": tr("바리톤(남성 저·중음)", "Baritone"),
        "tenor": tr("테너(남성 중·고음)", "Tenor"),
        "alto": tr("알토(여성 중·저음)", "Alto"),
        "mezzo_soprano": tr("메조 소프라노(여성 중음)", "Mezzo-Soprano"),
        "soprano": tr("소프라노(여성 고음)", "Soprano"),
    }

    # 1. Good point
    good_text = tr("전반적인 음정 흐름이 안정적입니다.", "Your overall pitch flow is steady.")
    if comparison and comparison.get("improved"):
        good_text = tr(
            f"직전 시도보다 {comparison['improved'][0]} 점이 좋아졌습니다.",
            f"Improved over your last take: {comparison['improved'][0]}.",
        )
    elif segments:
        best_seg = max(segments, key=lambda s: float(s.get("score", 0.0)))
        best_reg_loc = REG_LOC.get(best_seg["dominant_register"], best_seg["dominant_register"])
        if float(best_seg.get("score", 0.0)) >= 75.0:
            good_text = tr(
                f"{best_seg['note_name']} 구간({best_seg['start']:.1f}~{best_seg['end']:.1f}초)을 {best_reg_loc} 소리로 안정적으로 잘 유지했습니다({best_seg['score']:.0f}점).",
                f"You held {best_seg['note_name']} ({best_seg['start']:.1f}–{best_seg['end']:.1f}s) steadily in {best_reg_loc} ({best_seg['score']:.0f} pts).",
            )
        else:
            good_text = tr(
                f"전체 음정의 {summary.get('pitch_accuracy_pct', 0):.0f}%가 목표 음 높이에 잘 맞았습니다.",
                f"{summary.get('pitch_accuracy_pct', 0):.0f}% of your pitched frames matched the target notes.",
            )

    # 2. Primary problem
    if candidates:
        top = candidates[0]
        tag = top["tag"]
        t_start = round(float(top["t_start"]), 2)
        t_end = round(float(top["t_end"]), 2)
        prob_text = tr(
            f"[{t_start:.2f}~{t_end:.2f}초] {top['description']}",
            f"[{t_start:.2f}–{t_end:.2f}s] {top['description']}",
        )
    else:
        tag = "good_general"
        t_start = round(float(segments[0]["start"]) if segments else 0.0, 2)
        t_end = round(float(segments[-1]["end"]) if segments else 1.0, 2)
        prob_text = tr(
            "크게 어긋나거나 목을 조인 곳 없이 균형 잡힌 믹스보이스를 냈습니다.",
            "No major pitch errors or throat tension detected—your mixed voice stayed well balanced.",
        )

    kb_entry = kb.get(tag, kb["good_general"])

    # Personalize tip with voice_type / history
    tip_text = kb_entry["tips"][0]
    if frequent_tags:
        top_hist = [ft["tag"] for ft in frequent_tags if ft["tag"] == tag]
        if top_hist and len(kb_entry["tips"]) > 1:
            tip_text = tr(
                f"(자주 나오는 습관) {kb_entry['tips'][1]}",
                f"(Recurring pattern) {kb_entry['tips'][1]}",
            )
    if tag in ("crack", "strain", "register_flip") and voice_type:
        vt_loc = VOICE_LOC.get(voice_type, voice_type)
        tip_text = tr(
            f"{tip_text} ({vt_loc} 기준 고음 전환 구간 전후에서 힘 빼기에 집중하세요.)",
            f"{tip_text} (For a {vt_loc} voice, focus on lightening intensity around your bridge.)",
        )

    # 3. Safety escalation
    strain_count = sum(1 for e in events if e["type"] == "strain")
    rasp_count = sum(1 for e in events if e["type"] == "rasp")
    has_strain = strain_count > 0 or ("strain" in detected_tags)
    has_rasp = rasp_count > 0

    if strain_count >= 2 or (has_strain and has_rasp):
        safety_level = "stop"
        safety_msg = tr(
            "성대 과긴장과 거친 진동이 반복 감지되었습니다. 무리한 고음 시도를 즉시 중단하고 수분 섭취 후 가벼운 허밍이나 립 트릴로 전환하세요.",
            "Repeated vocal strain and roughness were detected. Stop pushing high notes, hydrate, and switch to light humming or lip trills.",
        )
    elif has_strain or has_rasp:
        safety_level = "caution"
        safety_msg = tr(
            "성대 과긴장 또는 마찰이 감지되었습니다. 볼륨을 30% 낮추고 가벼운 립 트릴 또는 '우' 허밍으로 2회 풀어준 뒤 재시도하세요.",
            "Vocal tension or friction was detected. Lower volume by 30% and run 2 easy lip trills or 'oo' hums before retrying.",
        )
    else:
        safety_level = "ok"
        safety_msg = kb_entry.get(
            "safety_note",
            tr("현재 성대 긴장도는 안전한 수준입니다.", "Current vocal tension is within a safe range."),
        )

    # Next recommended exercise (force gentle exercise if strain/rasp detected)
    rec_ex_id = "lip_trill_glide" if (has_strain or has_rasp) else kb_entry.get("recommended_exercise", "five_tone")
    ex_obj = EXERCISES_BY_ID.get(rec_ex_id, EXERCISES_BY_ID["five_tone"])
    ex_name, _ = exercise_text(ex_obj)
    why_text = (
        tr(
            "과긴장을 풀고 성대 접촉 부담을 줄이는 회복 연습입니다.",
            "A gentle recovery drill to release tension and lighten vocal fold load.",
        )
        if (has_strain or has_rasp)
        else tr(
            f"{kb_entry['label']} 개선을 위해 선택된 맞춤 연습입니다.",
            f"Targeted drill selected to improve: {kb_entry['label']}.",
        )
    )

    out = CoachOutput(
        source="local_engine",
        good={"text": good_text},
        problem={"text": prob_text, "t_start": t_start, "t_end": t_end, "tag": tag},
        tip={"text": tip_text},
        next_exercise={"id": ex_obj["id"], "name": ex_name, "why": why_text},
        safety={"level": safety_level, "message": safety_msg},
    )

    ok, reason = validate_coach_output(out, detected_tags, events, segments, has_strain, has_rasp)
    if not ok:
        # Failsafe clean output
        out.problem.tag = "good_general" if "good_general" in detected_tags else next(iter(detected_tags))
        if has_strain or has_rasp:
            out.safety.level = "caution"
    return out.model_dump()
