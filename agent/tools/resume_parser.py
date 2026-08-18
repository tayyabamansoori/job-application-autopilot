"""
resume_parser.py
------------------
Extracts plain text from an uploaded resume file (.pdf, .docx, .txt) and
does a lightweight keyword pass to pre-fill a skills list. The user still
reviews/edits the result in the UI before saving - this is a convenience
prefill, not a guarantee of accuracy.
"""

from __future__ import annotations

import io
import re
from typing import Dict, List

# Common skills/tools to look for in resume text. Extend freely.
KNOWN_SKILLS = [
    "React", "JavaScript", "TypeScript", "Next.js", "Node.js", "HTML", "CSS",
    "Python", "Flask", "Django", "FastAPI", "Java", "C++", "C#", "Go", "Rust",
    "SQL", "PostgreSQL", "MySQL", "MongoDB", "Firestore", "Redis",
    "AWS", "GCP", "Azure", "Docker", "Kubernetes", "Terraform", "CI/CD",
    "REST APIs", "GraphQL", "gRPC",
    "Machine Learning", "PyTorch", "TensorFlow", "MLOps", "Pandas", "NumPy",
    "Excel", "Data Entry", "Tableau", "Power BI",
    "Git", "Linux", "Agile", "Scrum",
]


class ResumeParseError(Exception):
    pass


def extract_text(filename: str, file_bytes: bytes) -> str:
    """Dispatches to the right extractor based on file extension."""
    lower = filename.lower()
    if lower.endswith(".txt"):
        return file_bytes.decode("utf-8", errors="ignore")
    if lower.endswith(".pdf"):
        return _extract_pdf(file_bytes)
    if lower.endswith(".docx"):
        return _extract_docx(file_bytes)
    raise ResumeParseError(
        "Unsupported file type. Please upload a .pdf, .docx, or .txt resume."
    )


def _extract_pdf(file_bytes: bytes) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as e:
        raise ResumeParseError(
            "PDF support needs the 'pypdf' package. Run: pip install pypdf"
        ) from e
    reader = PdfReader(io.BytesIO(file_bytes))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def _extract_docx(file_bytes: bytes) -> str:
    try:
        import docx  # python-docx
    except ImportError as e:
        raise ResumeParseError(
            "DOCX support needs the 'python-docx' package. Run: pip install python-docx"
        ) from e
    document = docx.Document(io.BytesIO(file_bytes))
    return "\n".join(p.text for p in document.paragraphs)


def guess_skills(text: str) -> List[str]:
    found = []
    for skill in KNOWN_SKILLS:
        if re.search(rf"\b{re.escape(skill)}\b", text, flags=re.IGNORECASE):
            found.append(skill)
    return found


def parse_resume_file(filename: str, file_bytes: bytes) -> Dict:
    text = extract_text(filename, file_bytes)
    text = text.strip()
    if not text:
        raise ResumeParseError(
            "Couldn't read any text from that file - it may be a scanned/image-only PDF."
        )
    skills = guess_skills(text)
    # Trim to a reasonable "experience summary" length; user can edit freely.
    experience = text[:2000]
    return {"experience": experience, "skills": skills, "raw_text": text}
