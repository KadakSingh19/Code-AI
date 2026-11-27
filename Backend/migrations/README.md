# Database migrations

The initial schema is in `001_initial_schema.sql`.

The class metadata update is in `002_add_class_metadata.sql`.

For the local Docker database, run it from PowerShell with:

```powershell
Get-Content backend/migrations/001_initial_schema.sql | docker exec -i tracemind-postgres psql -U tracemind -d tracemind
```

The embedding column is intentionally `vector(384)` for the configured
`text-embedding-3-small` setup. The model and dimension are recorded in
`embedding_models` so future embedding versions can be migrated deliberately.
