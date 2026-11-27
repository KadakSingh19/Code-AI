from __future__ import annotations

import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from openai import OpenAI

from ....querying.contracts import EvidenceItem, QueryLimits


class RetrievalService:
    """Bounded pgvector retrieval with relationship evidence."""

    def __init__(self, limits: QueryLimits | None = None) -> None:
        self.limits = limits or QueryLimits()
        load_dotenv(Path(__file__).resolve().parents[3] / ".env")
        self.database_url = os.getenv("DATABASE_URL")
        self.embedding_model = os.getenv("EMBEDDING_MODEL", "text-embedding-3-small")
        self.embedding_dimensions = int(os.getenv("EMBEDDING_DIMENSIONS", "384"))
        api_key = os.getenv("OPENAI_API_KEY", "").strip()
        self.client = OpenAI(api_key=api_key) if api_key else None

    def retrieve(self, repository_id: str, query: str) -> list[EvidenceItem]:
        if not self.database_url:
            raise RuntimeError("DATABASE_URL is required for retrieval")
        if not self.client:
            raise RuntimeError("OPENAI_API_KEY is required for retrieval")
        print(f"[retrieval] query={query!r} repository_id={repository_id}")
        vector = self.client.embeddings.create(
            model=self.embedding_model, input=[query], dimensions=self.embedding_dimensions,
        ).data[0].embedding
        vector_literal = "[" + ",".join(str(float(value)) for value in vector) + "]"
        with psycopg.connect(self.database_url) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT e.code_node_id, f.path, fn.source_code, fn.start_line,
                           fn.end_line, (1 - (e.embedding <=> %s::vector)) AS score
                    FROM embeddings e
                    JOIN repository_versions rv ON rv.id = e.repository_version_id
                    JOIN functions fn ON fn.id = e.code_node_id
                    JOIN files f ON f.id = fn.file_id
                    JOIN repositories r ON r.id = rv.repository_id
                    WHERE (r.id::text = %s OR lower(r.name) = lower(%s) OR r.github_url = %s)
                      AND rv.status = 'ready'
                    ORDER BY e.embedding <=> %s::vector
                    LIMIT %s
                    """,
                    (vector_literal, repository_id, repository_id, repository_id,
                     vector_literal, self.limits.results_per_variant * self.limits.max_query_variants),
                )
                rows = cursor.fetchall()
                evidence = [EvidenceItem(
                    node_id=row[0], file_path=row[1], source_code=row[2],
                    start_line=row[3], end_line=row[4], score=float(row[5] or 0.0),
                ) for row in rows]
                if evidence:
                    self._expand_relationships(cursor, evidence)
        print(f"[retrieval] semantic_results={len(evidence)}")
        return evidence[:self.limits.max_context_chunks]

    def _expand_relationships(self, cursor, evidence: list[EvidenceItem]) -> None:
        node_ids = [item.node_id for item in evidence]
        cursor.execute(
            """SELECT source_id, target_id, relationship_type
               FROM relationships
               WHERE source_id = ANY(%s) OR target_id = ANY(%s)
               LIMIT %s""",
            (node_ids, node_ids, self.limits.max_graph_expansions * 10),
        )
        by_node = {item.node_id: item for item in evidence}
        for source_id, target_id, relationship_type in cursor.fetchall():
            relation = {"source_id": source_id, "target_id": target_id,
                        "relationship_type": relationship_type}
            if source_id in by_node:
                by_node[source_id].relationships.append(relation)
            if target_id in by_node and target_id != source_id:
                by_node[target_id].relationships.append(relation)
