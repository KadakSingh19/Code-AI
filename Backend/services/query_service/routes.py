from fastapi import APIRouter
from pydantic import BaseModel, Field
import os
from pathlib import Path
import psycopg
from dotenv import load_dotenv

from .generation.service import GenerationService
from .retrieval.service import RetrievalService
from .router import QueryRouter

router = APIRouter()
retrieval = RetrievalService()
generation = GenerationService()
query_router = QueryRouter(generation.client, generation.model)
load_dotenv(Path(__file__).resolve().parents[3] / ".env")


class QueryRequest(BaseModel):
    repository_id: str
    query: str = Field(min_length=1)


@router.get('/health')
def health():
    return {'service': 'query', 'status': 'ok'}


@router.post('/query')
def query(request: QueryRequest):
    decision = query_router.route(request.query)
    if decision.route == "GENERAL":
        return {
            'answer': generation.general_reply(request.query),
            'citations': [], 'used_chunks': [],
            'retrieval': {'route': 'GENERAL', 'intent': decision.intent.value,
                          'router_confidence': decision.confidence,
                          'retrieval_quality': None, 'evidence_count': 0, 'evidence': [], 'trace': []},
            'judge': {'supported': True, 'confidence': 1.0},
        }
    evidence = retrieval.retrieve(request.repository_id, decision.cleaned_query)
    result = generation.generate(decision.cleaned_query, evidence)
    evidence_view = [item.model_dump(exclude={'source_code'}) for item in evidence]
    answer_nodes = [
        {'id': item.node_id, 'label': f"{item.file_path}:{item.start_line or ''}",
         'type': 'function', 'file_path': item.file_path,
         'start_line': item.start_line, 'end_line': item.end_line,
         'score': item.score}
        for item in evidence
    ]
    answer_edges = []
    known_ids = {node['id'] for node in answer_nodes}
    for item in evidence:
        for relation in item.relationships:
            source_id = relation.get('source_id')
            target_id = relation.get('target_id')
            if source_id in known_ids and target_id in known_ids:
                answer_edges.append({'source': source_id, 'target': target_id,
                                     'type': relation.get('relationship_type', 'related')})
    return {
        'answer': result['answer'],
        'citations': result['citations'],
        'judge': result['judge'],
        'used_chunks': result['citations'],
        'retrieval': {
            'route': 'REPOSITORY',
            'intent': decision.intent.value,
            'router_confidence': decision.confidence,
            'retrieval_quality': max((item.score for item in evidence), default=0.0),
            'evidence_count': len(evidence),
            'evidence': evidence_view,
            'answer_graph': {'nodes': answer_nodes, 'edges': answer_edges},
            'trace': [
                {'stage': 'router', 'status': 'complete', 'detail': decision.intent.value},
                {'stage': 'semantic_search', 'status': 'complete', 'detail': f'{len(evidence)} evidence items'},
                {'stage': 'relationship_expansion', 'status': 'complete', 'detail': 'related edges attached'},
                {'stage': 'generation_and_judge', 'status': 'complete', 'detail': 'answer evaluated'},
            ],
        },
    }


@router.get('/repositories/{repository_id}/graph')
def repository_graph(repository_id: str):
    """Return the persisted repository structure for the graph UI."""
    database_url = os.getenv('DATABASE_URL')
    if not database_url:
        raise RuntimeError('DATABASE_URL is required')
    with psycopg.connect(database_url) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """SELECT rv.id FROM repository_versions rv
                   JOIN repositories r ON r.id = rv.repository_id
                   WHERE (r.id::text=%s OR lower(r.name)=lower(%s) OR r.github_url=%s)
                     AND rv.status='ready'
                   ORDER BY rv.created_at DESC LIMIT 1""",
                (repository_id, repository_id, repository_id),
            )
            version = cursor.fetchone()
            if not version:
                return {'nodes': [], 'edges': []}
            version_id = version[0]
            cursor.execute("SELECT id, path FROM files WHERE repository_version_id=%s", (version_id,))
            files = cursor.fetchall()
            cursor.execute(
                """SELECT c.id, c.file_id, c.name FROM classes c
                   JOIN files f ON f.id=c.file_id
                   WHERE f.repository_version_id=%s""", (version_id,)
            )
            classes = cursor.fetchall()
            cursor.execute(
                """SELECT fn.id, fn.file_id, fn.class_id, fn.name FROM functions fn
                   JOIN files f ON f.id=fn.file_id
                   WHERE f.repository_version_id=%s""", (version_id,)
            )
            functions = cursor.fetchall()
            cursor.execute(
                """SELECT source_id, target_id, relationship_type FROM relationships
                   WHERE repository_version_id=%s""", (version_id,)
            )
            relationships = cursor.fetchall()
    nodes = ([{'id': item[0], 'label': item[1], 'type': 'file'} for item in files] +
             [{'id': item[0], 'label': item[2], 'type': 'class', 'file_id': item[1]} for item in classes] +
             [{'id': item[0], 'label': item[3], 'type': 'function', 'file_id': item[1], 'class_id': item[2]} for item in functions])
    return {'nodes': nodes, 'edges': [{'source': item[0], 'target': item[1], 'type': item[2]} for item in relationships]}


