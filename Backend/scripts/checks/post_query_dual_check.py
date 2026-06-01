import json
import urllib.error
import urllib.request

URL = "http://127.0.0.1:8000/query"


def main() -> None:
    payloads = [
        {
            "repo_id": "class-track-43aba04e88",
            "query": "what is this project about",
            "include_graph": False,
        },
        {
            "repo_id": "fastapi-248c26c0c2",
            "query": "what is this project about",
            "include_graph": False,
        },
    ]

    for payload in payloads:
        print(f"repo_id={payload['repo_id']}")
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            URL,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req) as response:
                body = response.read().decode("utf-8", "replace")
                print(f"HTTP status: {response.status}")
                try:
                    parsed = json.loads(body)
                    print(json.dumps(parsed, ensure_ascii=False))
                except Exception:
                    print(body)
        except urllib.error.HTTPError as err:
            body = err.read().decode("utf-8", "replace")
            print(f"HTTP status: {err.code}")
            try:
                parsed = json.loads(body)
                print(json.dumps(parsed, ensure_ascii=False))
            except Exception:
                print(body)
        print("-" * 60)


if __name__ == "__main__":
    main()
