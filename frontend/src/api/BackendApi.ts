import { ingestionNetwork, queryNetwork } from "../network/NetworkManager";
import {
  FlashcardsResponse,
  GraphNode,
  IngestRequest,
  IngestionJob,
  NodeDetails,
  QueryRequest,
  QueryResponse,
  RepositoryGraph,
  isFlashcardsResponse,
  isIngestionJob,
  isQueryResponse,
  isRepositoryGraph,
} from "./schemas";

function checked<T>(
  value: unknown,
  guard: (value: unknown) => value is T,
  label: string,
): T {
  if (!guard(value))
    throw new Error(`Invalid ${label} response from the backend.`);
  return value;
}

export const BackendApi = {
  async startIngestion(request: IngestRequest) {
    const { data } = await ingestionNetwork.post<IngestionJob, IngestRequest>(
      "/ingest",
      request,
    );
    return checked(data, isIngestionJob, "ingestion");
  },

  async getIngestionStatus(jobId: string) {
    const { data } = await ingestionNetwork.get<IngestionJob>(
      `/ingestion-jobs/${encodeURIComponent(jobId)}`,
    );
    return checked(data, isIngestionJob, "ingestion status");
  },

  async askRepository(request: QueryRequest) {
    const { data } = await queryNetwork.post<QueryResponse, QueryRequest>(
      "/query",
      request,
    );
    return checked(data, isQueryResponse, "query");
  },

  async getRepositoryGraph(repositoryId: string) {
    const { data } = await queryNetwork.get<RepositoryGraph>(
      `/repositories/${encodeURIComponent(repositoryId)}/graph`,
    );
    return checked(data, isRepositoryGraph, "graph");
  },

  async getRepositoryNode(repositoryId: string, nodeId: string) {
    const { data } = await queryNetwork.get<NodeDetails>(
      `/repositories/${encodeURIComponent(repositoryId)}/nodes/${encodeURIComponent(nodeId)}`,
    );
    return data;
  },

  async getFlashcards(repositoryId: string) {
    const { data } = await queryNetwork.get<FlashcardsResponse>(
      `/repositories/${encodeURIComponent(repositoryId)}/flashcards`,
    );
    return checked(data, isFlashcardsResponse, "flashcards");
  },
};

export type { GraphNode };