@router.get('/repositories/{repository_id}/nodes/{node_id:path}')
def repository_node(repository_id: str, node_id: str):
    """Return source details and relationships for one graph node."""
    database_url = os.getenv('DATABASE_URL')
    if not database_url:
        raise RuntimeError('DATABASE_URL is required')
    with psycopg.connect(database_url) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """SELECT fn.id, f.path, fn.name, fn.start_line, fn.end_line,
                          fn.source_code, rv.id
                   FROM functions fn JOIN files f ON f.id=fn.file_id
                   JOIN repository_versions rv ON rv.id=f.repository_version_id
                   JOIN repositories r ON r.id=rv.repository_id
                   WHERE fn.id=%s AND (r.id::text=%s OR lower(r.name)=lower(%s) OR r.github_url=%s)
                   ORDER BY rv.created_at DESC LIMIT 1""",
                (node_id, repository_id, repository_id, repository_id),
            )
            node = cursor.fetchone()
            node_type = 'function'
            if not node:
                cursor.execute(
                    """SELECT c.id, f.path, c.name, c.start_line, c.end_line,
                              c.source_code, rv.id
                       FROM classes c JOIN files f ON f.id=c.file_id
                       JOIN repository_versions rv ON rv.id=f.repository_version_id
                       JOIN repositories r ON r.id=rv.repository_id
                       WHERE c.id=%s AND (r.id::text=%s OR lower(r.name)=lower(%s) OR r.github_url=%s)
                       ORDER BY rv.created_at DESC LIMIT 1""",
                    (node_id, repository_id, repository_id, repository_id),
                )
                node = cursor.fetchone()
                node_type = 'class'
            if not node:
                cursor.execute(
                    """SELECT f.id, f.path, f.path, NULL, NULL, f.source_code, rv.id
                       FROM files f JOIN repository_versions rv ON rv.id=f.repository_version_id
                       JOIN repositories r ON r.id=rv.repository_id
                       WHERE f.id=%s AND (r.id::text=%s OR lower(r.name)=lower(%s) OR r.github_url=%s)
                       ORDER BY rv.created_at DESC LIMIT 1""",
                    (node_id, repository_id, repository_id, repository_id),
                )
                node = cursor.fetchone()
                node_type = 'file'
            if not node:
                return {'node': None, 'relationships': []}
            cursor.execute(
                """SELECT source_id, target_id, relationship_type FROM relationships
                   WHERE repository_version_id=%s AND (source_id=%s OR target_id=%s)""",
                (node[6], node_id, node_id),
            )
            relationships = cursor.fetchall()
    return {
        'node': {'id': node[0], 'type': node_type, 'file_path': node[1], 'name': node[2],
                 'start_line': node[3], 'end_line': node[4], 'source_code': node[5]},
        'relationships': [{'source': item[0], 'target': item[1], 'type': item[2]} for item in relationships],
    }


@router.get('/repositories/{repository_id}/flashcards')
def repository_flashcards(repository_id: str):
    """Create a small set of study cards grounded in the indexed source."""
    import json
    from .generation.service import GenerationService

    generator = GenerationService()
    if not generator.client:
        raise RuntimeError('OPENAI_API_KEY is required to generate flashcards')
    database_url = os.getenv('DATABASE_URL')
    if not database_url:
        raise RuntimeError('DATABASE_URL is required')
    with psycopg.connect(database_url) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """SELECT rv.id FROM repository_versions rv
                   JOIN repositories r ON r.id=rv.repository_id
                   WHERE (r.id::text=%s OR lower(r.name)=lower(%s) OR r.github_url=%s)
                     AND rv.status='ready'
                   ORDER BY rv.created_at DESC LIMIT 1""",
                (repository_id, repository_id, repository_id),
            )
            version = cursor.fetchone()
            if not version:
                return {'cards': []}
            cursor.execute(
                """SELECT fn.id, fn.name, f.path, fn.start_line, fn.end_line, fn.source_code
                   FROM functions fn JOIN files f ON f.id=fn.file_id
                   WHERE f.repository_version_id=%s AND fn.source_code IS NOT NULL
                   ORDER BY fn.start_line LIMIT 16""",
                (version[0],),
            )
            sources = cursor.fetchall()
    if not sources:
        return {'cards': []}
    evidence = '\n\n'.join(
        f'SOURCE_ID: {row[0]}\nFUNCTION: {row[1]}\nFILE: {row[2]}:{row[3]}-{row[4]}\nCODE:\n{row[5][:5000]}'
        for row in sources
    )
    raw = generator._complete(
        'Create 5 concise developer study flashcards from the supplied source code only. '
        'Each card should ask about a specific behavior or implementation detail. Answers should be short '
        'and explain the relevant behavior. Return only JSON: {"cards":[{"question":"...","answer":"...",'
        '"source_id":"..."}]}. Use source IDs exactly as supplied; never invent IDs.',
        evidence,
    )
    try:
        parsed = json.loads(raw)
        by_id = {str(row[0]): row for row in sources}
        cards = []
        for item in parsed.get('cards', []):
            row = by_id.get(str(item.get('source_id', '')))
            question, answer = item.get('question'), item.get('answer')
            if row and isinstance(question, str) and isinstance(answer, str) and question.strip() and answer.strip():
                cards.append({'question': question.strip(), 'answer': answer.strip(), 'node_id': str(row[0]),
                              'file_path': row[2], 'start_line': row[3], 'end_line': row[4]})
        return {'cards': cards[:8]}
    except (ValueError, TypeError, AttributeError):
        return {'cards': []}
