from __future__ import annotations

from typing import Any

import librosa
import numpy as np
from scipy.ndimage import median_filter

from app.config import THRESHOLDS, TIME_STEP
from app.i18n import tr


def classify_registers(
    f0: np.ndarray,
    hnr: np.ndarray,
    h1h2: np.ndarray,
    sfr: np.ndarray,
    loudness_db: np.ndarray,
    cents_err: np.ndarray,
    passaggio_midi: float,
    rel_lufs: float,
    crack_mask: np.ndarray | None = None,
) -> tuple[list[str], list[str]]:
    """Classify per-frame vocal register and status color ('ok'|'warn'|'bad'|'unvoiced')."""
    n = len(f0)
    voiced = np.isfinite(f0) & (f0 > 40.0)
    midi = np.full(n, np.nan, dtype=np.float64)
    if np.any(voiced):
        midi[voiced] = librosa.hz_to_midi(f0[voiced])

    # Estimate per-frame relative loudness around overall take rel_lufs
    v_loud_med = float(np.nanmedian(loudness_db[voiced])) if np.any(voiced) else -23.0
    frame_rel_lufs = rel_lufs + (loudness_db - v_loud_med)

    reg_codes = np.zeros(n, dtype=int)  # 0=unvoiced, 1=chest, 2=mix, 3=head, 4=breathy, 5=pressed
    for i in range(n):
        if not voiced[i]:
            continue
        hi_hnr = hnr[i] if np.isfinite(hnr[i]) else 15.0
        hi_h12 = h1h2[i] if np.isfinite(h1h2[i]) else 3.0
        hi_sfr = sfr[i] if np.isfinite(sfr[i]) else 0.1
        hi_midi = midi[i]
        hi_rel = frame_rel_lufs[i] if np.isfinite(frame_rel_lufs[i]) else rel_lufs

        if hi_hnr < THRESHOLDS["register_breathy_hnr"] and hi_h12 > THRESHOLDS["register_breathy_h1h2"]:
            reg_codes[i] = 4  # breathy
        elif hi_h12 > THRESHOLDS["register_head_h1h2"] and hi_hnr >= THRESHOLDS["register_breathy_hnr"] and (
            hi_sfr < THRESHOLDS["register_head_sfr"] or hi_h12 > 8.5
        ):
            reg_codes[i] = 3  # head
        elif (
            hi_h12 < THRESHOLDS["register_pressed_h1h2"]
            and hi_rel > THRESHOLDS["register_pressed_rel_lufs"]
            and hi_midi > passaggio_midi
        ) or (
            hi_h12 < -2.0 and hi_hnr < THRESHOLDS["register_pressed_hnr"] and hi_midi > passaggio_midi - 1.0
        ):
            reg_codes[i] = 5  # pressed
        elif hi_h12 < THRESHOLDS["register_chest_h1h2"] and hi_midi < passaggio_midi:
            reg_codes[i] = 1  # chest
        else:
            reg_codes[i] = 2  # mix

    # 50 ms (5 frames) median smoothing across voiced frames
    if np.sum(voiced) >= 5:
        v_idx = np.where(voiced)[0]
        reg_codes[v_idx] = median_filter(reg_codes[v_idx], size=5)

    code_map = {
        0: "unvoiced",
        1: "chest",
        2: "mix",
        3: "head",
        4: "breathy",
        5: "pressed",
    }
    registers = [code_map[int(c)] for c in reg_codes]

    states: list[str] = []
    for i in range(n):
        reg = registers[i]
        if reg == "unvoiced":
            states.append("unvoiced")
            continue
        ce = abs(float(cents_err[i])) if np.isfinite(cents_err[i]) else 0.0
        is_crack = bool(crack_mask[i]) if crack_mask is not None else False
        if reg == "pressed" or ce > THRESHOLDS["cents_warn"] or is_crack:
            states.append("bad")
        elif reg in ("head", "breathy") or ce >= THRESHOLDS["cents_ok"]:
            states.append("warn")
        else:
            states.append("ok")

    return registers, states


