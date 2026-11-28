import time

from app.analysis import analyze_attempt
from app.config import SR
from app.dsp.align import warmup
from app.references.exercises import create_uploaded_reference
from app.references.synth import synthesize


def test_full_pipeline_15s_under_3_seconds():
    """After warmup, 15s vocal analysis + coaching (offline rules) must finish in < 3.0s."""
    warmup()
    notes = []
    cur = 0.2
    for i in range(25):
        notes.append({"start": cur, "end": cur + 0.55, "midi": 55 + (i % 10)})
        cur += 0.58

    y_ref, _, _ = synthesize(notes, vowel="a", style="mix", sr=SR, vibrato=False)
    assert len(y_ref) / SR >= 14.5

    ref = create_uploaded_reference("15s_bench", y_ref, SR)
    y_user, _, _ = synthesize(notes, vowel="a", style="mix", sr=SR, seed=123, vibrato=True)

    t0 = time.perf_counter()
    res = analyze_attempt(y_user, SR, y_user, ref, guide_played=False, use_llm=False)
    elapsed = time.perf_counter() - t0

    assert "attempt_id" in res
    assert elapsed < 3.0, f"15s analysis took {elapsed:.2f}s (limit 3.0s)"
