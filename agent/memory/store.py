"""
memory/store.py
----------------
Persistent memory for the agent, mirroring the Firestore model described in
the project doc:

    users/{userId}
        resume: {skills, experience, preferences}
        feedback_history: [{jobId, action, reason}]

For the MVP this is implemented with SQLite (zero external services, no
cloud project required to run locally). The schema and access patterns are
deliberately shaped so swapping in a Firestore-backed implementation later
only requires replacing this module - the rest of the agent talks to
MemoryStore, not to SQLite directly.
"""

from __future__ import annotations

import json
import os
import sqlite3
import time
from typing import Dict, List, Optional

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get(
    "AUTOPILOT_DB_PATH",
    os.path.join(_THIS_DIR, "..", "data", "autopilot.db"),
)

DEFAULT_USER_ID = "local-user"


class MemoryStore:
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
                CREATE TABLE IF NOT EXISTS resumes (
                    user_id TEXT PRIMARY KEY,
                    name TEXT,
                    skills_json TEXT,
                    experience TEXT,
                    preferences_json TEXT,
                    updated_at REAL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS feedback_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id TEXT,
                    job_id TEXT,
                    company TEXT,
                    action TEXT,
                    reason TEXT,
                    created_at REAL
                )
                """
            )

    # ------------------------------------------------------------------ #
    # Resume profile
    # ------------------------------------------------------------------ #
    def save_resume(self, resume: Dict, user_id: str = DEFAULT_USER_ID) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO resumes (user_id, name, skills_json, experience, preferences_json, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    name=excluded.name,
                    skills_json=excluded.skills_json,
                    experience=excluded.experience,
                    preferences_json=excluded.preferences_json,
                    updated_at=excluded.updated_at
                """,
                (
                    user_id,
                    resume.get("name", ""),
                    json.dumps(resume.get("skills", [])),
                    resume.get("experience", ""),
                    json.dumps(resume.get("preferences", {})),
                    time.time(),
                ),
            )

    def get_resume(self, user_id: str = DEFAULT_USER_ID) -> Optional[Dict]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM resumes WHERE user_id = ?", (user_id,)
            ).fetchone()
            if not row:
                return None
            return {
                "name": row["name"],
                "skills": json.loads(row["skills_json"] or "[]"),
                "experience": row["experience"],
                "preferences": json.loads(row["preferences_json"] or "{}"),
            }

    # ------------------------------------------------------------------ #
    # Feedback / learning
    # ------------------------------------------------------------------ #
    def record_feedback(
        self, job_id: str, company: str, action: str, reason: str = "",
        user_id: str = DEFAULT_USER_ID,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO feedback_history (user_id, job_id, company, action, reason, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (user_id, job_id, company, action, reason, time.time()),
            )

    def get_feedback_history(self, user_id: str = DEFAULT_USER_ID) -> List[Dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM feedback_history WHERE user_id = ? ORDER BY created_at DESC",
                (user_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_learned_weights(self, user_id: str = DEFAULT_USER_ID) -> Dict:
        """Derives simple learned adjustments from feedback history.

        Example from the project doc: if a user repeatedly rejects a
        company's postings, that company is down-weighted in future scoring.
        """
        history = self.get_feedback_history(user_id)
        reject_counts: Dict[str, int] = {}
        for entry in history:
            if entry["action"] in ("reject", "skip"):
                company = (entry.get("company") or "").strip()
                if company:
                    reject_counts[company] = reject_counts.get(company, 0) + 1

        disliked_companies = [c for c, n in reject_counts.items() if n >= 2]
        return {"disliked_companies": disliked_companies}
