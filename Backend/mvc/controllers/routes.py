from typing import Any, Dict

from fastapi import APIRouter, HTTPException
from fastapi.responses import RedirectResponse

from mvc.schemas import (
    HealthResponse,
    IngestRequest,
    IngestResponse,
    QueryRequest,
    QueryResponse,
)
from mvc.services.groq_client import GroqClient
from mvc.services.repo_registry import RepoRegistry


def build_router(registry: RepoRegistry, groq_client: GroqClient) -> APIRouter:
    router = APIRouter()

    @router.get("/", include_in_schema=False)
    async def root_redirect() -> RedirectResponse:
        return RedirectResponse(url="/static/index.html")

    @router.get("/frontend", include_in_schema=False)
    async def frontend_redirect() -> RedirectResponse:
        return RedirectResponse(url="/static/index.html")

    @router.post("/ingest", response_model=IngestResponse)
    async def ingest_repo(request: IngestRequest) -> IngestResponse:
        return registry.ingest(request.github_url, branch=request.branch or "main")

    @router.post("/query", response_model=QueryResponse)
    async def query_repo(request: QueryRequest) -> QueryResponse:
        if not request.query.strip():
            raise HTTPException(status_code=400, detail="query field is required and cannot be empty")
        engine = registry.get_engine(request.repo_id)
        return engine.answer(request.query, include_graph=request.include_graph)

    @router.get("/health", response_model=HealthResponse)
    async def health() -> HealthResponse:
        return registry.health(groq_client)

    @router.get("/debug/groq")
    async def debug_groq() -> Dict[str, Any]:
        groq = GroqClient()
        if not groq.available:
            return {
                "status": "unavailable",
                "reason": "GROQ_API_KEY is missing or groq package is not installed",
                "api_key_set": False,
                "fix": "Set GROQ_API_KEY in your .env file and restart the server",
            }

        test_result = groq.chat(
            model=groq.main_model,
            system_prompt="You are a helpful assistant.",
            user_prompt="Reply with exactly: 'Groq is working correctly.'",
            temperature=0.0,
        )

        return {
            "status": "ok" if test_result else "failed",
            "model_used": groq.main_model,
            "small_model": groq.small_model,
            "response": test_result,
            "api_key_set": True,
            "api_key_prefix": "set",
            "fix": (
                None
                if test_result
                else "Model call failed — check model name or rate limits at console.groq.com"
            ),
        }

    return router
