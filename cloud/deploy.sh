#!/usr/bin/env bash
# Deploys the agent backend to Cloud Run.
#
# This is a TEMPLATE - it is not run automatically by anything in this
# project. Fill in PROJECT_ID/REGION, authenticate with `gcloud auth login`,
# and run it manually once you're ready to deploy for real.
#
# NOTE on storage: this MVP uses SQLite (agent/memory/store.py and
# agent/tools/application_tracker.py) as a Firestore stand-in. SQLite on
# Cloud Run's ephemeral, multi-instance filesystem will NOT persist
# reliably in production - it's fine for the hackathon demo (single
# instance, --min-instances=1 keeps the container warm) but before going
# further, swap MemoryStore/ApplicationTracker for a Firestore client using
# the same method signatures, matching the schema documented in
# docs/ARCHITECTURE.md.

set -euo pipefail

PROJECT_ID="${PROJECT_ID:-your-gcp-project-id}"
REGION="${REGION:-us-central1}"
SERVICE_NAME="${SERVICE_NAME:-job-autopilot-agent}"

echo "==> Building container image"
gcloud builds submit --project "$PROJECT_ID" \
  --tag "gcr.io/$PROJECT_ID/$SERVICE_NAME" \
  --file cloud/Dockerfile .

echo "==> Deploying to Cloud Run"
gcloud run deploy "$SERVICE_NAME" \
  --project "$PROJECT_ID" \
  --region "$REGION" \
  --image "gcr.io/$PROJECT_ID/$SERVICE_NAME" \
  --platform managed \
  --allow-unauthenticated \
  --min-instances=1 \
  --set-env-vars "GEMINI_API_KEY=${GEMINI_API_KEY:-}" \
  --set-env-vars "GEMINI_MODEL=${GEMINI_MODEL:-gemini-1.5-flash}"

echo "==> Done. Fetch the service URL with:"
echo "    gcloud run services describe $SERVICE_NAME --project $PROJECT_ID --region $REGION --format='value(status.url)'"
echo "Update frontend/index.html's API_BASE (window.AUTOPILOT_API_BASE) to that URL."
