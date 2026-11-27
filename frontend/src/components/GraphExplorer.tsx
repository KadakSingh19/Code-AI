import { useEffect, useMemo, useRef, useState } from "react";
import type { GraphEdge, GraphNode } from "../api/schemas";

const colors: Record<string, string> = {
  file: "#68b7ff",
  class: "#a985e8",
  function: "#ef9f46",
  module: "#68d391",
};

export function GraphExplorer({
  nodes,
  edges,
  onSelect,
}: {
  nodes: GraphNode[];
  edges: GraphEdge[];
  onSelect: (node: GraphNode | null) => void;
}) {
  const mount = useRef<HTMLDivElement>(null);
  const renderer = useRef<any>(null);
  const [search, setSearch] = useState("");
  const [labels, setLabels] = useState(true);
  const [force, setForce] = useState(true);
  const [zoom, setZoom] = useState(1);
  const matches = useMemo(
    () =>
      nodes.filter((node) =>
        `${node.label || ""} ${node.name || ""}`
          .toLowerCase()
          .includes(search.toLowerCase()),
      ),
    [nodes, search],
  );

  useEffect(() => {
    let cancelled = false;
    (async () => {
      const [{ default: Graphology }, { default: Sigma }, { default: layout }] =
        await Promise.all([
          import("graphology"),
          import("sigma"),
          import("graphology-layout-forceatlas2"),
        ]);
      if (cancelled || !mount.current) return;
      const graph = new Graphology({ multi: true });
      nodes.forEach((node, index) => {
        const id = String(node.id);
        if (graph.hasNode(id)) return;
        const angle = index * 2.39996;
        const radius = Math.sqrt(index + 1) * 3;
        graph.addNode(id, {
          label: String(node.label || node.name || id),
          x: Math.cos(angle) * radius,
          y: Math.sin(angle) * radius,
          size: node.type === "file" ? 8 : 5,
          color: colors[node.type || "function"] || "#94a3b8",
          attributes: node,
        });
      });
      edges.forEach((edge, index) => {
        const source = String(edge.source);
        const target = String(edge.target);
        if (graph.hasNode(source) && graph.hasNode(target) && source !== target)
          graph.addEdgeWithKey(`${index}-${source}-${target}`, source, target, {
            color: "#64748b",
            size: 0.7,
            type: "arrow",
          });
      });
      if (force && graph.order)
        layout.assign(graph, {
          iterations: 80,
          settings: {
            barnesHutOptimize: graph.order > 100,
            gravity: 1.1,
            scalingRatio: 9,
          },
        });
      renderer.current = new Sigma(graph, mount.current, {
        labelColor: { color: "#64748b" },
        labelFont: "Inter, sans-serif",
        labelSize: 10,
        labelRenderedSizeThreshold: labels ? 0 : 999,
        stagePadding: 35,
      } as any);
      renderer.current.on("clickNode", ({ node }: { node: string }) =>
        onSelect(graph.getNodeAttributes(node).attributes),
      );
      renderer.current.on("clickStage", () => onSelect(null));
    })();
    return () => {
      cancelled = true;
      renderer.current?.kill();
      renderer.current = null;
    };
  }, [nodes, edges, onSelect, force, labels]);

  function adjustZoom(amount: number) {
    const camera = renderer.current?.getCamera();
    if (!camera) return;
    const next = Math.max(0.5, Math.min(2, zoom + amount));
    setZoom(next);
    camera.animate({ ratio: 1 / next }, { duration: 250 });
  }

  return (
    <div className="relative min-h-[520px] overflow-hidden rounded-xl border border-[var(--tm-border)] bg-[var(--tm-surface)] md:min-h-[680px]">
      <div className="absolute inset-x-3 top-3 z-10 flex flex-wrap items-center gap-2 rounded-lg border border-[var(--tm-border)] bg-[var(--tm-background)]/95 p-2.5 text-xs text-[var(--tm-muted)] shadow-sm backdrop-blur md:inset-x-4 md:top-4">
        <span className="mr-1 font-medium text-[var(--tm-foreground)]">
          {nodes.length} nodes · {edges.length} edges
        </span>
        <button
          onClick={() => setLabels((value) => !value)}
          className="min-h-8 rounded-md border border-[var(--tm-border)] px-2.5 text-[var(--tm-foreground)] hover:bg-[var(--tm-elevated)]"
        >
          {labels ? "Hide labels" : "Show labels"}
        </button>
        <button
          onClick={() => setForce((value) => !value)}
          className="min-h-8 rounded-md border border-[var(--tm-border)] px-2.5 text-[var(--tm-foreground)] hover:bg-[var(--tm-elevated)]"
        >
          {force ? "Force on" : "Force off"}
        </button>
        <button
          onClick={() => adjustZoom(0.15)}
          className="min-h-8 min-w-8 rounded-md border border-[var(--tm-border)] text-[var(--tm-foreground)] hover:bg-[var(--tm-elevated)]"
        >
          ＋
        </button>
        <button
          onClick={() => adjustZoom(-0.15)}
          className="min-h-8 min-w-8 rounded-md border border-[var(--tm-border)] text-[var(--tm-foreground)] hover:bg-[var(--tm-elevated)]"
        >
          −
        </button>
        <button
          onClick={() =>
            renderer.current?.getCamera().animatedReset({ duration: 300 })
          }
          className="min-h-8 rounded-md border border-[var(--tm-border)] px-2.5 text-[var(--tm-foreground)] hover:bg-[var(--tm-elevated)]"
        >
          Reset
        </button>
        <input
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          placeholder="Search nodes"
          className="min-h-8 w-full rounded-md border border-[var(--tm-border)] bg-[var(--tm-surface)] px-2.5 text-xs text-[var(--tm-foreground)] outline-none placeholder:text-[var(--tm-muted)] focus:border-[var(--tm-primary)] sm:ml-auto sm:w-44"
        />
        {search && (
          <span className="text-[var(--tm-muted)]">
            {matches.length} match{matches.length === 1 ? "" : "es"}
          </span>
        )}
      </div>
      <div
        ref={mount}
        className="min-h-[520px] bg-[var(--tm-surface)] md:min-h-[680px]"
        aria-label="Interactive repository graph"
      />
    </div>
  );
}
