from typing import Any, Dict, List, Optional, Set

from pydantic import BaseModel, Field


# =========================================================
# INGESTION
# =========================================================

class IngestRequest(BaseModel):
    github_url: str
    branch: str = "main"


class IngestResponse(BaseModel):
    repo_id: str
    repo_name: str
    status: str
    chunks_indexed: int
    nodes_in_graph: int
    message: str


# =========================================================
# QUERY
# =========================================================

class QueryRequest(BaseModel):
    repo_id: str
    query: str
    include_graph: bool = False


class IntentResponse(BaseModel):
    primary_intent: str
    secondary_intent: Optional[str] = None
    confidence: float = 0.0
    query_scope: Optional[str] = None


# =========================================================
# GRAPH
# =========================================================

class GraphNode(BaseModel):
    id: str
    label: str
    type: str
    file: Optional[str] = None
    line_start: int = 0
    line_end: int = 0


class GraphEdge(BaseModel):
    source: str
    target: str
    type: str
    confidence: Optional[float] = None
    resolution_mode: Optional[str] = None
    ambiguous: Optional[bool] = None


class GraphPayload(BaseModel):
    nodes: List[GraphNode] = Field(default_factory=list)
    edges: List[GraphEdge] = Field(default_factory=list)
    highlighted_path: List[str] = Field(default_factory=list)


# =========================================================
# ANSWER / EVIDENCE
# =========================================================

class EvidenceChunk(BaseModel):
    chunk_id: str
    node_id: str
    file_path: Optional[str] = None
    function_name: Optional[str] = None
    class_name: Optional[str] = None
    module_name: Optional[str] = None
    start_line: int = 0
    end_line: int = 0
    chunk_type: Optional[str] = None
    summary: Optional[str] = None
    score: float = 0.0


class JudgeFeedback(BaseModel):
    relevance: float = 0.0
    groundedness: float = 0.0
    completeness: float = 0.0
    confidence: float = 0.0
    status: str = "PARTIAL"
    missing_information: List[str] = Field(default_factory=list)
    reason: str = ""


class QueryResponse(BaseModel):
    answer: str
    intent: IntentResponse
    verification_status: str
    graph: Optional[GraphPayload] = None
    used_chunks: List[EvidenceChunk] = Field(default_factory=list)

    # Optional future-friendly fields
    retrieval_quality: Optional[float] = None
    planner_status: Optional[str] = None
    trace_log: List[Dict[str, Any]] = Field(default_factory=list)
    judge_feedback: Optional[JudgeFeedback] = None


class HealthResponse(BaseModel):
    status: str
    vector_db: bool
    graph_interface: bool
    groq_connected: bool
    details: Dict[str, Any] = Field(default_factory=dict)


# =========================================================
# CHUNK / CANDIDATE
# =========================================================

class CandidateChunk(BaseModel):
    chunk_id: str
    node_id: str
    content: str
    metadata: Dict[str, Any] = Field(default_factory=dict)

    similarity_score: float = 0.0
    graph_score: float = 0.0
    keyword_match_score: float = 0.0
    query_agreement_score: float = 0.0
    composite_score: float = 0.0

    edge_path: List[Dict[str, Any]] = Field(default_factory=list)

    # Optional structured hints for planner / reranker
    file_path: Optional[str] = None
    function_name: Optional[str] = None
    class_name: Optional[str] = None
    module_name: Optional[str] = None
    start_line: Optional[int] = None
    end_line: Optional[int] = None
    chunk_type: Optional[str] = None
    function_type: Optional[str] = None
    node_type: Optional[str] = None
    summary: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    side_effects: List[str] = Field(default_factory=list)


# =========================================================
# RETRIEVAL DIAGNOSTICS / TOOL RESULTS
# =========================================================

class RetrievalDiagnostics(BaseModel):
    retrieval_quality: float = Field(
        default=0.0,
        description="0.0-1.0 quality score",
    )
    exact_match_found: bool = Field(
        default=False,
        description="Whether exact symbol/file match was found",
    )
    symbol_hits: List[str] = Field(
        default_factory=list,
        description="Symbols that were found",
    )
    coverage_summary: str = Field(
        default="",
        description="Brief summary of what was covered",
    )
    missing_signals: List[str] = Field(
        default_factory=list,
        description="What information is still missing",
    )
    retrieval_reason: str = Field(
        default="",
        description="Why this retrieval result occurred",
    )

    # Extra planner-friendly signals
    tool_name: Optional[str] = None
    candidate_count: int = 0
    quality_delta: float = 0.0
    stagnation_detected: bool = False


class ToolResult(BaseModel):
    candidates: List[CandidateChunk] = Field(default_factory=list)
    diagnostics: RetrievalDiagnostics
    tool_name: Optional[str] = None
    tool_args: Dict[str, Any] = Field(default_factory=dict)


