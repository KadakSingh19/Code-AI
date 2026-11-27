from __future__ import annotations

import threading
import uuid

from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from ..ingestion_worker.jobs import IngestionJob, IngestionStatus
from ..ingestion_worker.worker import process
from ...persistence.postgres import PostgresPersistence

app = FastAPI(title="TraceMind API Gateway")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

jobs: dict[str, IngestionJob] = {}
jobs_lock = threading.Lock()


class IngestRequest(BaseModel):
    github_url: str = Field(min_length=1)
    branch: str = "main"


def _run_job(job_id: str) -> None:
    with jobs_lock:
        job = jobs[job_id]
        job.status = IngestionStatus.CLONING
    try:
        completed = process(job)
        with jobs_lock:
            jobs[job_id] = completed
    except Exception as exc:
        with jobs_lock:
            jobs[job_id].status = IngestionStatus.FAILED
            jobs[job_id].error = str(exc)


@app.get("/health")
def health():
    return {"service": "api-gateway", "status": "ok"}


@app.post("/ingest", status_code=202)
def ingest(request: IngestRequest, background_tasks: BackgroundTasks):
    existing_repository_id = PostgresPersistence().find_repository_id(request.github_url)
    if existing_repository_id:
        return {
            "repository_id": str(existing_repository_id),
            "status": "already_exists",
            "created": False,
        }
    repository_id = request.github_url.rstrip("/").split("/")[-1].removesuffix(".git").lower()
    job_id = str(uuid.uuid4())
    job = IngestionJob(
        job_id=job_id,
        repository_id=repository_id,
        github_url=request.github_url,
        branch=request.branch,
    )
    with jobs_lock:
        jobs[job_id] = job
    background_tasks.add_task(_run_job, job_id)
    return {"job_id": job_id, "repository_id": repository_id, "status": "queued", "created": True}


@app.get("/ingestion-jobs/{job_id}")
def ingestion_status(job_id: str):
    with jobs_lock:
        job = jobs.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Ingestion job not found")
        return job.model_dump()
