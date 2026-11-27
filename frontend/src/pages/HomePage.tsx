import {
  ArrowRight,
  Boxes,
  GitBranch,
  MessageSquare,
  Network,
  Sparkles,
} from "lucide-react";
import { Link } from "react-router-dom";
import type { Repository } from "../api/schemas";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { PageHeader } from "../components/ui/PageHeader";

export function HomePage({ repository }: { repository: Repository | null }) {
  if (repository) return <ReturningHome repository={repository} />;
  return (
    <div className="mx-auto max-w-5xl px-5 py-16 md:px-8 md:py-24">
      <div className="max-w-2xl">
        <div className="inline-flex items-center gap-2 rounded-full border border-[var(--tm-border)] bg-[var(--tm-surface)] px-3 py-1.5 text-[11px] font-medium text-[var(--tm-muted)]">
          <Sparkles className="h-3.5 w-3.5 text-[var(--tm-primary)]" />
          Repository intelligence
        </div>
        <h1 className="mt-6 text-4xl font-semibold tracking-tight text-[var(--tm-foreground)] md:text-6xl">
          Understand any codebase
          <span className="text-[var(--tm-primary)]">.</span>
        </h1>
        <p className="mt-5 max-w-xl text-base leading-7 text-[var(--tm-muted)]">
          Connect a GitHub repository, explore how its code relates, and ask
          grounded questions with source-aware answers.
        </p>
        <Link to="/ingest" className="mt-8 inline-flex">
          <Button>
            Connect a repository <ArrowRight className="h-4 w-4" />
          </Button>
        </Link>
      </div>
      <div className="mt-20 grid gap-3 md:grid-cols-3">
        {[
          [
            GitBranch,
            "Index your code",
            "Build a searchable map of files, symbols, and relationships.",
          ],
          [
            MessageSquare,
            "Ask with context",
            "Get answers grounded in the source you are trying to understand.",
          ],
          [
            Network,
            "Trace relationships",
            "Follow callers, dependencies, and structural connections visually.",
          ],
        ].map(([Icon, title, description]) => (
          <Card key={String(title)} className="p-5">
            <Icon className="h-5 w-5 text-[var(--tm-primary)]" />
            <h2 className="mt-5 text-sm font-semibold">{String(title)}</h2>
            <p className="mt-2 text-sm leading-6 text-[var(--tm-muted)]">
              {String(description)}
            </p>
          </Card>
        ))}
      </div>
    </div>
  );
}

function ReturningHome({ repository }: { repository: Repository }) {
  return (
    <div className="mx-auto max-w-6xl px-5 py-10 md:px-8">
      <PageHeader
        eyebrow="Workspace"
        title={`Welcome back to ${repository.name}`}
        description="Continue exploring the indexed codebase or open a different repository from the sidebar."
        actions={
          <Link to={`/query/${encodeURIComponent(repository.id)}`}>
            <Button>
              Ask TraceMind <ArrowRight className="h-4 w-4" />
            </Button>
          </Link>
        }
      />
      <div className="mt-8 grid gap-4 md:grid-cols-3">
        <Link to={`/query/${encodeURIComponent(repository.id)}`}>
          <Card className="group p-5 transition-colors hover:border-[var(--tm-primary)]">
            <MessageSquare className="h-5 w-5 text-[var(--tm-primary)]" />
            <h2 className="mt-5 text-sm font-semibold">
              Ask about this repository
            </h2>
            <p className="mt-2 text-sm text-[var(--tm-muted)]">
              Understand architecture, behavior, and implementation details.
            </p>
            <ArrowRight className="mt-6 h-4 w-4 text-[var(--tm-muted)] transition-transform group-hover:translate-x-1" />
          </Card>
        </Link>
        <Link to={`/graph/${encodeURIComponent(repository.id)}`}>
          <Card className="group p-5 transition-colors hover:border-[var(--tm-primary)]">
            <Network className="h-5 w-5 text-[var(--tm-primary)]" />
            <h2 className="mt-5 text-sm font-semibold">
              Explore the code graph
            </h2>
            <p className="mt-2 text-sm text-[var(--tm-muted)]">
              Inspect files, functions, classes, and relationships.
            </p>
            <ArrowRight className="mt-6 h-4 w-4 text-[var(--tm-muted)] transition-transform group-hover:translate-x-1" />
          </Card>
        </Link>
        <Link to="/ingest">
          <Card className="group p-5 transition-colors hover:border-[var(--tm-primary)]">
            <Boxes className="h-5 w-5 text-[var(--tm-primary)]" />
            <h2 className="mt-5 text-sm font-semibold">
              Add another repository
            </h2>
            <p className="mt-2 text-sm text-[var(--tm-muted)]">
              Index another public GitHub repository in this workspace.
            </p>
            <ArrowRight className="mt-6 h-4 w-4 text-[var(--tm-muted)] transition-transform group-hover:translate-x-1" />
          </Card>
        </Link>
      </div>
    </div>
  );
}
