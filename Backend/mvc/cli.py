import argparse
import sys
import os

# Ensure proper import path from cli.py context
# From Backend/mvc/cli.py, need to go up to Backend, then to services
backend_dir = os.path.dirname(os.path.dirname(__file__))
sys.path.insert(0, backend_dir)
print(f"DEBUG: Added to sys.path: {backend_dir}")
print(f"DEBUG: Current sys.path: {sys.path[:3]}")

from mvc.services.ingestion_pipeline import run_pipeline


def run_api(host: str = "127.0.0.1", port: int = 8000, reload: bool = False):
    import uvicorn

    uvicorn.run("main:app", host=host, port=port, reload=reload)


def main_cli() -> None:
    parser = argparse.ArgumentParser(description="TraceMind application")
    parser.add_argument("--repo", required=False, help="GitHub repo URL to ingest")
    parser.add_argument("--cache", default="./cache", help="Cache directory")
    parser.add_argument("--serve-api", action="store_true", help="Run the FastAPI phase 2 server")
    parser.add_argument("--host", default="127.0.0.1", help="Host for the FastAPI server")
    parser.add_argument("--port", type=int, default=8000, help="Port for the FastAPI server")
    parser.add_argument("--reload", action="store_true", help="Enable uvicorn reload mode")
    args = parser.parse_args()

    if args.serve_api:
        run_api(host=args.host, port=args.port, reload=args.reload)
        return

    if not args.repo:
        parser.error("--repo is required unless --serve-api is set")

    run_pipeline(args.repo, cache_dir=args.cache)
