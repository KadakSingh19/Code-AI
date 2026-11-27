"""OpenAI embedding generation for semantic ingestion."""
from __future__ import annotations

import os
from dataclasses import replace
from typing import Iterable

from dotenv import load_dotenv
from openai import OpenAI

from ...ingestion.semantic_models import EmbeddingRecord


class EmbeddingGenerator:
    # UTF-8 byte counts are a conservative upper bound for tokenizer output.
    # Keep both per-input and per-request budgets comfortably below API limits.
    MAX_INPUT_BYTES = 7_500
    MAX_BATCH_BYTES = 240_000
    MAX_BATCH_ITEMS = 256

    def __init__(self) -> None:
        env_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), ".env")
        load_dotenv(env_path)
        self.model = os.getenv("EMBEDDING_MODEL", "text-embedding-3-small")
        self.dimensions = int(os.getenv("EMBEDDING_DIMENSIONS", "384"))
        api_key = os.getenv("OPENAI_API_KEY", "").strip()
        if not api_key:
            raise RuntimeError("OPENAI_API_KEY is required for ingestion embeddings")
        self.client = OpenAI(api_key=api_key)

    def generate(self, records: Iterable[EmbeddingRecord]) -> list[tuple[EmbeddingRecord, list[float]]]:
        pending: list[tuple[EmbeddingRecord, str, int]] = []
        pending_bytes = 0
        result: list[tuple[EmbeddingRecord, list[float]]] = []

        def flush() -> None:
            nonlocal pending, pending_bytes
            if not pending:
                return
            response = self.client.embeddings.create(
                model=self.model,
                input=[text for _, text, _ in pending],
                dimensions=self.dimensions,
            )
            ordered = sorted(response.data, key=lambda item: item.index)
            if len(ordered) != len(pending):
                raise RuntimeError("Embedding API returned an unexpected number of vectors")
            result.extend((pending[item.index][0], item.embedding) for item in ordered)
            pending = []
            pending_bytes = 0

        for record in records:
            raw = record.text.encode("utf-8")
            if len(raw) > self.MAX_INPUT_BYTES:
                # Keep truncation on a valid UTF-8 boundary.
                text = raw[: self.MAX_INPUT_BYTES].decode("utf-8", errors="ignore")
                record = replace(record, text=text)
            else:
                text = record.text
            size = len(text.encode("utf-8"))
            if pending and (pending_bytes + size > self.MAX_BATCH_BYTES or
                            len(pending) >= self.MAX_BATCH_ITEMS):
                flush()
            pending.append((record, text, size))
            pending_bytes += size
        flush()
        return result
