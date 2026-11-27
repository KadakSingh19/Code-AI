"""Repository ingestion worker.

This module owns the expensive semantic stage. It produces relational records
and code-only embedding inputs; persistence is injected separately.
"""
from pathlib import Path
import tempfile

from git import Repo

from ...ingestion.scanner import scan_source_files
from ...ingestion.ast_parser import parse_repo
from ...ingestion.semantic_pipeline import build_semantic_records
from .jobs import IngestionJob, IngestionStatus
from .embeddings import EmbeddingGenerator
from ...persistence.postgres import PostgresPersistence


def build_ingestion_result(job: IngestionJob):
    """Clone and transform one repository without writing application state."""
    job.status = IngestionStatus.CLONING
    with tempfile.TemporaryDirectory(
        prefix="tracemind-ingestion-",
        ignore_cleanup_errors=True,
    ) as temp_dir:
        clone_dir = Path(temp_dir) / "repository"
        repository = Repo.clone_from(
            job.github_url,
            str(clone_dir),
            depth=1,
            single_branch=True,
            branch=job.branch,
        )

        job.status = IngestionStatus.PARSING
        source_files = scan_source_files(str(clone_dir))
        file_infos = parse_repo(source_files, repo_root=str(clone_dir))

        job.status = IngestionStatus.CHUNKING
        result = build_semantic_records(file_infos, job.repository_id)
        job.status = IngestionStatus.EMBEDDING
        return result, repository.head.commit.hexsha


def process(job: IngestionJob) -> IngestionJob:
    result, commit_sha = build_ingestion_result(job)
    # Complete the potentially failing external API work before persisting the
    # repository as ready. This avoids partial, queryable versions on rejection.
    embedder = EmbeddingGenerator()
    vectors = embedder.generate(result.embeddings)

    job.status = IngestionStatus.PERSISTING
    persistence = PostgresPersistence()
    version_id = persistence.save_ingestion(
        repository_id=job.repository_id,
        github_url=job.github_url,
        repository_name=job.github_url.rstrip('/').split('/')[-1].removesuffix('.git'),
        branch=job.branch,
        commit_sha=commit_sha,
        job_id=job.job_id,
        result=result,
    )
    persistence.save_embeddings(
        version_id,
        model=embedder.model,
        dimensions=embedder.dimensions,
        vectors=vectors,
    )
    job.status = IngestionStatus.READY
    return job
