#!/usr/bin/env bash
# Sets up Cloud Scheduler to trigger the agent's background run on a
# schedule, matching section 4/5 of the project doc ("Trigger: a scheduled
# event can start a background agent run").
#
# TEMPLATE - fill in values and run manually after cloud/deploy.sh.
#
# Simplest wiring: Cloud Scheduler calls the deployed Cloud Run service's
# POST /api/run endpoint directly on an HTTP job. (A Pub/Sub-fronted
# variant is included below as a comment for when you want fan-out to
# multiple consumers, e.g. also notifying a Slack webhook on each run.)

set -euo pipefail

PROJECT_ID="${PROJECT_ID:-your-gcp-project-id}"
REGION="${REGION:-us-central1}"
SERVICE_URL="${SERVICE_URL:-https://job-autopilot-agent-xxxxxxxx-uc.a.run.app}"
JOB_NAME="${JOB_NAME:-job-autopilot-hourly-scan}"

echo "==> Creating Cloud Scheduler HTTP job (runs hourly)"
gcloud scheduler jobs create http "$JOB_NAME" \
  --project "$PROJECT_ID" \
  --location "$REGION" \
  --schedule "0 * * * *" \
  --uri "$SERVICE_URL/api/run" \
  --http-method POST \
  --headers "Content-Type=application/json" \
  --message-body '{"limit": 10}'

echo "==> Done. List jobs with:"
echo "    gcloud scheduler jobs list --project $PROJECT_ID --location $REGION"

# --- Optional Pub/Sub-fronted variant ---
# gcloud pubsub topics create job-autopilot-trigger --project "$PROJECT_ID"
# gcloud scheduler jobs create pubsub "$JOB_NAME" \
#   --project "$PROJECT_ID" --location "$REGION" \
#   --schedule "0 * * * *" \
#   --topic job-autopilot-trigger \
#   --message-body '{"limit": 10}'
# Then a Pub/Sub push subscription (or a small Cloud Function) forwards the
# message to POST $SERVICE_URL/api/run.
