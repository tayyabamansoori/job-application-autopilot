"""
orchestrator.py
-----------------
The agent's decision workflow, matching section 5 of the project doc:

    1. Trigger  - a scheduled event (or a manual "Run Agent" call) starts a run
    2. Fetch    - retrieve new jobs from a permitted public job API
    3. Score    - evaluate each job against the user's resume/preferences
    4. Decide   - APPLY / SKIP / FLAG FOR REVIEW
    5. Act      - APPLY jobs get a generated application package (cover letter);
                  FLAG jobs get a human-readable reason for review
    6. Track    - persist job, score, decision, cover letter, status
    7. Learn    - user feedback is stored and folded into future scoring

This module intentionally has no web framework or I/O concerns baked in -
`server.py` (Flask) is a thin adapter on top of it, so the same Orchestrator
could equally be invoked by a Cloud Scheduler-triggered Cloud Function/Run
job in production.
"""

from __future__ import annotations

from typing import Dict, List, Optional

from .tools.job_fetcher import JobFetcher
from .tools.resume_matcher import ResumeMatcher
from .tools.cover_letter_writer import CoverLetterWriter
from .tools.application_tracker import ApplicationTracker
from .memory.store import MemoryStore, DEFAULT_USER_ID

APPLY_THRESHOLD = 75
REVIEW_THRESHOLD = 50


class Orchestrator:
    def __init__(self):
        self.job_fetcher = JobFetcher()
        self.matcher = ResumeMatcher()
        self.writer = CoverLetterWriter()
        self.tracker = ApplicationTracker()
        self.memory = MemoryStore()

    # ------------------------------------------------------------------ #
    def decide(self, score: int) -> str:
        if score >= APPLY_THRESHOLD:
            return "APPLY"
        if score >= REVIEW_THRESHOLD:
            return "FLAG FOR REVIEW"
        return "SKIP"

    # ------------------------------------------------------------------ #
    def run(
        self, user_id: str = DEFAULT_USER_ID, query: Optional[str] = None, limit: int = 8
    ) -> Dict:
        """Executes one full agent run and returns a summary for the UI."""
        self.tracker.log("orchestrator", "trigger", "Agent run started")

        resume = self.memory.get_resume(user_id)
        if not resume:
            self.tracker.log("orchestrator", "error", "No resume on file for user")
            return {"error": "No resume on file. Upload a resume/preferences first."}

        jobs = self.job_fetcher.fetch_jobs(query=query, limit=limit)
        self.tracker.log(
            "job_fetcher", "fetch",
            f"Fetched {len(jobs)} job(s)"
            + (f" for query='{query}'" if query else " (default feed)"),
        )

        learned_weights = self.memory.get_learned_weights(user_id)
        results = []

        for job in jobs:
            match = self.matcher.score(resume, job, learned_weights)
            decision = self.decide(match["score"])
            self.tracker.log(
                "resume_matcher", "score",
                f"{job.get('title')} @ {job.get('company')} -> {match['score']}/100",
            )
            self.tracker.log(
                "orchestrator", "decide",
                f"{job.get('title')} @ {job.get('company')} -> {decision}",
            )

            cover_letter = None
            if decision == "APPLY":
                cover_letter = self.writer.write(resume, job, match)
                self.tracker.log(
                    "cover_letter_writer", "generate",
                    f"Drafted cover letter for {job.get('title')} @ {job.get('company')}",
                )

            self.tracker.upsert_application(job, decision, match, cover_letter)
            self.tracker.log(
                "application_tracker", "write",
                f"Recorded {decision} for job {job.get('id')}",
            )

            results.append({
                "job": job,
                "match": match,
                "decision": decision,
                "cover_letter": cover_letter,
            })

        self.tracker.log(
            "orchestrator", "complete",
            f"Run complete: {len(results)} job(s) processed",
        )
        return {"results": results, "count": len(results)}

    # ------------------------------------------------------------------ #
    def submit_feedback(
        self, job_id: str, company: str, action: str, reason: str = "",
        user_id: str = DEFAULT_USER_ID,
    ) -> None:
        """Stores user feedback (e.g. rejecting a suggested job) so future
        runs can adjust scoring - the 'Learn' step of the workflow."""
        self.memory.record_feedback(job_id, company, action, reason, user_id)
        self.tracker.log(
            "memory", "feedback",
            f"Recorded feedback '{action}' for job {job_id} ({company}): {reason}",
        )
        if action in ("reject", "skip"):
            self.tracker.update_status(job_id, "REJECTED_BY_USER")
        elif action == "applied":
            self.tracker.update_status(job_id, "USER_APPLIED")

    def list_applications(self) -> List[Dict]:
        return self.tracker.list_applications()

    def list_activity(self, limit: int = 200) -> List[Dict]:
        return self.tracker.list_activity(limit)
