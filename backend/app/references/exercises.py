from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any

import numpy as np

from app import db
from app.audio_io import load_wav_file, save_wav
from app.config import SR, TIME_STEP, get_data_dir
from app.dsp.features import extract
from app.i18n import get_lang, tr
from app.references.synth import synthesize

EXERCISES: list[dict[str, Any]] = [
    {
        "id": "five_tone",
        "name": "5음 스케일 (응/멈)",
        "name_en": "5-Tone Scale (ng / mum)",
        "description": "1-2-3-4-5-4-3-2-1 스케일로 성대 접촉과 균일한 호흡 압력을 다집니다.",
        "description_en": "Build steady vocal fold closure and even breath pressure across a 1-2-3-4-5-4-3-2-1 scale.",
        "intervals": [0, 2, 4, 5, 7, 5, 4, 2, 0],
        "durations": [0.45, 0.45, 0.45, 0.45, 0.6, 0.45, 0.45, 0.45, 0.8],
        "default_vowel": "ng",
        "default_style": "mix",
        "default_tempo": 1.0,
    },
    {
        "id": "octave_siren",
        "name": "옥타브 사이렌",
        "name_en": "Octave Siren",
        "description": "1옥타브를 부드럽게 오르내리며 브릿지 구간에서 성대가 뒤집히지 않게 연결합니다.",
        "description_en": "Glide smoothly across one octave without flipping through your vocal bridge.",
        "intervals": [0, 4, 7, 12, 7, 4, 0],
        "durations": [0.55, 0.55, 0.55, 0.9, 0.55, 0.55, 0.85],
        "default_vowel": "u",
        "default_style": "mix",
        "default_tempo": 1.0,
    },
    {
        "id": "nay_bridge",
        "name": "네이 브릿지 아르페지오",
        "name_en": "Nay Bridge Arpeggio",
        "description": "1-3-5-8-5-3-1 아르페지오와 'nay' 비강 공명으로 브릿지 통과 시 믹스 성대 접촉을 유지합니다.",
        "description_en": "1-3-5-8-5-3-1 arpeggio with bright 'nay' resonance to keep mixed closure through the passaggio.",
        "intervals": [0, 4, 7, 12, 7, 4, 0],
        "durations": [0.4, 0.4, 0.4, 0.75, 0.4, 0.4, 0.75],
        "default_vowel": "nay",
        "default_style": "mix",
        "default_tempo": 1.0,
    },
    {
        "id": "octave_half_scale",
        "name": "1.5옥타브 스케일",
        "name_en": "1.5-Octave Scale",
        "description": "저음 흉성에서 브릿지를 지나 고음 믹스까지 넓게 연결하는 확장 스케일입니다.",
        "description_en": "Extended scale connecting low chest voice across the bridge into upper mixed voice.",
        "intervals": [0, 4, 7, 12, 16, 19, 16, 12, 7, 4, 0],
        "durations": [0.35, 0.35, 0.35, 0.35, 0.45, 0.7, 0.35, 0.35, 0.35, 0.35, 0.7],
        "default_vowel": "a",
        "default_style": "mix",
        "default_tempo": 1.0,
    },
    {
        "id": "lip_trill_glide",
        "name": "립 트릴 가벼운 글라이드",
        "name_en": "Light Lip Trill Glide",
        "description": "입술 떨기('우' 계열 압력 분산)를 모방해 성대 과긴장을 풀고 가볍게 고음을 터치합니다.",
        "description_en": "Release laryngeal tension with a gentle 'oo'-filtered glide and touch high notes lightly.",
        "intervals": [0, 5, 10, 12, 10, 5, 0],
        "durations": [0.5, 0.5, 0.5, 0.85, 0.5, 0.5, 0.85],
        "default_vowel": "u",
        "default_style": "head",
        "default_tempo": 1.0,
    },
    {
        "id": "bridge_phrase",
        "name": "실전 브릿지 하이라이트 소절",
        "name_en": "Bridge Highlight Phrase",
        "description": "실제 발라드/팝 하이라이트처럼 브릿지 음역을 오르내리며 가사와 공명을 싣는 6초 소절입니다.",
        "description_en": "A 6-second pop/ballad chorus phrase navigating the bridge to apply mixed voice in real singing.",
        "intervals": [0, 2, 4, 7, 9, 12, 11, 9, 7, 4],
        "durations": [0.45, 0.45, 0.55, 0.5, 0.6, 0.95, 0.45, 0.5, 0.6, 0.9],
        "default_vowel": "a",
        "default_style": "mix",
        "default_tempo": 1.0,
    },
]

EXERCISES_BY_ID: dict[str, dict[str, Any]] = {e["id"]: e for e in EXERCISES}


def exercise_text(ex: dict[str, Any]) -> tuple[str, str]:
    if get_lang() == "en":
        return ex.get("name_en", ex["name"]), ex.get("description_en", ex["description"])
    return ex["name"], ex["description"]


def list_exercises() -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for ex in EXERCISES:
        name, desc = exercise_text(ex)
        out.append({**ex, "name": name, "description": desc})
    return out


def _build_notes(exercise: dict[str, Any], root_midi: int, tempo: float) -> list[dict[str, Any]]:
    tempo_clamped = float(np.clip(tempo, 0.6, 1.6))
    notes: list[dict[str, Any]] = []
    cur = 0.15
    for iv, dur in zip(exercise["intervals"], exercise["durations"]):
        d = float(dur) / tempo_clamped
        notes.append({"start": cur, "end": cur + d, "midi": int(root_midi + iv)})
        cur += d + 0.02
    return notes


