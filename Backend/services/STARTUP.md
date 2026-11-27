# Local startup

Start PostgreSQL:

```powershell
docker start tracemind-postgres
```

Start the frontend:

```powershell
cd frontend
npm.cmd run dev
```

Start the frontend-facing ingestion gateway:

```powershell
$env:PYTHONPATH = 'Backend'
uvicorn Backend.services.api_gateway.main:app --reload --port 8000
```

Start the new query service:

```powershell
uvicorn Backend.services.query_service.main:app --reload --port 8002
```

Run ingestion manually:

```powershell
python -m Backend.services.ingestion_worker.cli https://github.com/KadakSingh19/GetInfo --repository-id getinfo
```

The Vite frontend uses port `8000` for ingestion and port `8002` for querying
and graph exploration.

The query service exposes:

```text
POST /query
GET  /repositories/{repository_id}/graph
GET  /repositories/{repository_id}/nodes/{node_id}
```
