from __future__ import annotations

import uuid
from collections import Counter
from typing import Any

import librosa
import numpy as np
from scipy.ndimage import median_filter

from app import db
from app.audio_io import load_audio_bytes_multichannel, save_wav
from app.config import SR, TIME_STEP, get_data_dir
from app.dsp.articulation import analyze_articulation, classify_segment_onset
from app.dsp.features import extract
from app.dsp.preprocess import highpass, normalize_lufs
from app.dsp.vocal_sep import separate_vocals
from app.i18n import get_lang, tr

REGISTER_KO: dict[str, str] = {
    "chest": "진성 (단단한 기본 톤)",
    "mix": "믹스보이스 (균형 잡힌 연결)",
    "belt": "파워 믹스/벨팅 (힘 있는 고음)",
    "head": "두성/가성 (가볍고 맑은 고음)",
    "breathy": "바람 섞인 발성",
    "pressed": "목 조임 (과긴장)",
    "unvoiced": "무음/자음",
}

REGISTER_EN: dict[str, str] = {
    "chest": "Chest Voice (solid core tone)",
    "mix": "Mixed Voice (balanced connection)",
    "belt": "Power Mix / Belt (strong high note)",
    "head": "Head / Falsetto (light & clear)",
    "breathy": "Breathy Tone",
    "pressed": "Pressed / Strained",
    "unvoiced": "Unvoiced / Consonant",
}

REGISTER_SHORT_EN: dict[str, str] = {
    "chest": "Chest",
    "mix": "Mix",
    "belt": "Belt",
    "head": "Head",
    "breathy": "Breathy",
    "pressed": "Pressed",
    "unvoiced": "Unvoiced",
}

VOWEL_EN: dict[str, str] = {
    "아": "a (ah)",
    "어": "eo (uh)",
    "오": "o (oh)",
    "우": "u (oo)",
    "이": "i (ee)",
    "에": "e (eh)",
    "응": "ng (hum)",
}

OPENNESS_EN: dict[str, str] = {
    "열림": "open",
    "중간": "mid",
    "좁음": "narrow",
    "닫힘": "closed",
    "무음": "silent",
    "자음": "consonant",
}


def _reg_full(code: str) -> str:
    if get_lang() == "en":
        return REGISTER_EN.get(code, code)
    return REGISTER_KO.get(code, code)


def _reg_short(code: str) -> str:
    if get_lang() == "en":
        return REGISTER_SHORT_EN.get(code, code)
    return REGISTER_KO.get(code, code).split(" ")[0]


def _vowel_disp(v: str) -> str:
    if get_lang() == "en":
        return VOWEL_EN.get(v, v)
    return v


def _openness_disp(o: str) -> str:
    if get_lang() == "en":
        return OPENNESS_EN.get(o, o)
    return o


def _nan_to_none(arr: np.ndarray | list[float], decimals: int = 2) -> list[float | None]:
    out: list[float | None] = []
    for v in arr:
        fv = float(v)
        out.append(round(fv, decimals) if np.isfinite(fv) else None)
    return out


def _classify_solo_registers(
    f0: np.ndarray,
    hnr: np.ndarray,
    h1h2: np.ndarray,
    sfr: np.ndarray,
    est_passaggio: float,
) -> list[str]:
    """Classify frame registers into 6 vocal style categories with 70ms smoothing."""
    n = len(f0)
    voiced = np.isfinite(f0) & (f0 > 40.0)
    midi = np.full(n, np.nan, dtype=np.float64)
    if np.any(voiced):
        midi[voiced] = librosa.hz_to_midi(f0[voiced])

    # 0=unvoiced, 1=chest, 2=mix, 3=belt, 4=head, 5=breathy, 6=pressed
    codes = np.zeros(n, dtype=int)
    for i in range(n):
        if not voiced[i]:
            continue
        v_hnr = float(hnr[i]) if np.isfinite(hnr[i]) else 15.0
        v_h12 = float(h1h2[i]) if np.isfinite(h1h2[i]) else 3.0
        v_sfr = float(sfr[i]) if np.isfinite(sfr[i]) else 0.08
        v_midi = float(midi[i])

        if v_hnr < 10.0 and v_h12 > 7.0:
            codes[i] = 5  # breathy
        elif v_h12 > 6.0 and v_hnr >= 10.0 and (v_sfr < 0.10 or v_h12 > 8.5):
            codes[i] = 4  # head
        elif v_h12 < -1.5 and v_hnr < 13.5 and v_midi >= est_passaggio:
            codes[i] = 6  # pressed
        elif v_h12 < 2.0 and v_sfr >= 0.08 and v_hnr >= 14.0 and v_midi >= est_passaggio - 1.0:
            codes[i] = 3  # belt
        elif v_h12 < 3.0 and v_midi < est_passaggio:
            codes[i] = 1  # chest
        else:
            codes[i] = 2  # mix

    v_idx = np.where(voiced)[0]
    if len(v_idx) >= 7:
        codes[v_idx] = median_filter(codes[v_idx], size=7)

    cmap = {
        0: "unvoiced",
        1: "chest",
        2: "mix",
        3: "belt",
        4: "head",
        5: "breathy",
        6: "pressed",
    }
    return [cmap[int(c)] for c in codes]


