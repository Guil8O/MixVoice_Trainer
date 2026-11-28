from __future__ import annotations

import io
import json
from typing import Any

import numpy as np
import soundfile as sf

from app.coach.rules import collect_detected_tags, load_kb
from app.coach.validator import CoachOutput, validate_coach_output
from app.config import GEMINI_API_KEY, GEMINI_MODEL, SR
from app.i18n import get_lang
from app.references.exercises import EXERCISES_BY_ID, exercise_text


def is_llm_enabled() -> bool:
    return bool(GEMINI_API_KEY)


def _crop_wav_bytes(y: np.ndarray, sr: int, t_start: float, t_end: float) -> bytes:
    """Extract up to a 3-second WAV clip centered around the problem window."""
    center = 0.5 * (t_start + t_end)
    half = 1.5
    s_i = max(0, int(round((center - half) * sr)))
    e_i = min(len(y), int(round((center + half) * sr)))
    if e_i <= s_i:
        clip = y[: min(len(y), 3 * sr)]
    else:
        clip = y[s_i:e_i]
    buf = io.BytesIO()
    sf.write(buf, np.asarray(clip, dtype=np.float32), sr, format="WAV", subtype="PCM_16")
    return buf.getvalue()


def generate_llm_coach(
    y_norm: np.ndarray,
    summary: dict[str, Any],
    events: list[dict[str, Any]],
    segments: list[dict[str, Any]],
    profile: dict[str, Any],
    rule_fallback: dict[str, Any],
    frequent_tags: list[dict[str, Any]] | None = None,
) -> dict[str, Any] | None:
    """Call Gemini multimodal model with metrics JSON + KB + 3s problem WAV clip, with strict validation."""
    if not GEMINI_API_KEY:
        return None

    try:
        from google import genai
        from google.genai import types
    except Exception:
        return None

    passaggio_midi = float(profile.get("passaggio_midi", 64.0))
    detected_tags, _ = collect_detected_tags(events, segments, summary, passaggio_midi)
    kb = load_kb()
    kb_subset = {tag: kb[tag] for tag in detected_tags if tag in kb}

    has_strain = any(e["type"] == "strain" for e in events) or ("strain" in detected_tags)
    has_rasp = any(e["type"] == "rasp" for e in events)

    p_start = float(rule_fallback["problem"]["t_start"])
    p_end = float(rule_fallback["problem"]["t_end"])
    clip_bytes = _crop_wav_bytes(y_norm, SR, p_start, p_end)

    exercise_options = [{"id": ex["id"], "name": exercise_text(ex)[0]} for ex in EXERCISES_BY_ID.values()]

    lang = get_lang()
    if lang == "en":
        system_instruction = (
            "You are an English vocal coach grounded in SLS, CVT, and vocal acoustics. "
            "Write feedback strictly matching the provided quantitative JSON (never invent numbers or events). "
            "problem.tag MUST be one of detected_tags, and timestamps must match an actual event or segment window. "
            "NEVER use abstract or unsafe cues such as 'push harder', 'belt it louder', 'sing louder and harder', "
            "'tighten your throat', 'squeeze your throat', or 'use your stomach muscles'. "
            "Give concrete, actionable cues only (e.g., vowel shaping like 'oo' or 'nay', volume reduction, lip trills, humming). "
            "If strain or rasp is detected, safety.level MUST be 'caution' or 'stop' and guide toward rest, humming, or lip trills."
        )
    else:
        system_instruction = (
            "당신은 SLS·CVT·음향음성학 기반의 한국어 보컬 코치입니다. "
            "반드시 제공된 정량 분석 JSON과 일치하는 피드백만 작성하세요(숫자나 이벤트를 지어내지 마세요). "
            "problem.tag는 반드시 detected_tags 중 하나여야 하고, 타임스탬프는 실제 이벤트/세그먼트 구간과 일치해야 합니다. "
            "'배에 힘주세요', '목에 힘주세요', '더 크게 질러라', '세게 밀어라' 같은 추상적이거나 위험한 표현은 절대 금지합니다. "
            "모음 모양('우', '네이'), 볼륨 조절, 립 트릴/허밍 같은 구체적 행동 지침만 제시하세요. "
            "strain 또는 rasp가 검출된 경우 safety.level을 반드시 'caution' 또는 'stop'으로 설정하고 가벼운 휴식·허밍·립 트릴로 유도하세요."
        )

    payload = {
        "profile": profile,
        "summary": summary,
        "detected_tags": sorted(detected_tags),
        "events": events[:8],
        "segments": [
            {
                "note_name": s["note_name"],
                "start": s["start"],
                "end": s["end"],
                "mean_cents": s["mean_cents"],
                "dominant_register": s["dominant_register"],
                "verdict": s["verdict"],
            }
            for s in segments[:16]
        ],
        "frequent_history_tags": frequent_tags or [],
        "knowledge_base": kb_subset,
        "exercise_options": exercise_options,
    }

    prompt_prefix = (
        "Based on the attached 3-second audio clip (centered on the problem window) and the quantitative JSON below, generate English vocal coaching JSON.\n"
        if lang == "en"
        else "첨부된 3초 오디오 클립(문제 구간 중심)과 아래 정량 분석 JSON을 바탕으로 한국어 보컬 코칭 JSON을 생성하세요.\n"
    )
    prompt = prompt_prefix + json.dumps(payload, ensure_ascii=False)

    try:
        client = genai.Client(api_key=GEMINI_API_KEY, http_options={"timeout": 8000})
        resp = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=[
                types.Part.from_bytes(data=clip_bytes, mime_type="audio/wav"),
                prompt,
            ],
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                response_mime_type="application/json",
                response_schema=CoachOutput,
                temperature=0.4,
            ),
        )
        raw_text = resp.text
        if not raw_text:
            return None
        parsed = json.loads(raw_text)
        parsed["source"] = "gemini"
        co = CoachOutput.model_validate(parsed)
        ok, _ = validate_coach_output(co, detected_tags, events, segments, has_strain, has_rasp)
        if not ok:
            return None
        # Ensure exercise id is valid
        if co.next_exercise.id not in EXERCISES_BY_ID:
            co.next_exercise.id = rule_fallback["next_exercise"]["id"]
            co.next_exercise.name = rule_fallback["next_exercise"]["name"]
        return co.model_dump()
    except Exception:
        return None
