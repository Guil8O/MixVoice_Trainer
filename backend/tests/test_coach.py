from app.coach.rules import collect_detected_tags, generate_rule_coach
from app.coach.validator import FORBIDDEN_PHRASE_RE, validate_coach_output


def test_coach_strain_safety_and_no_forbidden_phrases():
    events = [
        {
            "type": "strain",
            "t_start": 1.2,
            "t_end": 1.8,
            "ref_t_start": 1.2,
            "ref_t_end": 1.8,
            "severity": 0.85,
            "description": "과긴장/쥐어짜기 감지",
        }
    ]
    segments = [
        {
            "start": 1.0,
            "end": 2.0,
            "ref_start": 1.0,
            "ref_end": 2.0,
            "note_name": "G4",
            "target_midi": 67,
            "mean_cents": 15.0,
            "stability": 12.0,
            "dominant_register": "pressed",
            "register_dist": {"pressed": 0.9},
            "verdict": "strained",
            "score": 55.0,
            "detail": "과긴장",
        }
    ]
    summary = {"score": 55.0, "pitch_accuracy_pct": 80.0, "sfr_mean": 0.1, "octave_offset": 0, "timing_offset_ms": 0.0}
    profile = {"voice_type": "tenor", "passaggio_midi": 64.0}

    out = generate_rule_coach(summary, events, segments, profile)
    assert out["safety"]["level"] in ("caution", "stop")
    joined = " ".join([out["good"]["text"], out["problem"]["text"], out["tip"]["text"], out["safety"]["message"]])
    assert not FORBIDDEN_PHRASE_RE.search(joined)


def test_coach_20_cases_tag_alignment():
    profile = {"voice_type": "tenor", "passaggio_midi": 64.0}
    cases = [
        "crack", "register_flip", "flat", "sharp", "wobble",
        "breathy", "strain", "dropout", "rasp", "late",
        "early", "scooped", "low_sfr", "heavy_chest_above_passaggio", "octave_error",
        "good_general", "crack", "flat", "strain", "breathy",
    ]
    for idx, tag in enumerate(cases):
        events = []
        segments = [
            {
                "start": 0.2,
                "end": 1.0,
                "ref_start": 0.2,
                "ref_end": 1.0,
                "note_name": "E4",
                "target_midi": 64 if tag != "heavy_chest_above_passaggio" else 68,
                "mean_cents": -50.0 if tag == "flat" else 0.0,
                "stability": 55.0 if tag == "wobble" else 10.0,
                "dominant_register": "chest" if tag == "heavy_chest_above_passaggio" else ("breathy" if tag == "breathy" else "mix"),
                "register_dist": {},
                "verdict": "scooped" if tag == "scooped" else ("breathy" if tag == "breathy" else "accurate"),
                "score": 70.0,
                "detail": "테스트 구간",
            }
        ]
        summary = {
            "score": 75.0,
            "pitch_accuracy_pct": 78.0,
            "sfr_mean": 0.02 if tag == "low_sfr" else 0.12,
            "octave_offset": 12 if tag == "octave_error" else 0,
            "timing_offset_ms": 200.0 if tag == "late" else (-200.0 if tag == "early" else 0.0),
        }
        if tag in ("crack", "register_flip", "flat", "sharp", "wobble", "breathy", "strain", "dropout", "rasp"):
            events.append(
                {
                    "type": tag,
                    "t_start": 0.4,
                    "t_end": 0.7,
                    "ref_t_start": 0.4,
                    "ref_t_end": 0.7,
                    "severity": 0.8,
                    "description": f"{tag} 발생",
                }
            )
        detected, _ = collect_detected_tags(events, segments, summary, 64.0)
        out = generate_rule_coach(summary, events, segments, profile)
        assert out["problem"]["tag"] in detected, f"Case {idx} ({tag}): {out['problem']['tag']} not in {detected}"


def test_coach_validator_rejects_hallucinations_and_unsafe():
    events = [{"type": "strain", "t_start": 1.0, "t_end": 1.5, "severity": 0.9, "description": "strain"}]
    segments = [{"start": 0.8, "end": 1.6}]
    detected = {"strain"}

    # 1. Wrong tag
    bad_tag = {
        "source": "gemini",
        "good": {"text": "좋음"},
        "problem": {"text": "플랫", "t_start": 1.0, "t_end": 1.5, "tag": "flat"},
        "tip": {"text": "우 모음"},
        "next_exercise": {"id": "five_tone", "name": "5음", "why": "이유"},
        "safety": {"level": "caution", "message": "주의"},
    }
    ok, _ = validate_coach_output(bad_tag, detected, events, segments, has_strain=True, has_rasp=False)
    assert not ok

    # 2. Unsafe level 'ok' when strain present
    unsafe_ok = {**bad_tag, "problem": {"text": "과긴장", "t_start": 1.0, "t_end": 1.5, "tag": "strain"}, "safety": {"level": "ok", "message": "좋음"}}
    ok, _ = validate_coach_output(unsafe_ok, detected, events, segments, has_strain=True, has_rasp=False)
    assert not ok

    # 3. Forbidden phrase
    forbidden = {**bad_tag, "problem": {"text": "과긴장", "t_start": 1.0, "t_end": 1.5, "tag": "strain"}, "tip": {"text": "더 크게 질러 보세요"}, "safety": {"level": "caution", "message": "주의"}}
    ok, _ = validate_coach_output(forbidden, detected, events, segments, has_strain=True, has_rasp=False)
    assert not ok

    # 4. Out-of-bounds timestamp
    bad_ts = {**bad_tag, "problem": {"text": "과긴장", "t_start": 4.0, "t_end": 4.5, "tag": "strain"}, "safety": {"level": "caution", "message": "주의"}}
    ok, _ = validate_coach_output(bad_ts, detected, events, segments, has_strain=True, has_rasp=False)
    assert not ok
