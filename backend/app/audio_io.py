from __future__ import annotations

import io
import os
import tempfile
from pathlib import Path

import librosa
import numpy as np
import soundfile as sf

from app.config import SR
from app.i18n import tr


class AudioDecodeError(Exception):
    """Raised when uploaded audio cannot be decoded."""


def load_audio_bytes(raw_bytes: bytes, target_sr: int = SR) -> tuple[np.ndarray, int, np.ndarray, int]:
    """Decode audio bytes to mono float32 at original sr and resampled target_sr."""
    if not raw_bytes or len(raw_bytes) < 44:
        raise AudioDecodeError(tr("오디오 데이터가 비어 있거나 손상되었습니다.", "Audio data is empty or corrupted."))

    y_orig: np.ndarray | None = None
    orig_sr: int = target_sr

    try:
        data, sr_read = sf.read(io.BytesIO(raw_bytes), dtype="float32", always_2d=True)
        y_orig = np.mean(data, axis=1).astype(np.float32)
        orig_sr = int(sr_read)
    except Exception:
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(suffix=".audio", delete=False) as tf:
                tf.write(raw_bytes)
                tmp_path = tf.name
            data, sr_read = librosa.load(tmp_path, sr=None, mono=True)
            y_orig = np.asarray(data, dtype=np.float32)
            orig_sr = int(sr_read)
        except Exception as exc:
            raise AudioDecodeError(
                tr(
                    f"오디오 파일을 디코딩할 수 없습니다. WAV 또는 표준 MP3 형식을 사용해 주세요. ({exc})",
                    f"Unable to decode audio file. Please use WAV or standard MP3 format. ({exc})",
                )
            ) from exc
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass

    if y_orig is None or len(y_orig) == 0:
        raise AudioDecodeError(tr("오디오 길이가 0초입니다.", "Audio duration is 0 seconds."))

    y_orig = np.nan_to_num(y_orig, nan=0.0, posinf=0.0, neginf=0.0).astype(np.float32)

    if orig_sr != target_sr:
        y_resamp = librosa.resample(y_orig, orig_sr=orig_sr, target_sr=target_sr).astype(np.float32)
    else:
        y_resamp = y_orig.copy()

    return y_orig, orig_sr, y_resamp, target_sr


def load_audio_bytes_multichannel(
    raw_bytes: bytes,
    start_sec: float | None = None,
    end_sec: float | None = None,
    max_duration_sec: float = 45.0,
) -> tuple[np.ndarray, int]:
    """Decode audio bytes preserving stereo channels (N, C) and optionally slice [start_sec, end_sec]."""
    if not raw_bytes or len(raw_bytes) < 44:
        raise AudioDecodeError(tr("오디오 데이터가 비어 있거나 손상되었습니다.", "Audio data is empty or corrupted."))

    data: np.ndarray | None = None
    orig_sr = SR

    try:
        arr, sr_read = sf.read(io.BytesIO(raw_bytes), dtype="float32", always_2d=True)
        data = arr
        orig_sr = int(sr_read)
    except Exception:
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(suffix=".audio", delete=False) as tf:
                tf.write(raw_bytes)
                tmp_path = tf.name
            arr, sr_read = librosa.load(tmp_path, sr=None, mono=False)
            arr_np = np.asarray(arr, dtype=np.float32)
            if arr_np.ndim == 1:
                data = arr_np[:, None]
            else:
                data = arr_np.T
            orig_sr = int(sr_read)
        except Exception as exc:
            raise AudioDecodeError(
                tr(
                    f"오디오 파일을 디코딩할 수 없습니다. WAV, MP3, FLAC, OGG 형식을 사용해 주세요. ({exc})",
                    f"Unable to decode audio file. Please use WAV, MP3, FLAC, or OGG format. ({exc})",
                )
            ) from exc
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass

    if data is None or data.shape[0] == 0:
        raise AudioDecodeError(tr("오디오 길이가 0초입니다.", "Audio duration is 0 seconds."))

    data = np.nan_to_num(data, nan=0.0, posinf=0.0, neginf=0.0).astype(np.float32)

    total_n = data.shape[0]
    s_i = max(0, int(round((start_sec or 0.0) * orig_sr)))
    if end_sec is not None and end_sec > (start_sec or 0.0):
        e_i = min(total_n, int(round(end_sec * orig_sr)))
    else:
        e_i = total_n
    max_n = int(round(max_duration_sec * orig_sr))
    if e_i - s_i > max_n:
        e_i = s_i + max_n
    if e_i <= s_i:
        raise AudioDecodeError(tr("선택한 구간 길이가 너무 짧습니다.", "The selected segment is too short."))

    return data[s_i:e_i], orig_sr


def load_wav_file(path: str | Path, target_sr: int = SR) -> tuple[np.ndarray, int]:
    data, sr_read = sf.read(str(path), dtype="float32", always_2d=True)
    y = np.mean(data, axis=1).astype(np.float32)
    if sr_read != target_sr:
        y = librosa.resample(y, orig_sr=int(sr_read), target_sr=target_sr).astype(np.float32)
        return y, target_sr
    return y, int(sr_read)


def save_wav(path: str | Path, y: np.ndarray, sr: int) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(p), np.asarray(y, dtype=np.float32), int(sr), subtype="PCM_16")


def trim_silence(
    y: np.ndarray,
    sr: int,
    top_db: float = 35.0,
    margin_sec: float = 0.05,
) -> tuple[np.ndarray, int, int]:
    """Trim leading and trailing silence while keeping a small safety margin."""
    if len(y) < int(0.2 * sr) or np.max(np.abs(y)) < 1e-6:
        return y, 0, len(y)
    _, idx = librosa.effects.trim(y, top_db=top_db, frame_length=1024, hop_length=256)
    margin = int(margin_sec * sr)
    start = max(0, int(idx[0]) - margin)
    end = min(len(y), int(idx[1]) + margin)
    if end - start < int(0.15 * sr):
        return y, 0, len(y)
    return y[start:end], start, end
