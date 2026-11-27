from enum import Enum
from pydantic import BaseModel, Field


class IngestionStatus(str, Enum):
    QUEUED = 'queued'
    CLONING = 'cloning'
    PARSING = 'parsing'
    CHUNKING = 'chunking'
    EMBEDDING = 'embedding'
    PERSISTING = 'persisting'
    READY = 'ready'
    FAILED = 'failed'


class IngestionJob(BaseModel):
    job_id: str
    repository_id: str
    github_url: str
    branch: str = 'main'
    status: IngestionStatus = IngestionStatus.QUEUED
    error: str | None = None


class IngestionQueue:
    """Temporary local queue seam; replace implementation with Redis later."""

    def enqueue(self, job: IngestionJob) -> IngestionJob:
        return job
