import re

from fastapi.testclient import TestClient

from app.coach.rules import generate_rule_coach, load_kb
from app.i18n import reset_lang, set_lang
from app.main import app

HANGUL_RE = re.compile(r"[가-힣]")


def test_api_i18n_errors_and_exercises():
    with TestClient(app) as client:
        r_ko = client.get("/api/attempts/does-not-exist")
        assert r_ko.status_code == 404
        assert HANGUL_RE.search(r_ko.json()["detail"])

        r_en = client.get("/api/attempts/does-not-exist", headers={"X-Lang": "en"})
        assert r_en.status_code == 404
        assert not HANGUL_RE.search(r_en.json()["detail"])

        r_ex = client.get("/api/exercises", headers={"X-Lang": "en"})
        assert r_ex.status_code == 200
        exercises = r_ex.json()
        assert len(exercises) >= 5
        for ex in exercises:
            assert not HANGUL_RE.search(ex["name"])
            assert not HANGUL_RE.search(ex["description"])


def test_rule_coach_english_output():
    events = [
        {
            "type": "strain",
            "t_start": 1.0,
            "t_end": 1.6,
            "ref_t_start": 1.0,
            "ref_t_end": 1.6,
            "severity": 0.85,
            "description": "Over-tension / pressed vocal strain detected at 1.00–1.60s",
        }
    ]
    segments = [
        {
            "start": 0.8,
            "end": 1.8,
            "ref_start": 0.8,
            "ref_end": 1.8,
            "note_name": "G4",
            "target_midi": 67,
            "mean_cents": 12.0,
            "stability": 10.0,
            "dominant_register": "pressed",
            "register_dist": {"pressed": 0.9},
            "verdict": "strained",
            "score": 58.0,
            "detail": "Note G4 was pushed with excessive throat tension.",
        }
    ]
    summary = {
        "score": 58.0,
        "pitch_accuracy_pct": 82.0,
        "sfr_mean": 0.1,
        "octave_offset": 0,
        "timing_offset_ms": 0.0,
    }
    profile = {"voice_type": "tenor", "passaggio_midi": 64.0}

    tok = set_lang("en")
    try:
        out = generate_rule_coach(summary, events, segments, profile)
    finally:
        reset_lang(tok)

    assert out["safety"]["level"] in ("caution", "stop")
    for text in (
        out["good"]["text"],
        out["problem"]["text"],
        out["tip"]["text"],
        out["next_exercise"]["name"],
        out["next_exercise"]["why"],
        out["safety"]["message"],
    ):
        assert text
        assert not HANGUL_RE.search(text), f"Unexpected Hangul in English coach output: {text}"


def test_knowledge_base_en_matches_ko_schema():
    kb_ko = load_kb("ko")
    kb_en = load_kb("en")
    assert set(kb_ko.keys()) == set(kb_en.keys())
    for key in kb_ko:
        assert set(kb_ko[key].keys()) == set(kb_en[key].keys()), f"Field mismatch on {key}"
        assert len(kb_ko[key]["tips"]) == len(kb_en[key]["tips"]), f"Tips length mismatch on {key}"
        assert kb_ko[key]["recommended_exercise"] == kb_en[key]["recommended_exercise"]
