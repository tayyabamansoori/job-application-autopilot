"""
job_fetcher.py
--------------
Tool the agent uses to discover job postings.

Design notes (see docs/ARCHITECTURE.md):
- Sources: three free, keyless public job APIs are queried and merged -
  Remotive, RemoteOK, and Arbeitnow. No job websites are scraped.
- LinkedIn and Indeed do not offer a free public job-search API (their
  data requires a paid partner/publisher agreement), so this tool does not
  pull job listings from them. Instead, every normalized job carries
  ready-made LinkedIn/Indeed *search* links (see external_search_links) so
  the user can jump straight to that platform's own search results for the
  same role - a legitimate deep link, not a scrape.
- If none of the live APIs are reachable (offline dev, rate limit, blocked
  network), the fetcher transparently falls back to a small local sample
  dataset so the rest of the agent pipeline can still be demoed/tested
  end-to-end.
- If a user supplies a direct job-posting link, `fetch_from_url` performs a
  best-effort fetch of that single page (subject to the source's own access
  rules) rather than treating it as a general scraping tool.
"""

from __future__ import annotations

import json
import os
import urllib.parse
from typing import List, Dict, Optional

import requests

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_SAMPLE_JOBS_PATH = os.path.join(_THIS_DIR, "..", "data", "sample_jobs.json")

REMOTIVE_API_URL = "https://remotive.com/api/remote-jobs"
REMOTEOK_API_URL = "https://remoteok.com/api"
ARBEITNOW_API_URL = "https://www.arbeitnow.com/api/job-board-api"

_HEADERS = {"User-Agent": "JobApplicationAutopilot/1.0 (hackathon demo; contact: n/a)"}


def external_search_links(title: str, company: str) -> Dict[str, str]:
    """Legitimate search-page deep links for platforms with no free API."""
    q = urllib.parse.quote(f"{title or ''} {company or ''}".strip())
    return {
        "linkedin": f"https://www.linkedin.com/jobs/search/?keywords={q}",
        "indeed": f"https://www.indeed.com/jobs?q={q}",
        "google": f"https://www.google.com/search?q={urllib.parse.quote((title or '') + ' ' + (company or '') + ' jobs')}",
    }


