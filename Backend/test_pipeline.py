import sys

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import json
from pathlib import Path

from dotenv import load_dotenv
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent

load_dotenv(ROOT / ".env")

from mvc.app_factory import app


client = TestClient(app)
failures: list[str] = []


def check(name: str, condition: bool, failure_reason: str) -> None:
    if condition:
        print(f"PASS: {name}")
    else:
        print(f"FAIL: {name} - {failure_reason}")
        failures.append(name)


response = client.get("/health")

print("STATUS:", response.status_code)
try:
    payload = response.json()
except Exception as exc:
    payload = {"error": str(exc)}

print(json.dumps(payload, indent=2, ensure_ascii=False))

check("status code is 200", response.status_code == 200, f"expected 200, got {response.status_code}")
check(
    "health payload has status",
    bool(payload.get("status")),
    "status field is missing",
)
check(
    "health status recognized",
    payload.get("status") in {"ok", "degraded"},
    f"unexpected status: {payload.get('status')}",
)
check(
    "health has details",
    isinstance(payload.get("details"), dict),
    "details missing or invalid",
)

ready_repos = payload.get("details", {}).get("repo_ids", [])
target_repo_id = ready_repos[0] if ready_repos else "class-track-43aba04e88"
query_response = client.post(
    "/query",
    json={"repo_id": target_repo_id, "query": "what is this project about", "include_graph": False},
)

print("QUERY STATUS:", query_response.status_code)
try:
    query_payload = query_response.json()
except Exception as exc:
    query_payload = {"error": str(exc)}

print(json.dumps(query_payload, indent=2, ensure_ascii=False))

check(
    "query status code is 200",
    query_response.status_code == 200,
    f"expected 200, got {query_response.status_code}",
)
check(
    "query answer present",
    bool(query_payload.get("answer") and str(query_payload["answer"]).strip()),
    "answer field is missing or empty",
)
check(
    "query intent present",
    isinstance(query_payload.get("intent"), dict) and bool(query_payload["intent"].get("primary_intent")),
    "intent.primary_intent missing",
)

if failures:
    print("FAIL: one or more assertions failed", ", ".join(failures))
    raise SystemExit(1)

print("PASS: all assertions passed")
