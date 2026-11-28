import numpy as np

from app.config import SR
from app.dsp.preprocess import loudness_lufs, normalize_lufs
from app.references.synth import synthesize


def test_relative_loudness_invariant_to_6db_gain():
    """Changing mic gain by +6dB on both baseline and take keeps relative LUFS within 1dB."""
    notes_base = [{"start": 0.1, "end": 1.4, "midi": 52}]
    notes_take = [{"start": 0.1, "end": 1.4, "midi": 62}]
    base_y, _, _ = synthesize(notes_base, vowel="a", style="chest", sr=SR)
    take_y, _, _ = synthesize(notes_take, vowel="a", style="mix", sr=SR)
    # Keep headroom before +6dB gain test and make take 4dB louder than base
    base_y = (base_y * 0.25).astype(np.float32)
    take_y = (take_y * 0.25 * (10.0 ** (4.0 / 20.0))).astype(np.float32)

    rel_1 = loudness_lufs(take_y, SR) - loudness_lufs(base_y, SR)

    gain_6db = 10.0 ** (6.0 / 20.0)
    base_6 = (base_y * gain_6db).astype(np.float32)
    take_6 = (take_y * gain_6db).astype(np.float32)
    rel_2 = loudness_lufs(take_6, SR) - loudness_lufs(base_6, SR)

    assert abs(rel_1 - rel_2) < 1.0, f"Relative LUFS shifted by {abs(rel_1 - rel_2):.3f} dB"

    # Also verify normalize_lufs stabilizes output level
    norm_a = normalize_lufs(take_y, SR, target_lufs=-23.0)
    norm_b = normalize_lufs(take_6, SR, target_lufs=-23.0)
    assert abs(loudness_lufs(norm_a, SR) - loudness_lufs(norm_b, SR)) < 1.0