def _detect_register_transitions(
    t: np.ndarray,
    f0: np.ndarray,
    registers: list[str],
    vowels: list[str | None],
) -> list[dict[str, Any]]:
    """Detect transitions between sustained vocal registers (>=80ms each)."""
    n = len(t)
    # Build contiguous voiced register runs
    runs: list[tuple[int, int, str]] = []
    i = 0
    while i < n:
        r = registers[i]
        if r == "unvoiced":
            i += 1
            continue
        j = i + 1
        while j < n and registers[j] == r:
            j += 1
        if j - i >= 8:  # >= 80ms
            runs.append((i, j - 1, r))
        i = j

    transitions: list[dict[str, Any]] = []
    for k in range(1, len(runs)):
        ps, pe, pr = runs[k - 1]
        cs, ce, cr = runs[k]
        if pr == cr:
            continue
        # Only connect transitions separated by <= 0.35s
        if (cs - pe) * TIME_STEP > 0.35:
            continue
        mid_f0 = f0[cs] if np.isfinite(f0[cs]) else f0[pe]
        note_name = (
            librosa.midi_to_note(int(round(librosa.hz_to_midi(mid_f0))), octave=True, unicode=False)
            if mid_f0 and np.isfinite(mid_f0) and mid_f0 > 40
            else "-"
        )
        v_before = next((vowels[x] for x in range(pe, ps - 1, -1) if vowels[x]), "어")
        v_after = next((vowels[x] for x in range(cs, ce + 1) if vowels[x]), "어")
        vb_disp = _vowel_disp(v_before)
        va_disp = _vowel_disp(v_after)
        v_note = (
            tr(f" (모음 '{vb_disp}' → '{va_disp}')", f" (vowel '{vb_disp}' → '{va_disp}')")
            if v_before != v_after
            else tr(f" (모음 '{va_disp}' 유지)", f" (holding '{va_disp}')")
        )
        pr_lbl = _reg_short(pr)
        cr_lbl = _reg_short(cr)
        transitions.append(
            {
                "t": round(float(t[cs]), 2),
                "from_register": pr,
                "to_register": cr,
                "note_name": note_name,
                "vowel_before": v_before,
                "vowel_after": v_after,
                "description": tr(
                    f"{t[cs]:.2f}초 ({note_name}) {pr_lbl} → {cr_lbl} 전환{v_note}",
                    f"{t[cs]:.2f}s ({note_name}) {pr_lbl} → {cr_lbl} shift{v_note}",
                ),
            }
        )
    return transitions


def _has_vibrato(seg_f0: np.ndarray) -> bool:
    """Detect gentle 4.5-7.5 Hz pitch modulation inside a held note (>=350ms)."""
    valid = seg_f0[np.isfinite(seg_f0) & (seg_f0 > 40.0)]
    if len(valid) < 35:
        return False
    midi = librosa.hz_to_midi(valid)
    cents = (midi - np.median(midi)) * 100.0
    # Detrend linear slope
    x = np.arange(len(cents), dtype=np.float64)
    detrend = cents - np.polyval(np.polyfit(x, cents, 1), x)
    std_c = float(np.std(detrend))
    if std_c < 10.0 or std_c > 85.0:
        return False
    # FFT peak in 4.5..7.5 Hz
    spec = np.abs(np.fft.rfft(detrend))
    freqs = np.fft.rfftfreq(len(detrend), d=TIME_STEP)
    band = (freqs >= 4.2) & (freqs <= 7.8)
    if not np.any(band):
        return False
    peak_ratio = float(np.max(spec[band]) / (np.sum(spec[1:]) + 1e-9))
    return peak_ratio > 0.22


