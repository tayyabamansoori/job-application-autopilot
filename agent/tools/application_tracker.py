"""
application_tracker.py
------------------------
Stores per-job application state (score, decision, cover letter, status,
follow-up date) and a running agent activity log, matching:

    applications/{jobId}
        status
        score
        coverLetter
        appliedAt
        followUpDate

Implemented with SQLite as the local stand-in for Firestore (see
memory/store.py for the rationale - same swap-in-a-real-backend design).
"""

from __future__ import annotations

import datetime
import json
import os
import sqlite3
import time
from typing import Dict, List, Optional

from ..memory.store import DB_PATH


class ApplicationTracker:
    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self._init_schema()

    def _connect(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self):
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS applications (
                    job_id TEXT PRIMARY KEY,
                    title TEXT,
                    company TEXT,
                    url TEXT,
                    status TEXT,
                    score INTEGER,
                    matched_skills_json TEXT,
                    missing_skills_json TEXT,
                    reason TEXT,
                    cover_letter TEXT,
                    applied_at REAL,
                    follow_up_date TEXT,
                    updated_at REAL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS activity_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts REAL,
                    actor TEXT,
                    action TEXT,
                    detail TEXT
                )
                """
            )

    # ------------------------------------------------------------------ #
    # Applications
    # ------------------------------------------------------------------ #
    def upsert_application(
        self,
        job: Dict,
        decision: str,
        match: Dict,
        cover_letter: Optional[str] = None,
    ) -> None:
        now = time.time()
        follow_up = None
        applied_at = None
        if decision == "APPLY":
            applied_at = now
            follow_up = (
                datetime.date.today() + datetime.timedelta(days=7)
            ).isoformat()

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO applications (
                    job_id, title, company, url, status, score,
                    matched_skills_json, missing_skills_json, reason,
                    cover_letter, applied_at, follow_up_date, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(job_id) DO UPDATE SET
                    title=excluded.title,
                    company=excluded.company,
                    url=excluded.url,
                    status=excluded.status,
                    score=excluded.score,
                    matched_skills_json=excluded.matched_skills_json,
                    missing_skills_json=excluded.missing_skills_json,
                    reason=excluded.reason,
                    cover_letter=COALESCE(excluded.cover_letter, applications.cover_letter),
                    applied_at=COALESCE(excluded.applied_at, applications.applied_at),
                    follow_up_date=COALESCE(excluded.follow_up_date, applications.follow_up_date),
                    updated_at=excluded.updated_at
                """,
                (
                    job["id"],
                    job.get("title"),
                    job.get("company"),
                    job.get("url"),
                    decision,
                    match.get("score"),
                    json.dumps(match.get("matched_skills", [])),
                    json.dumps(match.get("missing_skills", [])),
                    match.get("reason"),
                    cover_letter,
                    applied_at,
                    follow_up,
                    now,
                ),
            )

    def list_applications(self) -> List[Dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM applications ORDER BY updated_at DESC"
            ).fetchall()
            results = []
            for r in rows:
                d = dict(r)
                d["matched_skills"] = json.loads(d.pop("matched_skills_json") or "[]")
                d["missing_skills"] = json.loads(d.pop("missing_skills_json") or "[]")
                results.append(d)
            return results

    def update_status(self, job_id: str, status: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE applications SET status = ?, updated_at = ? WHERE job_id = ?",
                (status, time.time(), job_id),
            )

    # ------------------------------------------------------------------ #
    # Activity log (agentic proof: tool calls, decisions, memory writes)
    # ------------------------------------------------------------------ #
    def log(self, actor: str, action: str, detail: str = "") -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO activity_log (ts, actor, action, detail) VALUES (?, ?, ?, ?)",
                (time.time(), actor, action, detail),
            )

    def list_activity(self, limit: int = 200) -> List[Dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM activity_log ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]
