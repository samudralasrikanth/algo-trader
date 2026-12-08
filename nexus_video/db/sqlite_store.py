"""Local SQLite persistence for the independent NEXUS AI Video Production System."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional


SQLITE_SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS video_characters (
    character_id TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    archetype TEXT NOT NULL,
    species TEXT NOT NULL,
    age_appearance TEXT,
    personality_json TEXT NOT NULL DEFAULT '[]',
    costume_spec TEXT NOT NULL,
    accent_color TEXT NOT NULL,
    voice_profile_json TEXT NOT NULL DEFAULT '{}',
    signature_en TEXT NOT NULL,
    signature_te TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS character_assets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_id TEXT UNIQUE NOT NULL,
    character_id TEXT NOT NULL REFERENCES video_characters(character_id) ON DELETE CASCADE,
    asset_type TEXT NOT NULL,
    expression_tag TEXT,
    file_path TEXT NOT NULL,
    approved INTEGER NOT NULL DEFAULT 0,
    approved_by TEXT,
    approved_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS content_calendar (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slot_key TEXT UNIQUE NOT NULL,
    publish_date TEXT NOT NULL,
    scheduled_time_ist TEXT NOT NULL,
    format_id TEXT NOT NULL,
    title TEXT NOT NULL,
    characters_json TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'PLANNED',
    fact_snapshot_id TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS video_scripts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    script_id TEXT UNIQUE NOT NULL,
    slot_key TEXT NOT NULL REFERENCES content_calendar(slot_key) ON DELETE CASCADE,
    format_id TEXT NOT NULL,
    fact_payload_json TEXT NOT NULL,
    lines_json TEXT NOT NULL,
    fact_validation_passed INTEGER NOT NULL DEFAULT 0,
    validation_notes TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS video_scenes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scene_id TEXT UNIQUE NOT NULL,
    script_id TEXT NOT NULL REFERENCES video_scripts(script_id) ON DELETE CASCADE,
    scene_index INTEGER NOT NULL,
    beat_id TEXT NOT NULL,
    character_id TEXT NOT NULL REFERENCES video_characters(character_id),
    expression_tag TEXT NOT NULL DEFAULT 'neutral',
    background_key TEXT NOT NULL,
    camera_framing TEXT NOT NULL DEFAULT 'medium_closeup_9x16',
    reference_asset_path TEXT,
    start_sec REAL NOT NULL,
    end_sec REAL NOT NULL,
    overlay_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS video_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT UNIQUE NOT NULL,
    slot_key TEXT NOT NULL REFERENCES content_calendar(slot_key) ON DELETE CASCADE,
    script_id TEXT NOT NULL REFERENCES video_scripts(script_id) ON DELETE CASCADE,
    provider TEXT NOT NULL DEFAULT 'remotion_local',
    provider_job_id TEXT,
    status TEXT NOT NULL DEFAULT 'QUEUED',
    output_mp4_path TEXT,
    duration_sec REAL,
    error_message TEXT,
    reviewed_by TEXT,
    review_notes TEXT,
    reviewed_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS video_assets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_id TEXT UNIQUE NOT NULL,
    job_id TEXT NOT NULL REFERENCES video_jobs(job_id) ON DELETE CASCADE,
    asset_kind TEXT NOT NULL,
    character_id TEXT,
    file_path TEXT NOT NULL,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS video_analytics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT NOT NULL REFERENCES video_jobs(job_id) ON DELETE CASCADE,
    platform TEXT NOT NULL,
    external_video_id TEXT,
    views INTEGER NOT NULL DEFAULT 0,
    likes INTEGER NOT NULL DEFAULT 0,
    comments INTEGER NOT NULL DEFAULT 0,
    avg_retention_pct REAL DEFAULT 0.0,
    captured_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


class VideoStore:
    """SQLite state store for NEXUS AI video production & approval queue."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(SQLITE_SCHEMA)

    def seed_characters(self, characters_cfg: Dict[str, Any], repo_root: Path) -> None:
        """Upsert canonical 7 characters and register any existing reference sheets."""
        with self._connect() as conn:
            for ch in characters_cfg["characters"]:
                conn.execute(
                    """
                    INSERT INTO video_characters (
                        character_id, display_name, archetype, species, age_appearance,
                        personality_json, costume_spec, accent_color, voice_profile_json,
                        signature_en, signature_te
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(character_id) DO UPDATE SET
                        display_name=excluded.display_name,
                        archetype=excluded.archetype,
                        species=excluded.species,
                        age_appearance=excluded.age_appearance,
                        personality_json=excluded.personality_json,
                        costume_spec=excluded.costume_spec,
                        accent_color=excluded.accent_color,
                        voice_profile_json=excluded.voice_profile_json,
                        signature_en=excluded.signature_en,
                        signature_te=excluded.signature_te,
                        updated_at=datetime('now')
                    """,
                    (
                        ch["id"],
                        ch["display_name"],
                        ch["archetype"],
                        ch["species"],
                        ch.get("age_appearance"),
                        json.dumps(ch.get("personality", [])),
                        ch["costume"],
                        ch["accent_color"],
                        json.dumps(ch.get("voice_profile", {})),
                        ch["signature_en"],
                        ch["signature_te"],
                    ),
                )
                ref_rel = ch.get("reference_assets", {}).get("master_sheet")
                if ref_rel:
                    full_path = repo_root / ref_rel
                    if full_path.exists():
                        asset_id = f"{ch['id']}_MASTER_SHEET"
                        conn.execute(
                            """
                            INSERT INTO character_assets (
                                asset_id, character_id, asset_type, expression_tag, file_path, approved
                            ) VALUES (?, ?, 'turnaround_sheet', 'all', ?, ?)
                            ON CONFLICT(asset_id) DO UPDATE SET file_path=excluded.file_path
                            """,
                            (
                                asset_id,
                                ch["id"],
                                str(ref_rel),
                                1 if ch.get("reference_assets", {}).get("approved") else 0,
                            ),
                        )

    def approve_character_asset(self, character_id: str, reviewer: str = "human") -> int:
        with self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE character_assets
                SET approved = 1, approved_by = ?, approved_at = datetime('now')
                WHERE character_id = ?
                """,
                (reviewer, character_id.upper()),
            )
            return cur.rowcount

    def list_character_status(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT c.character_id, c.display_name, c.archetype, c.accent_color,
                       a.file_path, COALESCE(a.approved, 0) AS approved
                FROM video_characters c
                LEFT JOIN character_assets a
                  ON c.character_id = a.character_id AND a.asset_type = 'turnaround_sheet'
                ORDER BY c.rowid
                """
            ).fetchall()
            return [dict(r) for r in rows]

    def upsert_calendar_slot(
        self,
        slot_key: str,
        publish_date: str,
        scheduled_time_ist: str,
        format_id: str,
        title: str,
        characters: List[str],
        fact_snapshot_id: Optional[str] = None,
        status: str = "PLANNED",
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO content_calendar (
                    slot_key, publish_date, scheduled_time_ist, format_id, title,
                    characters_json, status, fact_snapshot_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(slot_key) DO UPDATE SET
                    status=excluded.status,
                    fact_snapshot_id=COALESCE(excluded.fact_snapshot_id, content_calendar.fact_snapshot_id),
                    updated_at=datetime('now')
                """,
                (
                    slot_key,
                    publish_date,
                    scheduled_time_ist,
                    format_id,
                    title,
                    json.dumps(characters),
                    status,
                    fact_snapshot_id,
                ),
            )

    def save_script_and_scenes(
        self,
        script_id: str,
        slot_key: str,
        format_id: str,
        fact_payload: Dict[str, Any],
        lines: List[Dict[str, Any]],
        scenes: List[Dict[str, Any]],
        validation_passed: bool,
        validation_notes: str,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO video_scripts (
                    script_id, slot_key, format_id, fact_payload_json, lines_json,
                    fact_validation_passed, validation_notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(script_id) DO UPDATE SET
                    fact_payload_json=excluded.fact_payload_json,
                    lines_json=excluded.lines_json,
                    fact_validation_passed=excluded.fact_validation_passed,
                    validation_notes=excluded.validation_notes
                """,
                (
                    script_id,
                    slot_key,
                    format_id,
                    json.dumps(fact_payload, ensure_ascii=False),
                    json.dumps(lines, ensure_ascii=False),
                    1 if validation_passed else 0,
                    validation_notes,
                ),
            )
            conn.execute("DELETE FROM video_scenes WHERE script_id = ?", (script_id,))
            for sc in scenes:
                conn.execute(
                    """
                    INSERT INTO video_scenes (
                        scene_id, script_id, scene_index, beat_id, character_id,
                        expression_tag, background_key, camera_framing,
                        reference_asset_path, start_sec, end_sec, overlay_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        sc["scene_id"],
                        script_id,
                        sc["scene_index"],
                        sc["beat_id"],
                        sc["character_id"],
                        sc["expression_tag"],
                        sc["background_key"],
                        sc["camera_framing"],
                        sc.get("reference_asset_path"),
                        sc["start_sec"],
                        sc["end_sec"],
                        json.dumps(sc.get("overlay", {}), ensure_ascii=False),
                    ),
                )
            conn.execute(
                "UPDATE content_calendar SET status = 'SCRIPTED', updated_at = datetime('now') WHERE slot_key = ?",
                (slot_key,),
            )

    def create_or_update_job(
        self,
        job_id: str,
        slot_key: str,
        script_id: str,
        status: str = "AWAITING_APPROVAL",
        output_mp4_path: Optional[str] = None,
        duration_sec: Optional[float] = None,
        provider: str = "remotion_local",
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO video_jobs (
                    job_id, slot_key, script_id, provider, status, output_mp4_path, duration_sec
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(job_id) DO UPDATE SET
                    status=excluded.status,
                    output_mp4_path=COALESCE(excluded.output_mp4_path, video_jobs.output_mp4_path),
                    duration_sec=COALESCE(excluded.duration_sec, video_jobs.duration_sec),
                    updated_at=datetime('now')
                """,
                (job_id, slot_key, script_id, provider, status, output_mp4_path, duration_sec),
            )

    def review_job(self, job_id: str, approve: bool, reviewer: str = "human", notes: str = "") -> int:
        new_status = "APPROVED" if approve else "REJECTED"
        with self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE video_jobs
                SET status = ?, reviewed_by = ?, review_notes = ?, reviewed_at = datetime('now'),
                    updated_at = datetime('now')
                WHERE job_id = ?
                """,
                (new_status, reviewer, notes, job_id),
            )
            if cur.rowcount:
                conn.execute(
                    """
                    UPDATE content_calendar
                    SET status = ?, updated_at = datetime('now')
                    WHERE slot_key = (SELECT slot_key FROM video_jobs WHERE job_id = ?)
                    """,
                    (new_status, job_id),
                )
            return cur.rowcount

    def list_approval_queue(self, status_filter: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            if status_filter:
                rows = conn.execute(
                    """
                    SELECT j.job_id, j.slot_key, c.title, c.publish_date, c.scheduled_time_ist,
                           j.status, j.output_mp4_path, j.duration_sec, j.reviewed_by, j.created_at
                    FROM video_jobs j
                    JOIN content_calendar c ON j.slot_key = c.slot_key
                    WHERE j.status = ?
                    ORDER BY j.created_at DESC
                    """,
                    (status_filter,),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT j.job_id, j.slot_key, c.title, c.publish_date, c.scheduled_time_ist,
                           j.status, j.output_mp4_path, j.duration_sec, j.reviewed_by, j.created_at
                    FROM video_jobs j
                    JOIN content_calendar c ON j.slot_key = c.slot_key
                    ORDER BY j.created_at DESC
                    """
                ).fetchall()
            return [dict(r) for r in rows]
