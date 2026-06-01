import json
import urllib.request


URL = "http://127.0.0.1:8000/query"
REPO_ID = "class-track-43aba04e88"
QUERIES = ["hello", "thanks bro", "who are you", "what is this project about"]


def main() -> None:
    for query in QUERIES:
        payload = json.dumps({"repo_id": REPO_ID, "query": query, "include_graph": False}).encode("utf-8")
        req = urllib.request.Request(URL, data=payload, headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=60) as response:
            body = json.loads(response.read().decode("utf-8", "replace"))
            print("Q:", query)
            print("STATUS:", response.status)
            print("INTENT:", body.get("intent", {}).get("primary_intent"))
            print("ANSWER:", body.get("answer"))
            print("=" * 70)


if __name__ == "__main__":
    main()
