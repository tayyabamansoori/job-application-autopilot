# Job-Application Autopilot

An autonomous AI agent that helps job seekers discover, evaluate, prepare,
and track job applications — built for the All Things Agentic Hackathon,
Taskmaster Track.

It fetches job postings, scores them against your resume and preferences,
decides **APPLY / SKIP / FLAG FOR REVIEW**, drafts a personalized cover
letter for strong matches, tracks everything, and learns from your
feedback over time. It never auto-submits applications to third-party
sites — an APPLY decision prepares a reviewable application package for
you to submit yourself.

See `docs/ARCHITECTURE.md` for the full design and a workflow diagram, and
`demo/DEMO_SCRIPT.md` for a ~4 minute walkthrough script.

## Quickstart (runs fully locally, no API keys required)

```bash
# 1. Install backend dependencies
pip install -r requirements.txt

# 2. Start the agent API server
python server.py
# -> listening on http://localhost:8080

# 3. Open the dashboard
#    (just open the file directly in a browser, or serve it)
open frontend/index.html
# or: cd frontend && python3 -m http.server 5500   then visit http://localhost:5500
```

Then in the dashboard: fill in the resume panel → **Save profile** →
**Run agent now**. Watch jobs get fetched, scored, decided on, and
(for APPLY) drafted into a cover letter — all logged live in the Activity
Log panel.

By default the app runs with **zero external dependencies**:
- Job data comes from the public Remotive API, and transparently falls
  back to a small bundled sample dataset if that API is unreachable
  (offline dev, rate limits, or a blocked demo network).
- Matching and cover-letter generation use a deterministic rule-based
  engine — no AI API key needed to run the full loop end to end.
- Storage is local SQLite (`agent/data/autopilot.db`), created
  automatically on first run.

## Enabling Gemini (optional)

To use Gemini for semantic matching/reasoning and cover-letter generation
instead of the rule-based fallback:

```bash
pip install google-generativeai
cp .env.example .env   # then set GEMINI_API_KEY
export $(cat .env | xargs)   # or use a proper env loader / your shell profile
python server.py
```

If the key isn't set, or the package isn't installed, or a Gemini call
fails for any reason, the app automatically and silently falls back to the
rule-based engine — the agent loop never crashes because of this.

## Project structure

```
job-application-autopilot/
├── frontend/
│   └── index.html          # React (CDN, no build step) dashboard
├── agent/
│   ├── orchestrator.py     # fetch → score → decide → act → track → learn
│   ├── tools/
│   │   ├── job_fetcher.py
│   │   ├── resume_matcher.py
│   │   ├── cover_letter_writer.py
│   │   └── application_tracker.py
│   ├── memory/
│   │   └── store.py        # resume profile + feedback history
│   └── data/
│       └── sample_jobs.json
├── server.py                # Flask API adapter over the orchestrator
├── cloud/                   # deployment scaffolding (see below)
│   ├── Dockerfile
│   ├── deploy.sh
│   └── scheduler_setup.sh
├── docs/
│   └── ARCHITECTURE.md
├── demo/
│   └── DEMO_SCRIPT.md
├── requirements.txt
└── .env.example
```

## Deploying to Google Cloud

The `cloud/` folder contains templates (not auto-executed):

- `cloud/Dockerfile` — containerizes `server.py` for Cloud Run
- `cloud/deploy.sh` — builds the image and deploys to Cloud Run
- `cloud/scheduler_setup.sh` — wires Cloud Scheduler to call
  `POST /api/run` on a schedule, so the agent scans for new jobs in the
  background without anyone opening the dashboard

**Before deploying for real:** SQLite is used locally as a stand-in for
Firestore. Cloud Run's filesystem is ephemeral and can scale to multiple
instances, so SQLite will not persist reliably in production. Swap
`agent/memory/store.py` and `agent/tools/application_tracker.py` for a
Firestore-backed implementation using the same method signatures — the
schema is documented in `docs/ARCHITECTURE.md`, and nothing else in the
codebase needs to change.

After deploying, point the dashboard at your live backend by setting
`window.AUTOPILOT_API_BASE` before `frontend/index.html`'s script runs
(or just edit the `API_BASE` constant near the top of the script).

## Implementation priorities (as shipped)

- **Priority 1 (done):** resume input, one job API + fallback, agent
  orchestrator, scoring, cover-letter generation, SQLite tracking.
- **Priority 2 (done):** visible tool calls, decisions, and activity log;
  persistent memory with feedback-driven learning.
- **Priority 3 (scaffolded, not deployed):** Cloud Run + Scheduler/Pub-Sub
  templates in `cloud/` — run `deploy.sh` / `scheduler_setup.sh` yourself
  against a real GCP project.
- **Priority 4 (partial):** dashboard UI is built; additional job sources
  and richer learning are natural next steps (see Architecture doc).

## Submission checklist mapping

| Checklist item | Where |
|---|---|
| Project description and feature explanation | This README + `docs/ARCHITECTURE.md` |
| Architecture diagram | `docs/ARCHITECTURE.md` (Mermaid flowchart) |
| ~4-minute demo script | `demo/DEMO_SCRIPT.md` |
| Evidence of agent/model/cloud usage | `agent/orchestrator.py`, `cloud/` |
| README with setup instructions | This file |

Model names, API availability, hackathon requirements, and cloud-service
constraints should be verified against the current official hackathon
rules and documentation before final submission.
