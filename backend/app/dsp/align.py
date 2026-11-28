from __future__ import annotations

from typing import Any

import librosa
import numpy as np

from app.config import SR, TIME_STEP

_WARMED_UP = False


def warmup() -> None:
    """Trigger numba/librosa JIT compilation once on startup."""
    global _WARMED_UP
    if _WARMED_UP:
        return
    dummy = np.sin(2.0 * np.pi * 220.0 * np.arange(int(1.5 * SR)) / SR).astype(np.float32)
    hop = int(round(SR * TIME_STEP))
    chroma = librosa.feature.chroma_cqt(y=dummy, sr=SR, hop_length=hop)
    _ = librosa.onset.onset_strength(y=dummy, sr=SR, hop_length=hop)
    _ = librosa.sequence.dtw(X=chroma, Y=chroma, metric="euclidean")
    _WARMED_UP = True


def _build_dtw_features(
    y: np.ndarray,
    sr: int,
    f0: np.ndarray,
    t: np.ndarray,
    octave_shift_semitones: float = 0.0,
) -> np.ndarray:
    """Build combined (pitch_semitone, chroma_12, onset_env) feature matrix (D, T)."""
    n_frames = len(t)
    hop = max(1, int(round(sr * TIME_STEP)))

    # 1. Pitch contour in semitones relative to C4 (MIDI 60), interpolated over unvoiced gaps
    voiced = np.isfinite(f0) & (f0 > 40.0)
    midi = np.full(n_frames, 0.0, dtype=np.float64)
    if np.any(voiced):
        v_idx = np.where(voiced)[0]
        v_midi = librosa.hz_to_midi(f0[v_idx]) + octave_shift_semitones
        all_idx = np.arange(n_frames)
        midi = np.interp(all_idx, v_idx, v_midi)
        # Normalize to gentle range around 0
        midi_feat = (midi - np.median(v_midi)) / 12.0
        # Softly attenuate unvoiced pitch confidence by mixing voiced indicator
        v_mask = voiced.astype(np.float64)
    else:
        midi_feat = np.zeros(n_frames, dtype=np.float64)
        v_mask = np.zeros(n_frames, dtype=np.float64)

    # Use direct semitone value (centered on ref median later? Wait: keep absolute MIDI / 12 so pitch distance is meaningful!)
    if np.any(voiced):
        abs_midi_feat = (midi - 60.0) / 12.0
    else:
        abs_midi_feat = np.zeros(n_frames, dtype=np.float64)

    # 2. 12-dim CQT chroma aligned to t
    chroma = librosa.feature.chroma_cqt(y=y.astype(np.float32), sr=sr, hop_length=hop, n_chroma=12)
    chroma_t = librosa.frames_to_time(np.arange(chroma.shape[1]), sr=sr, hop_length=hop)
    chroma_aligned = np.zeros((12, n_frames), dtype=np.float64)
    for b in range(12):
        chroma_aligned[b] = np.interp(t, chroma_t, chroma[b])
    norms = np.linalg.norm(chroma_aligned, axis=0, keepdims=True) + 1e-9
    chroma_aligned = chroma_aligned / norms

    # 3. Onset strength envelope
    onset = librosa.onset.onset_strength(y=y.astype(np.float32), sr=sr, hop_length=hop)
    onset_t = librosa.frames_to_time(np.arange(len(onset)), sr=sr, hop_length=hop)
    onset_aligned = np.interp(t, onset_t, onset)
    if np.max(onset_aligned) > 1e-6:
        onset_aligned = onset_aligned / np.max(onset_aligned)

    # Weighting: pitch (1.5), voiced_mask (0.5), chroma (0.55), onset (0.35)
    feat_matrix = np.vstack([
        abs_midi_feat[None, :] * 1.5,
        v_mask[None, :] * 0.5,
        chroma_aligned * 0.55,
        onset_aligned[None, :] * 0.35,
    ])
    return feat_matrix


