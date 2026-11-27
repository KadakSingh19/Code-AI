-- TraceMind Version 1 schema.
-- Apply after enabling: CREATE EXTENSION IF NOT EXISTS vector;

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS repositories (
    id UUID PRIMARY KEY,
    github_url TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    default_branch TEXT NOT NULL DEFAULT 'main',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS repository_versions (
    id UUID PRIMARY KEY,
    repository_id UUID NOT NULL REFERENCES repositories(id) ON DELETE CASCADE,
    branch TEXT NOT NULL,
    commit_sha TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('pending', 'processing', 'ready', 'failed')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at TIMESTAMPTZ,
    UNIQUE (repository_id, commit_sha)
);

CREATE INDEX IF NOT EXISTS repository_versions_repository_idx
    ON repository_versions(repository_id);

CREATE TABLE IF NOT EXISTS ingestion_jobs (
    id UUID PRIMARY KEY,
    repository_version_id UUID NOT NULL REFERENCES repository_versions(id) ON DELETE CASCADE,
    status TEXT NOT NULL CHECK (status IN ('queued', 'cloning', 'parsing', 'chunking', 'embedding', 'persisting', 'ready', 'failed')),
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS ingestion_jobs_status_idx ON ingestion_jobs(status);

CREATE TABLE IF NOT EXISTS files (
    id TEXT PRIMARY KEY,
    repository_version_id UUID NOT NULL REFERENCES repository_versions(id) ON DELETE CASCADE,
    path TEXT NOT NULL,
    language TEXT NOT NULL,
    source_code TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    UNIQUE (repository_version_id, path)
);

CREATE INDEX IF NOT EXISTS files_version_idx ON files(repository_version_id);
CREATE INDEX IF NOT EXISTS files_path_idx ON files(path);

CREATE TABLE IF NOT EXISTS classes (
    id TEXT PRIMARY KEY,
    file_id TEXT NOT NULL REFERENCES files(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    UNIQUE (file_id, name)
);

CREATE INDEX IF NOT EXISTS classes_file_idx ON classes(file_id);

CREATE TABLE IF NOT EXISTS functions (
    id TEXT PRIMARY KEY,
    file_id TEXT NOT NULL REFERENCES files(id) ON DELETE CASCADE,
    class_id TEXT REFERENCES classes(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    qualified_name TEXT NOT NULL,
    start_line INTEGER NOT NULL,
    end_line INTEGER NOT NULL,
    source_code TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS functions_file_idx ON functions(file_id);
CREATE INDEX IF NOT EXISTS functions_class_idx ON functions(class_id);
CREATE INDEX IF NOT EXISTS functions_name_idx ON functions(name);
CREATE INDEX IF NOT EXISTS functions_qualified_name_idx ON functions(qualified_name);

CREATE TABLE IF NOT EXISTS relationships (
    id BIGSERIAL PRIMARY KEY,
    repository_version_id UUID NOT NULL REFERENCES repository_versions(id) ON DELETE CASCADE,
    source_id TEXT NOT NULL,
    source_type TEXT NOT NULL CHECK (source_type IN ('file', 'class', 'function')),
    target_id TEXT NOT NULL,
    target_type TEXT NOT NULL CHECK (target_type IN ('file', 'class', 'function')),
    relationship_type TEXT NOT NULL CHECK (relationship_type IN ('contains', 'imports', 'calls')),
    UNIQUE (repository_version_id, source_id, target_id, relationship_type)
);

CREATE INDEX IF NOT EXISTS relationships_source_idx
    ON relationships(source_id, relationship_type);
CREATE INDEX IF NOT EXISTS relationships_target_idx
    ON relationships(target_id, relationship_type);

CREATE TABLE IF NOT EXISTS external_dependencies (
    id BIGSERIAL PRIMARY KEY,
    file_id TEXT NOT NULL REFERENCES files(id) ON DELETE CASCADE,
    dependency_name TEXT NOT NULL,
    UNIQUE (file_id, dependency_name)
);

CREATE TABLE IF NOT EXISTS embedding_models (
    id UUID PRIMARY KEY,
    provider TEXT NOT NULL,
    model_name TEXT NOT NULL,
    dimensions INTEGER NOT NULL CHECK (dimensions > 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (provider, model_name, dimensions)
);

CREATE TABLE IF NOT EXISTS embeddings (
    id TEXT PRIMARY KEY,
    repository_version_id UUID NOT NULL REFERENCES repository_versions(id) ON DELETE CASCADE,
    code_node_id TEXT NOT NULL,
    code_node_type TEXT NOT NULL CHECK (code_node_type IN ('file', 'class', 'function', 'document')),
    embedding_model_id UUID NOT NULL REFERENCES embedding_models(id),
    embedding_text TEXT NOT NULL,
    embedding vector(384) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (repository_version_id, code_node_id, embedding_model_id)
);

CREATE INDEX IF NOT EXISTS embeddings_version_idx ON embeddings(repository_version_id);
CREATE INDEX IF NOT EXISTS embeddings_node_idx ON embeddings(code_node_id);
CREATE INDEX IF NOT EXISTS embeddings_vector_idx
    ON embeddings USING hnsw (embedding vector_cosine_ops);
