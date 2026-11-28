from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any

from app.config import get_db_path


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(str(get_db_path()), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS profile (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                voice_type TEXT NOT NULL DEFAULT 'tenor',
                lowest_midi REAL DEFAULT 48.0,
                highest_midi REAL DEFAULT 72.0,
                passaggio_midi REAL DEFAULT 64.0,
                root_midi INTEGER DEFAULT 55,
                updated_at TEXT
            );

            CREATE TABLE IF NOT EXISTS mic_profiles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                device_label TEXT DEFAULT '',
                noise_floor_db REAL NOT NULL,
                baseline_lufs REAL NOT NULL,
                snr_db REAL NOT NULL,
                rt60_sec REAL NOT NULL,
                eq_curve_json TEXT NOT NULL,
                noise_profile_json TEXT NOT NULL,
                warnings_json TEXT NOT NULL,
                advice_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                active INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS "references" (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                source TEXT NOT NULL,
                audio_path TEXT NOT NULL,
                data_json TEXT NOT NULL,
                meta_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS attempts (
                id TEXT PRIMARY KEY,
                reference_id TEXT NOT NULL,
                audio_path TEXT NOT NULL,
                score REAL NOT NULL,
                summary_json TEXT NOT NULL,
                analysis_json TEXT NOT NULL,
                problem_tags_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS solo_analyses (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                source TEXT NOT NULL,
                audio_path TEXT NOT NULL,
                summary_json TEXT NOT NULL,
                analysis_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )
        cur = conn.execute("SELECT id FROM profile WHERE id = 1")
        if cur.fetchone() is None:
            conn.execute(
                """
                INSERT INTO profile (id, voice_type, lowest_midi, highest_midi, passaggio_midi, root_midi, updated_at)
                VALUES (1, 'tenor', 48.0, 72.0, 64.0, 55, ?)
                """,
                (_now_iso(),),
            )


def get_profile() -> dict[str, Any]:
    init_db()
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM profile WHERE id = 1").fetchone()
        return dict(row)


def update_profile(**fields: Any) -> dict[str, Any]:
    init_db()
    allowed = {"voice_type", "lowest_midi", "highest_midi", "passaggio_midi", "root_midi"}
    updates = {k: v for k, v in fields.items() if k in allowed and v is not None}
    if not updates:
        return get_profile()
    updates["updated_at"] = _now_iso()
    set_clause = ", ".join(f"{k} = ?" for k in updates)
    values = list(updates.values())
    with get_conn() as conn:
        conn.execute(f"UPDATE profile SET {set_clause} WHERE id = 1", values)
    return get_profile()


def save_mic_profile(
    name: str,
    device_label: str,
    noise_floor_db: float,
    baseline_lufs: float,
    snr_db: float,
    rt60_sec: float,
    eq_curve: dict[str, Any],
    noise_profile: dict[str, Any],
    warnings: list[str],
    advice: list[str],
    activate: bool = True,
) -> dict[str, Any]:
    init_db()
    created = _now_iso()
    with get_conn() as conn:
        if activate:
            conn.execute("UPDATE mic_profiles SET active = 0")
        cur = conn.execute(
            """
            INSERT INTO mic_profiles (
                name, device_label, noise_floor_db, baseline_lufs, snr_db, rt60_sec,
                eq_curve_json, noise_profile_json, warnings_json, advice_json, created_at, active
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                name,
                device_label,
                float(noise_floor_db),
                float(baseline_lufs),
                float(snr_db),
                float(rt60_sec),
                json.dumps(eq_curve, ensure_ascii=False),
                json.dumps(noise_profile, ensure_ascii=False),
                json.dumps(warnings, ensure_ascii=False),
                json.dumps(advice, ensure_ascii=False),
                created,
                1 if activate else 0,
            ),
        )
        new_id = cur.lastrowid
    return get_mic_profile(new_id)  # type: ignore[return-value]


def _row_to_mic_profile(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["eq_curve"] = json.loads(d.pop("eq_curve_json"))
    d["noise_profile"] = json.loads(d.pop("noise_profile_json"))
    d["warnings"] = json.loads(d.pop("warnings_json"))
    d["advice"] = json.loads(d.pop("advice_json"))
    d["active"] = bool(d["active"])
    return d


def get_mic_profile(profile_id: int) -> dict[str, Any] | None:
    init_db()
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM mic_profiles WHERE id = ?", (profile_id,)).fetchone()
        return _row_to_mic_profile(row) if row else None


def get_active_mic_profile() -> dict[str, Any] | None:
    init_db()
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM mic_profiles WHERE active = 1 ORDER BY id DESC LIMIT 1").fetchone()
        return _row_to_mic_profile(row) if row else None


def list_mic_profiles() -> list[dict[str, Any]]:
    init_db()
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM mic_profiles ORDER BY id DESC").fetchall()
        return [_row_to_mic_profile(r) for r in rows]


def activate_mic_profile(profile_id: int) -> dict[str, Any] | None:
    init_db()
    with get_conn() as conn:
        row = conn.execute("SELECT id FROM mic_profiles WHERE id = ?", (profile_id,)).fetchone()
        if row is None:
            return None
        conn.execute("UPDATE mic_profiles SET active = 0")
        conn.execute("UPDATE mic_profiles SET active = 1 WHERE id = ?", (profile_id,))
    return get_mic_profile(profile_id)


def save_reference(
    ref_id: str,
    name: str,
    source: str,
    audio_path: str,
    data: dict[str, Any],
    meta: dict[str, Any],
) -> dict[str, Any]:
    init_db()
    created = _now_iso()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO "references" (id, name, source, audio_path, data_json, meta_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ref_id,
                name,
                source,
                audio_path,
                json.dumps(data, ensure_ascii=False),
                json.dumps(meta, ensure_ascii=False),
                created,
            ),
        )
    return get_reference(ref_id)  # type: ignore[return-value]


def _row_to_reference(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["data"] = json.loads(d.pop("data_json"))
    d["meta"] = json.loads(d.pop("meta_json"))
    return d


def get_reference(ref_id: str) -> dict[str, Any] | None:
    init_db()
    with get_conn() as conn:
        row = conn.execute('SELECT * FROM "references" WHERE id = ?', (ref_id,)).fetchone()
        return _row_to_reference(row) if row else None


def list_references() -> list[dict[str, Any]]:
    init_db()
    with get_conn() as conn:
        rows = conn.execute('SELECT * FROM "references" ORDER BY created_at DESC').fetchall()
        out = []
        for r in rows:
            d = _row_to_reference(r)
            out.append(
                {
                    "id": d["id"],
                    "name": d["name"],
                    "source": d["source"],
                    "meta": d["meta"],
                    "created_at": d["created_at"],
                    "duration": d["data"].get("duration", 0.0),
                    "note_count": len(d["data"].get("notes", [])),
                }
            )
        return out


def save_attempt(
    attempt_id: str,
    reference_id: str,
    audio_path: str,
    score: float,
    summary: dict[str, Any],
    analysis: dict[str, Any],
    problem_tags: list[str],
) -> dict[str, Any]:
    init_db()
    created = _now_iso()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO attempts (id, reference_id, audio_path, score, summary_json, analysis_json, problem_tags_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                attempt_id,
                reference_id,
                audio_path,
                float(score),
                json.dumps(summary, ensure_ascii=False),
                json.dumps(analysis, ensure_ascii=False),
                json.dumps(problem_tags, ensure_ascii=False),
                created,
            ),
        )
    return get_attempt(attempt_id)  # type: ignore[return-value]


def get_attempt(attempt_id: str) -> dict[str, Any] | None:
    init_db()
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM attempts WHERE id = ?", (attempt_id,)).fetchone()
        if not row:
            return None
        d = dict(row)
        d["summary"] = json.loads(d.pop("summary_json"))
        d["analysis"] = json.loads(d.pop("analysis_json"))
        d["problem_tags"] = json.loads(d.pop("problem_tags_json"))
        return d


def get_latest_attempt_for_ref(reference_id: str) -> dict[str, Any] | None:
    init_db()
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM attempts WHERE reference_id = ? ORDER BY created_at DESC LIMIT 1",
            (reference_id,),
        ).fetchone()
        if not row:
            return None
        d = dict(row)
        d["summary"] = json.loads(d.pop("summary_json"))
        d["analysis"] = json.loads(d.pop("analysis_json"))
        d["problem_tags"] = json.loads(d.pop("problem_tags_json"))
        return d


def list_attempts(reference_id: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
    init_db()
    with get_conn() as conn:
        if reference_id:
            rows = conn.execute(
                """
                SELECT a.id, a.reference_id, a.score, a.summary_json, a.problem_tags_json, a.created_at,
                       r.name as reference_name
                FROM attempts a
                LEFT JOIN "references" r ON a.reference_id = r.id
                WHERE a.reference_id = ?
                ORDER BY a.created_at DESC LIMIT ?
                """,
                (reference_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT a.id, a.reference_id, a.score, a.summary_json, a.problem_tags_json, a.created_at,
                       r.name as reference_name
                FROM attempts a
                LEFT JOIN "references" r ON a.reference_id = r.id
                ORDER BY a.created_at DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
        out = []
        for r in rows:
            out.append(
                {
                    "id": r["id"],
                    "reference_id": r["reference_id"],
                    "reference_name": r["reference_name"] or r["reference_id"],
                    "score": r["score"],
                    "summary": json.loads(r["summary_json"]),
                    "problem_tags": json.loads(r["problem_tags_json"]),
                    "created_at": r["created_at"],
                }
            )
        return out


def get_frequent_problem_tags(limit: int = 10) -> list[dict[str, Any]]:
    init_db()
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT problem_tags_json FROM attempts ORDER BY created_at DESC LIMIT 30"
        ).fetchall()
    counts: dict[str, int] = {}
    for r in rows:
        for tag in json.loads(r["problem_tags_json"]):
            if tag == "good_general":
                continue
            counts[tag] = counts.get(tag, 0) + 1
    ranked = sorted(counts.items(), key=lambda x: (-x[1], x[0]))[:limit]
    return [{"tag": k, "count": v} for k, v in ranked]


def get_setting(key: str, default: str = "") -> str:
    init_db()
    with get_conn() as conn:
        row = conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
        return str(row["value"]) if row else default


def set_setting(key: str, value: str) -> None:
    init_db()
    with get_conn() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO app_settings (key, value) VALUES (?, ?)",
            (key, str(value)),
        )


def save_solo_analysis(
    solo_id: str,
    name: str,
    source: str,
    audio_path: str,
    summary: dict[str, Any],
    analysis: dict[str, Any],
) -> dict[str, Any]:
    init_db()
    created = _now_iso()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO solo_analyses (id, name, source, audio_path, summary_json, analysis_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                solo_id,
                name,
                source,
                audio_path,
                json.dumps(summary, ensure_ascii=False),
                json.dumps(analysis, ensure_ascii=False),
                created,
            ),
        )
    return get_solo_analysis(solo_id)  # type: ignore[return-value]


def get_solo_analysis(solo_id: str) -> dict[str, Any] | None:
    init_db()
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM solo_analyses WHERE id = ?", (solo_id,)).fetchone()
        if not row:
            return None
        d = dict(row)
        d["summary"] = json.loads(d.pop("summary_json"))
        d["analysis"] = json.loads(d.pop("analysis_json"))
        return d


def list_solo_analyses(limit: int = 30) -> list[dict[str, Any]]:
    init_db()
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, name, source, summary_json, created_at FROM solo_analyses ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
        out = []
        for r in rows:
            out.append(
                {
                    "id": r["id"],
                    "name": r["name"],
                    "source": r["source"],
                    "summary": json.loads(r["summary_json"]),
                    "created_at": r["created_at"],
                }
            )
        return out
