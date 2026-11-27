# Ingestion v1

`semantic_pipeline.py` is the simplified ingestion boundary. It produces
relational records and code-only embedding inputs without NetworkX, pickle, or
filesystem snapshots. A PostgreSQL persistence adapter will consume
`IngestionResult` once local PostgreSQL/pgvector is configured.
