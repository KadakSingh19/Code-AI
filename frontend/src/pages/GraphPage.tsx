import { useState } from "react";
import { ArrowLeft, ArrowRight, BookOpen, Code2, Network } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import type { GraphNode } from "../api/schemas";
import {
  useFlashcards,
  useRepositoryGraph,
  useRepositoryNode,
} from "../queries/backendQueries";
import { GraphExplorer } from "../components/GraphExplorer";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { EmptyState } from "../components/ui/EmptyState";
import { ErrorState } from "../components/ui/ErrorState";
import { LoadingState } from "../components/ui/LoadingState";
import { PageHeader } from "../components/ui/PageHeader";

export function GraphPage() {
  const { id = "" } = useParams();
  const graph = useRepositoryGraph(id);
  const [selected, setSelected] = useState<GraphNode | null>(null);
  const [tab, setTab] = useState<"graph" | "cards">("graph");
  const node = useRepositoryNode(id, selected?.id || null);
  const cards = useFlashcards(id);

  return (
    <div className="mx-auto max-w-7xl px-5 py-8 md:px-8">
      <PageHeader
        eyebrow="Repository map"
        title="Explore your codebase"
        description="Inspect relationships, source details, and study cards generated from indexed code."
        actions={
          <Link to={`/query/${encodeURIComponent(id)}`}>
            <Button variant="secondary">
              <Code2 className="h-4 w-4" />
              Ask a question
            </Button>
          </Link>
        }
      />
      <div className="mt-7 flex gap-1 border-b border-[var(--tm-border)]">
        <button
          onClick={() => setTab("graph")}
          className={`inline-flex items-center gap-2 border-b-2 px-3 py-3 text-sm font-medium ${tab === "graph" ? "border-[var(--tm-primary)] text-[var(--tm-primary)]" : "border-transparent text-[var(--tm-muted)]"}`}
        >
          <Network className="h-4 w-4" />
          Relationship graph
        </button>
        <button
          onClick={() => setTab("cards")}
          className={`inline-flex items-center gap-2 border-b-2 px-3 py-3 text-sm font-medium ${tab === "cards" ? "border-[var(--tm-primary)] text-[var(--tm-primary)]" : "border-transparent text-[var(--tm-muted)]"}`}
        >
          <BookOpen className="h-4 w-4" />
          Flashcards
        </button>
      </div>
      {tab === "graph" ? (
        <GraphView
          graph={graph.data}
          loading={graph.isLoading}
          error={graph.error}
          selected={selected}
          setSelected={setSelected}
          node={node.data?.node}
        />
      ) : (
        <FlashcardView query={cards} />
      )}
    </div>
  );
}

function GraphView({
  graph,
  loading,
  error,
  selected,
  setSelected,
  node,
}: {
  graph?: {
    nodes: GraphNode[];
    edges: { source: string; target: string; type?: string }[];
  };
  loading: boolean;
  error: Error | null;
  selected: GraphNode | null;
  setSelected: (node: GraphNode | null) => void;
  node?: {
    file_path?: string;
    start_line?: number;
    end_line?: number;
    source_code?: string;
  } | null;
}) {
  if (loading) return <LoadingState label="Loading repository graph…" />;
  if (error) return <ErrorState message={error.message} />;
  if (!graph?.nodes.length)
    return (
      <EmptyState
        title="No graph data yet"
        description="The repository may still be indexing, or its graph is not available."
      />
    );
  return (
    <div
      className={`mt-5 grid gap-4 ${selected ? "lg:grid-cols-[minmax(0,1fr)_320px]" : "grid-cols-1"}`}
    >
      <GraphExplorer
        nodes={graph.nodes}
        edges={graph.edges}
        onSelect={setSelected}
      />
      {selected && <NodeDetails selected={selected} node={node} />}
    </div>
  );
}

