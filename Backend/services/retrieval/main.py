from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(title="TraceMind Retrieval Service")

class RetrievalRequest(BaseModel):
    repo_id: str
    query: str
    top_k: int = 8

@app.get('/health')
def health():
    return {'service': 'retrieval', 'status': 'ok'}

@app.post('/retrieve')
def retrieve(request: RetrievalRequest):
    # The legacy engine is intentionally not moved in this first boundary pass.
    # This endpoint is the seam where vector and graph retrieval will be extracted.
    return {'repo_id': request.repo_id, 'query': request.query, 'chunks': []}