class RetrievalBudget(BaseModel):
    max_iterations: int = 3
    max_chunks: int = 50
    max_context_tokens: int = 10000
    max_graph_expansions: int = 5
    max_tool_calls: int = 10


class RetrievalTrace(BaseModel):
    iteration: int
    selected_tool: str
    planner_reason: str
    tool_args: Dict[str, Any] = Field(default_factory=dict)
    retrieved_chunks: int = 0
    retrieval_quality: float = 0.0
    missing_information: List[str] = Field(default_factory=list)
    budget_remaining: Dict[str, Any] = Field(default_factory=dict)

    # Extra traceability
    status_before: Optional[str] = None
    status_after: Optional[str] = None
    quality_before: Optional[float] = None
    quality_after: Optional[float] = None
    selected_chunk_ids: List[str] = Field(default_factory=list)
    selected_node_ids: List[str] = Field(default_factory=list)


# =========================================================
# RETRIEVAL STATE
# =========================================================

class RetrievalState(BaseModel):
    # Core query info
    original_query: str = ""
    normalized_query: str = ""
    intent: IntentResponse = Field(default_factory=IntentResponse)

    # Candidates and tracking
    candidates: List[CandidateChunk] = Field(default_factory=list)
    seen_chunk_ids: Set[str] = Field(default_factory=set)
    expanded_node_ids: Set[str] = Field(default_factory=set)

    # Learning / planner memory
    high_signal_nodes: Set[str] = Field(default_factory=set)
    dead_end_nodes: Set[str] = Field(default_factory=set)
    failed_queries: List[str] = Field(default_factory=list)
    successful_tools: List[str] = Field(default_factory=list)
    failed_tools: List[str] = Field(default_factory=list)

    # Control state
    iteration_count: int = 0
    tool_history: List[Dict[str, Any]] = Field(default_factory=list)
    trace_log: List[RetrievalTrace] = Field(default_factory=list)

    # Quality tracking
    quality_history: List[float] = Field(default_factory=list)
    last_quality: float = 0.0
    stagnation_count: int = 0
    last_tool: Optional[str] = None

    # Budget tracking
    budget: RetrievalBudget = Field(default_factory=RetrievalBudget)
    budget_used: Dict[str, int] = Field(default_factory=lambda: {
        "iterations": 0,
        "chunks": 0,
        "tokens": 0,
        "expansions": 0,
        "tool_calls": 0,
    })

    # Planner bookkeeping
    last_decision: Optional[Dict[str, Any]] = None
    last_diagnostics: Optional[RetrievalDiagnostics] = None
    evidence_groups: List[Dict[str, Any]] = Field(default_factory=list)

    # Final output
    final_context: str = ""
    final_selected_chunks: List[CandidateChunk] = Field(default_factory=list)
    judge_feedback: Optional[JudgeFeedback] = None


# =========================================================
# PLANNER
# =========================================================

class PlannerDecision(BaseModel):
    status: str = Field(
        default="NEED_MORE_CONTEXT",
        description="NEED_MORE_CONTEXT | ENOUGH_CONTEXT | INSUFFICIENT_CONTEXT | STOP",
    )
    next_tool: Optional[str] = Field(
        default=None,
        description="Name of next retrieval tool to use",
    )
    tool_args: Dict[str, Any] = Field(
        default_factory=dict,
        description="Arguments for the tool",
    )
    missing_information: List[str] = Field(
        default_factory=list,
        description="What information is still missing",
    )
    reason: str = Field(
        default="",
        description="Why this decision was made",
    )
    confidence: float = Field(
        default=0.0,
        description="0.0-1.0 confidence in the decision",
    )

    # Optional policy hints
    allow_graph_expansion: bool = True
    allow_multi_query: bool = True
    stop_reason: Optional[str] = None


class PlannerContext(BaseModel):
    """
    Lightweight context for planner reasoning.
    Keep this compact. No raw code dumps here.
    """
    query_summary: str
    intent_summary: str

    current_candidates_summary: List[Dict[str, Any]] = Field(default_factory=list)
    recent_diagnostics: List[RetrievalDiagnostics] = Field(default_factory=list)
    retrieval_history: List[Dict[str, Any]] = Field(default_factory=list)

    budget_status: Dict[str, Any] = Field(default_factory=dict)

    high_signal_hints: List[str] = Field(default_factory=list)
    dead_end_warnings: List[str] = Field(default_factory=list)

    # Extra compact evidence and quality signals
    evidence_groups: List[Dict[str, Any]] = Field(default_factory=list)
    quality_history: List[float] = Field(default_factory=list)
    stagnation_count: int = 0
    last_quality: float = 0.0
    judge_feedback: Optional[JudgeFeedback] = None