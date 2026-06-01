from collections import defaultdict
from typing import Dict, List, Optional, Tuple

import networkx as nx

from ingestion.ast_parser import FileInfo
from ingestion.id_utils import derive_chunk_type, derive_module_name, make_chunk_id, make_node_id


def _function_node_id(fn) -> str:
    return make_chunk_id(
        fn.file_path,
        fn.start_line,
        fn.end_line,
        fn.source,
        function_name=fn.name,
        class_name=getattr(fn, "class_name", None),
    )


def _qualified_name(fn) -> str:
    class_name = getattr(fn, "class_name", None)
    if class_name:
        return f"{class_name}.{fn.name}"
    return fn.name


def _normalize_call_name(call_name: str) -> str:
    if not call_name:
        return ""
    cleaned = call_name.strip()
    if not cleaned:
        return ""
    cleaned = cleaned.replace("(", "").replace(")", "")
    return cleaned.split(".")[-1]


def _add_edge_once(
    G: nx.DiGraph,
    src: str,
    dst: str,
    edge_type: str,
    weight: float = 1.0,
    **edge_attrs,
) -> bool:
    # Safety checks: valid endpoints, no self-loop, no duplicate edge.
    if not src or not dst or src == dst:
        return False
    if not G.has_node(src) or not G.has_node(dst):
        return False
    if G.has_edge(src, dst):
        return False

    attrs = {"edge_type": edge_type, "weight": weight}
    attrs.update(edge_attrs)
    G.add_edge(src, dst, **attrs)
    return True


def attach_metadata(fn, metadata: Optional[Dict] = None) -> Dict:
    chunk_id = _function_node_id(fn)
    module_name = derive_module_name(fn.file_path)
    chunk_type = derive_chunk_type(fn.name, getattr(fn, "class_name", None))
    attrs = {
        "chunk_id": chunk_id,
        "name": fn.name,
        "function_name": fn.name,
        "file_path": fn.file_path,
        "class_name": getattr(fn, "class_name", None),
        "start_line": fn.start_line,
        "end_line": fn.end_line,
        "source": fn.source,
        "chunk_type": chunk_type,
        "module_name": module_name,
        "node_type": "function",
    }

    # Include enriched fields when available from parser/chunker metadata.
    for key in ("summary", "tags", "function_type", "side_effects"):
        value = getattr(fn, key, None)
        if value not in (None, "", []):
            attrs[key] = value

    if metadata:
        if "summary" in metadata:
            attrs["summary"] = metadata["summary"]
        if "tags" in metadata:
            attrs["tags"] = metadata["tags"]
        if "function_type" in metadata:
            attrs["function_type"] = metadata["function_type"]
        if "side_effects" in metadata:
            attrs["side_effects"] = metadata["side_effects"]

    return attrs


def build_function_nodes(
    G: nx.DiGraph,
    file_infos: List[FileInfo],
    enrichment_by_key: Optional[Dict[str, Dict]] = None,
) -> Dict[str, Dict]:
    function_name_index: Dict[str, List[str]] = defaultdict(list)
    qualified_name_index: Dict[str, List[str]] = defaultdict(list)
    file_path_index: Dict[str, List[str]] = defaultdict(list)
    function_lookup: Dict[str, object] = {}

    for fi in file_infos:
        file_node = fi.file_path
        if not G.has_node(file_node):
            is_doc = fi.file_path.lower().endswith(("readme.md", ".md"))
            G.add_node(
                file_node,
                node_type="doc" if is_doc else "file",
                file_path=fi.file_path,
                chunk_id=make_node_id(fi.file_path, prefix="doc" if is_doc else "file"),
                module_name=derive_module_name(fi.file_path),
                chunk_type="doc" if is_doc else "module",
            )

        for fn in fi.functions:
            node_id = _function_node_id(fn)
            qualified = _qualified_name(fn)

            metadata = None
            if enrichment_by_key:
                key_candidates = [
                    node_id,
                    f"{fn.file_path}::{qualified}@{fn.start_line}",
                    f"{fn.file_path}::{qualified}",
                    f"{fn.file_path}::{fn.name}@{fn.start_line}",
                    f"{fn.file_path}::{fn.name}",
                ]
                for key in key_candidates:
                    if key in enrichment_by_key:
                        metadata = enrichment_by_key[key]
                        break

            G.add_node(node_id, **attach_metadata(fn, metadata))
            _add_edge_once(G, file_node, node_id, edge_type="contains", weight=1.0)

            function_lookup[node_id] = fn
            function_name_index[fn.name].append(node_id)
            function_name_index[fn.name.lower()].append(node_id)
            qualified_name_index[qualified].append(node_id)
            file_path_index[fn.file_path].append(node_id)

    return {
        "function_name": function_name_index,
        "qualified_name": qualified_name_index,
        "file_path": file_path_index,
        "function_lookup": function_lookup,
    }


