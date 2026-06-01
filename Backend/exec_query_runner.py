import json, sys, time, traceback, urllib.request, subprocess, os
from pathlib import Path

BASE = "http://127.0.0.1:8000"
ROOT = Path(__file__).resolve().parent
OUT_LOG = ROOT / "uvicorn.out.log"
ERR_LOG = ROOT / "uvicorn.err.log"

def one_line(s):
    return " ".join(str(s).split())

def tail(path, n=80):
    if not path.exists():
        return []
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except Exception:
        return []
    return lines[-n:]

def poll_health(seconds=120):
    last = None
    end = time.time() + seconds
    while time.time() < end:
        try:
            with urllib.request.urlopen(BASE + "/health", timeout=5) as r:
                if r.getcode() == 200:
                    return
                last = f"status={r.getcode()}"
        except Exception as e:
            last = repr(e)
        time.sleep(1)
    raise RuntimeError(f"health check failed: {last}")

def extract_used_chunks(data):
    if isinstance(data.get("used_chunks"), list):
        return data["used_chunks"]
    if isinstance(data.get("context"), dict) and isinstance(data["context"].get("used_chunks"), list):
        return data["context"]["used_chunks"]
    return []

def post_query(label, q):
    payload = {"repo_id": "class-track-c554eab85a", "query": q, "include_graph": True}
    req = urllib.request.Request(BASE + "/query", data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=360) as r:
        status = r.getcode()
        body = r.read().decode("utf-8", "replace")
    data = json.loads(body)
    used = extract_used_chunks(data)
    paths = []
    for c in used:
        if isinstance(c, dict) and c.get("file_path") is not None:
            paths.append(str(c.get("file_path")))
    answer = data.get("answer") or data.get("response") or data.get("result") or ""
    scope = data.get("query_scope", "none")
    if scope is None:
        scope = "none"
    print(f"RESULT {label}")
    print(f"status={status}")
    print(f"query_scope={scope}")
    print(f"used_chunks_count={len(used)}")
    print(f"used_chunk_paths={'|'.join(paths[:8]) if paths else 'none'}")
    print(f"answer_head={one_line(answer)[:700]}")

proc = None
try:
    for p in (OUT_LOG, ERR_LOG):
        if p.exists():
            p.unlink()
    out_f = OUT_LOG.open("w", encoding="utf-8", errors="replace")
    err_f = ERR_LOG.open("w", encoding="utf-8", errors="replace")
    proc = subprocess.Popen([str(ROOT / "venv" / "Scripts" / "python.exe"), "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", "8000"], cwd=str(ROOT), stdout=out_f, stderr=err_f)
    print(f"Started server PID={proc.pid}")
    poll_health()
    post_query("q1", "how does getResult func works")
    post_query("q2", "explain the whole flow of the backend")
except Exception:
    print("ERROR")
    traceback.print_exc(limit=12)
    if OUT_LOG.exists():
        print("LOG uvicorn.out.log")
        for ln in tail(OUT_LOG, 80):
            print(ln)
    if ERR_LOG.exists():
        print("LOG uvicorn.err.log")
        for ln in tail(ERR_LOG, 120):
            print(ln)
    sys.exit(1)
finally:
    try:
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except Exception:
                proc.kill()
                proc.wait(timeout=5)
            print(f"Stopped server PID={proc.pid}")
        elif proc:
            print(f"Server already exited PID={proc.pid} code={proc.returncode}")
    except Exception:
        pass
