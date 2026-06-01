import json
import sys
import urllib.request
import urllib.error

url = "http://127.0.0.1:8000/query"
queries = [
    "how does getResult func works",
    "explain the whole flow of the backend",
]

for i, q in enumerate(queries, 1):
    payload = json.dumps({
        "repo_id": "class-track-c554eab85a",
        "query": q,
        "include_graph": True,
    }).encode("utf-8")
    req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")

    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            status = r.status
            raw = r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace") if hasattr(e, "read") else ""
        print(f"ERROR: HTTPError query {i}: {e}")
        if body:
            print(body)
        sys.exit(1)
    except Exception as e:
        print(f"ERROR: request failed query {i}: {e}")
        sys.exit(1)

    try:
        obj = json.loads(raw)
    except Exception as e:
        print(f"ERROR: JSON parse failed query {i}: {e}")
        print(raw[:1000])
        sys.exit(1)

    used = obj.get("used_chunks")
    if not isinstance(used, list):
        used = []

    used_count = obj.get("used_chunks_count")
    if used_count is None:
        used_count = len(used)

    paths = []
    for ch in used:
        if isinstance(ch, dict):
            p = ch.get("file_path") or ch.get("path") or ch.get("source") or ch.get("filepath")
            if p:
                paths.append(p)

    ans = obj.get("answer")
    if not isinstance(ans, str):
        ans = str(ans) if ans is not None else ""
    ans = ans.replace("\n", " ")

    qscope = obj.get("query_scope")
    if qscope is None:
        qscope = "<absent>"

    print(f"Q{i} status: {status}")
    print(f"Q{i} query_scope: {qscope}")
    print(f"Q{i} used_chunks_count: {used_count}")
    print(f"Q{i} first_8_paths: {paths[:8]}")
    print(f"Q{i} answer_500: {ans[:500]}")
