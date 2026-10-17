import os
import json
import numpy as np
import faiss
from typing import List, Dict, Optional

try:
    from openai import OpenAI
except Exception:
    OpenAI = None  # type: ignore[assignment]

class FAISSStore:
    """
    Vector store using FAISS.
    Uses OpenAI embeddings (text-embedding-3-small) when available.
    Falls back to a simple hash embedding for offline/sandbox use.
    """
    EMBEDDING_MODEL = "text-embedding-3-small"

    def __init__(self, store_dir: str = "./faiss_store", dim: int = 384):
        self.store_dir = store_dir
        os.makedirs(store_dir, exist_ok=True)
        self.index_path = os.path.join(store_dir, "index.faiss")
        self.meta_path  = os.path.join(store_dir, "metadata.json")
        self.config_path = os.path.join(store_dir, "embedding_config.json")
        self.dim = dim
        self.index = faiss.IndexFlatL2(self.dim)
        self.metadata: List[Dict] = []
        self._client: Optional[object] = None
        self._use_openai = False
        self.embedding_model = self.EMBEDDING_MODEL
        self._try_load_model()

    def _try_load_model(self):
        try:
            if OpenAI is None:
                raise RuntimeError("openai package is not available")
            api_key = os.getenv("OPENAI_API_KEY")
            if not api_key or not api_key.strip():
                raise RuntimeError("OPENAI_API_KEY is not set")
            client = OpenAI(api_key=api_key)
            client.embeddings.create(
                model=self.embedding_model,
                input=["probe"],
                dimensions=self.dim,
            )
            self._client = client
            self._use_openai = True
            print(f"[faiss_store] Using OpenAI embeddings ({self.embedding_model}, dim={self.dim})")
        except Exception as exc:
            self._use_openai = False
            self._client = None
            self.embedding_model = "hash"
            print(f"[faiss_store] OpenAI embeddings unavailable ({type(exc).__name__}) — using hash embedding (dim={self.dim})")

    def _normalize_rows(self, vectors: np.ndarray) -> np.ndarray:
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        return vectors / norms

    def _hash_embed(self, texts: List[str]) -> np.ndarray:
        """Deterministic fallback: hash n-grams into a fixed-dim float32 vector."""
        vecs = []
        for text in texts:
            v = np.zeros(self.dim, dtype=np.float32)
            words = text.lower().split()
            for i, w in enumerate(words):
                for ng in [w, w[:4]] + [w[j:j+3] for j in range(len(w)-2)]:
                    h = hash(ng) % self.dim
                    v[h] += 1.0
            norm = np.linalg.norm(v)
            if norm > 0:
                v /= norm
            vecs.append(v)
        return np.vstack(vecs)

    def _openai_embed(self, texts: List[str]) -> np.ndarray:
        if not self._client:
            raise RuntimeError("OpenAI client is not initialized")

        response = self._client.embeddings.create(
            model=self.embedding_model,
            input=texts,
            dimensions=self.dim,
        )
        vectors = np.array([item.embedding for item in response.data], dtype=np.float32)
        return self._normalize_rows(vectors)

    def _embed(self, texts: List[str]) -> np.ndarray:
        if self._use_openai:
            try:
                return self._openai_embed(texts)
            except Exception as exc:
                print(f"[faiss_store] OpenAI embedding call failed — falling back to hash embedding: {exc}")
                self._use_openai = False
                self.embedding_model = "hash"
                if self.metadata and self.index.ntotal > 0:
                    self._rebuild_index_from_metadata()
                    self.save()
        return self._hash_embed(texts)

    def _rebuild_index_from_metadata(self):
        texts = [str(meta.get("content") or meta.get("text") or "") for meta in self.metadata]
        if not texts:
            self.index = faiss.IndexFlatL2(self.dim)
            return

        print("[faiss_store] Rebuilding FAISS index from stored chunk text...")
        self.index = faiss.IndexFlatL2(self.dim)
        all_embs = []
        batch_size = 128
        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]
            all_embs.append(self._embed(batch))
        embeddings = np.vstack(all_embs).astype("float32")
        self.index.add(embeddings)
        print(f"[faiss_store] Rebuilt index has {self.index.ntotal} vectors")

    def add_chunks(self, chunks: List[Dict], batch_size: int = 128):
        texts = [c["text"] for c in chunks]
        print(f"[faiss_store] Embedding {len(texts)} chunks...")
        all_embs = []
        for i in range(0, len(texts), batch_size):
            batch = texts[i:i+batch_size]
            all_embs.append(self._embed(batch))
            if i % 512 == 0:
                print(f"  [{min(i+batch_size, len(texts))}/{len(texts)}]")
        embeddings = np.vstack(all_embs).astype("float32")
        self.index.add(embeddings)
        for chunk in chunks:
            meta = {k: v for k, v in chunk.items() if k != "text"}
            meta.setdefault("content", chunk.get("text", ""))
            meta.setdefault("text", chunk.get("text", ""))
            self.metadata.append(meta)
        print(f"[faiss_store] Index has {self.index.ntotal} vectors")

    def save(self):
        faiss.write_index(self.index, self.index_path)
        with open(self.meta_path, "w") as f:
            json.dump(self.metadata, f, indent=2)
        with open(self.config_path, "w") as f:
            json.dump({"embedding_model": self.embedding_model, "embedding_dim": self.dim}, f, indent=2)
        print(f"[faiss_store] Saved → {self.store_dir}")

    def load(self):
        with open(self.meta_path, "r") as f:
            self.metadata = json.load(f)

        config = {}
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, "r") as f:
                    config = json.load(f)
            except Exception:
                config = {}

        config_matches = (
            str(config.get("embedding_model") or "") == self.embedding_model
            and int(config.get("embedding_dim") or self.dim) == self.dim
        )

        index_exists = os.path.exists(self.index_path)
        if index_exists and config_matches:
            self.index = faiss.read_index(self.index_path)
            if self.index.d != self.dim:
                print(
                    f"[faiss_store] Index dimension mismatch ({self.index.d} != {self.dim}) — rebuilding with current embeddings"
                )
                self._rebuild_index_from_metadata()
                self.save()
            else:
                print(f"[faiss_store] Loaded {self.index.ntotal} vectors")
            return

        if self.metadata:
            print("[faiss_store] Existing cache uses a different embedding setup — rebuilding it now")
            self._rebuild_index_from_metadata()
            self.save()
            return

        self.index = faiss.IndexFlatL2(self.dim)
        print("[faiss_store] No existing vectors found; initialized empty index")

    def search(self, query: str, top_k: int = 5) -> List[Dict]:
        q_emb = self._embed([query])
        distances, indices = self.index.search(q_emb, top_k)
        results = []
        for dist, idx in zip(distances[0], indices[0]):
            if idx == -1:
                continue
            meta = self.metadata[idx].copy()
            similarity = 1.0 / (1.0 + float(dist))
            meta["distance"] = float(dist)
            meta["similarity_score"] = similarity
            meta["score"] = similarity
            results.append(meta)
        return results
