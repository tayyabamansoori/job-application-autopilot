"""
resume_matcher.py
------------------
Scores a job against a user's resume/preferences and returns a structured
match result the orchestrator can turn into a decision.

Two backends:
  1. Gemini (preferred, used automatically if GEMINI_API_KEY is set and the
     `google-generativeai` package is installed) - semantic scoring and
     reasoning over unstructured resume/job text.
  2. Rule-based fallback (always available, zero dependencies/keys) - skill
     keyword overlap + salary/location/remote preference checks. This keeps
     the MVP runnable and demoable with no external services, and matches
     the project's Priority-1 requirement of a working end-to-end flow.

Both backends return the same shape:
    {
        "score": int (0-100),
        "matched_skills": [str],
        "missing_skills": [str],
        "reason": str,
    }
"""

from __future__ import annotations

import os
import re
from typing import Dict, List

_GEMINI_AVAILABLE = False
try:
    import google.generativeai as genai  # type: ignore
    _GEMINI_AVAILABLE = True
except Exception:
    _GEMINI_AVAILABLE = False


class ResumeMatcher:
    def __init__(self):
        self.api_key = os.environ.get("GEMINI_API_KEY")
        self.use_gemini = bool(self.api_key) and _GEMINI_AVAILABLE
        if self.use_gemini:
            genai.configure(api_key=self.api_key)
            self.model = genai.GenerativeModel(
                os.environ.get("GEMINI_MODEL", "gemini-1.5-flash")
            )

    def score(self, resume: Dict, job: Dict, learned_weights: Dict | None = None) -> Dict:
        if self.use_gemini:
            try:
                return self._score_with_gemini(resume, job)
            except Exception:
                # Never let an external API hiccup break the agent loop.
                return self._score_with_rules(resume, job, learned_weights or {})
        return self._score_with_rules(resume, job, learned_weights or {})

    # ------------------------------------------------------------------ #
    # Rule-based fallback
    # ------------------------------------------------------------------ #
    def _score_with_rules(self, resume: Dict, job: Dict, learned_weights: Dict) -> Dict:
        resume_skills = {s.strip().lower() for s in resume.get("skills", [])}
        job_tags = {t.strip().lower() for t in job.get("tags", [])}
        job_text = f"{job.get('title', '')} {job.get('description', '')}".lower()

        # Also credit skills mentioned in the job text but not tagged.
        text_mentioned = {s for s in resume_skills if re.search(rf"\b{re.escape(s)}\b", job_text)}
        matched = sorted(job_tags & resume_skills | text_mentioned)
        missing = sorted(job_tags - resume_skills)

        skill_pool = job_tags or {t.lower() for t in re.findall(r"[A-Za-z][A-Za-z0-9\.\+#]{1,}", job_text)}
        skill_ratio = (len(matched) / len(skill_pool)) if skill_pool else 0.0

        score = 40 + round(skill_ratio * 50)  # base 40, up to +50 for skill overlap

        prefs = resume.get("preferences", {})
        reasons = []

        if prefs.get("remote_only") and job.get("remote") is False:
            score -= 25
            reasons.append("user requires remote but job is on-site")
        elif job.get("remote"):
            score += 5

        min_salary_pref = prefs.get("min_salary")
        job_salary_max = job.get("salary_max")
        if min_salary_pref and job_salary_max:
            if job_salary_max < min_salary_pref:
                score -= 20
                reasons.append(f"salary below preferred minimum (${min_salary_pref:,})")
            else:
                score += 5

        # Apply learned feedback penalties, e.g. company or keyword the user
        # has repeatedly rejected in the past.
        disliked_companies = {c.lower() for c in learned_weights.get("disliked_companies", [])}
        if job.get("company", "").lower() in disliked_companies:
            score -= 15
            reasons.append("company matches a pattern the user has previously skipped")

        score = max(0, min(100, score))

        if not reasons:
            if matched:
                reasons.append(f"strong overlap on {', '.join(matched[:4])}")
            else:
                reasons.append("limited overlap between resume skills and job requirements")

        return {
            "score": score,
            "matched_skills": matched,
            "missing_skills": missing,
            "reason": "; ".join(reasons),
        }

    # ------------------------------------------------------------------ #
    # Gemini-backed scoring (used automatically when GEMINI_API_KEY is set)
    # ------------------------------------------------------------------ #
    def _score_with_gemini(self, resume: Dict, job: Dict) -> Dict:
        prompt = f"""You are a job-matching engine. Compare the resume and job below.
Return ONLY a JSON object with keys: score (0-100 integer), matched_skills
(array of strings), missing_skills (array of strings), reason (one sentence).

RESUME:
skills: {resume.get('skills')}
experience: {resume.get('experience')}
preferences: {resume.get('preferences')}

JOB:
title: {job.get('title')}
company: {job.get('company')}
tags: {job.get('tags')}
description: {job.get('description')}
"""
        response = self.model.generate_content(prompt)
        import json as _json
        text = response.text.strip()
        text = re.sub(r"^```json\s*|\s*```$", "", text.strip())
        return _json.loads(text)
