from __future__ import annotations

from typing import Any

import librosa
import numpy as np
from scipy.ndimage import median_filter

from app.config import SR, TIME_STEP
from app.i18n import get_lang

# Korean vowel prototypes in (F1, F2) Hz space for average vocal tract.
VOWEL_PROTOTYPES: dict[str, tuple[float, float, str, str]] = {
    "아": (760.0, 1280.0, "열림", "입을 크게 연 개방 모음"),
    "어": (580.0, 1120.0, "중간", "자연스럽게 중간 열린 모음"),
    "오": (485.0, 890.0, "좁음", "입술을 둥글게 모은 좁은 모음"),
    "우": (360.0, 800.0, "좁음", "입술을 좁힌 깊은 모음 (고음 연결 유리)"),
    "이": (320.0, 2250.0, "좁음", "앞쪽이 밝게 울리는 좁은 모음"),
    "에": (510.0, 1850.0, "중간", "앞쪽으로 선명하게 뻗는 모음"),
    "응": (290.0, 1250.0, "닫힘", "코 뒤쪽 비강 공명(허밍/비음)"),
}

CONSONANT_LABELS: dict[str, dict[str, tuple[str, str]]] = {
    "ko": {
        "plosive": ("파열음·강한 어택 (ㅂ/ㄷ/ㄱ)", "소리가 딱 끊어졌다가 힘 있게 터지며 시작됨"),
        "fricative": ("마찰음·숨 어택 (ㅅ/ㅎ/ㅊ)", "바람·치찰음이 먼저 나오며 부드럽거나 숨 섞여 시작됨"),
        "nasal_glide": ("비음·부드러운 연결 (ㅁ/ㄴ/ㅇ/ㄹ)", "성대 진동이 끊기지 않고 매끄럽게 이어짐"),
        "glottal_hard": ("강한 성대 시작 (목 찍기)", "첫 음을 목에서 세게 부딪히며 시작함"),
        "smooth": ("부드러운 모음 시작", "과한 힘이나 바람 없이 깔끔하게 소리가 열림"),
    },
    "en": {
        "plosive": ("Plosive / Strong Attack (p/t/k)", "Tone begins with a clean stop followed by a crisp burst of energy"),
        "fricative": ("Fricative / Breathy Onset (s/h/ch)", "Airflow or sibilance precedes the tone for a soft or breathy start"),
        "nasal_glide": ("Nasal / Smooth Glide (m/n/ng/l)", "Vocal fold vibration flows smoothly without interruption"),
        "glottal_hard": ("Glottal Hard Attack", "First note begins with a firm glottal strike"),
        "smooth": ("Balanced Vowel Onset", "Tone opens cleanly without excess tension or airiness"),
    },
}


def get_consonant_label(ctype: str) -> tuple[str, str]:
    lang = get_lang()
    table = CONSONANT_LABELS["en"] if lang == "en" else CONSONANT_LABELS["ko"]
    return table.get(ctype, table["smooth"])


