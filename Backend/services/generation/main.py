from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(title="TraceMind Generation Service")

class GenerationRequest(BaseModel):
    query: str
    context: list[dict] = []

@app.get('/health')
def health():
    return {'service': 'generation', 'status': 'ok'}

@app.post('/generate')
def generate(request: GenerationRequest):
    return {'answer': '', 'query': request.query, 'context_used': len(request.context)}