def _resolve_callee_node_id(
    caller_fn,
    caller_id: str,
    raw_call: str,
    candidate_ids: List[str],
    G: nx.DiGraph,
) -> Tuple[Optional[str], int, bool]:
    if not candidate_ids:
        return None, 0, False

    caller_file = caller_fn.file_path
    caller_class = getattr(caller_fn, "class_name", None)
    is_self_call = raw_call.startswith("self.") or raw_call.startswith("cls.")

    best_id = None
    best_score = None
    n_best = 0
    for cid in candidate_ids:
        if cid == caller_id:
            continue

        attrs = G.nodes.get(cid, {})
        score = 0

        if attrs.get("file_path") == caller_file:
            score += 100

        callee_class = attrs.get("class_name")
        if caller_class and callee_class == caller_class:
            score += 80

        if is_self_call:
            if caller_class and callee_class == caller_class:
                score += 200
            else:
                score -= 50

        if best_score is None or score > best_score:
            best_score = score
            best_id = cid
            n_best = 1
        elif score == best_score:
            n_best += 1

    if best_id is None or best_score is None:
        return None, 0, False
    return best_id, best_score, n_best > 1


def _derive_call_confidence(
    resolution_mode: str,
    score: int,
    is_tied: bool,
) -> str:
    if is_tied:
        return "low"

    if resolution_mode == "qualified" and score >= 100:
        return "high"

    if score >= 180:
        return "high"

    if score >= 100:
        return "medium"

    return "low"


def build_call_edges(G: nx.DiGraph, file_infos: List[FileInfo], indexes: Dict[str, Dict]) -> int:
    added = 0
    unresolved = 0
    high_conf = 0
    medium_conf = 0
    low_conf = 0
    fn_name_index: Dict[str, List[str]] = indexes["function_name"]
    qname_index: Dict[str, List[str]] = indexes["qualified_name"]

    for fi in file_infos:
        for fn in fi.functions:
            caller_id = _function_node_id(fn)
            if not G.has_node(caller_id):
                continue

            for raw_call in getattr(fn, "calls", []) or []:
                cleaned_call = (raw_call or "").strip().replace("(", "").replace(")", "")
                callee_id = None
                resolve_mode = "name"
                resolve_score = 0
                is_tied = False

                if cleaned_call:
                    # Prefer explicit qualified calls first (e.g., ClassName.method).
                    q_candidates = []
                    if cleaned_call in qname_index:
                        q_candidates.extend(qname_index[cleaned_call])

                    parts = cleaned_call.split(".")
                    if len(parts) >= 2:
                        trailing_qname = ".".join(parts[-2:])
                        q_candidates.extend(qname_index.get(trailing_qname, []))

                    if q_candidates:
                        q_candidates = list(dict.fromkeys(q_candidates))
                        callee_id, resolve_score, is_tied = _resolve_callee_node_id(
                            fn,
                            caller_id,
                            raw_call,
                            q_candidates,
                            G,
                        )
                        resolve_mode = "qualified"

                if callee_id:
                    confidence = _derive_call_confidence(resolve_mode, resolve_score, is_tied)
                    if _add_edge_once(
                        G,
                        caller_id,
                        callee_id,
                        edge_type="calls",
                        weight=1.0,
                        resolution_mode=resolve_mode,
                        resolution_confidence=confidence,
                        resolution_score=resolve_score,
                        resolution_ambiguous=is_tied,
                        raw_call=cleaned_call,
                    ):
                        added += 1
                        if confidence == "high":
                            high_conf += 1
                        elif confidence == "medium":
                            medium_conf += 1
                        else:
                            low_conf += 1
                    continue

                normalized = _normalize_call_name(cleaned_call)
                if not normalized:
                    continue

                candidates = fn_name_index.get(normalized, []) + fn_name_index.get(normalized.lower(), [])
                if not candidates:
                    unresolved += 1
                    continue

                # Preserve insertion order while deduplicating candidate list.
                candidates = list(dict.fromkeys(candidates))
                callee_id, resolve_score, is_tied = _resolve_callee_node_id(
                    fn,
                    caller_id,
                    raw_call,
                    candidates,
                    G,
                )
                if not callee_id:
                    unresolved += 1
                    continue

                confidence = _derive_call_confidence(resolve_mode, resolve_score, is_tied)
                if _add_edge_once(
                    G,
                    caller_id,
                    callee_id,
                    edge_type="calls",
                    weight=1.0,
                    resolution_mode=resolve_mode,
                    resolution_confidence=confidence,
                    resolution_score=resolve_score,
                    resolution_ambiguous=is_tied,
                    raw_call=cleaned_call,
                ):
                    added += 1
                    if confidence == "high":
                        high_conf += 1
                    elif confidence == "medium":
                        medium_conf += 1
                    else:
                        low_conf += 1

    print(
        "[graph_builder] CALLS confidence -> "
        f"high={high_conf}, medium={medium_conf}, low={low_conf}, unresolved={unresolved}"
    )

    return added


