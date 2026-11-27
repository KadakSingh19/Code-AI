"""Validated contracts for the simplified query pipeline."""
from enum import Enum
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class QueryIntent(str, Enum):
    GENERAL = "GENERAL"
    LOOKUP = "LOOKUP"
    FLOW = "FLOW"
    DEPENDENCY = "DEPENDENCY"
    OVERVIEW = "OVERVIEW"
    DEBUG = "DEBUG"


class RouterDecision(BaseModel):
    route: Literal["GENERAL", "REPOSITORY"] = "REPOSITORY"
    intent: QueryIntent
    cleaned_query: str = Field(min_length=1)
    query_variants: List[str] = Field(default_factory=list, max_length=5)
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)


class RetrievalAction(str, Enum):
    SEMANTIC_RETRIEVE = "semantic_retrieve"
    GRAPH_EXPAND = "graph_expand"
    FINISH = "finish"


class PlannerDecision(BaseModel):
    action: RetrievalAction
    reason: str = ""
    query: Optional[str] = None
    node_ids: List[str] = Field(default_factory=list, max_length=20)
    graph_hops: int = Field(default=1, ge=1, le=3)


class QueryLimits(BaseModel):
    max_query_variants: int = Field(default=5, ge=1, le=5)
    results_per_variant: int = Field(default=2, ge=1, le=2)
    max_semantic_retrievals: int = Field(default=3, ge=1, le=3)
    max_graph_hops: int = Field(default=3, ge=1, le=3)
    max_graph_expansions: int = Field(default=3, ge=1, le=3)
    max_context_chunks: int = Field(default=10, ge=1, le=50)
    max_regenerations: int = Field(default=1, ge=0, le=1)


class EvidenceItem(BaseModel):
    node_id: str
    file_path: str
    source_code: str
    start_line: Optional[int] = None
    end_line: Optional[int] = None
    score: float = 0.0
    relationships: List[Dict[str, Any]] = Field(default_factory=list)


class JudgeResult(BaseModel):
    supported: bool
    confidence: float = Field(ge=0.0, le=1.0)
    weakness: Optional[str] = None
    missing_context: List[str] = Field(default_factory=list)


ROUTER_SYSTEM_PROMPT = """You route repository questions for a code intelligence system.
Decide whether the user is making ordinary conversation or asking about the indexed codebase.
Return JSON only with route GENERAL or REPOSITORY, intent GENERAL/LOOKUP/FLOW/DEPENDENCY/OVERVIEW/DEBUG,
cleaned_query, up to five query_variants, and confidence from 0 to 1.
For greetings, thanks, and general capabilities questions choose GENERAL. Do not answer the question."""


PLANNER_SYSTEM_PROMPT = """You are a bounded retrieval planner.
Return JSON only matching the PlannerDecision schema.
Allowed actions are semantic_retrieve, graph_expand, and finish.
Never request more than three semantic retrieval calls.
Graph expansion may use at most three hops.
Choose finish when the evidence is sufficient."""


JUDGE_SYSTEM_PROMPT = """Judge whether an answer is directly supported by the supplied repository evidence.
Return JSON only matching the JudgeResult schema.
If weak, explain the missing context briefly so the answer can be generated once more."""
