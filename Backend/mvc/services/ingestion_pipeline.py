import os
from typing import Tuple

from ingestion.ast_parser import parse_repo
from ingestion.chunker import chunk_functions
from ingestion.cloner import clone_repo
from ingestion.graph_builder import build_graph
from ingestion.scanner import scan_source_files
from storage.faiss_store import FAISSStore
from storage.graph_store import GraphStore


def run_pipeline(repo_url: str, cache_dir: str = "./cache") -> Tuple[GraphStore, FAISSStore]:
    print("\n" + "=" * 60)
    print("TraceMind — Layer 1 Ingestion Pipeline")
    print("=" * 60 + "\n")

    repo_path = clone_repo(repo_url, target_dir=os.path.join(cache_dir, "repos"))

    source_files = scan_source_files(repo_path)
    if not source_files:
        print("[main] No supported source files found. Exiting.")
        return None, None

    file_infos = parse_repo(source_files, repo_root=repo_path)
    graph = build_graph(file_infos)

    graph_store = GraphStore(store_dir=os.path.join(cache_dir, "graph"))
    graph_store.set_graph(graph)
    graph_store.save()
    print(f"[main] Graph stats: {graph_store.stats()}")

    chunks = chunk_functions(file_infos)

    faiss_store = FAISSStore(store_dir=os.path.join(cache_dir, "faiss"))
    faiss_store.add_chunks(chunks)
    faiss_store.save()

    print("\n" + "=" * 60)
    print("Layer 1 complete! Knowledge store is ready.")
    print(f"  Graph: {graph_store.stats()}")
    print(f"  FAISS: {faiss_store.index.ntotal} vectors indexed")
    print("=" * 60 + "\n")

    return graph_store, faiss_store
