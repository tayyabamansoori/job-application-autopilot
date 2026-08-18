# Architecture

## Overview

Job-Application Autopilot is an autonomous agent, not a chatbot: it fetches
external data, evaluates it against user context, chooses an action,
generates an artifact, writes persistent state, and uses past feedback in
future decisions.

```mermaid
flowchart TD
    subgraph Trigger
        A1[Cloud Scheduler\n"cron: hourly"] -->|POST /api/run| A2
        A0[User clicks\n"Run Agent"] -->|POST /api/run| A2
    end

    A2[Orchestrator.run] --> B[JobFetcher\nfetch_jobs]
    B -->|public job API\nfallback: sample data| C[Normalized job list]

    C --> D[ResumeMatcher.score]
    D -->|Gemini if configured,\notherwise rule-based| E{Decision}

    E -->|score >= 75| F[APPLY]
    E -->|50-74| G[FLAG FOR REVIEW]
    E -->|< 50| H[SKIP]

    F --> I[CoverLetterWriter.write]
    I --> J[ApplicationTracker.upsert_application]
    G --> J
    H --> J

    J --> K[(SQLite\nFirestore stand-in)]
    A2 --> L[ApplicationTracker.log]
    L --> K

    M[User feedback\napply / reject] -->|POST /api/feedback| N[MemoryStore.record_feedback]
    N --> K
    N --> O[get_learned_weights]
    O -.influences future runs.-> D

    K --> P[React dashboard\nfrontend/index.html]
```

## Components

| Component | File | Responsibility |
|---|---|---|
| Orchestrator | `agent/orchestrator.py` | Runs the trigger → fetch → score → decide → act → track → learn loop |
| Job Fetcher | `agent/tools/job_fetcher.py` | Pulls postings from three free public job APIs (Remotive, RemoteOK, Arbeitnow), de-duplicates and merges them, falls back to bundled sample data if all are unreachable; builds LinkedIn/Indeed/Google search deep-links per job |
| Resume Matcher | `agent/tools/resume_matcher.py` | Scores a job against the resume/preferences; Gemini-backed if `GEMINI_API_KEY` is set, otherwise a deterministic rule-based scorer |
| Cover Letter Writer | `agent/tools/cover_letter_writer.py` | Drafts a personalized cover letter for APPLY decisions, grounded in the actual matched skills |
| Application Tracker | `agent/tools/application_tracker.py` | Persists applications (status/score/cover letter/follow-up) and the agent activity log |
| Memory Store | `agent/memory/store.py` | Persists the resume profile and feedback history; derives learned weights (e.g. down-weighting a repeatedly-rejected company) |
| API server | `server.py` | Thin Flask adapter exposing the orchestrator over HTTP for the dashboard (and for Cloud Scheduler in production) |
| Dashboard | `frontend/index.html` | Resume input, live job feed with decisions, cover letter viewer, activity log, application tracker |

## Why SQLite instead of Firestore in the MVP

The persistent-memory schema in the project doc:

```
users/{userId}
    resume: {skills, experience, preferences}
    feedback_history: [{jobId, action, reason}]

applications/{jobId}
    status
    score
    coverLetter
    appliedAt
    followUpDate
```

...is implemented here with SQLite, using the same shape, so the project
runs completely locally with zero cloud setup. `MemoryStore` and
`ApplicationTracker` are the only two modules that touch the database - to
move to Firestore, reimplement their public methods against the Firestore
client using the same schema and the rest of the agent (orchestrator, API,
frontend) does not need to change.

## Why a rule-based fallback for matching/cover letters

Both `ResumeMatcher` and `CoverLetterWriter` check for `GEMINI_API_KEY` at
startup. If it's missing (or the `google-generativeai` package isn't
installed, or a Gemini call throws), they transparently fall back to a
deterministic, dependency-free implementation. This means:

- The MVP is demoable and testable with no API keys and no network access.
- A flaky external API call during a live demo degrades gracefully instead
  of crashing the agent loop.

## Scope boundary

The agent never submits applications to third-party sites. An `APPLY`
decision produces an application package (job, reasoning, cover letter)
for the user to review and submit themselves - this avoids building
browser automation against external, frequently-changing application
systems, which the project doc explicitly calls out as a scope risk.

## Why LinkedIn/Indeed aren't fetched directly

LinkedIn and Indeed do not offer a free public API for general job search -
both require a paid partner/publisher agreement, and scraping their pages
would violate their Terms of Service. Rather than fetch listings from them,
every job the agent finds (from Remotive/RemoteOK/Arbeitnow) is paired with
a ready-made **search-page deep link** for LinkedIn and Indeed
(`agent/tools/job_fetcher.py::external_search_links`), so the user can jump
to that platform's own search results for the same role with one click.
This keeps the agent's data sourcing fully within permitted-API bounds
while still surfacing the familiar platforms in the UI.