def align_sequences(
    y_user: np.ndarray,
    user_f0: np.ndarray,
    user_t: np.ndarray,
    y_ref: np.ndarray,
    ref_f0: np.ndarray,
    ref_t: np.ndarray,
    ref_notes: list[dict[str, Any]],
    sr: int = SR,
) -> dict[str, Any]:
    """Align user vocal to reference using multi-feature DTW with octave offset detection."""
    warmup()

    # Global octave offset estimation
    u_voiced = np.isfinite(user_f0) & (user_f0 > 40.0)
    r_voiced = np.isfinite(ref_f0) & (ref_f0 > 40.0)
    octave_offset = 0
    if np.sum(u_voiced) >= 5 and np.sum(r_voiced) >= 5:
        u_med = float(np.median(librosa.hz_to_midi(user_f0[u_voiced])))
        r_med = float(np.median(librosa.hz_to_midi(ref_f0[r_voiced])))
        diff = r_med - u_med
        rounded_oct = int(round(diff / 12.0)) * 12
        if abs(diff) >= 8.5 and abs(rounded_oct) >= 12:
            octave_offset = int(np.clip(rounded_oct, -24, 24))

    X_user = _build_dtw_features(y_user, sr, user_f0, user_t, octave_shift_semitones=float(octave_offset))
    Y_ref = _build_dtw_features(y_ref, sr, ref_f0, ref_t, octave_shift_semitones=0.0)

    _, wp = librosa.sequence.dtw(X=X_user, Y=Y_ref, metric="euclidean", subseq=False)
    # wp is reversed: [(u_idx, r_idx), ...] from end to start
    wp_fwd = wp[::-1]
    u_path = wp_fwd[:, 0]
    r_path = wp_fwd[:, 1]

    # Map each user frame i -> median corresponding ref frame
    n_u = len(user_t)
    aligned_ref_idx = np.zeros(n_u, dtype=int)
    for ui in range(n_u):
        matches = r_path[u_path == ui]
        if len(matches) > 0:
            aligned_ref_idx[ui] = int(np.round(np.median(matches)))
        elif ui > 0:
            aligned_ref_idx[ui] = aligned_ref_idx[ui - 1]

    aligned_ref_idx = np.clip(aligned_ref_idx, 0, len(ref_t) - 1)
    aligned_ref_t = ref_t[aligned_ref_idx]
    aligned_ref_f0 = ref_f0[aligned_ref_idx]

    # Compute cents error (after accounting for octave_offset if detected? Wait: if singer sang octave off,
    # cents_err reflects actual error vs ref unless octave offset was compensated—report raw cents_err against ref_f0!)
    cents_err = np.full(n_u, np.nan, dtype=np.float64)
    both_voiced = u_voiced & np.isfinite(aligned_ref_f0) & (aligned_ref_f0 > 40.0)
    cents_err[both_voiced] = 1200.0 * np.log2(user_f0[both_voiced] / aligned_ref_f0[both_voiced])

    # Project reference note boundaries -> user times
    # Build inverse mapping: for each ref frame ri, median matching user time
    n_r = len(ref_t)
    ref_to_user_t = np.zeros(n_r, dtype=np.float64)
    for ri in range(n_r):
        u_matches = u_path[r_path == ri]
        if len(u_matches) > 0:
            ref_to_user_t[ri] = float(np.median(user_t[u_matches]))
        elif ri > 0:
            ref_to_user_t[ri] = ref_to_user_t[ri - 1]

    projected_notes: list[dict[str, Any]] = []
    for note in ref_notes:
        rs = float(note["start"])
        re = float(note["end"])
        ri_start = int(np.clip(np.searchsorted(ref_t, rs), 0, n_r - 1))
        ri_end = int(np.clip(np.searchsorted(ref_t, re), ri_start, n_r - 1))
        us = float(ref_to_user_t[ri_start])
        ue = float(ref_to_user_t[ri_end])
        if ue <= us:
            ue = min(float(user_t[-1]), us + TIME_STEP)
        projected_notes.append(
            {
                **note,
                "ref_start": round(rs, 3),
                "ref_end": round(re, 3),
                "user_start": round(us, 3),
                "user_end": round(ue, 3),
            }
        )

    # Timing offset (ms): mean difference between projected user start and ref start
    timing_diffs = [
        (pn["user_start"] - pn["ref_start"]) * 1000.0 for pn in projected_notes
    ]
    timing_offset_ms = float(np.median(timing_diffs)) if timing_diffs else 0.0

    return {
        "aligned_ref_t": aligned_ref_t,
        "aligned_ref_f0": aligned_ref_f0,
        "cents_err": cents_err,
        "projected_notes": projected_notes,
        "octave_offset": octave_offset,
        "timing_offset_ms": round(timing_offset_ms, 1),
    }
