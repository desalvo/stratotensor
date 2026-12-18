#!/usr/bin/env python3
"""UAHP structural checks; no network, release or readiness assertions."""
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / ".handoff"
def require(condition, message):
    if not condition:
        raise ValueError(message)
def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))
def ref_path(value):
    require(isinstance(value, str) and value, "Invalid referenced path")
    path = (ROOT / value).resolve()
    require(path.is_relative_to(ROOT) and path.exists(), "Missing or unsafe reference: " + value)
def validate():
    for path in ["AGENTS.md", "CLAUDE.md", "HANDOFF.md", "AI_RESUME_PROMPTS.md", ".handoff/PROTOCOL.md", ".handoff/state.schema.json"]:
        ref_path(path)
    state = read_json(BASE / "state.json")
    schema = read_json(BASE / "state.schema.json")
    require(set(schema["required"]).issubset(state), "Missing required state fields")
    require(state["schema_version"] == "1.0", "Unsupported protocol version")
    require(bool(re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", state["repository"])), "Invalid repository")
    require(isinstance(state["work_branch"], str) and bool(state["work_branch"].strip()), "Missing work branch")
    require(state["status"] in ["active", "source_import_pending"], "Invalid status")
    require(isinstance(state["updated_at"], str) and bool(state["updated_at"]), "Missing timestamp")
    require(isinstance(state["last_agent"], str) and bool(state["last_agent"]), "Missing agent")
    require(isinstance(state["summary"], str) and bool(state["summary"]), "Missing summary")
    require(isinstance(state["ci_status"], str) and bool(state["ci_status"]), "Missing CI status")
    require(isinstance(state["evidence"], list) and all(isinstance(x, str) for x in state["evidence"]), "Invalid evidence")
    sha = state["baseline_source_commit"]
    if sha is not None:
        require(bool(re.fullmatch(r"[0-9a-f]{40}", sha)), "Invalid source SHA")
        result = subprocess.run(["git", "merge-base", "--is-ancestor", sha, "HEAD"], cwd=ROOT, capture_output=True)
        require(result.returncode == 0, "Source baseline is not an ancestor (fetch full history)")
    else:
        require(state["status"] == "source_import_pending", "Missing source baseline")
    p = state["progress_percent"]
    require(p is None or (type(p) in (float, int) and 0 <= p <= 100), "Invalid progress")
    require(isinstance(state["progress_basis"], str) and bool(state["progress_basis"]), "Missing progress basis")
    require(re.fullmatch(r"[A-Za-z0-9._-]+\.md", state["library_backup_filename"]) is not None, "Invalid backup filename")
    require(isinstance(state["detail_paths"], list), "Invalid detail paths")
    for path in state["detail_paths"]:
        ref_path(path)
    tasks = read_json(BASE / "tasks.json")
    require(isinstance(tasks, list), "Tasks must be an array")
    ids = set()
    for task in tasks:
        require(isinstance(task["id"], str) and task["id"] and task["id"] not in ids, "Duplicate/missing task ID")
        ids.add(task["id"])
        require(task["status"] in ["pending", "in_progress", "blocked", "done"], "Invalid task status")
        require(isinstance(task["title"], str) and task["title"], "Missing task title")
        require(isinstance(task["evidence"], list), "Missing task evidence")
        require(task["status"] != "done" or bool(task["evidence"]), "Done task requires evidence")
    events = [json.loads(line) for line in (BASE / "history.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    require(bool(events), "History is empty")
    require(len({e["id"] for e in events}) == len(events), "Duplicate event IDs")
    require(all(e["repository"] == state["repository"] for e in events), "Mixed repository history")
    require(all(e.get("agent") and e.get("at") and e.get("summary") for e in events), "Incomplete event")
    require(events[-1]["baseline_source_commit"] == sha, "History and state baseline mismatch")
    print("UAHP structure: PASS (not an application/CI/release certification)")
if __name__ == "__main__":
    try:
        validate()
    except (ValueError, KeyError, TypeError, OSError) as exc:
        raise SystemExit("UAHP validation failed: " + str(exc))
