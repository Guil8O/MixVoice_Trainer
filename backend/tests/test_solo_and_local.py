import io
from collections import Counter

import numpy as np
import soundfile as sf
from fastapi.testclient import TestClient

from app.config import SR
from app.dsp.articulation import analyze_articulation
from app.dsp.features import extract
from app.main import app
from app.references.synth import synthesize


def test_vowel_articulation_distinguishes_a_u_i():
    """Synthesized vowels a, u, i should be classified as 아, 우, 이."""
    notes = [{"start": 0.1, "end": 1.0, "midi": 55}]
    expected = {"a": "아", "u": "우", "i": "이"}
    for vw, ko in expected.items():
        y, _, _ = synthesize(notes, vowel=vw, style="mix", sr=SR, vibrato=False)
        feats = extract(y, SR, include_spectrogram=False)
        art = analyze_articulation(
            y, SR, feats["t"], feats["f0"], feats["f1"], feats["f2"], feats["hnr"], feats["loudness_db"]
        )
        vows = [v for v in art["vowels"] if v is not None]
        assert len(vows) > 20
        top = Counter(vows).most_common(1)[0][0]
        assert top == ko, f"Vowel {vw} predicted as {top} instead of {ko} (counts={Counter(vows)})"


def test_solo_analysis_api_and_to_reference():
    """Upload multi-register/multi-vowel phrase to /api/analyze/solo and convert to reference."""
    y1, _, _ = synthesize([{"start": 0.05, "end": 0.8, "midi": 52}], vowel="a", style="chest", sr=SR, vibrato=False)
    y2, _, _ = synthesize([{"start": 0.05, "end": 0.8, "midi": 62}], vowel="e", style="mix", sr=SR, vibrato=False)
    y3, _, _ = synthesize([{"start": 0.05, "end": 0.8, "midi": 69}], vowel="u", style="head", sr=SR, vibrato=False)
    y_song = np.concatenate([y1, y2, y3])

    buf = io.BytesIO()
    sf.write(buf, y_song, SR, format="WAV", subtype="PCM_16")
    buf.seek(0)

    with TestClient(app) as client:
        r = client.post(
            "/api/analyze/solo",
            data={"name": "테스트 노래 소절", "separate_vocals": "true", "source": "song"},
            files={"file": ("song.wav", buf, "audio/wav")},
        )
        assert r.status_code == 200, r.text
        solo = r.json()
        assert solo["solo_id"].startswith("solo_")
        assert len(solo["phrases"]) >= 2
        assert len(solo["summary"]["vowel_distribution"]) >= 1
        assert len(solo["frames"]["vowel"]) == len(solo["frames"]["t"])
        assert len(solo["frames"]["register"]) == len(solo["frames"]["t"])

        # Convert solo analysis to practice reference
        r_ref = client.post(f"/api/analyze/solo/{solo['solo_id']}/to-reference")
        assert r_ref.status_code == 200, r_ref.text
        ref = r_ref.json()
        assert ref["id"].startswith("ref_")
        assert len(ref["data"]["notes"]) >= 1


def test_coach_config_and_subscores():
    with TestClient(app) as client:
        r_cfg = client.get("/api/coach/config")
        assert r_cfg.status_code == 200
        assert r_cfg.json()["coach_mode"] == "local_engine"

        r_put = client.put("/api/coach/config", json={"coach_mode": "local_engine", "ollama_model": ""})
        assert r_put.status_code == 200

        # Generate ref & attempt to verify 5 subscores
        ref = client.post(
            "/api/references/generate",
            json={"exercise": "five_tone", "root_midi": 55},
        ).json()
        y_u, _, _ = synthesize(ref["data"]["notes"], vowel="a", style="mix", sr=SR, seed=12)
        buf = io.BytesIO()
        sf.write(buf, y_u, SR, format="WAV", subtype="PCM_16")
        buf.seek(0)
        att = client.post(
            "/api/attempts",
            data={"reference_id": ref["id"], "guide_played": "false", "ref_start_in_recording": "0.0"},
            files={"file": ("u.wav", buf, "audio/wav")},
        ).json()

        sub = att["summary"].get("subscores", {})
        for k in ("pitch", "stability", "closure", "resonance", "mix_balance"):
            assert k in sub, f"Missing subscore {k}"
            assert 0.0 <= sub[k] <= 100.0
