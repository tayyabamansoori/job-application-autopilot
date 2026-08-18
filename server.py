"""
server.py
---------
Thin Flask adapter around agent.orchestrator.Orchestrator.

Run locally:
    pip install -r requirements.txt
    python server.py
Then open frontend/index.html in a browser (it talks to http://localhost:8080).

In production this same set of endpoints (especially POST /api/run) is what
Cloud Scheduler + Pub/Sub would invoke on a schedule - see cloud/ for the
deployment scaffolding.
"""

from __future__ import annotations

import os

from flask import Flask, jsonify, request
from flask.json.provider import DefaultJSONProvider

from agent.orchestrator import Orchestrator
from agent.memory.store import DEFAULT_USER_ID
from agent.tools.resume_parser import parse_resume_file, ResumeParseError

app = Flask(__name__)
orchestrator = Orchestrator()


def _cors(resp):
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
    resp.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return resp


@app.after_request
def add_cors_headers(resp):
    return _cors(resp)


@app.route("/api/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"})


@app.route("/api/resume", methods=["POST", "OPTIONS"])
def save_resume():
    if request.method == "OPTIONS":
        return _cors(app.make_default_options_response())
    data = request.get_json(force=True, silent=True) or {}
    required_shape = {
        "name": data.get("name", ""),
        "skills": data.get("skills", []),
        "experience": data.get("experience", ""),
        "preferences": data.get("preferences", {}),
    }
    orchestrator.memory.save_resume(required_shape, DEFAULT_USER_ID)
    orchestrator.tracker.log("api", "resume_saved", f"Resume saved for {required_shape['name'] or 'user'}")
    return jsonify({"status": "saved", "resume": required_shape})


@app.route("/api/resume", methods=["GET"])
def get_resume():
    resume = orchestrator.memory.get_resume(DEFAULT_USER_ID)
    return jsonify({"resume": resume})


@app.route("/api/resume/upload", methods=["POST", "OPTIONS"])
def upload_resume():
    if request.method == "OPTIONS":
        return _cors(app.make_default_options_response())
    if "file" not in request.files:
        return jsonify({"error": "No file uploaded (expected form field 'file')"}), 400
    file = request.files["file"]
    if not file.filename:
        return jsonify({"error": "No file selected"}), 400
    try:
        parsed = parse_resume_file(file.filename, file.read())
    except ResumeParseError as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        return jsonify({"error": f"Could not parse resume: {e}"}), 400

    orchestrator.tracker.log(
        "api", "resume_upload",
        f"Parsed resume file '{file.filename}', found {len(parsed['skills'])} known skill(s)",
    )
    return jsonify({
        "experience": parsed["experience"],
        "skills": parsed["skills"],
    })


@app.route("/api/run", methods=["POST", "OPTIONS"])
def run_agent():
    if request.method == "OPTIONS":
        return _cors(app.make_default_options_response())
    data = request.get_json(force=True, silent=True) or {}
    query = data.get("query")
    limit = int(data.get("limit", 8))
    result = orchestrator.run(query=query, limit=limit)
    status_code = 400 if "error" in result else 200
    return jsonify(result), status_code


@app.route("/api/applications", methods=["GET"])
def get_applications():
    return jsonify({"applications": orchestrator.list_applications()})


@app.route("/api/activity-log", methods=["GET"])
def get_activity_log():
    limit = int(request.args.get("limit", 200))
    return jsonify({"activity": orchestrator.list_activity(limit)})


@app.route("/api/feedback", methods=["POST", "OPTIONS"])
def post_feedback():
    if request.method == "OPTIONS":
        return _cors(app.make_default_options_response())
    data = request.get_json(force=True, silent=True) or {}
    job_id = data.get("jobId")
    company = data.get("company", "")
    action = data.get("action")
    reason = data.get("reason", "")
    if not job_id or not action:
        return jsonify({"error": "jobId and action are required"}), 400
    orchestrator.submit_feedback(job_id, company, action, reason)
    return jsonify({"status": "recorded"})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port, debug=True)
