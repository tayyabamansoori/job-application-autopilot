# Container image for the Job-Application Autopilot agent backend.
# Build & deploy with cloud/deploy.sh, or manually:
#   gcloud builds submit --tag gcr.io/PROJECT_ID/job-autopilot-agent
#   gcloud run deploy job-autopilot-agent --image gcr.io/PROJECT_ID/job-autopilot-agent

FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt gunicorn

COPY agent/ ./agent/
COPY server.py .

# Cloud Run injects PORT; gunicorn binds to it.
ENV PORT=8080
EXPOSE 8080

CMD exec gunicorn --bind :$PORT --workers 2 --threads 4 --timeout 60 server:app
