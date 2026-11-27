import { useMutation, useQuery } from "@tanstack/react-query";
import { BackendApi } from "../api/BackendApi";
import { IngestRequest, QueryRequest } from "../api/schemas";

export function useStartIngestion() {
  return useMutation({
    mutationFn: (request: IngestRequest) => BackendApi.startIngestion(request),
  });
}

export function useIngestionStatus(jobId: string | null) {
  return useQuery({
    queryKey: ["ingestion-status", jobId],
    queryFn: () => BackendApi.getIngestionStatus(jobId as string),
    enabled: Boolean(jobId),
    staleTime: 0,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === "ready" || status === "failed" ? false : 1300;
    },
  });
}

export function useAskRepository() {
  return useMutation({
    mutationFn: (request: QueryRequest) => BackendApi.askRepository(request),
  });
}

export function useRepositoryGraph(repositoryId: string) {
  return useQuery({
    queryKey: ["repository-graph", repositoryId],
    queryFn: () => BackendApi.getRepositoryGraph(repositoryId),
    enabled: Boolean(repositoryId),
  });
}

export function useRepositoryNode(repositoryId: string, nodeId: string | null) {
  return useQuery({
    queryKey: ["repository-node", repositoryId, nodeId],
    queryFn: () => BackendApi.getRepositoryNode(repositoryId, nodeId as string),
    enabled: Boolean(repositoryId && nodeId),
  });
}

export function useFlashcards(repositoryId: string) {
  return useQuery({
    queryKey: ["flashcards", repositoryId],
    queryFn: () => BackendApi.getFlashcards(repositoryId),
    enabled: false,
  });
}
