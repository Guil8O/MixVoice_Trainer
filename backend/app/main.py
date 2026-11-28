from __future__ import annotations

import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app import db
from app.analysis import analyze_attempt
from app.audio_io import AudioDecodeError, load_audio_bytes, load_wav_file
from app.coach.llm import is_llm_enabled
from app.coach.ollama import get_ollama_status
from app.config import BASE_DIR, SR
from app.dsp.align import warmup
from app.dsp.calibration import analyze_noise, analyze_speech
from app.dsp.range_test import analyze_range
from app.dsp.vocal_sep import is_demucs_available
from app.i18n import parse_lang, reset_lang, set_lang, tr
from app.references.exercises import (
    create_uploaded_reference,
    generate_reference,
    list_exercises,
)
from app.solo_analysis import analyze_solo_vocal

_LAST_NOISE: dict[str, Any] = {
    "noise_floor_db": -55.0,
    "noise_profile": {"freqs": [], "mag": []},
}


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    warmup()
    yield


app = FastAPI(title="MixVoice Trainer API", lifespan=lifespan)


class LangMiddleware:
    """Pure ASGI middleware to propagate request language into ContextVar."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] in ("http", "websocket"):
            headers = {k.lower(): v.decode("latin1") for k, v in scope.get("headers", [])}
            lang = parse_lang(headers.get(b"x-lang"), headers.get(b"accept-language"))
            token = set_lang(lang)
            try:
                await self.app(scope, receive, send)
            finally:
                reset_lang(token)
            return
        await self.app(scope, receive, send)


app.add_middleware(LangMiddleware)


class ProfileUpdateBody(BaseModel):
    voice_type: str | None = None
    root_midi: int | None = None
    passaggio_midi: float | None = None


class GenerateRefBody(BaseModel):
    exercise: str
    root_midi: int = 55
    vowel: str | None = None
    style: str | None = None
    tempo: float = 1.0


class PromoteBody(BaseModel):
    name: str | None = None


class CoachConfigBody(BaseModel):
    coach_mode: str = "local_engine"  # local_engine | ollama | gemini
    ollama_model: str = ""


@app.get("/api/health")
def health() -> dict[str, Any]:
    ollama_st = get_ollama_status()
    return {
        "ok": True,
        "llm_enabled": is_llm_enabled(),
        "coach_mode": db.get_setting("coach_mode", "local_engine"),
        "ollama_available": ollama_st["available"],
        "demucs_available": is_demucs_available(),
        "active_mic_profile": db.get_active_mic_profile(),
        "profile": db.get_profile(),
    }


@app.get("/api/coach/config")
def get_coach_config() -> dict[str, Any]:
    ollama_st = get_ollama_status()
    return {
        "coach_mode": db.get_setting("coach_mode", "local_engine"),
        "ollama_model": db.get_setting("ollama_model", ""),
        "ollama": ollama_st,
        "gemini_available": is_llm_enabled(),
    }


@app.put("/api/coach/config")
def put_coach_config(body: CoachConfigBody) -> dict[str, Any]:
    if body.coach_mode not in ("local_engine", "ollama", "gemini"):
        raise HTTPException(status_code=400, detail=tr("지원하지 않는 코칭 모드입니다.", "Unsupported coaching mode."))
    db.set_setting("coach_mode", body.coach_mode)
    db.set_setting("ollama_model", body.ollama_model.strip())
    return get_coach_config()


@app.post("/api/calibration/noise")
async def calibration_noise(file: UploadFile = File(...)) -> dict[str, Any]:
    global _LAST_NOISE
    raw = await file.read()
    try:
        _, _, y_22k, sr = load_audio_bytes(raw, SR)
    except AudioDecodeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    res = analyze_noise(y_22k, sr)
    _LAST_NOISE = res
    return res


@app.post("/api/calibration/speech")
async def calibration_speech(
    file: UploadFile = File(...),
    name: str | None = Form(None),
    device_label: str = Form(""),
    noise_json: str | None = Form(None),
) -> dict[str, Any]:
    raw = await file.read()
    try:
        _, _, y_22k, sr = load_audio_bytes(raw, SR)
    except AudioDecodeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    noise_data = _LAST_NOISE
    if noise_json:
        try:
            noise_data = json.loads(noise_json)
        except Exception:
            pass

    default_mic = tr("기본 마이크", "Default Mic")
    res = analyze_speech(y_22k, noise_data, sr)
    saved = db.save_mic_profile(
        name=(name or "").strip() or default_mic,
        device_label=device_label,
        noise_floor_db=res["noise_floor_db"],
        baseline_lufs=res["baseline_lufs"],
        snr_db=res["snr_db"],
        rt60_sec=res["rt60_sec"],
        eq_curve=res["eq_curve"],
        noise_profile=res["noise_profile"],
        warnings=res["warnings"],
        advice=res["advice"],
        activate=True,
    )
    return {
        **saved,
        "clipping_ratio": res["clipping_ratio"],
        "proximity_low_ratio": res["proximity_low_ratio"],
    }


@app.get("/api/calibration/profiles")
def get_mic_profiles() -> list[dict[str, Any]]:
    return db.list_mic_profiles()


@app.post("/api/calibration/profiles/{profile_id}/activate")
def activate_profile(profile_id: int) -> dict[str, Any]:
    prof = db.activate_mic_profile(profile_id)
    if prof is None:
        raise HTTPException(status_code=404, detail=tr("마이크 프로파일을 찾을 수 없습니다.", "Microphone profile not found."))
    return prof


@app.post("/api/range-test")
async def range_test(file: UploadFile = File(...)) -> dict[str, Any]:
    raw = await file.read()
    try:
        _, _, y_22k, sr = load_audio_bytes(raw, SR)
    except AudioDecodeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    res = analyze_range(y_22k, sr)
    if res.get("ok"):
        prof = db.update_profile(
            voice_type=res["voice_type"],
            lowest_midi=res["lowest_midi"],
            highest_midi=res["highest_midi"],
            passaggio_midi=res["passaggio_midi"],
            root_midi=res["root_midi"],
        )
    else:
        prof = db.get_profile()
    return {**res, "profile": prof}


@app.get("/api/profile")
def get_user_profile() -> dict[str, Any]:
    return db.get_profile()


@app.put("/api/profile")
def put_user_profile(body: ProfileUpdateBody) -> dict[str, Any]:
    return db.update_profile(
        voice_type=body.voice_type,
        root_midi=body.root_midi,
        passaggio_midi=body.passaggio_midi,
    )


@app.get("/api/exercises")
def get_exercises() -> list[dict[str, Any]]:
    return list_exercises()


@app.get("/api/references")
def get_references() -> list[dict[str, Any]]:
    return db.list_references()


@app.post("/api/references/generate")
def post_generate_reference(body: GenerateRefBody) -> dict[str, Any]:
    try:
        return generate_reference(
            exercise_id=body.exercise,
            root_midi=body.root_midi,
            vowel=body.vowel,
            style=body.style,
            tempo=body.tempo,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/references/upload")
async def post_upload_reference(
    file: UploadFile = File(...),
    name: str | None = Form(None),
) -> dict[str, Any]:
    raw = await file.read()
    try:
        _, _, y_22k, sr = load_audio_bytes(raw, SR)
    except AudioDecodeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    default_ref = tr("업로드 레퍼런스", "Uploaded Reference")
    clean_name = (name or "").strip() or (file.filename or default_ref)
    return create_uploaded_reference(clean_name, y_22k, sr, source="upload")


@app.get("/api/references/{ref_id}")
def get_reference_detail(ref_id: str) -> dict[str, Any]:
    ref = db.get_reference(ref_id)
    if ref is None:
        raise HTTPException(status_code=404, detail=tr("레퍼런스를 찾을 수 없습니다.", "Reference not found."))
    return ref


@app.get("/api/references/{ref_id}/audio")
def get_reference_audio(ref_id: str) -> FileResponse:
    ref = db.get_reference(ref_id)
    if ref is None or not Path(ref["audio_path"]).exists():
        raise HTTPException(status_code=404, detail=tr("레퍼런스 오디오를 찾을 수 없습니다.", "Reference audio not found."))
    return FileResponse(ref["audio_path"], media_type="audio/wav")


@app.post("/api/attempts")
async def post_attempt(
    file: UploadFile = File(...),
    reference_id: str = Form(...),
    guide_played: bool = Form(False),
    ref_start_in_recording: float = Form(0.0),
) -> dict[str, Any]:
    ref = db.get_reference(reference_id)
    if ref is None:
        raise HTTPException(status_code=404, detail=tr("대상 레퍼런스를 찾을 수 없습니다.", "Target reference not found."))
    raw = await file.read()
    try:
        y_orig, orig_sr, y_22k, _ = load_audio_bytes(raw, SR)
    except AudioDecodeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return analyze_attempt(
        y_orig=y_orig,
        orig_sr=orig_sr,
        y_22k=y_22k,
        reference=ref,
        guide_played=guide_played,
        ref_start_in_recording=ref_start_in_recording,
        use_llm=True,
    )


@app.get("/api/attempts")
def get_attempts(reference_id: str | None = Query(None)) -> list[dict[str, Any]]:
    return db.list_attempts(reference_id=reference_id)


@app.get("/api/attempts/{attempt_id}")
def get_attempt_detail(attempt_id: str) -> dict[str, Any]:
    att = db.get_attempt(attempt_id)
    if att is None:
        raise HTTPException(status_code=404, detail=tr("분석 기록을 찾을 수 없습니다.", "Analysis record not found."))
    return att["analysis"]


@app.get("/api/attempts/{attempt_id}/audio")
def get_attempt_audio(attempt_id: str) -> FileResponse:
    att = db.get_attempt(attempt_id)
    if att is None or not Path(att["audio_path"]).exists():
        raise HTTPException(status_code=404, detail=tr("녹음 파일을 찾을 수 없습니다.", "Recording file not found."))
    return FileResponse(att["audio_path"], media_type="audio/wav")


@app.post("/api/attempts/{attempt_id}/promote")
def promote_attempt(attempt_id: str, body: PromoteBody | None = None) -> dict[str, Any]:
    att = db.get_attempt(attempt_id)
    if att is None or not Path(att["audio_path"]).exists():
        raise HTTPException(status_code=404, detail=tr("승격할 시도 오디오를 찾을 수 없습니다.", "Attempt audio to promote not found."))
    y, sr = load_wav_file(att["audio_path"], target_sr=SR)
    ref_name = (body.name if body and body.name else None) or tr(
        f"내 베스트 테이크 ({att['score']:.0f}점)",
        f"My Best Take ({att['score']:.0f} pts)",
    )
    return create_uploaded_reference(ref_name, y, sr, source="attempt")


@app.get("/api/progress")
def get_progress() -> dict[str, Any]:
    attempts = db.list_attempts(limit=100)
    per_ref: dict[str, dict[str, Any]] = {}
    for a in reversed(attempts):
        rid = a["reference_id"]
        if rid not in per_ref:
            per_ref[rid] = {"name": a["reference_name"], "points": []}
        per_ref[rid]["points"].append(
            {
                "attempt_id": a["id"],
                "created_at": a["created_at"],
                "score": a["score"],
            }
        )
    return {
        "per_reference": per_ref,
        "frequent_tags": db.get_frequent_problem_tags(),
    }


@app.post("/api/analyze/solo")
async def post_solo_analysis(
    file: UploadFile = File(...),
    name: str | None = Form(None),
    separate_vocals: bool = Form(False),
    start_sec: float | None = Form(None),
    end_sec: float | None = Form(None),
    source: str = Form("song"),
) -> dict[str, Any]:
    raw = await file.read()
    try:
        default_solo = tr("노래 소절 분석", "Song Phrase Analysis")
        clean_name = (name or "").strip() or (file.filename or default_solo)
        return analyze_solo_vocal(
            raw_bytes=raw,
            name=clean_name,
            separate_vocals_flag=separate_vocals,
            start_sec=start_sec,
            end_sec=end_sec,
            source=source,
        )
    except AudioDecodeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/analyze/solo")
def get_solo_analyses() -> list[dict[str, Any]]:
    return db.list_solo_analyses()


@app.get("/api/analyze/solo/{solo_id}")
def get_solo_analysis_detail(solo_id: str) -> dict[str, Any]:
    item = db.get_solo_analysis(solo_id)
    if item is None:
        raise HTTPException(status_code=404, detail=tr("단독 분석 기록을 찾을 수 없습니다.", "Solo analysis record not found."))
    return item["analysis"]


@app.get("/api/analyze/solo/{solo_id}/audio")
def get_solo_analysis_audio(solo_id: str) -> FileResponse:
    item = db.get_solo_analysis(solo_id)
    if item is None or not Path(item["audio_path"]).exists():
        raise HTTPException(status_code=404, detail=tr("분석 오디오를 찾을 수 없습니다.", "Analyzed audio not found."))
    return FileResponse(item["audio_path"], media_type="audio/wav")


@app.post("/api/analyze/solo/{solo_id}/to-reference")
def solo_to_reference(solo_id: str, body: PromoteBody | None = None) -> dict[str, Any]:
    item = db.get_solo_analysis(solo_id)
    if item is None or not Path(item["audio_path"]).exists():
        raise HTTPException(status_code=404, detail=tr("변환할 분석 오디오를 찾을 수 없습니다.", "Audio to convert not found."))
    y, sr = load_wav_file(item["audio_path"], target_sr=SR)
    ref_name = (body.name if body and body.name else None) or tr(
        f"노래 연습: {item['name']}",
        f"Song Practice: {item['name']}",
    )
    return create_uploaded_reference(ref_name, y, sr, source="upload")


DIST_DIR = BASE_DIR.parent / "frontend" / "dist"
if DIST_DIR.exists():
    app.mount("/", StaticFiles(directory=str(DIST_DIR), html=True), name="frontend")
