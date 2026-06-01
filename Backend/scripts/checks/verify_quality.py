import json
import urllib.request


def main() -> None:
    url = "http://127.0.0.1:8000/query"
    queries = ["hello", "what is this project about"]

    for i, query in enumerate(queries, 1):
        payload = json.dumps(
            {
                "repo_id": "class-track-43aba04e88",
                "query": query,
                "include_graph": False,
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=30) as response:
            body = response.read().decode("utf-8", "replace")
            print(f"QUERY{i}")
            print(body)


if __name__ == "__main__":
    main()
