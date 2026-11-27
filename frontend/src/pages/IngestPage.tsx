import { FormEvent, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Check, LoaderCircle } from "lucide-react";
import {
  useIngestionStatus,
  useStartIngestion,
} from "../queries/backendQueries";
import type { Repository } from "../api/schemas";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { Input } from "../components/ui/Input";
import { PageHeader } from "../components/ui/PageHeader";

const stages = ["cloning", "parsing", "embedding", "persisting", "ready"];

export function IngestPage({
  onReady,
}: {
  onReady: (repository: Repository) => void;
}) {
  const [url, setUrl] = useState("");
  const [branch, setBranch] = useState("main");
  const [jobId, setJobId] = useState<string | null>(null);
  const [error, setError] = useState("");
  const navigate = useNavigate();
  const start = useStartIngestion();
  const status = useIngestionStatus(jobId);
  const active =
    start.isPending ||
    Boolean(jobId && !["ready", "failed"].includes(status.data?.status || ""));

  useEffect(() => {
    if (status.data?.status !== "ready" || !jobId) return;
    const name =
      url
        .split("/")
        .filter(Boolean)
        .at(-1)
        ?.replace(/\.git$/, "") || status.data.repository_id;
    const repository = { id: status.data.repository_id, name };
    onReady(repository);
    navigate(`/query/${encodeURIComponent(repository.id)}`, { replace: true });
    setJobId(null);
  }, [
    status.data?.status,
    status.data?.repository_id,
    jobId,
    url,
    onReady,
    navigate,
  ]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    if (
      !/^https:\/\/github\.com\/[\w.-]+\/[\w.-]+\/?(?:\.git)?$/.test(url.trim())
    ) {
      setError("Enter a valid GitHub repository URL.");
      return;
    }
    try {
      const job = await start.mutateAsync({
        github_url: url.trim(),
        branch: branch.trim() || "main",
      });
      const name =
        url
          .split("/")
          .filter(Boolean)
          .at(-1)
          ?.replace(/\.git$/, "") || job.repository_id;
      if (job.status === "already_exists") {
        const repository = { id: job.repository_id, name };
        onReady(repository);
        navigate(`/query/${encodeURIComponent(repository.id)}`, {
          replace: true,
        });
        return;
      }
      if (!job.job_id)
        throw new Error("The ingestion service did not return a job ID.");
      setJobId(job.job_id);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Ingestion failed.");
    }
  }

  const currentStage = status.data?.status || (start.isPending ? "queued" : "");
  return (
    <div className="mx-auto max-w-3xl px-5 py-10 md:px-8">
      <PageHeader
        eyebrow="Repository onboarding"
        title="Connect a repository"
        description="Index a public GitHub repository to ask questions and explore its code relationships."
      />
      <Card className="mt-8 p-6 md:p-8">
        <form onSubmit={submit} className="space-y-5">
          <label className="block text-sm font-medium">
            GitHub repository URL
            <Input
              value={url}
              onChange={(event) => setUrl(event.target.value)}
              disabled={active}
              placeholder="https://github.com/owner/repository"
              className="mt-2"
            />
          </label>
          <label className="block text-sm font-medium">
            Branch{" "}
            <span className="ml-1 text-[11px] font-normal text-[var(--tm-muted)]">
              Optional
            </span>
            <Input
              value={branch}
              onChange={(event) => setBranch(event.target.value)}
              disabled={active}
              placeholder="main"
              className="mt-2"
            />
          </label>
          <Button type="submit" disabled={active} className="w-full">
            {active && <LoaderCircle className="h-4 w-4 animate-spin" />}
            <span>{active ? `Indexing: ${currentStage}` : "Start indexing"}</span>
          </Button>
        </form>
        {error && (
          <div className="mt-5 rounded-lg border border-red-500/20 bg-red-500/5 p-3 text-sm text-[var(--tm-error)]">
            {error}
          </div>
        )}
        {jobId && (
          <div className="mt-8 border-t border-[var(--tm-border)] pt-6">
            <div className="flex items-center justify-between">
              <span className="text-sm font-medium">
                Building your code map
              </span>
              <Badge tone={currentStage === "failed" ? "error" : "neutral"}>
                {currentStage}
              </Badge>
            </div>
            <div className="mt-5 grid gap-3 sm:grid-cols-5">
              {stages.map((stage, index) => {
                const complete = stages.indexOf(currentStage) >= index;
                return (
                  <div
                    key={stage}
                    className="flex items-center gap-2 text-xs text-[var(--tm-muted)]"
                  >
                    <span
                      className={`grid h-6 w-6 place-items-center rounded-full ${complete ? "bg-[var(--tm-primary)] text-white" : "bg-[var(--tm-elevated)]"}`}
                    >
                      {complete ? <Check className="h-3.5 w-3.5" /> : index + 1}
                    </span>
                    <span className="capitalize">{stage}</span>
                  </div>
                );
              })}
            </div>
          </div>
        )}
      </Card>
    </div>
  );
}
