from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, Field


class CoachGood(BaseModel):
    text: str


class CoachProblem(BaseModel):
    text: str
    t_start: float
    t_end: float
    tag: str


class CoachTip(BaseModel):
    text: str


class CoachNextExercise(BaseModel):
    id: str
    name: str
    why: str


class CoachSafety(BaseModel):
    level: str  # 'ok' | 'caution' | 'stop'
    message: str


class CoachOutput(BaseModel):
    source: str = "rules"
    good: CoachGood
    problem: CoachProblem
    tip: CoachTip
    next_exercise: CoachNextExercise
    safety: CoachSafety


FORBIDDEN_PHRASE_RE = re.compile(
    r"더\s*크게\s*질러|세게\s*밀어|배에\s*힘|목에\s*힘|힘을\s*꽉"
    r"|push\s+(it\s+)?harder|belt\s+it\s+louder|sing\s+louder\s+and\s+harder"
    r"|tighten\s+your\s+(throat|stomach)|squeeze\s+your\s+throat"
    r"|use\s+your\s+(stomach|belly)\s+muscles",
    re.IGNORECASE,
)


def validate_coach_output(
    output: CoachOutput | dict[str, Any],
    detected_tags: set[str],
    events: list[dict[str, Any]],
    segments: list[dict[str, Any]],
    has_strain: bool,
    has_rasp: bool,
) -> tuple[bool, str]:
    """Validate LLM or generated coaching output against quantitative detections and safety rules."""
    try:
        co = output if isinstance(output, CoachOutput) else CoachOutput.model_validate(output)
    except Exception as exc:
        return False, f"스키마 오류: {exc}"

    # 1. Tag must match detected tags
    if co.problem.tag not in detected_tags:
        return False, f"미검출 태그 사용: {co.problem.tag} not in {detected_tags}"

    # 2. Timestamp must lie within ±0.35s of an actual event or segment (or be 0..0 for good_general)
    if co.problem.tag != "good_general":
        ts = co.problem.t_start
        te = co.problem.t_end
        if te < ts:
            return False, "잘못된 타임스탬프 구간(t_end < t_start)"
        tol = 0.35
        matches_ev = any(
            (ts <= ev["t_end"] + tol and te >= ev["t_start"] - tol) for ev in events
        )
        matches_seg = any(
            (ts <= seg["end"] + tol and te >= seg["start"] - tol) for seg in segments
        )
        if not (matches_ev or matches_seg):
            return False, f"타임스탬프({ts}~{te}s)가 검출된 이벤트/세그먼트와 일치하지 않음"

    # 3. Forbidden abstract or dangerous phrases
    all_text = " ".join([co.good.text, co.problem.text, co.tip.text, co.next_exercise.why, co.safety.message])
    m = FORBIDDEN_PHRASE_RE.search(all_text)
    if m:
        return False, f"금지/추상/위험 표현 포함: {m.group(0)}"

    # 4. Safety check: strain or rasp cannot be 'ok'
    if (has_strain or has_rasp) and co.safety.level == "ok":
        return False, "과긴장/거친 발성(strain/rasp) 검출 시 safety.level은 'ok'일 수 없음"

    if co.safety.level not in ("ok", "caution", "stop"):
        return False, f"유효하지 않은 safety.level: {co.safety.level}"

    return True, "ok"
