from pathlib import Path
from typing import Tuple

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from mvc.controllers.routes import build_router
from mvc.services.groq_client import GroqClient
from mvc.services.repo_registry import RepoRegistry


BASE_DIR = Path(__file__).resolve().parents[1]
def create_app() -> Tuple[FastAPI, RepoRegistry, GroqClient]:
    registry = RepoRegistry(base_cache_dir=str(BASE_DIR / "cache"))
    groq_client = GroqClient()

    app = FastAPI(title="TraceMind", version="2.0")
    app.add_middleware(CORSMiddleware, allow_origins=['http://localhost:5173', 'http://127.0.0.1:5173'], allow_credentials=True, allow_methods=['*'], allow_headers=['*'])
    router = build_router(registry, groq_client)
    app.include_router(router)
    return app, registry, groq_client


app, registry, global_groq = create_app()
router = app.router
