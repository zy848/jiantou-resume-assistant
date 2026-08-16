from __future__ import annotations

import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List


JOB_SOURCES = {"boss", "liepin", "zhaopin", "other"}


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


class AppDatabase:
    def __init__(self, path: str | None = None):
        default = Path(__file__).resolve().parent.parent / "data" / "resume_assistant.db"
        self.path = Path(path or os.environ.get("RESUME_ASSISTANT_DB", default))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(str(self.path), timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")
        return connection

    def initialize(self) -> None:
        with self.connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    company TEXT NOT NULL DEFAULT '',
                    title TEXT NOT NULL,
                    location TEXT NOT NULL DEFAULT '',
                    url TEXT NOT NULL DEFAULT '',
                    description TEXT NOT NULL DEFAULT '',
                    source TEXT NOT NULL DEFAULT 'manual',
                    workflow_state TEXT NOT NULL DEFAULT 'captured',
                    analysis_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS variants (
                    id TEXT PRIMARY KEY,
                    job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
                    name TEXT NOT NULL,
                    content_json TEXT NOT NULL,
                    approved INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS applications (
                    id TEXT PRIMARY KEY,
                    job_id TEXT NOT NULL UNIQUE REFERENCES jobs(id) ON DELETE CASCADE,
                    status TEXT NOT NULL DEFAULT 'draft',
                    notes TEXT NOT NULL DEFAULT '',
                    submitted_at TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    entity_type TEXT NOT NULL,
                    entity_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    payload_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_jobs_updated ON jobs(updated_at DESC);
                CREATE INDEX IF NOT EXISTS idx_variants_job ON variants(job_id, created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_events_entity ON events(entity_type, entity_id, created_at DESC);
                """
            )

    @staticmethod
    def _json(value: str, fallback: Any) -> Any:
        try:
            return json.loads(value)
        except (TypeError, json.JSONDecodeError):
            return fallback

    def event(self, connection: sqlite3.Connection, entity_type: str, entity_id: str, event_type: str, payload: Dict[str, Any] | None = None) -> None:
        connection.execute(
            "INSERT INTO events(entity_type, entity_id, event_type, payload_json, created_at) VALUES(?,?,?,?,?)",
            (entity_type, entity_id, event_type, json.dumps(payload or {}, ensure_ascii=False), now_iso()),
        )

    def create_job(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        title = str(payload.get("title", "")).strip()
        description = str(payload.get("description", "")).strip()
        if not title:
            raise ValueError("岗位名称不能为空")
        if not description:
            raise ValueError("岗位描述不能为空")
        job_id = str(uuid.uuid4())
        timestamp = now_iso()
        source = str(payload.get("source", "other")).strip().lower()
        if source not in JOB_SOURCES:
            source = "other"
        values = (
            job_id,
            str(payload.get("company", "")).strip(),
            title,
            str(payload.get("location", "")).strip(),
            str(payload.get("url", "")).strip(),
            description,
            source,
            timestamp,
            timestamp,
        )
        with self.connect() as connection:
            connection.execute(
                "INSERT INTO jobs(id,company,title,location,url,description,source,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)",
                values,
            )
            application_id = str(uuid.uuid4())
            connection.execute(
                "INSERT INTO applications(id,job_id,status,created_at,updated_at) VALUES(?,?,?,?,?)",
                (application_id, job_id, "draft", timestamp, timestamp),
            )
            self.event(connection, "job", job_id, "job_captured", {"title": title})
        return self.get_job(job_id)

    def _job_from_row(self, row: sqlite3.Row) -> Dict[str, Any]:
        value = dict(row)
        value["analysis"] = self._json(value.pop("analysis_json", "{}"), {})
        return value

    def list_jobs(self) -> List[Dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT j.*, a.status AS application_status, a.submitted_at
                FROM jobs j LEFT JOIN applications a ON a.job_id = j.id
                ORDER BY j.updated_at DESC
                """
            ).fetchall()
        return [self._job_from_row(row) for row in rows]

    def get_job(self, job_id: str) -> Dict[str, Any]:
        with self.connect() as connection:
            row = connection.execute(
                """
                SELECT j.*, a.id AS application_id, a.status AS application_status,
                       a.notes AS application_notes, a.submitted_at
                FROM jobs j LEFT JOIN applications a ON a.job_id = j.id
                WHERE j.id = ?
                """,
                (job_id,),
            ).fetchone()
            if not row:
                raise ValueError("岗位不存在")
            variants = connection.execute(
                "SELECT * FROM variants WHERE job_id = ? ORDER BY created_at DESC", (job_id,)
            ).fetchall()
            events = connection.execute(
                "SELECT event_type,payload_json,created_at FROM events WHERE entity_type='job' AND entity_id=? ORDER BY created_at DESC LIMIT 30",
                (job_id,),
            ).fetchall()
        result = self._job_from_row(row)
        result["variants"] = [
            {**dict(value), "content": self._json(value["content_json"], {}), "approved": bool(value["approved"])}
            for value in variants
        ]
        for value in result["variants"]:
            value.pop("content_json", None)
        result["events"] = [
            {"event_type": value["event_type"], "payload": self._json(value["payload_json"], {}), "created_at": value["created_at"]}
            for value in events
        ]
        return result

    def save_analysis(self, job_id: str, analysis: Dict[str, Any], mode: str) -> Dict[str, Any]:
        timestamp = now_iso()
        with self.connect() as connection:
            cursor = connection.execute(
                "UPDATE jobs SET analysis_json=?, workflow_state='analyzed', updated_at=? WHERE id=?",
                (json.dumps(analysis, ensure_ascii=False), timestamp, job_id),
            )
            if cursor.rowcount != 1:
                raise ValueError("岗位不存在")
            self.event(connection, "job", job_id, "job_analyzed", {"mode": mode, "match_score": analysis.get("match_score")})
        return self.get_job(job_id)

    def save_variant(self, job_id: str, content: Dict[str, Any], name: str = "岗位定制版") -> Dict[str, Any]:
        variant_id = str(uuid.uuid4())
        timestamp = now_iso()
        with self.connect() as connection:
            connection.execute(
                "INSERT INTO variants(id,job_id,name,content_json,created_at) VALUES(?,?,?,?,?)",
                (variant_id, job_id, name, json.dumps(content, ensure_ascii=False), timestamp),
            )
            connection.execute(
                "UPDATE jobs SET workflow_state='variant_ready', updated_at=? WHERE id=?",
                (timestamp, job_id),
            )
            self.event(connection, "job", job_id, "variant_created", {"variant_id": variant_id})
        return self.get_job(job_id)

    def save_application(self, job_id: str, status: str, notes: str = "") -> Dict[str, Any]:
        allowed = {"draft", "ready", "submitted", "interview", "offer", "rejected", "withdrawn"}
        if status not in allowed:
            raise ValueError("投递状态无效")
        timestamp = now_iso()
        submitted_at = timestamp if status == "submitted" else ""
        workflow = "submitted" if status in {"submitted", "interview", "offer", "rejected", "withdrawn"} else "ready_to_fill" if status == "ready" else "variant_ready"
        with self.connect() as connection:
            cursor = connection.execute(
                "UPDATE applications SET status=?,notes=?,submitted_at=CASE WHEN ? != '' THEN ? ELSE submitted_at END,updated_at=? WHERE job_id=?",
                (status, notes.strip(), submitted_at, submitted_at, timestamp, job_id),
            )
            if cursor.rowcount != 1:
                raise ValueError("投递记录不存在")
            connection.execute("UPDATE jobs SET workflow_state=?,updated_at=? WHERE id=?", (workflow, timestamp, job_id))
            self.event(connection, "job", job_id, "application_status_changed", {"status": status})
        return self.get_job(job_id)

    def delete_job(self, job_id: str) -> Dict[str, Any]:
        if not job_id:
            raise ValueError("缺少岗位 ID")
        with self.connect() as connection:
            row = connection.execute("SELECT company,title FROM jobs WHERE id=?", (job_id,)).fetchone()
            if not row:
                raise ValueError("岗位不存在")
            # Variants and the application record use ON DELETE CASCADE. Events
            # are a generic audit table, so remove this job's history explicitly.
            connection.execute("DELETE FROM events WHERE entity_type='job' AND entity_id=?", (job_id,))
            connection.execute("DELETE FROM jobs WHERE id=?", (job_id,))
        return {"deleted": True, "job_id": job_id, "company": row["company"], "title": row["title"]}

    def dashboard(self) -> Dict[str, Any]:
        jobs = self.list_jobs()
        counts = {key: 0 for key in ["draft", "ready", "submitted", "interview", "offer", "rejected", "withdrawn"]}
        for job in jobs:
            status = job.get("application_status", "draft")
            counts[status] = counts.get(status, 0) + 1
        active = sum(counts.get(key, 0) for key in ["ready", "submitted", "interview"])
        return {
            "counts": {"total": len(jobs), "active": active, **counts},
            "recent_jobs": jobs[:8],
        }
