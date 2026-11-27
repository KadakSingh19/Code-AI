

import os
import pickle
from collections import deque
import networkx as nx

class GraphStore:
    """
    Thin wrapper around a NetworkX DiGraph.
    Supports save/load from disk so re-parsing is skipped on reruns.
    """
    def __init__(self, store_dir: str = "./graph_store"):
        self.store_dir = store_dir
        try:
            os.makedirs(store_dir, exist_ok=True)
        except (OSError, PermissionError) as e:
            print(f"Warning: Could not create graph store directory {store_dir}: {e}")
            # Use a temporary directory as fallback
            import tempfile
            self.store_dir = tempfile.mkdtemp(prefix="tracemind_graph_")
            print(f"Using temporary directory: {self.store_dir}")
        self.graph_path = os.path.join(store_dir, "graph.pkl")
        self.G: nx.DiGraph = None

    def set_graph(self, G: nx.DiGraph):
        self.G = G

    def save(self):
        with open(self.graph_path, "wb") as f:
            pickle.dump(self.G, f)
        print(f"[graph_store] Graph saved ({self.G.number_of_nodes()} nodes) → {self.graph_path}")

    def load(self) -> nx.DiGraph:
        with open(self.graph_path, "rb") as f:
            self.G = pickle.load(f)
        print(f"[graph_store] Graph loaded ({self.G.number_of_nodes()} nodes)")
        return self.G

    def neighbors(self, node_id: str, edge_type: str = None):
        """Get neighbors of a node, optionally filtered by edge type."""
        if edge_type:
            return [
                n for n in self.G.successors(node_id)
                if self.G[node_id][n].get("edge_type") == edge_type
            ]
        return list(self.G.successors(node_id))

    def get_node(self, node_id: str) -> dict:
        return self.G.nodes.get(node_id, {})

    def callers_of(self, node_id: str):
        """Who calls this function? (reverse edges)"""
        return [
            n for n in self.G.predecessors(node_id)
            if self.G[n][node_id].get("edge_type") == "calls"
        ]

    def callees_of(self, node_id: str):
        """What does this function call?"""
        return self.neighbors(node_id, edge_type="calls")

    def traverse(self, seed_node_id: str, max_hops: int, allowed_edge_types=None):
        if self.G is None or not self.G.has_node(seed_node_id):
            return []

        allowed = {edge_type.lower() for edge_type in allowed_edge_types} if allowed_edge_types else None
        visited = {seed_node_id}
        queue = deque([(seed_node_id, 0, [seed_node_id], [])])
        results = []

        while queue:
            node_id, depth, path_nodes, path_edges = queue.popleft()
            if depth >= max_hops:
                continue

            for neighbor in self.G.successors(node_id):
                edge_attrs = self.G[node_id][neighbor]
                edge_type = str(edge_attrs.get("edge_type", "")).lower()
                if allowed is not None and edge_type not in allowed:
                    continue

                edge_entry = {
                    "source": node_id,
                    "target": neighbor,
                    "type": edge_type,
                }
                if "resolution_mode" in edge_attrs:
                    edge_entry["resolution_mode"] = edge_attrs.get("resolution_mode")
                if "resolution_confidence" in edge_attrs:
                    edge_entry["resolution_confidence"] = edge_attrs.get("resolution_confidence")
                if "resolution_score" in edge_attrs:
                    edge_entry["resolution_score"] = edge_attrs.get("resolution_score")
                if "resolution_ambiguous" in edge_attrs:
                    edge_entry["resolution_ambiguous"] = edge_attrs.get("resolution_ambiguous")
                if "raw_call" in edge_attrs:
                    edge_entry["raw_call"] = edge_attrs.get("raw_call")

                next_path_nodes = path_nodes + [neighbor]
                next_path_edges = path_edges + [edge_entry]
                results.append({
                    "node_id": neighbor,
                    "metadata": dict(self.G.nodes[neighbor]),
                    "depth": depth + 1,
                    "path_nodes": next_path_nodes,
                    "path_edges": next_path_edges,
                })

                if neighbor not in visited and depth + 1 < max_hops:
                    visited.add(neighbor)
                    queue.append((neighbor, depth + 1, next_path_nodes, next_path_edges))

        return results

    def get_node_by_chunk_id(self, chunk_id: str):
        for node_id, attrs in self.G.nodes(data=True):
            if attrs.get("chunk_id") == chunk_id or node_id == chunk_id:
                return node_id, attrs
        return None, {}

    def stats(self):
        G = self.G
        n_funcs = sum(1 for _, d in G.nodes(data=True) if d.get("node_type") == "function")
        n_calls = sum(1 for _, _, d in G.edges(data=True) if d.get("edge_type") == "calls")
        return {"total_nodes": G.number_of_nodes(), "functions": n_funcs, "call_edges": n_calls}
