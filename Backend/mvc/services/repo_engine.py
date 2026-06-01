from __future__ import annotations

import os

from mvc.services.groq_client import GroqClient
from mvc.services.repo_engine_mixins import (
    AnsweringMixin,
    IntentMixin,
    RepoEngineHelpersMixin,
    RetrievalMixin,
    SerializationMixin,
)
from storage.faiss_store import FAISSStore
from storage.graph_store import GraphStore


class RepoEngine(
    RepoEngineHelpersMixin,
    IntentMixin,
    RetrievalMixin,
    SerializationMixin,
    AnsweringMixin,
):
    def __init__(self, cache_dir: str) -> None:
        self.cache_dir = cache_dir
        self.source_root = os.path.join(cache_dir, "repo_snapshot")

        # Initialize stores with error handling
        try:
            self.graph_store = GraphStore(store_dir=os.path.join(cache_dir, "graph"))
            self.graph_store.load()
        except Exception as e:
            print(f"Warning: Graph store initialization failed: {e}")
            self.graph_store = None

        try:
            self.faiss_store = FAISSStore(store_dir=os.path.join(cache_dir, "faiss"))
            self.faiss_store.load()
        except Exception as e:
            print(f"Warning: FAISS store initialization failed: {e}")
            self.faiss_store = None

        try:
            self.groq = GroqClient()
        except Exception as e:
            print(f"Warning: Groq client initialization failed: {e}")
            self.groq = None
