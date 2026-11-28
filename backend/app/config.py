from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

SR = 22050
TIME_STEP = 0.01  # 10 ms frame step
HOP_LENGTH = int(round(SR * TIME_STEP))  # 221 samples (~10.02 ms)

THRESHOLDS: dict[str, float] = {
    # Pitch extraction
    "pitch_floor": 60.0,
    "pitch_ceiling": 1400.0,
    # Signal quality & calibration
    "clip_level": 0.99,
    "clip_ratio_warn": 0.001,
    "snr_warn_db": 20.0,
    "snr_gate_threshold_db": 25.0,
    "gate_max_reduction_db": 12.0,
    "rt60_warn_sec": 0.6,
    "proximity_low_ratio_warn": 0.42,
    "bleed_corr_warn": 0.30,
    "low_input_lufs": -36.0,
    # Pitch accuracy states
    "cents_ok": 35.0,
    "cents_warn": 70.0,
    # Register classification
    "register_breathy_hnr": 10.0,
    "register_breathy_h1h2": 8.0,
    "register_head_h1h2": 6.0,
    "register_head_sfr": 0.08,
    "register_pressed_h1h2": 0.0,
    "register_pressed_rel_lufs": 8.0,
    "register_pressed_hnr": 14.0,
    "register_chest_h1h2": 3.0,
    # Event detection
    "crack_delta_cents": 300.0,
    "crack_ref_tol_ms": 30.0,
    "flip_delta_h1h2_db": 6.0,
    "flip_window_ms": 50.0,
    "flip_pitch_tol_cents": 120.0,
    "dropout_min_ms": 30.0,
    "dropout_max_ms": 200.0,
    "dropout_energy_margin_db": 15.0,
    "rasp_hnr_drop_db": 8.0,
    "rasp_min_ms": 40.0,
    "strain_min_ms": 150.0,
    "wobble_std_cents": 40.0,
    "timing_err_ms": 150.0,
    "event_merge_ms": 80.0,
}

GEMINI_API_KEY: str = os.environ.get("GEMINI_API_KEY", "").strip()
GEMINI_MODEL: str = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash").strip()


def get_data_dir() -> Path:
    data_dir = Path(os.environ.get("MIXVOICE_DATA_DIR", str(BASE_DIR / "data")))
    for sub in ("audio/refs", "audio/attempts", "audio/calibrations", "audio/solo", "cache/refs"):
        (data_dir / sub).mkdir(parents=True, exist_ok=True)
    return data_dir


def get_db_path() -> Path:
    return get_data_dir() / "mixvoice.db"
