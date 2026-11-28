from __future__ import annotations

from typing import Any

import librosa
import numpy as np
from scipy.ndimage import median_filter

from app.config import SR
from app.dsp.features import extract
from app.i18n import tr


def _midi_to_note_name(midi: float) -> str:
    return librosa.midi_to_note(int(round(midi)), octave=True, unicode=False)


def _classify_voice_type(low_midi: float, high_midi: float) -> tuple[str, float, int]:
    """Infer voice type, fallback passaggio MIDI, and comfortable practice root MIDI."""
    mid = (low_midi + high_midi) / 2.0
    if low_midi <= 43 and mid < 55:
        return "bass", 60.0, 48  # C3
    if low_midi <= 47 and mid < 59:
        return "baritone", 62.0, 50  # D3
    if mid < 63:
        return "tenor", 64.0, 55  # G3
    if mid < 67:
        return "alto", 68.0, 57  # A3
    if mid < 71:
        return "mezzo_soprano", 69.0, 60  # C4
    return "soprano", 71.0, 62  # D4


def analyze_range(y: np.ndarray, sr: int = SR) -> dict[str, Any]:
    """Analyze a siren vocal glide to determine range, passaggio, and recommended key."""
    feats = extract(y, sr, include_spectrogram=False)
    f0 = feats["f0"]
    h1h2 = feats["h1h2"]
    loud = feats["loudness_db"]

    max_l = float(np.nanmax(loud)) if len(loud) else -60.0
    voiced = np.isfinite(f0) & (f0 > 55.0) & (loud > max_l - 32.0)

    if int(np.sum(voiced)) < 10:
        return {
            "ok": False,
            "message": tr(
                "유효한 음성이 충분히 감지되지 않았습니다. '아~' 또는 '우~' 소리로 저음에서 고음까지 이어서 올려주세요.",
                "Not enough valid voice detected. Please glide smoothly from low to high on 'ah' or 'oo'.",
            ),
            "lowest_midi": 48.0,
            "highest_midi": 72.0,
            "lowest_note": "C3",
            "highest_note": "C5",
            "passaggio_midi": 64.0,
            "passaggio_note": "E4",
            "voice_type": "tenor",
            "root_midi": 55,
        }

    midi_all = np.full_like(f0, np.nan)
    midi_all[voiced] = librosa.hz_to_midi(f0[voiced])

    # Median smooth voiced MIDI values to reject octave spikes
    v_idx = np.where(voiced)[0]
    v_midi = median_filter(midi_all[v_idx], size=5)
    low_midi = float(np.percentile(v_midi, 5))
    high_midi = float(np.percentile(v_midi, 95))

    voice_type, fallback_passaggio, root_midi = _classify_voice_type(low_midi, high_midi)

    # Estimate passaggio where h1h2 shifts upward sharply in the upper-middle range
    passaggio_midi = fallback_passaggio
    valid_h = voiced & np.isfinite(h1h2)
    if int(np.sum(valid_h)) >= 20:
        vh_idx = np.where(valid_h)[0]
        vh_midi = midi_all[vh_idx]
        vh_h1h2 = h1h2[vh_idx]
        # Bin by semitone and find steepest positive jump in h1h2
        m_min = int(np.floor(low_midi + 6))
        m_max = int(np.ceil(high_midi - 2))
        if m_max > m_min + 2:
            semi_means = []
            semi_notes = []
            for m in range(m_min, m_max + 1):
                mask = (vh_midi >= m - 0.5) & (vh_midi < m + 0.5)
                if np.sum(mask) >= 2:
                    semi_means.append(float(np.median(vh_h1h2[mask])))
                    semi_notes.append(m)
            if len(semi_means) >= 4:
                diffs = np.diff(semi_means)
                best_k = int(np.argmax(diffs))
                if diffs[best_k] >= 2.5:
                    passaggio_midi = float(semi_notes[best_k + 1])

    passaggio_midi = float(np.clip(passaggio_midi, low_midi + 5.0, max(low_midi + 6.0, high_midi - 1.0)))
    root_midi = int(np.clip(round(low_midi + 4.0), 43, 64))

    return {
        "ok": True,
        "message": tr("음역 분석이 완료되었습니다.", "Vocal range analysis complete."),
        "lowest_midi": round(low_midi, 1),
        "highest_midi": round(high_midi, 1),
        "lowest_note": _midi_to_note_name(low_midi),
        "highest_note": _midi_to_note_name(high_midi),
        "passaggio_midi": round(passaggio_midi, 1),
        "passaggio_note": _midi_to_note_name(passaggio_midi),
        "voice_type": voice_type,
        "root_midi": root_midi,
    }