function NodeDetails({
  selected,
  node,
}: {
  selected: GraphNode;
  node?: {
    file_path?: string;
    start_line?: number;
    end_line?: number;
    source_code?: string;
  } | null;
}) {
  return (
    <Card className="h-fit p-5">
      <div className="flex items-center justify-between">
        <Badge>{selected.type || "node"}</Badge>
        <span className="text-[11px] text-[var(--tm-muted)]">
          Source details
        </span>
      </div>
      <h2 className="mt-4 break-words text-sm font-semibold">
        {selected.label || selected.name || selected.id}
      </h2>
      {node ? (
        <>
          <p className="mt-3 break-words font-mono text-[11px] text-[var(--tm-primary)]">
            {node.file_path}:{node.start_line || 1}
            {node.end_line ? `–${node.end_line}` : ""}
          </p>
          <pre className="mt-4 max-h-[440px] overflow-auto whitespace-pre-wrap rounded-lg bg-[var(--tm-elevated)] p-3 font-mono text-xs leading-6 text-[var(--tm-foreground)]">
            {node.source_code || "Source unavailable."}
          </pre>
        </>
      ) : (
        <LoadingState label="Loading source…" />
      )}
    </Card>
  );
}

function FlashcardView({ query }: { query: ReturnType<typeof useFlashcards> }) {
  const [index, setIndex] = useState(0);
  const [revealed, setRevealed] = useState(false);
  const cards = query.data?.cards || [];
  const card = cards[index];
  return (
    <Card className="mt-5 p-5 md:p-8">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-[var(--tm-primary)]">
            Study mode
          </p>
          <h2 className="mt-1 text-lg font-semibold">Review this repository</h2>
          <p className="mt-1 text-sm text-[var(--tm-muted)]">
            Flashcards are generated from indexed functions and cached for this
            repository.
          </p>
        </div>
        <Button onClick={() => query.refetch()} disabled={query.isFetching}>
          {query.isFetching
            ? "Generating…"
            : cards.length
              ? "Generate again"
              : "Generate flashcards"}
        </Button>
      </div>
      {query.error && (
        <p className="mt-5 text-sm text-[var(--tm-error)]">
          {query.error.message}
        </p>
      )}
      {!query.isFetching && !card && !query.error && (
        <EmptyState
          title="No cards loaded"
          description="Generate a set of source-grounded study cards to begin."
        />
      )}
      {card && (
        <>
          <button
            onClick={() => setRevealed((value) => !value)}
            className="mx-auto mt-8 flex min-h-72 w-full max-w-3xl flex-col items-start justify-center rounded-xl border border-[var(--tm-border)] bg-[var(--tm-elevated)] p-8 text-left transition-colors hover:border-[var(--tm-primary)]"
          >
            <span className="text-[11px] font-semibold uppercase tracking-[0.14em] text-[var(--tm-primary)]">
              {revealed ? "Answer" : "Question"}
            </span>
            <strong className="mt-5 text-xl leading-8 text-[var(--tm-foreground)]">
              {revealed ? card.answer : card.question}
            </strong>
            <span className="mt-auto text-xs text-[var(--tm-muted)]">
              Click to {revealed ? "hide" : "reveal"}
            </span>
          </button>
          <div className="mx-auto mt-5 flex w-full max-w-3xl items-center justify-between">
            <Button
              variant="secondary"
              disabled={cards.length < 2}
              onClick={() => {
                setIndex((index - 1 + cards.length) % cards.length);
                setRevealed(false);
              }}
            >
              <ArrowLeft className="h-4 w-4" />
              Previous
            </Button>
            <span className="text-xs text-[var(--tm-muted)]">
              Card {index + 1} of {cards.length}
            </span>
            <Button
              variant="secondary"
              disabled={cards.length < 2}
              onClick={() => {
                setIndex((index + 1) % cards.length);
                setRevealed(false);
              }}
            >
              Next
              <ArrowRight className="h-4 w-4" />
            </Button>
          </div>
        </>
      )}
    </Card>
  );
}

