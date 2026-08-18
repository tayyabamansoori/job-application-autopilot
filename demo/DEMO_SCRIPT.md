# Demo Script (~4 minutes)

Matches the plan in the project concept doc, section 9.

## 0:00–0:30 — The problem
"Job hunting means hours spent finding postings, reading descriptions,
deciding fit, writing custom cover letters, and tracking it all in a
spreadsheet. Job-Application Autopilot automates the repetitive parts."

## 0:30–1:00 — What the agent does
"It's not a chatbot - it's an agent. On its own it fetches live job
postings, scores them against your resume, decides APPLY / SKIP / FLAG FOR
REVIEW, drafts a cover letter for the strong matches, and tracks everything
- learning from your feedback over time."

## 1:00–2:30 — Live walkthrough
1. Open the dashboard (`frontend/index.html`). Point out the "backend
   online" status pill.
2. Fill in the resume panel: name, a short skill list, one line of
   experience, minimum salary, remote-only toggle. Click **Save profile**.
3. Click **Run agent now**. Narrate what's streaming into the Activity Log
   panel in real time: fetch → score → decide → (generate cover letter) →
   track, per job.
4. Point at the job feed: an APPLY card (green), a FLAG FOR REVIEW card
   (amber), a SKIP card (slate). Open a cover letter on an APPLY card and
   show it's grounded in the actual matched skills, not generic filler.
5. Click **Not relevant** on a job from a company you don't want. Explain
   this is written to feedback history and will down-weight that company
   next run (the "Learn" step).
6. Scroll the Application Tracker panel to show persisted status/score per
   job.

## 2:30–3:15 — Background / scheduled execution
Show `cloud/scheduler_setup.sh` and explain: in production, Cloud
Scheduler calls the same `POST /api/run` endpoint hourly, so the agent
scans for new jobs without the user opening the dashboard. The activity
log is the same whether triggered by a click or by Cloud Scheduler -
that's the agentic proof, not just a chat UI.

## 3:15–3:45 — Technical proof
Show, briefly:
- `agent/orchestrator.py` - the fetch/score/decide/act/track/learn loop
- `agent/tools/resume_matcher.py` - Gemini-backed when `GEMINI_API_KEY` is
  set, deterministic fallback otherwise (so the demo never breaks on a
  flaky API call)
- `cloud/Dockerfile` + `cloud/deploy.sh` - Cloud Run deployment
- `docs/ARCHITECTURE.md` diagram

## 3:45–4:00 — Recap
"Fetch, score, decide, act, track, learn - all backed by persistent
memory, all running on a schedule, with the user always in control of the
final Submit step. Next up: a real Firestore backend, more job sources,
and richer learning from feedback."

## Pre-demo checklist
- [ ] `python server.py` running, `/api/health` returns `ok`
- [ ] `frontend/index.html` open, status pill shows "backend online"
- [ ] Resume profile pre-saved as a fallback in case live typing eats time
- [ ] If demoing offline / rate-limited: confirm the sample job dataset
      (`agent/data/sample_jobs.json`) is in place - the fetcher falls back
      to it automatically, so the demo never depends on a live API call
      succeeding