def _function_uses_import(fn, module_name: str) -> bool:
    # Best-effort usage check without hallucinating symbol-level bindings.
    source = getattr(fn, "source", "") or ""
    root = module_name.split(".")[0]
    return (module_name in source) or (root in source)


def build_import_edges(G: nx.DiGraph, file_infos: List[FileInfo], indexes: Dict[str, Dict]) -> int:
    added = 0

    for fi in file_infos:
        file_node = fi.file_path
        if not G.has_node(file_node):
            G.add_node(file_node, node_type="file", file_path=fi.file_path)

        for imp in fi.imports:
            module_node = f"module::{imp}"
            if not G.has_node(module_node):
                G.add_node(module_node, node_type="module", name=imp)

            if _add_edge_once(G, file_node, module_node, edge_type="imports", weight=1.0):
                added += 1

            # Function-level IMPORTS edges when module appears to be referenced in the body.
            for fn in fi.functions:
                fn_node = _function_node_id(fn)
                if not G.has_node(fn_node):
                    continue
                if not _function_uses_import(fn, imp):
                    continue

                if _add_edge_once(G, fn_node, module_node, edge_type="imports", weight=1.0):
                    added += 1

    return added


def _build_enrichment_index(enriched_chunks: Optional[List[Dict]]) -> Dict[str, Dict]:
    if not enriched_chunks:
        return {}

    index: Dict[str, Dict] = {}
    for chunk in enriched_chunks:
        enrichment = chunk.get("enrichment", chunk)
        payload = {
            "summary": enrichment.get("summary"),
            "tags": enrichment.get("tags"),
            "function_type": enrichment.get("function_type"),
            "side_effects": enrichment.get("side_effects"),
        }

        for key in (
            chunk.get("id"),
            chunk.get("func_id"),
            chunk.get("node_id"),
        ):
            if key:
                index[key] = payload

        file_path = chunk.get("file_path")
        func_name = chunk.get("func_name")
        class_name = chunk.get("class_name")
        start_line = chunk.get("start_line")
        if file_path and func_name:
            qname = f"{class_name}.{func_name}" if class_name else func_name
            index[f"{file_path}::{qname}"] = payload
            if start_line is not None:
                index[f"{file_path}::{qname}@{start_line}"] = payload

    return index


def build_graph(file_infos: List[FileInfo], enriched_chunks: Optional[List[Dict]] = None) -> nx.DiGraph:
    """
    Build an in-memory directed graph for code intelligence.

    Nodes:
      - function nodes (unique identity with optional class qualification)
      - file nodes
      - module nodes

    Edges:
    - calls
    - imports
    - contains

    All edges include: edge_type, weight
    """
    G = nx.DiGraph()

    enrichment_index = _build_enrichment_index(enriched_chunks)
    indexes = build_function_nodes(G, file_infos, enrichment_by_key=enrichment_index)
    call_edges = build_call_edges(G, file_infos, indexes)
    import_edges = build_import_edges(G, file_infos, indexes)

    # Expose indexes for retrieval/ranking layers.
    G.graph["indexes"] = {
        "function_name": dict(indexes["function_name"]),
        "qualified_name": dict(indexes["qualified_name"]),
        "file_path": dict(indexes["file_path"]),
    }

    n_total = G.number_of_nodes()
    n_funcs = sum(1 for _, d in G.nodes(data=True) if d.get("node_type") == "function")
    n_calls = sum(1 for _, _, d in G.edges(data=True) if d.get("edge_type") == "calls")
    n_imports = sum(1 for _, _, d in G.edges(data=True) if d.get("edge_type") == "imports")

    print(
        f"[graph_builder] Graph: {n_total} nodes | {n_funcs} functions | "
        f"{n_calls} call edges | {n_imports} import edges"
    )
    print(
        f"[graph_builder] Added edges -> CALLS: {call_edges}, IMPORTS: {import_edges}"
    )

    return G
