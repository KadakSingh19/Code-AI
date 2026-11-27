"""PostgreSQL persistence for semantic ingestion records."""
from __future__ import annotations

import hashlib
import os
import uuid
from urllib.parse import urlparse
from typing import Optional

import psycopg
from dotenv import load_dotenv

from ..ingestion.semantic_models import IngestionResult


def _uuid(value: str) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, value)


def _hash_source(source: str) -> str:
    return hashlib.sha256(source.encode("utf-8", "ignore")).hexdigest()


def canonical_github_url(value: str) -> str:
    raw = value.strip()
    parsed = urlparse(raw if "://" in raw else f"https://{raw}")
    path = parsed.path.strip("/")
    if path.lower().endswith(".git"):
        path = path[:-4]
    return f"https://github.com/{path.lower()}"


class PostgresPersistence:
    def __init__(self, database_url: Optional[str] = None) -> None:
        load_dotenv(os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env"))
        self.database_url = database_url or os.getenv("DATABASE_URL")
        if not self.database_url:
            raise RuntimeError("DATABASE_URL is required")

    def find_repository_id(self, github_url: str) -> Optional[uuid.UUID]:
        canonical_url = canonical_github_url(github_url)
        with psycopg.connect(self.database_url) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT repository_id FROM github_repository_map WHERE github_url=%s",
                    (canonical_url,),
                )
                row = cursor.fetchone()
        return row[0] if row else None

    def save_ingestion(
        self,
        *,
        repository_id: str,
        github_url: str,
        repository_name: str,
        branch: str,
        commit_sha: str,
        job_id: str,
        result: IngestionResult,
    ) -> uuid.UUID:
        canonical_url = canonical_github_url(github_url)
        job_uuid = _uuid(job_id)

        with psycopg.connect(self.database_url) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT repository_id FROM github_repository_map WHERE github_url=%s FOR UPDATE",
                    (canonical_url,),
                )
                mapped = cursor.fetchone()
                repository_uuid = mapped[0] if mapped else _uuid(repository_id)
                cursor.execute(
                    """
                    INSERT INTO repositories (id, github_url, name, default_branch)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (id) DO UPDATE SET
                        github_url = EXCLUDED.github_url,
                        name = EXCLUDED.name,
                        default_branch = EXCLUDED.default_branch,
                        updated_at = now()
                    """,
                    (repository_uuid, canonical_url, repository_name, branch),
                )
                cursor.execute(
                    """
                    INSERT INTO github_repository_map (github_url, repository_id)
                    VALUES (%s, %s)
                    ON CONFLICT (github_url) DO UPDATE SET repository_id=EXCLUDED.repository_id
                    """,
                    (canonical_url, repository_uuid),
                )
                version_uuid = _uuid(f"{repository_uuid}:{commit_sha}")
                cursor.execute(
                    """
                    INSERT INTO repository_versions (id, repository_id, branch, commit_sha, status)
                    VALUES (%s, %s, %s, %s, 'processing')
                    ON CONFLICT (repository_id, commit_sha) DO UPDATE SET status = 'processing'
                    """,
                    (version_uuid, repository_uuid, branch, commit_sha),
                )
                cursor.execute(
                    """
                    INSERT INTO ingestion_jobs (id, repository_version_id, status, started_at)
                    VALUES (%s, %s, 'persisting', now())
                    ON CONFLICT (id) DO UPDATE SET status = 'persisting', started_at = now()
                    """,
                    (job_uuid, version_uuid),
                )

                for item in result.files:
                    cursor.execute(
                        """INSERT INTO files
                        (id, repository_version_id, path, language, source_code, content_hash)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        ON CONFLICT (id) DO UPDATE SET source_code=EXCLUDED.source_code,
                        content_hash=EXCLUDED.content_hash""",
                        (item.id, version_uuid, item.path, item.language, item.source_code, _hash_source(item.source_code)),
                    )
                for item in result.classes:
                    cursor.execute(
                        """INSERT INTO classes (id, file_id, name) VALUES (%s, %s, %s)
                        ON CONFLICT (id) DO UPDATE SET name=EXCLUDED.name""",
                        (item.id, item.file_id, item.name),
                    )
                for item in result.functions:
                    qualified_name = f"{item.class_id}.{item.name}" if item.class_id else item.name
                    cursor.execute(
                        """INSERT INTO functions
                        (id, file_id, class_id, name, qualified_name, start_line, end_line, source_code)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (id) DO UPDATE SET source_code=EXCLUDED.source_code,
                        start_line=EXCLUDED.start_line, end_line=EXCLUDED.end_line""",
                        (item.id, item.file_id, item.class_id, item.name, qualified_name,
                         item.start_line, item.end_line, item.source_code),
                    )
                for item in result.relationships:
                    source_type = item.source_id.split("_", 1)[0] if "_" in item.source_id else "file"
                    target_type = item.target_id.split("_", 1)[0] if "_" in item.target_id else "file"
                    if source_type not in {"file", "class", "function"}:
                        source_type = "function"
                    if target_type not in {"file", "class", "function"}:
                        target_type = "function"
                    cursor.execute(
                        """INSERT INTO relationships
                        (repository_version_id, source_id, source_type, target_id, target_type, relationship_type)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        ON CONFLICT DO NOTHING""",
                        (version_uuid, item.source_id, source_type, item.target_id, target_type, item.relationship_type),
                    )
                for item in result.external_dependencies:
                    cursor.execute(
                        """INSERT INTO external_dependencies (file_id, dependency_name)
                        VALUES (%s, %s) ON CONFLICT DO NOTHING""",
                        (item.file_id, item.dependency_name),
                    )
                cursor.execute(
                    """UPDATE repository_versions SET status='processing', completed_at=NULL WHERE id=%s""",
                    (version_uuid,),
                )
                cursor.execute(
                    """UPDATE ingestion_jobs SET status='persisting', completed_at=NULL WHERE id=%s""",
                    (job_uuid,),
                )
        return version_uuid

    def save_embeddings(self, version_id: uuid.UUID, model: str, dimensions: int, vectors) -> None:
        model_id = _uuid(f"openai:{model}:{dimensions}")
        with psycopg.connect(self.database_url) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """INSERT INTO embedding_models (id, provider, model_name, dimensions)
                    VALUES (%s, 'openai', %s, %s) ON CONFLICT (provider, model_name, dimensions)
                    DO UPDATE SET model_name=EXCLUDED.model_name RETURNING id""",
                    (model_id, model, dimensions),
                )
                model_id = cursor.fetchone()[0]
                for record, vector in vectors:
                    cursor.execute(
                        """INSERT INTO embeddings
                        (id, repository_version_id, code_node_id, code_node_type,
                         embedding_model_id, embedding_text, embedding)
                        VALUES (%s, %s, %s, 'function', %s, %s, %s)
                        ON CONFLICT (id) DO UPDATE SET embedding=%s, embedding_text=%s""",
                        (record.id, version_id, record.code_node_id, model_id,
                         record.text, vector, vector, record.text),
                    )
                cursor.execute(
                    """UPDATE repository_versions SET status='ready', completed_at=now() WHERE id=%s""",
                    (version_id,),
                )
                cursor.execute(
                    """UPDATE ingestion_jobs SET status='ready', completed_at=now()
                       WHERE repository_version_id=%s""",
                    (version_id,),
                )
