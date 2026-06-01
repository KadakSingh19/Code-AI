import json
import socket
import urllib.error
import urllib.request


def main() -> None:
    url = "http://127.0.0.1:8000/query"
    payloads = [
        {"repo_id": "class-track-43aba04e88", "query": "hello", "include_graph": False},
        {"repo_id": "class-track-43aba04e88", "query": "what is this project about", "include_graph": False},
    ]

    for i, payload in enumerate(payloads, 1):
        print(f"--- Request {i} ---")
        print("Payload:", json.dumps(payload, ensure_ascii=False))
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as response:
                body = response.read().decode("utf-8", "replace")
                print("HTTP status:", response.status)
                try:
                    print(json.dumps(json.loads(body), ensure_ascii=False))
                except Exception:
                    print(body)
        except urllib.error.HTTPError as err:
            body = err.read().decode("utf-8", "replace")
            print("HTTP status:", err.code)
            try:
                print(json.dumps(json.loads(body), ensure_ascii=False))
            except Exception:
                print(body)
        except (urllib.error.URLError, socket.timeout, ConnectionError) as err:
            print("Server not reachable:", str(err))
            break


if __name__ == "__main__":
    main()
