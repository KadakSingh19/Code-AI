# Backend service boundaries

Version 1 uses three runtime boundaries:

```text
api_gateway
  ├── ingestion_worker (asynchronous)
  └── query_service (synchronous)
        ├── retrieval
        └── generation
```

Retrieval and generation remain in one query service for now. Ingestion is a
separate worker boundary because repository parsing and embedding are long
running. The worker queue is currently an interface and will use local Redis
once infrastructure configuration is supplied.
