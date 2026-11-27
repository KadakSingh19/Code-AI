import { useState, type ReactNode } from "react";
import { Navigate, Route, Routes, useParams } from "react-router-dom";
import type { Repository } from "../api/schemas";
import { AppShell } from "../components/AppShell";
import { GraphPage } from "../pages/GraphPage";
import { HomePage } from "../pages/HomePage";
import { IngestPage } from "../pages/IngestPage";
import { QueryPage } from "../pages/QueryPage";

function loadRepositories(): Repository[] {
  try {
    const stored = JSON.parse(
      localStorage.getItem("tracemind.repositories") || "null",
    );
    if (Array.isArray(stored))
      return stored.filter((item) => item && typeof item.id === "string");
    const legacy = JSON.parse(
      localStorage.getItem("tracemind.repository") || "null",
    );
    return legacy && typeof legacy.id === "string" ? [legacy] : [];
  } catch {
    return [];
  }
}

export function App() {
  const [repositories, setRepositories] =
    useState<Repository[]>(loadRepositories);

  function ready(value: Repository) {
    const repository = { ...value, lastOpenedAt: Date.now() };
    const next = [
      repository,
      ...repositories.filter((item) => item.id !== repository.id),
    ].slice(0, 8);
    localStorage.setItem("tracemind.repositories", JSON.stringify(next));
    setRepositories(next);
  }

  return (
    <AppShell repositories={repositories}>
      <Routes>
        <Route
          path="/"
          element={<HomePage repository={repositories[0] || null} />}
        />
        <Route path="/ingest" element={<IngestPage onReady={ready} />} />
        <Route
          path="/query/:id"
          element={
            <Protected repositories={repositories}>
              <QueryPage />
            </Protected>
          }
        />
        <Route
          path="/graph/:id"
          element={
            <Protected repositories={repositories}>
              <GraphPage />
            </Protected>
          }
        />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </AppShell>
  );
}

function Protected({
  repositories,
  children,
}: {
  repositories: Repository[];
  children: ReactNode;
}) {
  const { id } = useParams();
  return repositories.some((repository) => repository.id === id) ? (
    children
  ) : (
    <Navigate to="/ingest" replace />
  );
}
