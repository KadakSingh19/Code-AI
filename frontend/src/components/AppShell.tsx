import { useEffect, useState, type ReactNode } from "react";
import {
  FolderGit2,
  GitBranch,
  LayoutDashboard,
  MessageSquare,
  Moon,
  PanelLeft,
  Search,
  Sun,
  Workflow,
  X,
} from "lucide-react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import type { Repository } from "../api/schemas";
import { IconButton } from "./ui/IconButton";

export function AppShell({
  repositories,
  children,
}: {
  repositories: Repository[];
  children: ReactNode;
}) {
  const location = useLocation();
  const navigate = useNavigate();
  const [dark, setDark] = useState(
    () => localStorage.getItem("tracemind.theme") !== "light",
  );
  const [mobileOpen, setMobileOpen] = useState(false);
  const [commandOpen, setCommandOpen] = useState(false);
  const routeRepositoryId = location.pathname.split("/")[2];
  const repository =
    repositories.find((item) => item.id === routeRepositoryId) ||
    repositories[0] ||
    null;

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    localStorage.setItem("tracemind.theme", dark ? "dark" : "light");
  }, [dark]);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setCommandOpen((value) => !value);
      }
      if (event.key === "Escape") setCommandOpen(false);
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const navClass = ({ isActive }: { isActive: boolean }) =>
    `flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm transition-colors ${isActive ? "bg-blue-500/10 text-[var(--tm-primary)]" : "text-[var(--tm-muted)] hover:bg-[var(--tm-elevated)] hover:text-[var(--tm-foreground)]"}`;

  return (
    <div className="min-h-[100dvh] bg-[var(--tm-background)] text-[var(--tm-foreground)] md:flex md:h-[100dvh] md:overflow-hidden">
      <div className="flex h-14 items-center justify-between border-b border-[var(--tm-border)] bg-[var(--tm-sidebar)] px-4 md:hidden">
        <Link to="/" className="flex items-center gap-2 font-semibold">
          <span className="grid h-7 w-7 place-items-center rounded-md bg-[var(--tm-primary)] text-xs text-white">
            T
          </span>
          TraceMind
        </Link>
        <IconButton
          label="Open navigation"
          onClick={() => setMobileOpen((value) => !value)}
        >
          <PanelLeft className="h-4 w-4" />
        </IconButton>
      </div>
      <aside
        className={`${mobileOpen ? "block" : "hidden"} absolute inset-x-0 top-14 z-30 border-b border-[var(--tm-border)] bg-[var(--tm-sidebar)] p-4 md:relative md:inset-auto md:block md:h-[100dvh] md:w-60 md:shrink-0 md:border-b-0 md:border-r md:p-4`}
      >
        <Link
          to="/"
          className="hidden items-center gap-3 px-2 py-2 font-semibold md:flex"
        >
          <span className="grid h-8 w-8 place-items-center rounded-lg bg-[var(--tm-primary)] text-sm text-white">
            T
          </span>
          <span>
            TraceMind
            <small className="block text-[9px] font-medium tracking-[0.16em] text-[var(--tm-muted)]">
              CODE INTELLIGENCE
            </small>
          </span>
        </Link>
        <nav className="mt-4 space-y-1">
          <p className="px-3 pb-2 text-[10px] font-semibold uppercase tracking-widest text-[var(--tm-muted)]">
            Workspace
          </p>
          <NavLink end to="/" onClick={() => setMobileOpen(false)} className={navClass}>
            <LayoutDashboard className="h-4 w-4" />
            Overview
          </NavLink>
          <NavLink to="/ingest" onClick={() => setMobileOpen(false)} className={navClass}>
            <GitBranch className="h-4 w-4" />
            Connect repository
          </NavLink>
        </nav>
        <button
          onClick={() => setCommandOpen(true)}
          className="mt-5 flex w-full items-center justify-between rounded-lg border border-[var(--tm-border)] px-3 py-2 text-xs text-[var(--tm-muted)] hover:bg-[var(--tm-elevated)]"
        >
          <span className="inline-flex items-center gap-2">
            <Search className="h-3.5 w-3.5" />
            Quick search
          </span>
          <kbd className="rounded border border-[var(--tm-border)] px-1.5 py-0.5 text-[10px]">
            ⌘K
          </kbd>
        </button>
        {repositories.length > 0 && (
          <section className="mt-7">
            <p className="px-3 pb-2 text-[10px] font-semibold uppercase tracking-widest text-[var(--tm-muted)]">
              Recent repositories
            </p>
            <div className="space-y-1">
              {repositories.map((item) => (
                <div
                  key={item.id}
                  className={`rounded-lg ${repository?.id === item.id ? "bg-blue-500/10" : ""}`}
                >
                  <Link
                    to={`/query/${encodeURIComponent(item.id)}`}
                    className="flex items-center gap-2 truncate px-3 py-2 text-sm font-medium text-[var(--tm-foreground)]"
                  >
                    <FolderGit2 className="h-4 w-4 shrink-0 text-[var(--tm-muted)]" />
                    {item.name}
                  </Link>
                  <div className="flex gap-3 px-9 pb-2 text-[11px] text-[var(--tm-muted)]">
                    <Link
                      to={`/query/${encodeURIComponent(item.id)}`}
                      className="inline-flex items-center gap-1 hover:text-[var(--tm-primary)]"
                    >
                      <MessageSquare className="h-3 w-3" />
                      Chat
                    </Link>
                    <Link
                      to={`/graph/${encodeURIComponent(item.id)}`}
                      className="inline-flex items-center gap-1 hover:text-[var(--tm-primary)]"
                    >
                      <Workflow className="h-3 w-3" />
                      Graph
                    </Link>
                  </div>
                </div>
              ))}
            </div>
          </section>
        )}
        <div className="mt-8 flex items-center gap-1 border-t border-[var(--tm-border)] pt-4">
          <IconButton
            label={dark ? "Use light mode" : "Use dark mode"}
            onClick={() => setDark((value) => !value)}
          >
            {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          </IconButton>
          <span className="text-xs text-[var(--tm-muted)]">
            {dark ? "Dark mode" : "Light mode"}
          </span>
        </div>
      </aside>
      <main className="min-w-0 flex-1 md:h-[100dvh] md:overflow-y-auto">
        <header className="sticky top-0 z-20 flex h-14 items-center justify-between border-b border-[var(--tm-border)] bg-[var(--tm-background)]/90 px-5 backdrop-blur md:px-8">
          <span className="truncate text-xs text-[var(--tm-muted)]">
            Workspace {repository ? `/ ${repository.name}` : ""}
          </span>
          <Link
            to="/ingest"
            className="text-xs font-medium text-[var(--tm-primary)] hover:text-[var(--tm-primary-hover)]"
          >
            ＋ {repository ? "Add repository" : "Connect repository"}
          </Link>
        </header>
        {children}
      </main>
      {commandOpen && (
        <div
          className="fixed inset-0 z-50 flex items-start justify-center bg-black/50 px-4 pt-[14vh]"
          onMouseDown={(event) => {
            if (event.currentTarget === event.target) setCommandOpen(false);
          }}
        >
          <div className="w-full max-w-lg overflow-hidden rounded-xl border border-[var(--tm-border)] bg-[var(--tm-surface)] shadow-2xl">
            <div className="flex items-center justify-between border-b border-[var(--tm-border)] px-4 py-3">
              <span className="text-sm font-semibold">Quick search</span>
              <button
                onClick={() => setCommandOpen(false)}
                className="text-[var(--tm-muted)]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="p-2">
              <CommandItem
                label="Go to overview"
                onClick={() => {
                  navigate("/");
                  setCommandOpen(false);
                }}
              />
              <CommandItem
                label="Connect a repository"
                onClick={() => {
                  navigate("/ingest");
                  setCommandOpen(false);
                }}
              />
              {repositories.map((item) => (
                <CommandItem
                  key={item.id}
                  label={`Open ${item.name} chat`}
                  onClick={() => {
                    navigate(`/query/${encodeURIComponent(item.id)}`);
                    setCommandOpen(false);
                  }}
                />
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function CommandItem({
  label,
  onClick,
}: {
  label: string;
  onClick: () => void;
}) {
  return (
    <button
      onClick={onClick}
      className="flex w-full items-center rounded-lg px-3 py-2.5 text-left text-sm text-[var(--tm-muted)] hover:bg-[var(--tm-elevated)] hover:text-[var(--tm-foreground)]"
    >
      {label}
    </button>
  );
}
