import json
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8000"


def do_get(path):
    url = BASE + path
    try:
        with urllib.request.urlopen(url) as response:
            body = response.read()
            return ("ok", response.status, response.geturl(), body)
    except urllib.error.HTTPError as err:
        body = err.read()
        return ("http_error", err.code, getattr(err, "url", url), body)
    except Exception as err:
        return ("error", None, url, str(err).encode("utf-8", "replace"))


def main() -> None:
    kind, status, url, body = do_get("/health")
    if kind == "ok":
        print(f"GET /health -> {status}")
    elif kind == "http_error":
        print(f"GET /health -> {status}")
    else:
        print(f"GET /health -> error={body.decode('utf-8','replace')}")

    kind, status, url, body = do_get("/")
    if kind in ("ok", "http_error"):
        print(f"GET / -> status={status} final_url={url}")
    else:
        print(f"GET / -> error={body.decode('utf-8','replace')}")

    kind, status, url, body = do_get("/static/index.html")
    if kind in ("ok", "http_error"):
        print(f"GET /static/index.html -> status={status} bytes={len(body)}")
    else:
        print(f"GET /static/index.html -> error={body.decode('utf-8','replace')}")

    payload = json.dumps(
        {
            "repo_id": "fastapi-248c26c0c2",
            "query": "how does graph traversal work",
            "include_graph": False,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        BASE + "/query",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req) as response:
            text = response.read().decode("utf-8", "replace")
            print(f"POST /query -> {response.status} bytes={len(text.encode('utf-8'))}")
            print(text[:500])
    except urllib.error.HTTPError as err:
        text = err.read().decode("utf-8", "replace")
        print(f"POST /query -> {err.code} bytes={len(text.encode('utf-8'))}")
        print(text[:500])
    except Exception as err:
        print(f"POST /query -> error={err}")


if __name__ == "__main__":
    main()
