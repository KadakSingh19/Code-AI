import json
import urllib.request


def main() -> None:
    url = "http://127.0.0.1:8000/query"
    repo_id = "class-track-43aba04e88"
    queries = ["hello", "thanks bro", "who are you", "what is this project about"]

    for query in queries:
        payload = json.dumps({"repo_id": repo_id, "query": query, "include_graph": False}).encode("utf-8")
        req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=60) as response:
            body = json.loads(response.read().decode("utf-8", "replace"))
            print("Q:", query)
            print("STATUS:", response.status)
            print(json.dumps({"answer": body.get("answer"), "intent": body.get("intent")}, ensure_ascii=False))
            print("-" * 50)


if __name__ == "__main__":
    main()