def analyze_articulation(
    y: np.ndarray,
    sr: int,
    t: np.ndarray,
    f0: np.ndarray,
    f1: np.ndarray,
    f2: np.ndarray,
    hnr: np.ndarray,
    loudness_db: np.ndarray,
) -> dict[str, Any]:
    """Estimate frame-by-frame Korean vowel space, openness, and consonant/onset articulation."""
    n = len(t)
    y32 = np.asarray(y, dtype=np.float32)
    hop = max(1, int(round(sr * TIME_STEP)))
    n_fft = 1024

    zcr_raw = librosa.feature.zero_crossing_rate(y=y32, frame_length=n_fft, hop_length=hop)[0]
    cent_raw = librosa.feature.spectral_centroid(y=y32, sr=sr, n_fft=n_fft, hop_length=hop)[0]
    onset_raw = librosa.onset.onset_strength(y=y32, sr=sr, hop_length=hop)
    stft_t = librosa.frames_to_time(np.arange(len(zcr_raw)), sr=sr, hop_length=hop)

    S_pow = np.abs(librosa.stft(y32, n_fft=n_fft, hop_length=hop)) ** 2
    s_freqs = librosa.fft_frequencies(sr=sr, n_fft=n_fft)
    b_low = (s_freqs >= 50.0) & (s_freqs <= 420.0)
    b_mid = (s_freqs > 420.0) & (s_freqs <= 1100.0)
    low_mid_raw = np.sum(S_pow[b_low, :], axis=0) / (np.sum(S_pow[b_mid, :], axis=0) + 1e-9)
    low_mid_ratio = np.interp(t, stft_t, low_mid_raw)

    zcr = np.interp(t, stft_t, zcr_raw)
    centroid = np.interp(t, stft_t, cent_raw)
    onset_t = librosa.frames_to_time(np.arange(len(onset_raw)), sr=sr, hop_length=hop)
    onset_env = np.interp(t, onset_t, onset_raw)
    if np.max(onset_env) > 1e-6:
        onset_env = onset_env / float(np.max(onset_env))

    voiced = np.isfinite(f0) & (f0 > 45.0)
    med_f0 = float(np.nanmedian(f0[voiced])) if np.any(voiced) else 180.0
    vt_scale = float(np.clip(1.0 + (med_f0 - 170.0) / 1400.0, 0.92, 1.18))

    vowel_keys = list(VOWEL_PROTOTYPES.keys())
    vowel_codes = np.full(n, -1, dtype=int)
    openness_arr: list[str] = ["무음"] * n
    consonant_arr: list[str] = ["none"] * n

    max_loud = float(np.nanmax(loudness_db)) if n > 0 else -50.0
    active_thresh = max_loud - 36.0

    for i in range(n):
        is_active = np.isfinite(loudness_db[i]) and loudness_db[i] > active_thresh
        if not is_active:
            continue

        if not voiced[i]:
            if zcr[i] > 0.14 or centroid[i] > 2800.0:
                consonant_arr[i] = "fricative"
            elif onset_env[i] > 0.25:
                consonant_arr[i] = "plosive"
            else:
                consonant_arr[i] = "fricative"
            openness_arr[i] = "자음"
            continue

        vf1 = f1[i] if np.isfinite(f1[i]) and f1[i] > 150.0 else np.nan
        vf2 = f2[i] if np.isfinite(f2[i]) and f2[i] > 500.0 else np.nan
        if not (np.isfinite(vf1) and np.isfinite(vf2)):
            vowel_codes[i] = 1  # default '어'
            openness_arr[i] = "중간"
            continue

        if vf1 < 325.0 * vt_scale and centroid[i] < 850.0 and loudness_db[i] < max_loud - 4.0:
            vowel_codes[i] = vowel_keys.index("응")
            openness_arr[i] = "닫힘"
            continue

        # Distinguish back closed vowel '우' vs mid-back '오' using low-band energy dominance
        if vf2 < 1150.0 * vt_scale and vf1 < 540.0 * vt_scale and low_mid_ratio[i] > 7.5:
            vowel_codes[i] = vowel_keys.index("우")
            openness_arr[i] = VOWEL_PROTOTYPES["우"][2]
            continue

        best_k = 0
        best_dist = 1e9
        for k, vname in enumerate(vowel_keys):
            if vname == "응":
                continue
            pf1, pf2, _, _ = VOWEL_PROTOTYPES[vname]
            sf1 = pf1 * vt_scale
            sf2 = pf2 * vt_scale
            d1 = np.log2(vf1 / sf1) * 1.25
            d2 = np.log2(vf2 / sf2) * 1.0
            dist = d1 * d1 + d2 * d2
            if dist < best_dist:
                best_dist = dist
                best_k = k

        vowel_codes[i] = best_k
        openness_arr[i] = VOWEL_PROTOTYPES[vowel_keys[best_k]][2]

    v_idx = np.where(vowel_codes >= 0)[0]
    if len(v_idx) >= 7:
        vowel_codes[v_idx] = median_filter(vowel_codes[v_idx], size=7)

    vowels: list[str | None] = [
        vowel_keys[int(c)] if c >= 0 else None for c in vowel_codes
    ]
    for i in range(n):
        if vowel_codes[i] >= 0:
            openness_arr[i] = VOWEL_PROTOTYPES[vowel_keys[int(vowel_codes[i])]][2]

    consonant_events: list[dict[str, Any]] = []
    i = 1
    while i < n:
        is_voice_start = voiced[i] and not voiced[i - 1]
        is_reattack = voiced[i] and voiced[i - 1] and onset_env[i] > 0.48 and onset_env[i] >= onset_env[i - 1]
        if is_voice_start or is_reattack:
            lo = max(0, i - 6)
            prev_cons = [consonant_arr[k] for k in range(lo, i) if consonant_arr[k] != "none"]
            hi = min(n, i + 5)
            loud_jump = float(np.max(loudness_db[i:hi]) - np.min(loudness_db[lo : i + 1]))
            hnr_start = float(np.nanmedian(hnr[i:hi])) if np.any(np.isfinite(hnr[i:hi])) else 15.0

            if "fricative" in prev_cons or (hnr_start < 10.0 and is_voice_start):
                ctype = "fricative"
            elif "plosive" in prev_cons or (loud_jump > 20.0 and onset_env[i] > 0.45):
                ctype = "plosive"
            elif is_voice_start and loud_jump > 16.0 and hnr_start > 16.0:
                ctype = "glottal_hard"
            elif is_reattack and vowels[i] == "응":
                ctype = "nasal_glide"
            else:
                ctype = "smooth" if is_voice_start else "nasal_glide"

            label, desc = get_consonant_label(ctype)
            consonant_events.append(
                {
                    "t": round(float(t[i]), 3),
                    "type": ctype,
                    "label": label,
                    "description": desc,
                    "vowel_after": vowels[i] or "어",
                }
            )
            i += 8
        else:
            i += 1

    v_counts: dict[str, int] = {}
    for v in vowels:
        if v is not None:
            v_counts[v] = v_counts.get(v, 0) + 1
    total_v = max(1, sum(v_counts.values()))
    vowel_dist = {
        k: round(v / total_v, 3)
        for k, v in sorted(v_counts.items(), key=lambda x: -x[1])
    }

    return {
        "vowels": vowels,
        "openness": openness_arr,
        "consonants": consonant_arr,
        "consonant_events": consonant_events,
        "vowel_distribution": vowel_dist,
        "zcr": zcr,
        "centroid": centroid,
        "onset_env": onset_env,
    }


def classify_segment_onset(
    seg_start: float,
    consonant_events: list[dict[str, Any]],
) -> dict[str, str]:
    """Find the consonant/onset event closest to a segment start."""
    best = None
    best_d = 0.18
    for ce in consonant_events:
        d = abs(float(ce["t"]) - seg_start)
        if d < best_d:
            best_d = d
            best = ce
    if best:
        return {
            "type": best["type"],
            "label": best["label"],
            "description": best["description"],
        }
    default_label, default_desc = get_consonant_label("nasal_glide")
    return {
        "type": "nasal_glide",
        "label": default_label,
        "description": default_desc,
    }