def generate_reference(
    exercise_id: str,
    root_midi: int = 55,
    vowel: str | None = None,
    style: str | None = None,
    tempo: float = 1.0,
) -> dict[str, Any]:
    """Generate (or retrieve cached) synthetic vocal reference and register it in DB."""
    if exercise_id not in EXERCISES_BY_ID:
        raise ValueError(tr(f"알 수 없는 연습 ID입니다: {exercise_id}", f"Unknown exercise ID: {exercise_id}"))

    ex = EXERCISES_BY_ID[exercise_id]
    use_vowel = vowel or ex["default_vowel"]
    use_style = style or ex["default_style"]
    use_tempo = float(np.clip(tempo or ex["default_tempo"], 0.6, 1.6))
    root_i = int(np.clip(root_midi, 36, 76))

    cache_key = f"{exercise_id}_{root_i}_{use_vowel}_{use_style}_{use_tempo:.2f}"
    ref_id = "ref_" + hashlib.sha1(cache_key.encode("utf-8")).hexdigest()[:12]

    existing = db.get_reference(ref_id)
    if existing is not None:
        return existing

    notes = _build_notes(ex, root_i, use_tempo)
    audio, truth_f0, norm_notes = synthesize(notes, vowel=use_vowel, style=use_style, sr=SR)

    data_dir = get_data_dir()
    audio_path = data_dir / "audio" / "refs" / f"{ref_id}.wav"
    save_wav(audio_path, audio, SR)

    t_grid = np.arange(len(truth_f0), dtype=np.float64) * TIME_STEP
    f0_list = [None if not np.isfinite(v) else round(float(v), 2) for v in truth_f0]

    data = {
        "duration": round(float(len(audio) / SR), 3),
        "t": [round(float(x), 3) for x in t_grid],
        "f0": f0_list,
        "notes": norm_notes,
    }
    ex_name, _ = exercise_text(ex)
    meta = {
        "exercise_id": exercise_id,
        "exercise_name": ex_name,
        "root_midi": root_i,
        "vowel": use_vowel,
        "style": use_style,
        "tempo": round(use_tempo, 2),
    }
    ref_name = f"{ex_name} (Key {norm_notes[0]['note_name'] if norm_notes else root_i}, {use_vowel}/{use_style})"
    return db.save_reference(
        ref_id=ref_id,
        name=ref_name,
        source="synth",
        audio_path=str(audio_path),
        data=data,
        meta=meta,
    )


def extract_reference_from_audio(y: np.ndarray, sr: int = SR) -> dict[str, Any]:
    """Extract F0 curve and stable note segments (>=100ms within ±50 cents) from recorded audio."""
    import librosa

    feats = extract(y, sr, include_spectrogram=False)
    t = feats["t"]
    f0 = feats["f0"]
    n = len(t)

    notes: list[dict[str, Any]] = []
    min_frames = max(2, int(round(0.10 / TIME_STEP)))  # 100ms

    i = 0
    while i < n:
        if not np.isfinite(f0[i]) or f0[i] <= 40.0:
            i += 1
            continue
        anchor_hz = f0[i]
        j = i + 1
        seg_vals = [anchor_hz]
        while j < n and np.isfinite(f0[j]) and f0[j] > 40.0:
            med_hz = float(np.median(seg_vals))
            cents = abs(1200.0 * np.log2(f0[j] / med_hz))
            if cents <= 50.0:
                seg_vals.append(f0[j])
                j += 1
            else:
                break
        if j - i >= min_frames:
            med_hz = float(np.median(seg_vals))
            midi_val = float(librosa.hz_to_midi(med_hz))
            notes.append(
                {
                    "start": round(float(t[i]), 3),
                    "end": round(float(t[j - 1] + TIME_STEP), 3),
                    "midi": round(midi_val, 2),
                    "note_name": librosa.midi_to_note(int(round(midi_val)), octave=True, unicode=False),
                }
            )
            i = j
        else:
            i += 1

    if not notes and np.any(np.isfinite(f0)):
        med_hz = float(np.nanmedian(f0))
        midi_val = float(librosa.hz_to_midi(med_hz))
        notes.append(
            {
                "start": 0.0,
                "end": round(float(feats["duration"]), 3),
                "midi": round(midi_val, 2),
                "note_name": librosa.midi_to_note(int(round(midi_val)), octave=True, unicode=False),
            }
        )

    f0_list = [None if not np.isfinite(v) else round(float(v), 2) for v in f0]
    return {
        "duration": round(float(feats["duration"]), 3),
        "t": [round(float(x), 3) for x in t],
        "f0": f0_list,
        "notes": notes,
    }


def create_uploaded_reference(name: str, y: np.ndarray, sr: int = SR, source: str = "upload") -> dict[str, Any]:
    ref_id = f"ref_{uuid.uuid4().hex[:10]}"
    audio_path = get_data_dir() / "audio" / "refs" / f"{ref_id}.wav"
    save_wav(audio_path, y, sr)
    data = extract_reference_from_audio(y, sr)
    return db.save_reference(
        ref_id=ref_id,
        name=name,
        source=source,
        audio_path=str(audio_path),
        data=data,
        meta={"custom": True},
    )
