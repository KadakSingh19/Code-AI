# TraceMind backend services

The backend is split into three deployable boundaries:

- `services/api_gateway`: public API used by the frontend (`:8000`)
- `services/retrieval`: vector and graph retrieval (`:8001`)
- `services/generation`: LLM answer generation (`:8002`)

The gateway currently delegates to the legacy implementation in `Backend/` so
the service split can be introduced without changing API behavior. Retrieval
and generation endpoints are deliberately small seams for the next extraction.

Run locally from the repository root:

```powershell
uvicorn backend.services.api_gateway.main:app --reload --port 8000
uvicorn backend.services.retrieval.main:app --reload --port 8001
uvicorn backend.services.generation.main:app --reload --port 8002
```