def _merge_events(events: list[dict[str, Any]], gap_sec: float = 0.08) -> list[dict[str, Any]]:
    if not events:
        return []
    events_sorted = sorted(events, key=lambda e: (e["type"], e["t_start"]))
    merged: list[dict[str, Any]] = []
    for ev in events_sorted:
        if (
            merged
            and merged[-1]["type"] == ev["type"]
            and ev["t_start"] - merged[-1]["t_end"] <= gap_sec
        ):
            prev = merged[-1]
            prev["t_end"] = max(prev["t_end"], ev["t_end"])
            prev["ref_t_end"] = max(prev["ref_t_end"], ev["ref_t_end"])
            if ev["severity"] > prev["severity"]:
                prev["severity"] = ev["severity"]
                prev["description"] = ev["description"]
        else:
            merged.append(dict(ev))
    return sorted(merged, key=lambda e: e["t_start"])


def detect_events_and_segments(
    t: np.ndarray,
    f0: np.ndarray,
    aligned_ref_t: np.ndarray,
    aligned_ref_f0: np.ndarray,
    cents_err: np.ndarray,
    loudness_db: np.ndarray,
    hnr: np.ndarray,
    h1h2: np.ndarray,
    sfr: np.ndarray,
    projected_notes: list[dict[str, Any]],
    passaggio_midi: float,
    rel_lufs: float,
) -> tuple[list[str], list[str], list[dict[str, Any]], list[dict[str, Any]]]:
    """Detect vocal fault events and evaluate per-note segments."""
    n = len(t)
    voiced = np.isfinite(f0) & (f0 > 40.0)
    raw_events: list[dict[str, Any]] = []
    crack_mask = np.zeros(n, dtype=bool)

    def _ref_t(idx: int) -> float:
        return round(float(aligned_ref_t[int(np.clip(idx, 0, n - 1))]), 3)

    # 1. Pitch cracks (삑사리): sudden jump > 300 cents within <= 65ms not present in aligned ref within ±70ms
    v_indices = np.where(voiced)[0]
    tol_frames = max(3, int(round(0.070 / TIME_STEP)))
    for k in range(1, len(v_indices)):
        i_curr = int(v_indices[k])
        # Check jump against up to 6 previous voiced frames within 65ms
        matched_prev = None
        best_dc = 0.0
        for back in range(1, min(7, k + 1)):
            i_prev = int(v_indices[k - back])
            if (i_curr - i_prev) * TIME_STEP > 0.065:
                break
            dc = abs(1200.0 * np.log2(f0[i_curr] / f0[i_prev]))
            if dc > THRESHOLDS["crack_delta_cents"] and dc > best_dc:
                best_dc = dc
                matched_prev = i_prev
        if matched_prev is not None:
            i_prev = matched_prev
            dcents = best_dc
            # Check if reference also jumped near here
            lo = max(0, i_prev - tol_frames)
            hi = min(n, i_curr + tol_frames + 1)
            ref_seg = aligned_ref_f0[lo:hi]
            ref_v = ref_seg[np.isfinite(ref_seg) & (ref_seg > 40.0)]
            ref_jump = 0.0
            if len(ref_v) >= 2:
                ref_jump = abs(1200.0 * np.log2(np.max(ref_v) / np.min(ref_v)))
            if ref_jump < 200.0:
                s_i = max(0, i_prev)
                e_i = min(n - 1, i_curr + 2)
                crack_mask[s_i : e_i + 1] = True
                is_octave = 1050.0 <= dcents <= 1350.0
                desc = (
                    tr(
                        f"{t[i_prev]:.2f}초 부근 옥타브 뒤집힘(삑사리, 약 {dcents:.0f} cents 이탈)",
                        f"Octave pitch crack around {t[i_prev]:.2f}s (~{dcents:.0f} cents jump)",
                    )
                    if is_octave
                    else tr(
                        f"{t[i_prev]:.2f}초 부근 급격한 음정 튐/삑사리 ({dcents:.0f} cents)",
                        f"Sudden pitch crack around {t[i_prev]:.2f}s ({dcents:.0f} cents)",
                    )
                )
                raw_events.append(
                    {
                        "type": "crack",
                        "t_start": round(float(t[s_i]), 3),
                        "t_end": round(float(t[e_i] + TIME_STEP), 3),
                        "ref_t_start": _ref_t(s_i),
                        "ref_t_end": _ref_t(e_i),
                        "severity": round(float(min(1.0, dcents / 1200.0 + 0.3)), 2),
                        "description": desc,
                    }
                )

    # First pass registers (so strain/flip can inspect)
    registers, _ = classify_registers(
        f0, hnr, h1h2, sfr, loudness_db, cents_err, passaggio_midi, rel_lufs, crack_mask=crack_mask
    )

    # 2. Register flip (성구 뒤집힘): pitch stays within 120 cents while h1h2 jumps > 6dB in <= 50ms
    win_f = max(2, int(round(THRESHOLDS["flip_window_ms"] / 1000.0 / TIME_STEP)))
    for i in range(n - win_f):
        if not (voiced[i] and voiced[i + win_f]):
            continue
        if not (np.isfinite(h1h2[i]) and np.isfinite(h1h2[i + win_f])):
            continue
        pitch_diff = abs(1200.0 * np.log2(f0[i + win_f] / f0[i]))
        dh12 = abs(float(h1h2[i + win_f] - h1h2[i]))
        if pitch_diff <= THRESHOLDS["flip_pitch_tol_cents"] and dh12 > THRESHOLDS["flip_delta_h1h2_db"]:
            direction = (
                tr("가성 쪽으로 풀림", "released toward falsetto")
                if h1h2[i + win_f] > h1h2[i]
                else tr("흉성 쪽으로 급격히 굳음", "snapped toward chest")
            )
            raw_events.append(
                {
                    "type": "register_flip",
                    "t_start": round(float(t[i]), 3),
                    "t_end": round(float(t[i + win_f] + TIME_STEP), 3),
                    "ref_t_start": _ref_t(i),
                    "ref_t_end": _ref_t(i + win_f),
                    "severity": round(float(min(1.0, dh12 / 14.0)), 2),
                    "description": tr(
                        f"{t[i]:.2f}초 부근 음정은 유지됐으나 성대 접촉이 급변함 ({direction}, ΔH1-H2 {dh12:.1f}dB)",
                        f"Around {t[i]:.2f}s pitch held steady but fold closure flipped ({direction}, ΔH1-H2 {dh12:.1f} dB)",
                    ),
                }
            )

    # 3. Dropout (소리 끊김): ref voiced, user unvoiced 30-200ms between voiced frames with remaining energy
    v_loud_med = float(np.nanmedian(loudness_db[voiced])) if np.any(voiced) else -25.0
    min_gap = max(2, int(round(THRESHOLDS["dropout_min_ms"] / 1000.0 / TIME_STEP)))
    max_gap = int(round(THRESHOLDS["dropout_max_ms"] / 1000.0 / TIME_STEP))
    i = 1
    while i < n - 1:
        if not voiced[i] and voiced[i - 1] and np.isfinite(aligned_ref_f0[i]):
            j = i
            while j < n and not voiced[j] and np.isfinite(aligned_ref_f0[j]):
                j += 1
            gap_len = j - i
            if min_gap <= gap_len <= max_gap and j < n and voiced[j]:
                gap_energy = float(np.max(loudness_db[i:j]))
                if gap_energy > v_loud_med - THRESHOLDS["dropout_energy_margin_db"]:
                    raw_events.append(
                        {
                            "type": "dropout",
                            "t_start": round(float(t[i]), 3),
                            "t_end": round(float(t[j - 1] + TIME_STEP), 3),
                            "ref_t_start": _ref_t(i),
                            "ref_t_end": _ref_t(j - 1),
                            "severity": 0.65,
                            "description": tr(
                                f"{t[i]:.2f}초에서 약 {gap_len * 10}ms 동안 소리가 갈라지며 끊김(무성화)",
                                f"Voice dropped out for ~{gap_len * 10} ms at {t[i]:.2f}s (unvoiced gap)",
                            ),
                        }
                    )
            i = j + 1
        else:
            i += 1

    # 4. Rasp (거친 갈라짐): HNR drops > 8dB below voiced median for >= 40ms
    if np.sum(voiced & np.isfinite(hnr)) >= 10:
        med_hnr = float(np.nanmedian(hnr[voiced]))
        rasp_mask = voiced & np.isfinite(hnr) & (hnr < med_hnr - THRESHOLDS["rasp_hnr_drop_db"])
        min_rasp = max(3, int(round(THRESHOLDS["rasp_min_ms"] / 1000.0 / TIME_STEP)))
        i = 0
        while i < n:
            if rasp_mask[i]:
                j = i
                while j < n and rasp_mask[j]:
                    j += 1
                if j - i >= min_rasp:
                    raw_events.append(
                        {
                            "type": "rasp",
                            "t_start": round(float(t[i]), 3),
                            "t_end": round(float(t[j - 1] + TIME_STEP), 3),
                            "ref_t_start": _ref_t(i),
                            "ref_t_end": _ref_t(j - 1),
                            "severity": 0.6,
                            "description": tr(
                                f"{t[i]:.2f}~{t[j-1]:.2f}초 구간 성대 진동이 거칠어짐(HNR 급락)",
                                f"Rough/raspy vocal vibration from {t[i]:.2f}s to {t[j-1]:.2f}s (HNR drop)",
                            ),
                        }
                    )
                i = j
            else:
                i += 1

    # 5. Strain (목 쥐어짜기): pressed register sustained >= 150ms
    min_strain = max(5, int(round(THRESHOLDS["strain_min_ms"] / 1000.0 / TIME_STEP)))
    i = 0
    while i < n:
        if registers[i] == "pressed":
            j = i
            while j < n and registers[j] == "pressed":
                j += 1
            if j - i >= min_strain:
                raw_events.append(
                    {
                        "type": "strain",
                        "t_start": round(float(t[i]), 3),
                        "t_end": round(float(t[j - 1] + TIME_STEP), 3),
                        "ref_t_start": _ref_t(i),
                        "ref_t_end": _ref_t(j - 1),
                        "severity": 0.85,
                        "description": tr(
                            f"{t[i]:.2f}~{t[j-1]:.2f}초 구간 과긴장/쥐어짜기(Pressed) 감지",
                            f"Over-tension / pressed vocal strain detected at {t[i]:.2f}–{t[j-1]:.2f}s",
                        ),
                    }
                )
            i = j
        else:
            i += 1

    # Merge micro-events within 80ms
    events = _merge_events(raw_events, gap_sec=THRESHOLDS["event_merge_ms"] / 1000.0)

    # Recompute final states incorporating merged crack_mask
    registers, states = classify_registers(
        f0, hnr, h1h2, sfr, loudness_db, cents_err, passaggio_midi, rel_lufs, crack_mask=crack_mask
    )

    # 6. Per-note segments + note-level events (flat, sharp, wobble, late/early)
    segments: list[dict[str, Any]] = []
    for pn in projected_notes:
        us = float(pn["user_start"])
        ue = float(pn["user_end"])
        rs = float(pn["ref_start"])
        re = float(pn["ref_end"])
        target_midi = float(pn["midi"])
        note_name = pn.get("note_name") or librosa.midi_to_note(int(round(target_midi)), octave=True, unicode=False)

        mask = (t >= us) & (t <= ue)
        idx_seg = np.where(mask)[0]
        v_seg = idx_seg[voiced[idx_seg]]

        if len(v_seg) < 2:
            segments.append(
                {
                    "start": round(us, 3),
                    "end": round(ue, 3),
                    "ref_start": round(rs, 3),
                    "ref_end": round(re, 3),
                    "note_name": note_name,
                    "target_midi": round(target_midi, 2),
                    "mean_cents": None,
                    "stability": None,
                    "dominant_register": "unvoiced",
                    "register_dist": {},
                    "verdict": "missing",
                    "score": 0.0,
                    "detail": tr(
                        f"{note_name} 음 구간에서 유효한 발성이 감지되지 않았습니다.",
                        f"No valid vocal tone was detected on note {note_name}.",
                    ),
                }
            )
            continue

        # Target cents error relative to note's target_midi
        target_hz = float(librosa.midi_to_hz(target_midi))
        seg_cents = 1200.0 * np.log2(f0[v_seg] / target_hz)
        mean_cents = float(np.mean(seg_cents))

        # Stability: detrended std (removes slow pitch scoop/drift and smooth vibrato effect roughly)
        if len(seg_cents) >= 5:
            x_ax = np.arange(len(seg_cents), dtype=np.float64)
            trend = np.polyval(np.polyfit(x_ax, seg_cents, 1), x_ax)
            detrended = seg_cents - trend
            stability = float(np.std(detrended))
        else:
            stability = float(np.std(seg_cents))

        # Check onset scoop (first 120ms off by > 50 cents while tail settles within ±30 cents)
        scoop_desc = None
        if len(seg_cents) >= 12:
            head_n = min(len(seg_cents) // 3, 12)
            head_err = float(np.mean(seg_cents[:head_n]))
            tail_err = float(np.mean(seg_cents[head_n:]))
            if abs(head_err) > 50.0 and abs(tail_err) < 30.0:
                direction = (
                    tr("끌어올림(scoop)", "scooped up from below")
                    if head_err < 0
                    else tr("위에서 내려찍음", "dropped down from above")
                )
                scoop_desc = tr(
                    f"앞 {head_n * 10}ms 동안 {head_err:+.0f} cents에서 {direction} 후 안착",
                    f"Started {head_err:+.0f} cents off ({direction}) for {head_n * 10} ms before settling",
                )

        # Register distribution in this note
        reg_counts: dict[str, int] = {}
        for vi in v_seg:
            r = registers[vi]
            reg_counts[r] = reg_counts.get(r, 0) + 1
        total_v = len(v_seg)
        reg_dist = {k: round(v / total_v, 3) for k, v in reg_counts.items()}
        dom_reg = max(reg_counts.items(), key=lambda x: x[1])[0]

        # Events overlapping this segment
        seg_evs = [e for e in events if e["t_start"] < ue and e["t_end"] > us]
        seg_ev_types = {e["type"] for e in seg_evs}

        # Note-level fault events
        if mean_cents < -THRESHOLDS["cents_ok"]:
            events.append(
                {
                    "type": "flat",
                    "t_start": round(us, 3),
                    "t_end": round(ue, 3),
                    "ref_t_start": round(rs, 3),
                    "ref_t_end": round(re, 3),
                    "severity": round(float(min(1.0, abs(mean_cents) / 100.0)), 2),
                    "description": tr(
                        f"{note_name} 음이 평균 {mean_cents:.0f} cents 플랫(음정 처짐)",
                        f"Note {note_name} averaged {mean_cents:.0f} cents flat",
                    ),
                }
            )
        elif mean_cents > THRESHOLDS["cents_ok"]:
            events.append(
                {
                    "type": "sharp",
                    "t_start": round(us, 3),
                    "t_end": round(ue, 3),
                    "ref_t_start": round(rs, 3),
                    "ref_t_end": round(re, 3),
                    "severity": round(float(min(1.0, abs(mean_cents) / 100.0)), 2),
                    "description": tr(
                        f"{note_name} 음이 평균 +{mean_cents:.0f} cents 샤프(음정 들뜸)",
                        f"Note {note_name} averaged +{mean_cents:.0f} cents sharp",
                    ),
                }
            )

        if stability > THRESHOLDS["wobble_std_cents"]:
            events.append(
                {
                    "type": "wobble",
                    "t_start": round(us, 3),
                    "t_end": round(ue, 3),
                    "ref_t_start": round(rs, 3),
                    "ref_t_end": round(re, 3),
                    "severity": round(float(min(1.0, stability / 80.0)), 2),
                    "description": tr(
                        f"{note_name} 음에서 피치가 흔들림(변동폭 {stability:.0f} cents)",
                        f"Pitch wobbled on {note_name} (variation {stability:.0f} cents)",
                    ),
                }
            )

        # Verdict & beginner-friendly localized distortion description
        reg_ko_map = {
            "chest": tr("진성", "chest voice"),
            "mix": tr("믹스보이스", "mixed voice"),
            "head": tr("두성", "head voice"),
            "breathy": tr("바람 섞인 발성", "breathy tone"),
            "pressed": tr("목 조임", "pressed tone"),
            "unvoiced": tr("무음", "unvoiced"),
        }
        dom_reg_label = reg_ko_map.get(dom_reg, dom_reg)
        if "crack" in seg_ev_types:
            verdict = "cracked"
            detail = tr(
                f"{note_name} 음 구간에서 삑사리(음정이 갑자기 크게 튐)가 발생해 소리가 뭉개졌습니다.",
                f"A sudden pitch crack broke the tone on note {note_name}.",
            )
        elif "strain" in seg_ev_types or dom_reg == "pressed":
            verdict = "strained"
            detail = tr(
                f"{note_name} 음을 성대를 과하게 누른 긴장 상태로 밀어붙였습니다.",
                f"Note {note_name} was pushed with excessive throat tension.",
            )
        elif reg_dist.get("breathy", 0.0) > 0.45:
            verdict = "breathy"
            detail = tr(
                f"{note_name} 음에서 성대가 덜 닫혀 바람이 새는 흐릿한 소리가 났습니다.",
                f"Incomplete vocal fold closure produced a breathy tone on {note_name}.",
            )
        elif scoop_desc is not None and abs(mean_cents) <= 35.0:
            verdict = "scooped"
            detail = tr(
                f"{note_name} 음을 처음에 낮게 긁어 올리다가 뒤늦게 자리를 잡았습니다.",
                f"Note {note_name} started low and scooped up late onto pitch.",
            )
        elif mean_cents < -THRESHOLDS["cents_ok"]:
            verdict = "flat"
            semis_off = abs(mean_cents) / 100.0
            detail = tr(
                f"{note_name} 음이 목표보다 약 {semis_off:.1f}반음 낮게(음정 처짐) 불렸습니다.",
                f"Note {note_name} sat about {semis_off:.1f} semitones flat of target.",
            )
        elif mean_cents > THRESHOLDS["cents_ok"]:
            verdict = "sharp"
            semis_off = mean_cents / 100.0
            detail = tr(
                f"{note_name} 음이 목표보다 약 {semis_off:.1f}반음 높게(음정 들뜸) 떴습니다.",
                f"Note {note_name} sat about {semis_off:.1f} semitones sharp of target.",
            )
        elif stability > THRESHOLDS["wobble_std_cents"]:
            verdict = "unstable"
            detail = tr(
                f"{note_name} 음이 한 높이로 유지되지 않고 위아래로 흔들렸습니다.",
                f"Pitch on {note_name} fluctuated instead of holding steady.",
            )
        else:
            verdict = "accurate"
            detail = tr(
                f"{note_name} 음을 {dom_reg_label} 소리로 정확하고 안정되게 유지했습니다.",
                f"Held {note_name} accurately and steadily in {dom_reg_label}.",
            )

        # Segment score 0-100
        err_pen = max(0.0, abs(mean_cents) - 10.0) * 1.05
        stab_pen = max(0.0, stability - 15.0) * 0.65
        ev_pen = sum(e["severity"] * 22.0 for e in seg_evs if e["type"] in ("crack", "strain", "register_flip", "dropout", "rasp"))
        seg_score = float(np.clip(100.0 - err_pen - stab_pen - ev_pen, 0.0, 100.0))

        segments.append(
            {
                "start": round(us, 3),
                "end": round(ue, 3),
                "ref_start": round(rs, 3),
                "ref_end": round(re, 3),
                "note_name": note_name,
                "target_midi": round(target_midi, 2),
                "mean_cents": round(mean_cents, 1),
                "stability": round(stability, 1),
                "dominant_register": dom_reg,
                "register_dist": reg_dist,
                "verdict": verdict,
                "score": round(seg_score, 1),
                "detail": detail,
            }
        )

    events = sorted(events, key=lambda e: e["t_start"])
    return registers, states, events, segments
