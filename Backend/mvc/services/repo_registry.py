from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
from typing import Any, Dict

from fastapi import HTTPException
from git import Repo

from ingestion.ast_parser import parse_repo
from ingestion.chunker import chunk_functions
from ingestion.graph_builder import build_graph
from ingestion.scanner import scan_source_files
from mvc.schemas import HealthResponse, IngestResponse
from mvc.services.groq_client import GroqClient
from mvc.services.repo_engine import RepoEngine
from storage.faiss_store import FAISSStore
from storage.graph_store import GraphStore


class RepoRegistry:
    def __init__(self, base_cache_dir: str) -> None:
        self.base_cache_dir = base_cache_dir
        self.repo_index_dir = os.path.join(base_cache_dir, "repos_index")
        os.makedirs(self.repo_index_dir, exist_ok=True)
        self.meta_path = os.path.join(self.repo_index_dir, "repos.json")
        self.repo_meta: Dict[str, Dict[str, Any]] = self._load_meta()
        self.engines: Dict[str, RepoEngine] = {}

    def _load_meta(self) -> Dict[str, Dict[str, Any]]:
        if not os.path.exists(self.meta_path):
            return {}
        try:
            with open(self.meta_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                return {}

            normalized: Dict[str, Dict[str, Any]] = {}
            for repo_id, meta in data.items():
                if not isinstance(meta, dict):
                    continue
                updated = dict(meta)
                expected_cache = self._repo_cache_dir(repo_id)
                current_cache = str(updated.get("cache_dir") or "")
                if not os.path.isdir(current_cache) or os.path.isdir(expected_cache):
                    updated["cache_dir"] = expected_cache
                    updated["source_snapshot_dir"] = os.path.join(expected_cache, "repo_snapshot")
                normalized[repo_id] = updated

            if normalized != data:
                self.repo_meta = normalized
                self._save_meta()

            return normalized
        except Exception:
            return {}

    def _save_meta(self) -> None:
        with open(self.meta_path, "w", encoding="utf-8") as f:
            json.dump(self.repo_meta, f, indent=2)

    def _validate_github_url(self, url: str) -> bool:
        return bool(
            re.match(
                r"^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:\.git)?/?$",
                url.strip(),
            )
        )

    def _repo_name_from_url(self, url: str) -> str:
        return url.rstrip("/").split("/")[-1].replace(".git", "")

    def _repo_id(self, url: str) -> str:
        repo_name = self._repo_name_from_url(url)
        digest = hashlib.sha1(url.strip().lower().encode("utf-8")).hexdigest()[:10]
        slug = re.sub(r"[^A-Za-z0-9_.-]+", "-", repo_name).strip("-").lower() or "repo"
        return f"{slug}-{digest}"

    def _repo_cache_dir(self, repo_id: str) -> str:
        return os.path.join(self.repo_index_dir, repo_id)

    def ingest(self, github_url: str, branch: str = "main") -> IngestResponse:
        if not self._validate_github_url(github_url):
            raise HTTPException(
                status_code=400,
                detail="Invalid GitHub URL. Use a full URL like https://github.com/owner/repo",
            )

        repo_name = self._repo_name_from_url(github_url)
        repo_id = self._repo_id(github_url)
        cache_dir = self._repo_cache_dir(repo_id)
        print(f"[ingest] Starting ingestion: url={github_url} branch={branch} repo_id={repo_id}")

        with tempfile.TemporaryDirectory(prefix="tracemind_ingest_") as tmpdir:
            clone_dir = os.path.join(tmpdir, repo_name)

            try:
                Repo.clone_from(
                    github_url,
                    clone_dir,
                    depth=1,
                    single_branch=True,
                    branch=branch,
                )
                print(f"[ingest] Cloned successfully to {clone_dir}")
            except Exception as exc:
                message = str(exc)
                if branch == "main" and "Remote branch" in message and "not found" in message:
                    print("[ingest] 'main' branch not found, retrying without branch spec")
                    try:
                        Repo.clone_from(github_url, clone_dir, depth=1)
                    except Exception as retry_exc:
                        raise HTTPException(
                            status_code=500,
                            detail=f"Clone failed: {retry_exc}",
                        ) from retry_exc
                else:
                    raise HTTPException(
                        status_code=500,
                        detail=f"Clone failed: {exc}",
                    ) from exc

            try:
                source_files = scan_source_files(clone_dir)
                if not source_files:
                    raise RuntimeError("No supported source files found in repository")
                print(f"[ingest] Found {len(source_files)} source files")

                file_infos = parse_repo(source_files, repo_root=clone_dir)
                chunks = chunk_functions(file_infos)
                graph = build_graph(file_infos, enriched_chunks=chunks)
                print(f"[ingest] Chunks: {len(chunks)} | Graph nodes: {graph.number_of_nodes()}")

                if os.path.isdir(cache_dir):
                    shutil.rmtree(cache_dir)
                os.makedirs(cache_dir, exist_ok=True)

                source_snapshot_dir = os.path.join(cache_dir, "repo_snapshot")
                shutil.copytree(
                    clone_dir,
                    source_snapshot_dir,
                    dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns(
                        ".git",
                        "__pycache__",
                        "node_modules",
                        ".venv",
                        "venv",
                    ),
                )

                graph_store = GraphStore(store_dir=os.path.join(cache_dir, "graph"))
                graph_store.set_graph(graph)
                graph_store.save()

                faiss_store = FAISSStore(store_dir=os.path.join(cache_dir, "faiss"))
                faiss_store.add_chunks(chunks)
                faiss_store.save()
                print(f"[ingest] Saved index to {cache_dir}")

            except HTTPException:
                raise
            except Exception as exc:
                raise HTTPException(
                    status_code=500,
                    detail=f"Indexing failed: {exc}",
                ) from exc

        self.repo_meta[repo_id] = {
            "repo_id": repo_id,
            "repo_name": repo_name,
            "github_url": github_url,
            "branch": branch,
            "cache_dir": cache_dir,
            "source_snapshot_dir": os.path.join(cache_dir, "repo_snapshot"),
            "status": "ready",
            "chunks_indexed": len(chunks),
            "nodes_in_graph": int(graph.number_of_nodes()),
        }
        self._save_meta()
        self.engines[repo_id] = RepoEngine(cache_dir)
        print(f"[ingest] Done. repo_id={repo_id}")

        return IngestResponse(
            repo_id=repo_id,
            repo_name=repo_name,
            status="ready",
            chunks_indexed=len(chunks),
            nodes_in_graph=int(graph.number_of_nodes()),
            message="Repo is ready. Start chatting.",
        )

    def get_engine(self, repo_id: str) -> RepoEngine:
        meta = self.repo_meta.get(repo_id)
        if not meta:
            raise HTTPException(
                status_code=404,
                detail="Unknown repo_id. Ingest a repository first.",
            )
        expected_cache = self._repo_cache_dir(repo_id)
        current_cache = str(meta.get("cache_dir") or "")
        if not os.path.isdir(current_cache) or os.path.isdir(expected_cache):
            cache_dir = expected_cache
            meta["cache_dir"] = cache_dir
            meta["source_snapshot_dir"] = os.path.join(cache_dir, "repo_snapshot")
            self._save_meta()
        else:
            cache_dir = current_cache
        if repo_id not in self.engines:
            self.engines[repo_id] = RepoEngine(cache_dir)
        return self.engines[repo_id]

    def health(self, groq: GroqClient) -> HealthResponse:
        ready_repos = [m for m in self.repo_meta.values() if m.get("status") == "ready"]
        vector_ok = len(ready_repos) > 0
        graph_ok = len(ready_repos) > 0
        groq_ok = groq.check_connectivity()
        status = "ok" if vector_ok and graph_ok and groq_ok else "degraded"
        return HealthResponse(
            status=status,
            vector_db=vector_ok,
            graph_interface=graph_ok,
            groq_connected=groq_ok,
            details={
                "ready_repos": len(ready_repos),
                "repo_ids": [m["repo_id"] for m in ready_repos],
                "small_model": groq.small_model,
                "main_model": groq.main_model,
            },
        )