class JobFetcher:
    """Fetches job postings from several permitted public APIs, with a local fallback."""

    def __init__(self, timeout_seconds: float = 6.0):
        self.timeout_seconds = timeout_seconds

    def fetch_jobs(self, query: Optional[str] = None, limit: int = 20) -> List[Dict]:
        """Returns a normalized, de-duplicated list of job postings pooled
        from every reachable source. Falls back to bundled sample data
        (source="sample") only if every live source fails."""
        per_source_limit = max(limit, 10)
        collected: List[Dict] = []

        for fetch_fn in (self._fetch_remotive, self._fetch_remoteok, self._fetch_arbeitnow):
            try:
                collected.extend(fetch_fn(query, per_source_limit))
            except Exception:
                continue  # one source failing shouldn't break the others

        if not collected:
            return self._load_sample_jobs(limit)

        seen = set()
        deduped = []
        for job in collected:
            key = (job.get("title", "").strip().lower(), job.get("company", "").strip().lower())
            if key in seen:
                continue
            seen.add(key)
            deduped.append(job)

        return deduped[:limit]

    def fetch_from_url(self, url: str) -> Optional[Dict]:
        """Best-effort fetch of a single job posting the user explicitly supplied.

        This does not perform general web scraping; it only fetches a single
        page the user has pointed the agent at, and is subject to that
        source's own access rules (robots.txt, ToS).
        """
        try:
            resp = requests.get(url, timeout=self.timeout_seconds, headers=_HEADERS)
            resp.raise_for_status()
            return {
                "id": f"url-{abs(hash(url))}",
                "title": "Unknown (from URL)",
                "company": "Unknown",
                "location": "Unknown",
                "remote": None,
                "salary_min": None,
                "salary_max": None,
                "tags": [],
                "description": resp.text[:5000],
                "url": url,
                "posted_at": None,
                "source": "user_url",
                "source_label": "Direct link",
            }
        except Exception:
            return None

    # ------------------------------------------------------------------ #
    # Source: Remotive
    # ------------------------------------------------------------------ #
    def _fetch_remotive(self, query: Optional[str], limit: int) -> List[Dict]:
        params = {}
        if query:
            params["search"] = query
        resp = requests.get(REMOTIVE_API_URL, params=params, timeout=self.timeout_seconds, headers=_HEADERS)
        resp.raise_for_status()
        data = resp.json()
        jobs = data.get("jobs", [])[:limit]
        return [self._normalize_remotive(job) for job in jobs]

    @staticmethod
    def _normalize_remotive(job: Dict) -> Dict:
        title = job.get("title")
        company = job.get("company_name")
        return {
            "id": f"remotive-{job.get('id')}",
            "title": title,
            "company": company,
            "location": job.get("candidate_required_location") or "Remote",
            "remote": True,
            "salary_min": None,
            "salary_max": None,
            "salary_text": (job.get("salary") or "").strip() or None,
            "tags": job.get("tags", []),
            "description": (job.get("description") or "")[:3000],
            "url": job.get("url"),
            "posted_at": job.get("publication_date"),
            "source": "remotive_api",
            "source_label": "Remotive",
            "external_search_links": external_search_links(title, company),
        }

    # ------------------------------------------------------------------ #
    # Source: RemoteOK
    # ------------------------------------------------------------------ #
    def _fetch_remoteok(self, query: Optional[str], limit: int) -> List[Dict]:
        resp = requests.get(REMOTEOK_API_URL, timeout=self.timeout_seconds, headers=_HEADERS)
        resp.raise_for_status()
        data = resp.json()
        # RemoteOK's first array element is a legal/metadata notice, not a job.
        jobs = [j for j in data if isinstance(j, dict) and j.get("id")]
        if query:
            q = query.lower()
            jobs = [
                j for j in jobs
                if q in (j.get("position", "") or "").lower()
                or q in (j.get("company", "") or "").lower()
                or any(q in str(t).lower() for t in j.get("tags", []))
            ]
        return [self._normalize_remoteok(job) for job in jobs[:limit]]

    @staticmethod
    def _normalize_remoteok(job: Dict) -> Dict:
        title = job.get("position") or job.get("slug", "").replace("-", " ").title()
        company = job.get("company")
        return {
            "id": f"remoteok-{job.get('id')}",
            "title": title,
            "company": company,
            "location": job.get("location") or "Remote",
            "remote": True,
            "salary_min": job.get("salary_min"),
            "salary_max": job.get("salary_max"),
            "tags": job.get("tags", []),
            "description": (job.get("description") or "")[:3000],
            "url": job.get("url") or (f"https://remoteok.com/{job.get('slug')}" if job.get("slug") else None),
            "posted_at": job.get("date"),
            "source": "remoteok_api",
            "source_label": "RemoteOK",
            "external_search_links": external_search_links(title, company),
        }

    # ------------------------------------------------------------------ #
    # Source: Arbeitnow
    # ------------------------------------------------------------------ #
    def _fetch_arbeitnow(self, query: Optional[str], limit: int) -> List[Dict]:
        resp = requests.get(ARBEITNOW_API_URL, timeout=self.timeout_seconds, headers=_HEADERS)
        resp.raise_for_status()
        data = resp.json()
        jobs = data.get("data", [])
        if query:
            q = query.lower()
            jobs = [
                j for j in jobs
                if q in (j.get("title", "") or "").lower()
                or q in (j.get("company_name", "") or "").lower()
                or any(q in str(t).lower() for t in j.get("tags", []))
            ]
        return [self._normalize_arbeitnow(job) for job in jobs[:limit]]

    @staticmethod
    def _normalize_arbeitnow(job: Dict) -> Dict:
        title = job.get("title")
        company = job.get("company_name")
        return {
            "id": f"arbeitnow-{job.get('slug')}",
            "title": title,
            "company": company,
            "location": job.get("location") or ("Remote" if job.get("remote") else "Unspecified"),
            "remote": bool(job.get("remote")),
            "salary_min": None,
            "salary_max": None,
            "tags": job.get("tags", []),
            "description": (job.get("description") or "")[:3000],
            "url": job.get("url"),
            "posted_at": job.get("created_at"),
            "source": "arbeitnow_api",
            "source_label": "Arbeitnow",
            "external_search_links": external_search_links(title, company),
        }

    # ------------------------------------------------------------------ #
    # Fallback: bundled sample data
    # ------------------------------------------------------------------ #
    def _load_sample_jobs(self, limit: int) -> List[Dict]:
        with open(_SAMPLE_JOBS_PATH, "r", encoding="utf-8") as f:
            jobs = json.load(f)
        for job in jobs:
            job["source"] = "sample"
            job["source_label"] = "Sample data"
            job["external_search_links"] = external_search_links(job.get("title"), job.get("company"))
        return jobs[:limit]
