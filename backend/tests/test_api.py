import io

import numpy as np
import soundfile as sf
from fastapi.testclient import TestClient

from app.config import SR
from app.main import app
from app.references.synth import synthesize


def test_api_end_to_end_flow():
    with TestClient(app) as client:
        # 1. Health
        r = client.get("/api/health")
        assert r.status_code == 200
        h = r.json()
        assert h["ok"] is True
        assert "llm_enabled" in h
        assert "profile" in h

        # 2. Exercises
        r = client.get("/api/exercises")
        assert r.status_code == 200
        exs = r.json()
        assert len(exs) >= 5

        # 3. Generate reference (five_tone, root 55)
        r = client.post(
            "/api/references/generate",
            json={"exercise": "five_tone", "root_midi": 55, "vowel": "ng", "style": "mix", "tempo": 1.0},
        )
        assert r.status_code == 200
        ref = r.json()
        ref_id = ref["id"]
        assert len(ref["data"]["notes"]) == 9

        # 4. Synthesize user WAV and upload to /api/attempts
        notes = ref["data"]["notes"]
        y_user, _, _ = synthesize(notes, vowel="a", style="mix", sr=SR, seed=77)
        buf = io.BytesIO()
        sf.write(buf, y_user, SR, format="WAV", subtype="PCM_16")
        buf.seek(0)

        r = client.post(
            "/api/attempts",
            data={"reference_id": ref_id, "guide_played": "false", "ref_start_in_recording": "0.0"},
            files={"file": ("take.wav", buf, "audio/wav")},
        )
        assert r.status_code == 200, r.text
        att = r.json()

        # 5. Assert JSON contract keys
        for key in (
            "attempt_id",
            "reference_id",
            "duration",
            "quality",
            "frames",
            "waveform",
            "spectrogram",
            "segments",
            "events",
            "summary",
            "coach",
            "comparison",
        ):
            assert key in att, f"Missing key: {key}"

        for fkey in ("t", "f0", "ref_f0", "ref_t", "cents_err", "loudness_db", "hnr", "h1h2", "sfr", "register", "state"):
            assert fkey in att["frames"], f"Missing frames key: {fkey}"

        for ckey in ("source", "good", "problem", "tip", "next_exercise", "safety"):
            assert ckey in att["coach"], f"Missing coach key: {ckey}"

        # 6. GET attempt
        r = client.get(f"/api/attempts/{att['attempt_id']}")
        assert r.status_code == 200
        assert r.json()["attempt_id"] == att["attempt_id"]

        # 7. GET progress
        r = client.get("/api/progress")
        assert r.status_code == 200
        prog = r.json()
        assert ref_id in prog["per_reference"]
        assert len(prog["per_reference"][ref_id]["points"]) == 1
