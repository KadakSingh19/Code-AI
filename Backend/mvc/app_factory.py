from pathlib import Path
from typing import Tuple

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from mvc.controllers.routes import build_router
from mvc.services.groq_client import GroqClient
from mvc.services.repo_registry import RepoRegistry


BASE_DIR = Path(__file__).resolve().parents[1]
STATIC_DIR = BASE_DIR / "static"
STATIC_DIR.mkdir(parents=True, exist_ok=True)


def create_app() -> Tuple[FastAPI, RepoRegistry, GroqClient]:
    registry = RepoRegistry(base_cache_dir=str(BASE_DIR / "cache"))
    groq_client = GroqClient()

    app = FastAPI(title="TraceMind", version="2.0")
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    router = build_router(registry, groq_client)
    app.include_router(router)
    return app, registry, groq_client


app, registry, global_groq = create_app()
router = app.router
