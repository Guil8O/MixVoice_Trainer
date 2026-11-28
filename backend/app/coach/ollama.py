from __future__ import annotations

import json
import os
from typing import Any

import httpx

from app.coach.rules import collect_detected_tags, load_kb
from app.coach.validator import CoachOutput, validate_coach_output
from app.i18n import get_lang
from app.references.exercises import EXERCISES_BY_ID, exercise_text

OLLAMA_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")


def get_ollama_status(base_url: str | None = None) -> dict[str, Any]:
    """Check if local Ollama server is reachable and list installed models."""
    url = (base_url or OLLAMA_BASE_URL).rstrip("/")
    try:
        with httpx.Client(timeout=2.0) as client:
            r = client.get(f"{url}/api/tags")
            r.raise_for_status()
            data = r.json()
            models = [m.get("name", "") for m in data.get("models", []) if m.get("name")]
            return {"available": True, "base_url": url, "models": models}
    except Exception:
        return {"available": False, "base_url": url, "models": []}


def generate_ollama_coach(
    summary: dict[str, Any],
    events: list[dict[str, Any]],
    segments: list[dict[str, Any]],
    profile: dict[str, Any],
    rule_fallback: dict[str, Any],
    model_name: str,
    frequent_tags: list[dict[str, Any]] | None = None,
    base_url: str | None = None,
) -> dict[str, Any] | None:
    """Generate 100% local AI vocal coaching JSON via Ollama, validated strictly against metrics."""
    if not model_name:
        return None
    url = (base_url or OLLAMA_BASE_URL).rstrip("/")

    passaggio_midi = float(profile.get("passaggio_midi", 64.0))
    detected_tags, _ = collect_detected_tags(events, segments, summary, passaggio_midi)
    kb = load_kb()
    kb_subset = {tag: kb[tag] for tag in detected_tags if tag in kb}

    has_strain = any(e["type"] == "strain" for e in events) or ("strain" in detected_tags)
    has_rasp = any(e["type"] == "rasp" for e in events)
    exercise_options = [{"id": ex["id"], "name": exercise_text(ex)[0]} for ex in EXERCISES_BY_ID.values()]

    lang = get_lang()
    if lang == "en":
        system_msg = (
            "You are a friendly English vocal coach who explains things simply for beginners. "
            "Avoid technical acoustic jargon like HNR, H1-H2, SFR, LUFS, or cents; use plain words like "
            "'vocal fold closure', 'voice clarity', 'flat pitch', and 'vocal bridge'. "
            "Only state facts matching the provided JSON data, and problem.tag must be one of detected_tags. "
            "NEVER say 'push harder', 'belt it louder', 'sing louder and harder', 'tighten your throat', "
            "'squeeze your throat', or 'use your stomach muscles'. "
            "If strain or rasp is present, safety.level MUST be 'caution' or 'stop'. "
            "Reply ONLY with JSON in this exact format:\n"
            '{"good":{"text":""},"problem":{"text":"","t_start":0.0,"t_end":1.0,"tag":""},"tip":{"text":""},'
            '"next_exercise":{"id":"","name":"","why":""},"safety":{"level":"ok|caution|stop","message":""}}'
        )
        user_prefix = "Write beginner-friendly English coaching JSON for the vocal analysis below:\n"
    else:
        system_msg = (
            "당신은 초보자도 쉽게 이해할 수 있게 설명하는 한국어 보컬 코치입니다. "
            "HNR, H1-H2, SFR, LUFS, cents 같은 어려운 영어 음향 용어 대신 '성대 밀착', '목소리 맑기', '음정 처짐', '고음 전환 구간' 같은 쉬운 한국어를 쓰세요. "
            "반드시 제공된 JSON 데이터와 일치하는 내용만 말하고, problem.tag는 detected_tags 중 하나여야 합니다. "
            "'배에 힘주세요', '목에 힘주세요', '더 크게 질러라', '세게 밀어라' 표현은 금지합니다. "
            "strain 또는 rasp가 있으면 safety.level은 반드시 'caution' 또는 'stop'으로 설정하세요. "
            "반드시 아래 JSON 형식으로만 답하세요:\n"
            '{"good":{"text":""},"problem":{"text":"","t_start":0.0,"t_end":1.0,"tag":""},"tip":{"text":""},'
            '"next_exercise":{"id":"","name":"","why":""},"safety":{"level":"ok|caution|stop","message":""}}'
        )
        user_prefix = "아래 발성 분석 결과를 보고 초보자 맞춤 한국어 코칭 JSON을 작성해 주세요.\n"

    payload = {
        "profile": profile,
        "summary": summary,
        "detected_tags": sorted(detected_tags),
        "events": events[:6],
        "segments": [
            {
                "note_name": s["note_name"],
                "start": s["start"],
                "end": s["end"],
                "mean_cents": s["mean_cents"],
                "dominant_register": s["dominant_register"],
                "verdict": s["verdict"],
            }
            for s in segments[:12]
        ],
        "frequent_history_tags": frequent_tags or [],
        "knowledge_base": kb_subset,
        "exercise_options": exercise_options,
    }

    try:
        with httpx.Client(timeout=18.0) as client:
            resp = client.post(
                f"{url}/api/chat",
                json={
                    "model": model_name,
                    "format": "json",
                    "stream": False,
                    "options": {"temperature": 0.35},
                    "messages": [
                        {"role": "system", "content": system_msg},
                        {
                            "role": "user",
                            "content": user_prefix + json.dumps(payload, ensure_ascii=False),
                        },
                    ],
                },
            )
            resp.raise_for_status()
            content = resp.json().get("message", {}).get("content", "")
            if not content:
                return None
            parsed = json.loads(content)
            parsed["source"] = f"ollama:{model_name}"
            co = CoachOutput.model_validate(parsed)
            ok, _ = validate_coach_output(co, detected_tags, events, segments, has_strain, has_rasp)
            if not ok:
                return None
            if co.next_exercise.id not in EXERCISES_BY_ID:
                co.next_exercise.id = rule_fallback["next_exercise"]["id"]
                co.next_exercise.name = rule_fallback["next_exercise"]["name"]
            return co.model_dump()
    except Exception:
        return None
