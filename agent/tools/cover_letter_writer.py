"""
cover_letter_writer.py
-----------------------
Generates a personalized cover-letter draft for APPLY-decision jobs.

To avoid the "generic cover letters" risk called out in the project doc,
every draft is grounded in the actual matched_skills for that job rather
than generic boilerplate - both in the Gemini prompt and in the rule-based
fallback template.
"""

from __future__ import annotations

import os
import re
from typing import Dict

_GEMINI_AVAILABLE = False
try:
    import google.generativeai as genai  # type: ignore
    _GEMINI_AVAILABLE = True
except Exception:
    _GEMINI_AVAILABLE = False


class CoverLetterWriter:
    def __init__(self):
        self.api_key = os.environ.get("GEMINI_API_KEY")
        self.use_gemini = bool(self.api_key) and _GEMINI_AVAILABLE
        if self.use_gemini:
            genai.configure(api_key=self.api_key)
            self.model = genai.GenerativeModel(
                os.environ.get("GEMINI_MODEL", "gemini-1.5-flash")
            )

    def write(self, resume: Dict, job: Dict, match: Dict) -> str:
        if self.use_gemini:
            try:
                return self._write_with_gemini(resume, job, match)
            except Exception:
                return self._write_with_template(resume, job, match)
        return self._write_with_template(resume, job, match)

    def _write_with_template(self, resume: Dict, job: Dict, match: Dict) -> str:
        name = resume.get("name", "Applicant")
        matched = match.get("matched_skills") or resume.get("skills", [])[:3]
        matched_str = ", ".join(matched[:4]) if matched else "relevant hands-on experience"
        experience = resume.get("experience", "").strip()
        experience_line = (
            f" In my current/most recent work, {experience}" if experience else ""
        )

        return (
            f"Dear {job.get('company', 'Hiring')} Hiring Team,\n\n"
            f"I'm writing to apply for the {job.get('title')} role. My background in "
            f"{matched_str} lines up closely with what you've described in the posting, "
            f"and I'd welcome the chance to bring that experience to your team."
            f"{experience_line}\n\n"
            f"I'm particularly drawn to this role at {job.get('company')} because of the "
            f"chance to work on {job.get('title', 'this kind of').lower()} problems day to day. "
            f"I've attached my resume with more detail on {matched_str}, and I'd welcome the "
            f"opportunity to discuss how I can contribute.\n\n"
            f"Thank you for your time and consideration.\n\n"
            f"Sincerely,\n{name}"
        )

    def _write_with_gemini(self, resume: Dict, job: Dict, match: Dict) -> str:
        prompt = f"""Write a concise, specific, non-generic cover letter (under 250 words).
Ground every claim in the resume evidence and matched skills provided below -
do not invent experience the resume does not support.

RESUME:
name: {resume.get('name')}
skills: {resume.get('skills')}
experience: {resume.get('experience')}

JOB:
title: {job.get('title')}
company: {job.get('company')}
description: {job.get('description')}

MATCH:
matched_skills: {match.get('matched_skills')}
reason: {match.get('reason')}

Return only the letter text, no preamble.
"""
        response = self.model.generate_content(prompt)
        return response.text.strip()
