export type IngestionStage =
  | "queued"
  | "cloning"
  | "parsing"
  | "chunking"
  | "embedding"
  | "persisting"
  | "ready"
  | "failed"
  | "already_exists";

export interface IngestRequest {
  github_url: string;
  branch: string;
}
export interface IngestionJob {
  job_id?: string;
  repository_id: string;
  github_url: string;
  branch?: string;
  status: IngestionStage;
  error?: string | null;
}
export interface Repository {
  id: string;
  name: string;
  lastOpenedAt?: number;
}

export interface QueryRequest {
  repository_id: string;
  query: string;
}
export interface Citation {
  node_id?: string;
  file_path?: string;
  path?: string;
  start_line?: number;
  end_line?: number;
  [key: string]: unknown;
}
export interface QueryResponse {
  answer: string;
  citations?: Citation[];
  used_chunks?: Citation[];
  retrieval?: {
    route?: string;
    intent?: string;
    evidence_count?: number;
    [key: string]: unknown;
  };
  judge?: { confidence?: number; [key: string]: unknown };
}

export interface GraphNode {
  id: string;
  label?: string;
  name?: string;
  type?: string;
  [key: string]: unknown;
}
export interface GraphEdge {
  source: string;
  target: string;
  type?: string;
  [key: string]: unknown;
}
export interface RepositoryGraph {
  nodes: GraphNode[];
  edges: GraphEdge[];
}
export interface NodeDetails {
  node: {
    id: string;
    type?: string;
    file_path?: string;
    name?: string;
    start_line?: number;
    end_line?: number;
    source_code?: string;
  } | null;
  relationships?: GraphEdge[];
}
export interface Flashcard {
  question: string;
  answer: string;
  node_id: string;
  file_path: string;
  start_line?: number;
  end_line?: number;
}
export interface FlashcardsResponse {
  cards: Flashcard[];
}

export function isIngestionJob(value: unknown): value is IngestionJob {
  const item = value as Partial<IngestionJob> | null;
  return Boolean(
    item &&
    typeof item.repository_id === "string" &&
    typeof item.status === "string" &&
    (item.status === "already_exists" || typeof item.job_id === "string"),
  );
}

export function isQueryResponse(value: unknown): value is QueryResponse {
  const item = value as Partial<QueryResponse> | null;
  return Boolean(item && typeof item.answer === "string");
}

export function isRepositoryGraph(value: unknown): value is RepositoryGraph {
  const item = value as Partial<RepositoryGraph> | null;
  return Boolean(
    item && Array.isArray(item.nodes) && Array.isArray(item.edges),
  );
}

export function isFlashcardsResponse(
  value: unknown,
): value is FlashcardsResponse {
  const item = value as Partial<FlashcardsResponse> | null;
  return Boolean(item && Array.isArray(item.cards));
}