def _segment_phrases(
    t: np.ndarray,
    f0: np.ndarray,
    registers: list[str],
    vowels: list[str | None],
    openness: list[str],
    sfr: np.ndarray,
    consonant_events: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Split solo performance into intelligible melodic/articulation phrases."""
    n = len(t)
    voiced = np.isfinite(f0) & (f0 > 40.0)
    reattack_frames = {int(round(ce["t"] / TIME_STEP)) for ce in consonant_events if ce["type"] in ("plosive", "fricative", "glottal_hard")}

    raw_spans: list[tuple[int, int]] = []
    i = 0
    while i < n:
        if not voiced[i]:
            i += 1
            continue
        start = i
        anchor_midi = float(librosa.hz_to_midi(f0[i]))
        j = i + 1
        while j < n and voiced[j]:
            cur_midi = float(librosa.hz_to_midi(f0[j]))
            if abs(cur_midi - anchor_midi) > 0.85 and (j - start) >= 12:
                break
            if j in reattack_frames and (j - start) >= 14:
                break
            j += 1
        if j - start >= 12:  # >= 120ms
            raw_spans.append((start, j - 1))
        i = j

    # Cap excessive fragmentation by merging adjacent tiny spans with similar pitch
    merged_spans: list[tuple[int, int]] = []
    for s, e in raw_spans:
        if merged_spans:
            ps, pe = merged_spans[-1]
            m_prev = float(np.nanmedian(librosa.hz_to_midi(f0[ps : pe + 1])))
            m_curr = float(np.nanmedian(librosa.hz_to_midi(f0[s : e + 1])))
            if (s - pe) <= 3 and abs(m_prev - m_curr) < 0.7 and (e - ps) < 160:
                merged_spans[-1] = (ps, e)
                continue
        merged_spans.append((s, e))

    phrases: list[dict[str, Any]] = []
    for s, e in merged_spans[:32]:
        seg_f0 = f0[s : e + 1]
        v_f0 = seg_f0[np.isfinite(seg_f0)]
        med_midi = float(np.median(librosa.hz_to_midi(v_f0)))
        note_name = librosa.midi_to_note(int(round(med_midi)), octave=True, unicode=False)

        seg_regs = [registers[k] for k in range(s, e + 1) if registers[k] != "unvoiced"]
        dom_reg = Counter(seg_regs).most_common(1)[0][0] if seg_regs else "mix"
        reg_flow = []
        for r in seg_regs:
            if not reg_flow or reg_flow[-1] != r:
                reg_flow.append(r)

        seg_vows = [vowels[k] for k in range(s, e + 1) if vowels[k] is not None]
        dom_vow = Counter(seg_vows).most_common(1)[0][0] if seg_vows else "어"
        vow_flow = []
        for vw in seg_vows:
            if not vow_flow or vow_flow[-1] != vw:
                vow_flow.append(vw)

        seg_open = [openness[k] for k in range(s, e + 1) if openness[k] not in ("무음", "자음")]
        dom_open = Counter(seg_open).most_common(1)[0][0] if seg_open else "중간"

        onset = classify_segment_onset(float(t[s]), consonant_events)
        vib = _has_vibrato(seg_f0)
        sfr_pct = float(np.nanmean(sfr[s : e + 1]) * 100.0)

        reg_lbl = _reg_short(dom_reg)
        if get_lang() == "en":
            vow_str = "→".join(_vowel_disp(v) for v in vow_flow[:3]) if len(vow_flow) > 1 else _vowel_disp(dom_vow)
            open_disp = _openness_disp(dom_open)
            onset_short = onset["label"].split(" (")[0]
            vib_txt = " · with vibrato tail" if vib else ""
            detail = (
                f"In {note_name} range, began with '{onset_short}' and held {reg_lbl} "
                f"on vowel [{vow_str}] (opening: {open_disp}){vib_txt}."
            )
        else:
            vow_str = "→".join(vow_flow[:3]) if len(vow_flow) > 1 else dom_vow
            vib_txt = " · 끝부분 비브라토 포함" if vib else ""
            detail = (
                f"{note_name} 음역에서 '{onset['label'].split(' ')[0]}'으로 시작해 "
                f"모음 [{vow_str}](입열림: {dom_open})로 {reg_lbl} 발성을 유지했습니다{vib_txt}."
            )

        phrases.append(
            {
                "start": round(float(t[s]), 2),
                "end": round(float(t[e] + TIME_STEP), 2),
                "note_name": note_name,
                "midi": round(med_midi, 2),
                "dominant_register": dom_reg,
                "register_flow": reg_flow[:4],
                "dominant_vowel": dom_vow,
                "vowel_flow": vow_flow[:4],
                "openness": dom_open,
                "onset_type": onset["type"],
                "onset_label": onset["label"],
                "vibrato": vib,
                "sfr_pct": round(sfr_pct, 1),
                "detail": detail,
            }
        )

    return phrases


def _build_insights(
    summary: dict[str, Any],
    transitions: list[dict[str, Any]],
    phrases: list[dict[str, Any]],
) -> list[str]:
    insights: list[str] = []
    dom_reg_label = _reg_full(summary["dominant_register"])
    insights.append(
        tr(
            f"이 구간의 음역은 {summary['lowest_note']} ~ {summary['highest_note']}이며, "
            f"전반적으로 '{dom_reg_label}' 중심으로 소리를 냈습니다 (믹스/밸런스 비중 {summary['mix_ratio_pct']}%).",
            f"Range spans {summary['lowest_note']} to {summary['highest_note']}, led mostly by "
            f"'{dom_reg_label}' (mix/belt share {summary['mix_ratio_pct']}%).",
        )
    )

    v_dist = summary.get("vowel_distribution", {})
    if v_dist:
        top_v = ", ".join(f"'{_vowel_disp(k)}'({int(round(v * 100))}%)" for k, v in list(v_dist.items())[:3])
        insights.append(
            tr(
                f"모음은 주로 {top_v} 순으로 발음되었고, 고음 구간 입 모양 변화 흐름을 타임라인에서 볼 수 있습니다.",
                f"Most used vowels: {top_v}. You can inspect mouth-opening shifts on high notes in the timeline.",
            )
        )

    if transitions:
        insights.append(
            tr(
                f"성구 전환 포인트가 {len(transitions)}곳 감지되었습니다: 예) {transitions[0]['description']}",
                f"Detected {len(transitions)} register transition(s): e.g. {transitions[0]['description']}",
            )
        )
    else:
        insights.append(
            tr(
                "성구 급변 없이 한 가지 발성 스타일을 안정적으로 이어갔습니다.",
                "Maintained a steady vocal style without abrupt register flips.",
            )
        )

    pressed_pct = summary["register_distribution"].get("pressed", 0.0) * 100.0
    breathy_pct = summary["register_distribution"].get("breathy", 0.0) * 100.0
    if pressed_pct > 15.0:
        insights.append(
            tr(
                "일부 고음에서 목 조임(과긴장) 구간이 보입니다. 해당 구간의 모음을 '우/오' 쪽으로 좁혀 따라 해보세요.",
                "Pressed tension appeared on some high notes. Try narrowing those vowels toward 'oo/oh' as you practice.",
            )
        )
    elif breathy_pct > 25.0:
        insights.append(
            tr(
                "바람이 많이 섞인 구간이 많습니다. 앞 자음('ㅁ/ㄴ')을 붙여 성대 접촉을 조금 더 모아보세요.",
                "Many sections are breathy. Try adding a light 'm' or 'n' consonant onset to gather vocal fold closure.",
            )
        )

    return insights


def analyze_solo_vocal(
    raw_bytes: bytes,
    name: str,
    separate_vocals_flag: bool = False,
    start_sec: float | None = None,
    end_sec: float | None = None,
    source: str = "song",
) -> dict[str, Any]:
    """Analyze any song clip or free vocal recording without a reference."""
    y_2d, orig_sr = load_audio_bytes_multichannel(raw_bytes, start_sec=start_sec, end_sec=end_sec, max_duration_sec=45.0)

    if separate_vocals_flag:
        y_voc, sr_use, sep_method = separate_vocals(y_2d, orig_sr, target_sr=SR)
    else:
        y_mono = np.mean(y_2d, axis=1).astype(np.float32) if y_2d.ndim == 2 else y_2d.astype(np.float32)
        if orig_sr != SR:
            y_voc = librosa.resample(y_mono, orig_sr=orig_sr, target_sr=SR).astype(np.float32)
        else:
            y_voc = y_mono
        sr_use = SR
        sep_method = "direct_vocal"

    solo_id = f"solo_{uuid.uuid4().hex[:10]}"
    audio_path = get_data_dir() / "audio" / "solo" / f"{solo_id}.wav"
    save_wav(audio_path, y_voc, sr_use)

    y_proc = normalize_lufs(highpass(y_voc, sr_use, cutoff=80.0), sr_use, target_lufs=-23.0)
    feats = extract(y_proc, sr_use, include_spectrogram=True)
    art = analyze_articulation(
        y=y_proc,
        sr=sr_use,
        t=feats["t"],
        f0=feats["f0"],
        f1=feats["f1"],
        f2=feats["f2"],
        hnr=feats["hnr"],
        loudness_db=feats["loudness_db"],
    )

    f0 = feats["f0"]
    voiced = np.isfinite(f0) & (f0 > 40.0)
    if np.sum(voiced) >= 5:
        v_midi = librosa.hz_to_midi(f0[voiced])
        low_m = float(np.percentile(v_midi, 5))
        high_m = float(np.percentile(v_midi, 95))
        est_passaggio = low_m + (high_m - low_m) * 0.62 if (high_m - low_m) >= 6.0 else float(db.get_profile().get("passaggio_midi", 64.0))
        low_note = librosa.midi_to_note(int(round(low_m)), octave=True, unicode=False)
        high_note = librosa.midi_to_note(int(round(high_m)), octave=True, unicode=False)
        bridge_note = librosa.midi_to_note(int(round(est_passaggio)), octave=True, unicode=False)
    else:
        est_passaggio = float(db.get_profile().get("passaggio_midi", 64.0))
        low_note, high_note, bridge_note = "-", "-", "-"

    registers = _classify_solo_registers(f0, feats["hnr"], feats["h1h2"], feats["sfr"], est_passaggio)
    transitions = _detect_register_transitions(feats["t"], f0, registers, art["vowels"])
    phrases = _segment_phrases(
        feats["t"], f0, registers, art["vowels"], art["openness"], feats["sfr"], art["consonant_events"]
    )

    v_regs = [r for r in registers if r != "unvoiced"]
    reg_counts = Counter(v_regs)
    total_vr = max(1, len(v_regs))
    reg_dist = {k: round(v / total_vr, 3) for k, v in reg_counts.most_common()}
    dom_reg = reg_counts.most_common(1)[0][0] if reg_counts else "mix"
    mix_ratio_pct = round((reg_dist.get("mix", 0.0) + reg_dist.get("belt", 0.0)) * 100.0, 1)

    onset_counts = Counter(ce["type"] for ce in art["consonant_events"])
    total_on = max(1, sum(onset_counts.values()))
    onset_dist = {k: round(v / total_on, 3) for k, v in onset_counts.most_common()}

    v_dist = art["vowel_distribution"]
    dom_vowel = next(iter(v_dist.keys())) if v_dist else "어"

    summary: dict[str, Any] = {
        "duration": round(float(feats["duration"]), 2),
        "lowest_note": low_note,
        "highest_note": high_note,
        "estimated_bridge_note": bridge_note,
        "dominant_register": dom_reg,
        "dominant_vowel": dom_vowel,
        "mix_ratio_pct": mix_ratio_pct,
        "register_distribution": reg_dist,
        "vowel_distribution": v_dist,
        "onset_distribution": onset_dist,
        "separation_method": sep_method,
        "transition_count": len(transitions),
        "phrase_count": len(phrases),
    }
    insights = _build_insights(summary, transitions, phrases)

    result: dict[str, Any] = {
        "solo_id": solo_id,
        "name": name,
        "source": source,
        "duration": round(float(feats["duration"]), 3),
        "frames": {
            "t": [round(float(x), 3) for x in feats["t"]],
            "f0": _nan_to_none(f0, 2),
            "loudness_db": _nan_to_none(feats["loudness_db"], 1),
            "hnr": _nan_to_none(feats["hnr"], 1),
            "h1h2": _nan_to_none(feats["h1h2"], 1),
            "sfr": _nan_to_none(feats["sfr"], 4),
            "register": registers,
            "vowel": art["vowels"],
            "openness": art["openness"],
            "consonant": art["consonants"],
        },
        "spectrogram": feats["spectrogram"],
        "transitions": transitions,
        "consonant_events": art["consonant_events"],
        "phrases": phrases,
        "summary": summary,
        "insights": insights,
    }

    db.save_solo_analysis(
        solo_id=solo_id,
        name=name,
        source=source,
        audio_path=str(audio_path),
        summary=summary,
        analysis=result,
    )
    return result
