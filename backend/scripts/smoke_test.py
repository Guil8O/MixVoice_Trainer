from __future__ import annotations

import io
import sys
from pathlib import Path

import httpx
import soundfile as sf

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import SR
from app.references.synth import synthesize

BASE_URL = "http://127.0.0.1:8000"


def main() -> int:
    with httpx.Client(base_url=BASE_URL, timeout=30.0) as client:
        h = client.get("/api/health")
        h.raise_for_status()
        print("Health:", h.json()["ok"], "LLM:", h.json()["llm_enabled"])

        # 1. Generate bridge_phrase reference
        r_ref = client.post(
            "/api/references/generate",
            json={"exercise": "bridge_phrase", "root_midi": 55, "vowel": "a", "style": "mix", "tempo": 1.0},
        )
        r_ref.raise_for_status()
        ref = r_ref.json()
        ref_notes = ref["data"]["notes"]

        # 2. Build user notes:
        #    - Note #2 is -50 cents flat (-0.50 semitone)
        #    - Note #5 (index 5) has a 0.15s +12 semitone octave jump (crack) in the middle
        user_notes = []
        for idx, n in enumerate(ref_notes):
            if idx == 2:
                user_notes.append({"start": n["start"], "end": n["end"], "midi": n["midi"] - 0.50})
            elif idx == 5 and (n["end"] - n["start"]) > 0.35:
                mid_s = n["start"] + 0.15
                mid_e = min(n["end"] - 0.08, mid_s + 0.15)
                user_notes.append({"start": n["start"], "end": mid_s, "midi": n["midi"]})
                user_notes.append({"start": mid_s, "end": mid_e, "midi": n["midi"] + 12})
                user_notes.append({"start": mid_e, "end": n["end"], "midi": n["midi"]})
            else:
                user_notes.append({"start": n["start"], "end": n["end"], "midi": n["midi"]})

        y_user, _, _ = synthesize(user_notes, vowel="a", style="mix", sr=SR, seed=99, vibrato=False)
        buf = io.BytesIO()
        sf.write(buf, y_user, SR, format="WAV", subtype="PCM_16")
        buf.seek(0)

        r_att = client.post(
            "/api/attempts",
            data={"reference_id": ref["id"], "guide_played": "false", "ref_start_in_recording": "0.0"},
            files={"file": ("smoke_take.wav", buf, "audio/wav")},
        )
        r_att.raise_for_status()
        res = r_att.json()

        cracks = [e for e in res["events"] if e["type"] == "crack"]
        flats = [s for s in res["segments"] if s["verdict"] == "flat"]

        print(f"attempt_id: {res['attempt_id']}")
        print(f"score: {res['summary']['score']}")
        print(f"crack_events: {len(cracks)}")
        print(f"flat_segments: {len(flats)}")
        print("coach:", res["coach"])
        print(f"result_url: http://localhost:8000/#/result/{res['attempt_id']}")

        if len(cracks) < 1 or len(flats) < 1:
            print("ERROR: Expected >=1 crack and >=1 flat segment!", file=sys.stderr)
            return 1
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
