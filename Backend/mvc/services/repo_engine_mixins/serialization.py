from typing import Dict, List, Sequence, Tuple

from mvc.schemas import CandidateChunk, EvidenceChunk, GraphEdge, GraphNode, GraphPayload


class SerializationMixin:
    def serialize_evidence(self, selected_chunks: Sequence[CandidateChunk]) -> List[EvidenceChunk]:
        evidence: List[EvidenceChunk] = []
        for chunk in selected_chunks:
            evidence.append(
                EvidenceChunk(
                    chunk_id=chunk.chunk_id,
                    node_id=chunk.node_id,
                    file_path=str(
                        chunk.metadata.get("file_path")
                        or chunk.metadata.get("file")
                        or "unknown"
                    ),
                    function_name=str(
                        chunk.metadata.get("function_name")
                        or chunk.metadata.get("func_name")
                        or chunk.metadata.get("name")
                        or chunk.node_id
                    ),
                    start_line=int(chunk.metadata.get("start_line") or 0),
                    end_line=int(chunk.metadata.get("end_line") or 0),
                    chunk_type=str(
                        chunk.metadata.get("chunk_type")
                        or chunk.metadata.get("node_type")
                        or "function"
                    ),
                    summary=str(chunk.metadata.get("summary") or ""),
                    score=float(chunk.composite_score or chunk.similarity_score or 0.0),
                )
            )
        return evidence

    def serialize_graph(self, selected_chunks: Sequence[CandidateChunk]) -> GraphPayload:
        nodes: Dict[str, GraphNode] = {}
        edges: Dict[Tuple[str, str, str], GraphEdge] = {}
        highlighted: List[str] = []

        for chunk in selected_chunks:
            file_path = str(
                chunk.metadata.get("file_path")
                or chunk.metadata.get("file")
                or "unknown"
            )
            file_node = f"file::{file_path}"
            if file_node not in nodes:
                nodes[file_node] = GraphNode(
                    id=file_node,
                    label=file_path,
                    type="file",
                    file=file_path,
                )

            nodes[chunk.node_id] = GraphNode(
                id=chunk.node_id,
                label=str(
                    chunk.metadata.get("function_name")
                    or chunk.metadata.get("func_name")
                    or chunk.node_id
                ),
                type=str(
                    chunk.metadata.get("node_type")
                    or chunk.metadata.get("chunk_type")
                    or "function"
                ),
                file=file_path,
                line_start=int(chunk.metadata.get("start_line") or 0),
                line_end=int(chunk.metadata.get("end_line") or 0),
            )
            key = (file_node, chunk.node_id, "contains")
            edges[key] = GraphEdge(source=file_node, target=chunk.node_id, type="contains")

            for edge in chunk.edge_path:
                src = str(edge.get("source", ""))
                tgt = str(edge.get("target", ""))
                etype = str(edge.get("type", ""))
                if src and tgt:
                    edges[(src, tgt, etype)] = GraphEdge(
                        source=src,
                        target=tgt,
                        type=etype,
                        confidence=(
                            str(edge.get("resolution_confidence"))
                            if edge.get("resolution_confidence") is not None
                            else None
                        ),
                        resolution_mode=(
                            str(edge.get("resolution_mode"))
                            if edge.get("resolution_mode") is not None
                            else None
                        ),
                        ambiguous=(
                            bool(edge.get("resolution_ambiguous"))
                            if edge.get("resolution_ambiguous") is not None
                            else None
                        ),
                    )

            if chunk.edge_path:
                for edge in chunk.edge_path:
                    if edge.get("source"):
                        highlighted.append(edge["source"])
                last_target = chunk.edge_path[-1].get("target")
                if last_target:
                    highlighted.append(last_target)

        return GraphPayload(
            nodes=list(nodes.values()),
            edges=list(edges.values()),
            highlighted_path=list(dict.fromkeys(highlighted)),
        )
