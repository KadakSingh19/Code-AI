import json
import re
from collections import defaultdict
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from mvc.config import (
    DEFAULT_RETRIEVAL_BUDGET,
    DOCUMENTATION_INTENTS,
    DOCUMENTATION_TAGS,
    RETRIEVAL_PLANNER_SYSTEM_PROMPT,
    RERANK_PRIORITIES,
    TOOL_POLICIES,
)
from mvc.schemas import (
    CandidateChunk,
    IntentResponse,
    PlannerContext,
    PlannerDecision,
    JudgeFeedback,
    RetrievalBudget,
    RetrievalDiagnostics,
    RetrievalState,
    ToolResult,
)


DEFAULT_TOOL_POLICIES: Dict[str, Dict[str, Any]] = {
    "FLOW": {
        "preferred": ["semantic_retrieve", "dependency_lookup", "fetch_node_metadata", "expand_graph", "fetch_file_context"],
        "avoid": [],
        "edge_priority": ["CALLS"],
    },
    "LOOKUP": {
        "preferred": ["fetch_exact_symbol", "fetch_file_context", "fetch_node_metadata", "semantic_retrieve"],
        "avoid": [],
        "edge_priority": [],
    },
    "DEPENDENCY": {
        "preferred": ["dependency_lookup", "fetch_node_metadata", "expand_graph", "fetch_file_context", "semantic_retrieve"],
        "avoid": [],
        "edge_priority": ["IMPORTS", "DEPENDS_ON"],
    },
    "OVERVIEW": {
        "preferred": ["module_summary_lookup", "semantic_retrieve", "fetch_node_metadata", "dependency_lookup"],
        "avoid": [],
        "edge_priority": [],
    },
    "IMPLEMENTATION": {
        "preferred": ["semantic_retrieve", "fetch_node_metadata", "fetch_file_context", "fetch_exact_symbol", "dependency_lookup", "module_summary_lookup", "expand_graph"],
        "avoid": [],
        "edge_priority": ["CALLS", "CONTAINS"],
    },
    "DEBUG": {
        "preferred": ["semantic_retrieve", "dependency_lookup", "fetch_node_metadata", "fetch_file_context", "expand_graph", "module_summary_lookup"],
        "avoid": [],
        "edge_priority": ["CALLS", "IMPORTS", "DEPENDS_ON"],
    },
    "FUNCTION_DETAIL": {
        "preferred": ["fetch_exact_symbol", "fetch_node_metadata", "fetch_file_context", "semantic_retrieve", "dependency_lookup", "expand_graph"],
        "avoid": [],
        "edge_priority": ["CALLS", "CONTAINS"],
    },
    "EXPLANATION": {
        "preferred": ["semantic_retrieve", "fetch_node_metadata", "fetch_file_context", "fetch_exact_symbol", "dependency_lookup", "module_summary_lookup", "expand_graph"],
        "avoid": [],
        "edge_priority": ["CALLS", "CONTAINS"],
    },
    "GENERAL": {
        "preferred": ["semantic_retrieve"],
        "avoid": ["expand_graph"],
        "edge_priority": [],
    },
}


class RetrievalMixin:
    """
    Planner-driven retrieval subsystem.

    The final answer model is NOT handled here.
    This mixin only:
    - gathers evidence
    - asks the planner what to do next
    - selectively expands context
    - reranks collected candidates
    - builds the final evidence context

    Important:
    - no blind BFS expansion
    - no recursion between retrieve() and semantic_retrieve()
    - no heavy scoring soup
    - planner remains bounded and tool-driven
    """

    MAX_PLANNER_ITERATIONS = 3
    MAX_MQR_CALLS = 1
    MAX_TOOL_CALLS = 8
    MAX_GRAPH_EXPANSION_SEEDS = 3
    MAX_CONTEXT_CHUNKS = 7
    MAX_CONTEXT_CHARS_PER_CHUNK = 1500

    # =========================================================
    # State / Budget helpers
    # =========================================================

    def _default_budget(self) -> RetrievalBudget:
        try:
            return RetrievalBudget(**DEFAULT_RETRIEVAL_BUDGET)
        except Exception:
            return RetrievalBudget(
                max_iterations=int(DEFAULT_RETRIEVAL_BUDGET.get("max_iterations", 3)),
                max_chunks=int(DEFAULT_RETRIEVAL_BUDGET.get("max_chunks", 20)),
                max_graph_expansions=int(DEFAULT_RETRIEVAL_BUDGET.get("max_graph_expansions", 3)),
                max_tool_calls=int(DEFAULT_RETRIEVAL_BUDGET.get("max_tool_calls", 8)),
            )

    def build_retrieval_state(
        self,
        query: str,
        intent: IntentResponse,
        budget: Optional[RetrievalBudget] = None,
    ) -> RetrievalState:
        """
        Build a retrieval state object. If your schema differs slightly,
        this method is the only place that should need adjustment.
        """
        budget = budget or self._default_budget()

        try:
            state = RetrievalState(
                original_query=query,
                normalized_query=query.strip(),
                intent=intent,
                candidates=[],
                seen_chunk_ids=set(),
                expanded_node_ids=set(),
                tool_history=[],
                iteration_count=0,
                high_signal_nodes=set(),
                dead_end_nodes=set(),
                failed_queries=[],
                successful_tools=[],
                failed_tools=[],
                final_context="",
                budget_used={
                    "iterations": 0,
                    "chunks": 0,
                    "expansions": 0,
                    "tool_calls": 0,
                    "context_tokens": 0,
                },
            )
        except Exception:
            # Fallback if your RetrievalState schema is stricter.
            state = RetrievalState()  # type: ignore[call-arg]
            self._set_state_attr(state, "original_query", query)
            self._set_state_attr(state, "normalized_query", query.strip())
            self._set_state_attr(state, "intent", intent)
            self._set_state_attr(state, "candidates", [])
            self._set_state_attr(state, "seen_chunk_ids", set())
            self._set_state_attr(state, "expanded_node_ids", set())
            self._set_state_attr(state, "tool_history", [])
            self._set_state_attr(state, "iteration_count", 0)
            self._set_state_attr(state, "high_signal_nodes", set())
            self._set_state_attr(state, "dead_end_nodes", set())
            self._set_state_attr(state, "failed_queries", [])
            self._set_state_attr(state, "successful_tools", [])
            self._set_state_attr(state, "failed_tools", [])
            self._set_state_attr(state, "final_context", "")
            self._set_state_attr(
                state,
                "budget_used",
                {
                    "iterations": 0,
                    "chunks": 0,
                    "expansions": 0,
                    "tool_calls": 0,
                    "context_tokens": 0,
                },
            )

        self._set_state_attr(state, "budget", budget)
        self._ensure_state_defaults(state)
        return state

    def _ensure_state_defaults(self, state: RetrievalState) -> None:
        self._ensure_attr(state, "candidates", [])
        self._ensure_attr(state, "seen_chunk_ids", set())
        self._ensure_attr(state, "expanded_node_ids", set())
        self._ensure_attr(state, "tool_history", [])
        self._ensure_attr(state, "iteration_count", 0)
        self._ensure_attr(state, "high_signal_nodes", set())
        self._ensure_attr(state, "dead_end_nodes", set())
        self._ensure_attr(state, "failed_queries", [])
        self._ensure_attr(state, "successful_tools", [])
        self._ensure_attr(state, "failed_tools", [])
        self._ensure_attr(state, "final_context", "")
        self._ensure_attr(
            state,
            "budget_used",
            {
                "iterations": 0,
                "chunks": 0,
                "expansions": 0,
                "tool_calls": 0,
                "context_tokens": 0,
            },
        )

    def _ensure_attr(self, obj: Any, name: str, default: Any) -> Any:
        value = getattr(obj, name, None)
        if value is None:
            try:
                setattr(obj, name, default)
                return default
            except Exception:
                return default
        return value

    def _set_state_attr(self, state: RetrievalState, name: str, value: Any) -> None:
        try:
            setattr(state, name, value)
        except Exception:
            pass

    def _query_scope(self, intent: IntentResponse) -> str:
        return str(getattr(intent, "query_scope", None) or intent.primary_intent).upper()

    def _tool_policies_for_scope(self, scope: str) -> Dict[str, Any]:
        scope = scope.upper()
        return TOOL_POLICIES.get(scope, DEFAULT_TOOL_POLICIES.get(scope, DEFAULT_TOOL_POLICIES["GENERAL"]))

    def _default_top_k(self, intent: IntentResponse) -> int:
        scope = self._query_scope(intent)
        if scope in {"FLOW", "DEPENDENCY", "DEBUG"}:
            return 8
        if scope in {"FUNCTION_DETAIL", "LOOKUP", "IMPLEMENTATION"}:
            return 7
        if scope == "OVERVIEW":
            return 6
        return 5

    def _variant_top_k(self, intent: IntentResponse) -> int:
        scope = self._query_scope(intent)
        if scope in {"FLOW", "DEPENDENCY", "DEBUG", "FUNCTION_DETAIL", "IMPLEMENTATION"}:
            return 3
        if scope == "OVERVIEW":
            return 4
        return 3

    def _tokenize(self, text: str) -> List[str]:
        return re.findall(r"[A-Za-z_][A-Za-z0-9_]*", text or "")

    def _query_terms(self, text: str) -> List[str]:
        stopwords = {
            "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
            "do", "does", "did", "how", "what", "why", "when", "where", "who",
            "please", "show", "tell", "explain", "this", "that", "these", "those",
            "of", "to", "for", "in", "on", "by", "with", "and", "or", "as", "at",
            "from", "it", "its", "can", "could", "would", "should", "will", "may",
            "me", "us", "we", "you", "i", "my", "your", "our", "their", "them",
        }
        return [t.lower() for t in self._tokenize(text) if t.lower() not in stopwords]

    def _extract_focus_terms(self, text: str) -> List[str]:
        terms = self._query_terms(text)
        noise = {
            "explain", "whole", "full", "entire", "project", "backend", "frontend",
            "code", "flow", "function", "func", "method", "works", "work", "working",
            "architecture", "overview", "summary", "system", "logic", "implementation",
            "internally", "details", "deep", "high", "level",
        }
        focus = [t for t in terms if t not in noise and len(t) >= 3]
        deduped = []
        seen = set()
        for t in focus:
            if t not in seen:
                seen.add(t)
                deduped.append(t)
        return deduped

    def _extract_json(self, text: str) -> Optional[Dict[str, Any]]:
        try:
            start = text.find("{")
            end = text.rfind("}")
            if start == -1 or end == -1 or end <= start:
                return None
            return json.loads(text[start : end + 1])
        except Exception:
            return None

    # =========================================================
    # Candidate conversion / merging
    # =========================================================

    def _candidate_from_row(self, row: Dict[str, Any]) -> Optional[CandidateChunk]:
        chunk_id = row.get("chunk_id") or row.get("id") or row.get("node_id")
        if not chunk_id:
            return None

        node_id = row.get("node_id") or chunk_id
        content = row.get("content") or row.get("text") or row.get("source") or ""
        return CandidateChunk(
            chunk_id=str(chunk_id),
            node_id=str(node_id),
            content=str(content),
            metadata=dict(row),
            similarity_score=float(row.get("similarity_score", row.get("score", 0.0))),
        )

    def _candidate_rank_value(self, candidate: CandidateChunk) -> float:
        comp = float(getattr(candidate, "composite_score", 0.0) or 0.0)
        sim = float(getattr(candidate, "similarity_score", 0.0) or 0.0)
        graph = float(getattr(candidate, "graph_score", 0.0) or 0.0)
        return comp if comp > 0 else (sim + graph)

    def _merge_candidate(
        self,
        existing: CandidateChunk,
        new: CandidateChunk,
    ) -> CandidateChunk:
        """
        Merge two chunks with the same chunk_id, preserving the best metadata.
        """
        if self._candidate_rank_value(new) >= self._candidate_rank_value(existing):
            keep = new
            other = existing
        else:
            keep = existing
            other = new

        keep.query_agreement_score = max(
            float(getattr(existing, "query_agreement_score", 0.0) or 0.0),
            float(getattr(new, "query_agreement_score", 0.0) or 0.0),
        )
        keep.graph_score = max(
            float(getattr(existing, "graph_score", 0.0) or 0.0),
            float(getattr(new, "graph_score", 0.0) or 0.0),
        )
        keep.keyword_match_score = max(
            float(getattr(existing, "keyword_match_score", 0.0) or 0.0),
            float(getattr(new, "keyword_match_score", 0.0) or 0.0),
        )

        # Keep any useful metadata from the other candidate.
        try:
            for k, v in getattr(other, "metadata", {}).items():
                if k not in keep.metadata or not keep.metadata.get(k):
                    keep.metadata[k] = v
        except Exception:
            pass

        # Prefer the most informative content.
        if len((other.content or "")) > len((keep.content or "")) and other.content:
            keep.content = other.content

        return keep

    def _merge_candidates(self, candidates: Sequence[CandidateChunk]) -> List[CandidateChunk]:
        merged: Dict[str, CandidateChunk] = {}
        for cand in candidates:
            if cand is None:
                continue
            if cand.chunk_id in merged:
                merged[cand.chunk_id] = self._merge_candidate(merged[cand.chunk_id], cand)
            else:
                merged[cand.chunk_id] = cand
        return list(merged.values())

    # =========================================================
    # Documentation / filtering helpers
    # =========================================================

    def _intent_allows_documentation(self, intent: Optional[IntentResponse]) -> bool:
        if intent is None:
            return False
        scope = self._query_scope(intent)
        return scope in DOCUMENTATION_INTENTS

    def _is_documentation_chunk(self, candidate: CandidateChunk) -> bool:
        chunk_type = str(
            candidate.metadata.get("chunk_type")
            or candidate.metadata.get("node_type")
            or ""
        ).lower()
        if chunk_type == "doc":
            return True

        if str(candidate.metadata.get("content_role") or "").lower() == "documentation":
            return True

        tags = candidate.metadata.get("tags") or []
        if isinstance(tags, (list, tuple, set)):
            lowered = {str(tag).lower() for tag in tags}
            if lowered.intersection(DOCUMENTATION_TAGS):
                return True

        file_path = str(candidate.metadata.get("file_path") or candidate.metadata.get("file") or "").lower()
        if file_path.endswith((".md", ".rst", ".txt")):
            return True

        return False

    # =========================================================
    # Tool execution / diagnostics
    # =========================================================

    def _build_diagnostics(
        self,
        query: str,
        candidates: Sequence[CandidateChunk],
        tool_name: str,
        intent: Optional[IntentResponse] = None,
        extra_info: Optional[Dict[str, Any]] = None,
    ) -> RetrievalDiagnostics:
        if not candidates:
            return RetrievalDiagnostics(
                retrieval_quality=0.0,
                exact_match_found=False,
                symbol_hits=[],
                coverage_summary="No candidates retrieved",
                missing_signals=["retrieval_results"],
                retrieval_reason=f"{tool_name} returned no results",
            )

        avg_similarity = sum(float(getattr(c, "similarity_score", 0.0) or 0.0) for c in candidates) / max(
            1, len(candidates)
        )

        query_terms = set(self._query_terms(query))
        content_coverage = 0
        exact_symbol_hits: List[str] = []

        for c in candidates:
            content_lower = (c.content or "").lower()
            content_coverage += sum(1 for term in query_terms if term in content_lower)

            fn = str(c.metadata.get("function_name") or c.metadata.get("func_name") or c.metadata.get("name") or "").lower()
            cl = str(c.metadata.get("class_name") or "").lower()
            if any(term == fn or term == cl for term in query_terms if term):
                exact_symbol_hits.append(fn or cl)

        term_coverage = content_coverage / max(1, len(query_terms) * len(candidates))
        quality = min(1.0, (avg_similarity * 0.6) + (term_coverage * 0.4))

        missing: List[str] = []
        if quality < 0.4:
            missing.append("low_quality_retrieval")
        if intent and intent.primary_intent in {"LOOKUP", "FUNCTION_DETAIL"} and not exact_symbol_hits:
            missing.append("exact_symbol_match")
        if len(candidates) < 3:
            missing.append("insufficient_candidates")

        if intent and intent.primary_intent == "FLOW":
            # Flow-specific hints
            paths = [c.metadata.get("function_name") or c.metadata.get("name") for c in candidates]
            if not any(paths):
                missing.append("flow_entrypoint")
        elif intent and intent.primary_intent == "DEPENDENCY":
            if not any(c.metadata.get("module_name") or c.metadata.get("file_path") for c in candidates):
                missing.append("dependency_path")

        if extra_info:
            if extra_info.get("missing_signals"):
                missing.extend([str(x) for x in extra_info["missing_signals"] if x])

        return RetrievalDiagnostics(
            retrieval_quality=round(quality, 3),
            exact_match_found=len(exact_symbol_hits) > 0,
            symbol_hits=list(dict.fromkeys(exact_symbol_hits))[:5],
            coverage_summary=f"{len(candidates)} chunks, avg similarity {avg_similarity:.2f}",
            missing_signals=list(dict.fromkeys(missing))[:8],
            retrieval_reason=f"{tool_name} completed with {len(candidates)} results",
        )

    def _record_tool_history(
        self,
        state: RetrievalState,
        tool_name: str,
        result: ToolResult,
    ) -> None:
        hist = self._ensure_attr(state, "tool_history", [])
        hist.append(
            {
                "tool": tool_name,
                "chunks_returned": len(result.candidates or []),
                "quality": float(getattr(result.diagnostics, "retrieval_quality", 0.0) or 0.0),
                "reason": getattr(result.diagnostics, "retrieval_reason", ""),
                "missing_signals": list(getattr(result.diagnostics, "missing_signals", []) or []),
            }
        )
        self._set_state_attr(state, "tool_history", hist)

        budget_used = self._ensure_attr(
            state,
            "budget_used",
            {"iterations": 0, "chunks": 0, "expansions": 0, "tool_calls": 0, "context_tokens": 0},
        )
        budget_used["tool_calls"] = int(budget_used.get("tool_calls", 0)) + 1
        budget_used["chunks"] = len(self._ensure_attr(state, "candidates", []))
        self._set_state_attr(state, "budget_used", budget_used)

    def _update_state_from_result(
        self,
        state: RetrievalState,
        tool_name: str,
        result: ToolResult,
    ) -> None:
        candidates = self._ensure_attr(state, "candidates", [])
        seen_chunk_ids: Set[str] = self._ensure_attr(state, "seen_chunk_ids", set())
        high_signal_nodes: Set[str] = self._ensure_attr(state, "high_signal_nodes", set())
        dead_end_nodes: Set[str] = self._ensure_attr(state, "dead_end_nodes", set())
        expanded_node_ids: Set[str] = self._ensure_attr(state, "expanded_node_ids", set())

        for cand in result.candidates or []:
            if not cand:
                continue
            seen_chunk_ids.add(cand.chunk_id)
            node_id = str(getattr(cand, "node_id", "") or cand.chunk_id)
            if node_id:
                if tool_name == "expand_graph":
                    expanded_node_ids.add(node_id)

            # High signal / dead end heuristics
            quality = float(getattr(result.diagnostics, "retrieval_quality", 0.0) or 0.0)
            if quality >= 0.65 or float(getattr(cand, "similarity_score", 0.0) or 0.0) >= 0.75:
                high_signal_nodes.add(node_id)
            elif quality < 0.35:
                dead_end_nodes.add(node_id)

        # Merge candidates, preserving best evidence
        candidates = self._merge_candidates(list(candidates) + list(result.candidates or []))
        self._set_state_attr(state, "candidates", candidates)
        self._set_state_attr(state, "seen_chunk_ids", seen_chunk_ids)
        self._set_state_attr(state, "high_signal_nodes", high_signal_nodes)
        self._set_state_attr(state, "dead_end_nodes", dead_end_nodes)
        self._set_state_attr(state, "expanded_node_ids", expanded_node_ids)

        self._record_tool_history(state, tool_name, result)

        # Failed/successful tools
        successful_tools = self._ensure_attr(state, "successful_tools", [])
        failed_tools = self._ensure_attr(state, "failed_tools", [])
        if float(getattr(result.diagnostics, "retrieval_quality", 0.0) or 0.0) >= 0.4:
            if tool_name not in successful_tools:
                successful_tools.append(tool_name)
        else:
            if tool_name not in failed_tools:
                failed_tools.append(tool_name)
        self._set_state_attr(state, "successful_tools", successful_tools)
        self._set_state_attr(state, "failed_tools", failed_tools)

    def _tool_policy_allows(self, scope: str, tool_name: str) -> bool:
        policy = self._tool_policies_for_scope(scope)
        preferred = set(policy.get("preferred", []) or [])
        avoid = set(policy.get("avoid", []) or [])

        if tool_name in avoid:
            return False
        if preferred and tool_name not in preferred and tool_name not in {"build_context", "rerank", "confidence_check"}:
            # Soft restriction: planner can still choose outside the preferred list,
            # but this can be used by the orchestrator to down-rank or override.
            return True
        return True

    # =========================================================
    # Retrieval planner context
    # =========================================================

    def create_planner_context(
        self,
        state: RetrievalState,
        recent_diagnostics: List[RetrievalDiagnostics],
    ) -> PlannerContext:
        candidates_summary: List[Dict[str, Any]] = []

        for i, candidate in enumerate(list(self._ensure_attr(state, "candidates", []))[-10:]):
            metadata = candidate.metadata or {}
            candidates_summary.append(
                {
                    "index": i,
                    "chunk_id": candidate.chunk_id,
                    "node_type": metadata.get("node_type", "unknown"),
                    "function_name": metadata.get("function_name", metadata.get("func_name", metadata.get("name", ""))),
                    "file_path": metadata.get("file_path", metadata.get("file", "")),
                    "module_name": metadata.get("module_name", ""),
                    "similarity_score": round(float(getattr(candidate, "similarity_score", 0.0) or 0.0), 3),
                    "graph_score": round(float(getattr(candidate, "graph_score", 0.0) or 0.0), 3),
                    "content_preview": (candidate.content or "")[:80],
                }
            )

        budget_used = self._ensure_attr(
            state,
            "budget_used",
            {"iterations": 0, "chunks": 0, "expansions": 0, "tool_calls": 0, "context_tokens": 0},
        )
        budget = self._ensure_attr(state, "budget", self._default_budget())

        budget_status = {
            "iterations_used": int(budget_used.get("iterations", 0)),
            "chunks_total": len(self._ensure_attr(state, "candidates", [])),
            "expansions_used": int(budget_used.get("expansions", 0)),
            "tool_calls_used": int(budget_used.get("tool_calls", 0)),
            "remaining_budget": {
                "iterations": max(0, budget.max_iterations - int(budget_used.get("iterations", 0))),
                "chunks": max(0, budget.max_chunks - len(self._ensure_attr(state, "candidates", []))),
                "expansions": max(0, budget.max_graph_expansions - int(budget_used.get("expansions", 0))),
                "tool_calls": max(0, budget.max_tool_calls - int(budget_used.get("tool_calls", 0))),
            },
        }

        tool_history = list(self._ensure_attr(state, "tool_history", []))
        recent_history = tool_history[-5:] if tool_history else []

        return PlannerContext(
            query_summary=f"Query: {getattr(state, 'original_query', '')}",
            intent_summary=f"Primary: {getattr(state.intent, 'primary_intent', 'EXPLANATION')} | Confidence: {getattr(state.intent, 'confidence', 0.0):.2f}",
            current_candidates_summary=candidates_summary,
            recent_diagnostics=recent_diagnostics[-3:],
            retrieval_history=[
                {
                    "tool": entry.get("tool", ""),
                    "chunks_returned": entry.get("chunks_returned", 0),
                    "quality": entry.get("quality", 0.0),
                    "reason": entry.get("reason", ""),
                }
                for entry in recent_history
            ],
            budget_status=budget_status,
            high_signal_hints=list(self._ensure_attr(state, "high_signal_nodes", set()))[:5],
            dead_end_warnings=list(self._ensure_attr(state, "dead_end_nodes", set()))[:5],
            evidence_groups=list(self._ensure_attr(state, "evidence_groups", []))[:5],
            quality_history=list(self._ensure_attr(state, "quality_history", []))[-5:],
            stagnation_count=int(self._ensure_attr(state, "stagnation_count", 0)),
            last_quality=float(self._ensure_attr(state, "last_quality", 0.0) or 0.0),
            judge_feedback=self._ensure_attr(state, "judge_feedback", None),
        )

    def _build_planner_user_prompt(
        self,
        context: PlannerContext,
        budget: RetrievalBudget,
    ) -> str:
        prompt_parts = [
            "You are a bounded retrieval planner for a code intelligence system.",
            "Return STRICT JSON only.",
            "",
            f"QUERY: {context.query_summary}",
            f"INTENT: {context.intent_summary}",
            "",
            "RECENT DIAGNOSTICS:",
        ]

        if context.recent_diagnostics:
            for i, diag in enumerate(context.recent_diagnostics[-3:], 1):
                prompt_parts.append(
                    f"{i}. quality={diag.retrieval_quality:.2f} | exact={diag.exact_match_found} | "
                    f"symbols={', '.join(diag.symbol_hits[:3]) or 'none'} | "
                    f"missing={', '.join(diag.missing_signals[:3]) or 'none'} | "
                    f"coverage={diag.coverage_summary}"
                )
            prompt_parts.extend(
                [
                    "",
                    "LATEST JUDGE FEEDBACK:",
                    (
                        f"status={context.judge_feedback.status} | "
                        f"relevance={context.judge_feedback.relevance:.2f} | "
                        f"groundedness={context.judge_feedback.groundedness:.2f} | "
                        f"completeness={context.judge_feedback.completeness:.2f} | "
                        f"confidence={context.judge_feedback.confidence:.2f} | "
                        f"missing={', '.join(context.judge_feedback.missing_information) or 'none'} | "
                        f"reason={context.judge_feedback.reason}"
                    ),
                ] if context.judge_feedback else ["", "LATEST JUDGE FEEDBACK:", "none"]
            )
        else:
            prompt_parts.append("none")

        prompt_parts.extend(
            [
                "",
                "RECENT CANDIDATES:",
            ]
        )

        if context.current_candidates_summary:
            for cand in context.current_candidates_summary[-5:]:
                prompt_parts.append(
                    f"- {cand['function_name'] or 'unknown'} | {cand['file_path'] or 'unknown'} | "
                    f"node={cand['node_type']} | sim={cand['similarity_score']} | graph={cand['graph_score']}"
                )
        else:
            prompt_parts.append("none")

        prompt_parts.extend(
            [
                "",
                "TOOL HISTORY:",
            ]
        )

        if context.retrieval_history:
            for hist in context.retrieval_history[-5:]:
                prompt_parts.append(
                    f"- {hist['tool']} | chunks={hist['chunks_returned']} | quality={hist['quality']:.2f} | "
                    f"reason={hist.get('reason', '')}"
                )
        else:
            prompt_parts.append("none")

        prompt_parts.extend(
            [
                "",
                "BUDGET:",
                f"- max_iterations={budget.max_iterations}",
                f"- max_chunks={budget.max_chunks}",
                f"- max_graph_expansions={budget.max_graph_expansions}",
                f"- max_tool_calls={budget.max_tool_calls}",
                "",
                "HIGH SIGNAL NODES:",
                ", ".join(context.high_signal_hints) if context.high_signal_hints else "none",
                "",
                "DEAD-END NODES:",
                ", ".join(context.dead_end_warnings) if context.dead_end_warnings else "none",
                "",
                "ALLOWED NEXT ACTIONS:",
                "- semantic_retrieve",
                "- multi_query_retrieve",
                "- fetch_exact_symbol",
                "- dependency_lookup",
                "- fetch_file_context",
                "- fetch_node_metadata",
                "- module_summary_lookup",
                "- expand_graph",
                "- confidence_check",
                "",
                "RULES:",
                "- Choose only ONE next tool.",
                "- Do not answer the user.",
                "- Explain missing information explicitly.",
                "- Think in terms of context completeness, not fixed-depth traversal.",
                "- If a symbol is referenced but unexplained, prefer fetch_node_metadata.",
                "- Use expand_graph only on high-signal nodes with a specific reason.",
                "- Stop when enough context exists or when no useful improvement is possible.",
            ]
        )

        return "\n".join(prompt_parts)

    def call_planner(
        self,
        planner_context: PlannerContext,
        budget: RetrievalBudget,
    ) -> PlannerDecision:
        if not getattr(self, "groq", None) or not self.groq.available:
            return self._heuristic_planner_decision(planner_context, budget)

        system_prompt = RETRIEVAL_PLANNER_SYSTEM_PROMPT
        user_prompt = self._build_planner_user_prompt(planner_context, budget)

        raw_response = self.groq.chat(
            self.groq.small_model,
            system_prompt,
            user_prompt,
            temperature=0.0,
        )

        if not raw_response or not raw_response.strip():
            return self._heuristic_planner_decision(planner_context, budget)

        parsed = self._extract_json(raw_response)
        if not parsed:
            return self._heuristic_planner_decision(planner_context, budget)

        try:
            decision = PlannerDecision(**parsed)
        except Exception:
            return self._heuristic_planner_decision(planner_context, budget)

        # Normalize / harden the planner output.
        decision.status = str(getattr(decision, "status", "NEED_MORE_CONTEXT")).upper()
        decision.next_tool = str(getattr(decision, "next_tool", "semantic_retrieve")).strip()
        decision.tool_args = dict(getattr(decision, "tool_args", {}) or {})
        decision.missing_information = list(getattr(decision, "missing_information", []) or [])
        decision.reason = str(getattr(decision, "reason", "")).strip()
        decision.confidence = float(getattr(decision, "confidence", 0.5) or 0.5)

        return decision

    def _heuristic_planner_decision(
        self,
        context: PlannerContext,
        budget: RetrievalBudget,
    ) -> PlannerDecision:
        # Parse primary intent from summary
        summary = str(context.intent_summary or "").lower()
        if "primary:" in summary:
            intent = summary.split("primary:", 1)[1].split("|", 1)[0].strip().upper()
        else:
            intent = "EXPLANATION"

        current_quality = 0.0
        if context.recent_diagnostics:
            current_quality = sum(d.retrieval_quality for d in context.recent_diagnostics) / max(
                1, len(context.recent_diagnostics)
            )

        judge = getattr(context, "judge_feedback", None)
        if judge is not None:
            missing_text = " ".join(str(x).lower() for x in (getattr(judge, "missing_information", []) or []))
            if getattr(judge, "status", "").upper() in {"RETRY", "PARTIAL"}:
                if any(token in missing_text for token in ["symbol", "function", "method", "definition"]):
                    return PlannerDecision(
                        status="NEED_MORE_CONTEXT",
                                next_tool="fetch_file_context",
                                tool_args={"file_path": str(context.current_candidates_summary[0].get("file_path", "") if context.current_candidates_summary else ""), "limit": 5},
                        missing_information=list(getattr(judge, "missing_information", []) or []) or ["exact_symbol_match"],
                                reason="Judge indicates the answer needs direct file evidence.",
                        confidence=max(0.55, float(getattr(judge, "confidence", 0.0) or 0.0)),
                    )
                if any(token in missing_text for token in ["flow", "path", "sequence", "call", "dependency"]):
                    return PlannerDecision(
                        status="NEED_MORE_CONTEXT",
                        next_tool="dependency_lookup",
                        tool_args={"symbol_or_node_id": context.high_signal_hints[0] if context.high_signal_hints else "", "limit": 10},
                        missing_information=list(getattr(judge, "missing_information", []) or []) or ["execution_chain"],
                        reason="Judge says the answer is missing flow or dependency evidence.",
                        confidence=max(0.55, float(getattr(judge, "confidence", 0.0) or 0.0)),
                    )
                if any(token in missing_text for token in ["overview", "module", "summary", "architecture"]):
                    return PlannerDecision(
                        status="NEED_MORE_CONTEXT",
                        next_tool="module_summary_lookup",
                        tool_args={"module_name": context.current_candidates_summary[0].get("module_name", "") if context.current_candidates_summary else "", "limit": 6},
                        missing_information=list(getattr(judge, "missing_information", []) or []) or ["module_summary"],
                        reason="Judge indicates the answer needs module-level summary context.",
                        confidence=max(0.55, float(getattr(judge, "confidence", 0.0) or 0.0)),
                    )
                if any(token in missing_text for token in ["more_context", "coverage", "completeness", "grounded", "relevance"]):
                    return PlannerDecision(
                        status="NEED_MORE_CONTEXT",
                        next_tool="semantic_retrieve",
                        tool_args={"query": context.query_summary.split("Query:", 1)[-1].strip(), "top_k": 7},
                        missing_information=list(getattr(judge, "missing_information", []) or []) or ["more_context"],
                        reason="Judge says the answer needs broader supporting evidence.",
                        confidence=max(0.55, float(getattr(judge, "confidence", 0.0) or 0.0)),
                    )

        # Budget exhaustion
        if (
            context.budget_status["iterations_used"] >= budget.max_iterations
            or context.budget_status["chunks_total"] >= budget.max_chunks
            or context.budget_status["tool_calls_used"] >= budget.max_tool_calls
        ):
            return PlannerDecision(
                status="INSUFFICIENT_CONTEXT",
                next_tool="build_context",
                tool_args={},
                missing_information=["budget_exhausted"],
                reason="Budget exhausted; proceeding with available context.",
                confidence=0.3,
            )

        # Enough context
        if len(context.current_candidates_summary) >= 5 and current_quality >= 0.6:
            return PlannerDecision(
                status="ENOUGH_CONTEXT",
                next_tool="build_context",
                tool_args={},
                missing_information=[],
                reason="Sufficient evidence collected.",
                confidence=0.85,
            )

        # Choose next tool.
        if intent == "LOOKUP":
            file_path = ""
            if context.current_candidates_summary:
                file_path = str(context.current_candidates_summary[0].get("file_path", "") or "")
            next_tool = "fetch_file_context" if file_path else "fetch_exact_symbol"
            tool_args = {"file_path": file_path, "limit": 5} if file_path else {"symbol_query": (context.high_signal_hints[0] if context.high_signal_hints else ""), "top_k": 5}
            missing = ["file_context"] if file_path else ["exact_symbol_match"]
            reason = "Lookup should start from direct file evidence." if file_path else "Lookup needs exact symbol resolution."

        elif intent == "FLOW":
            next_tool = "dependency_lookup"
            target = context.high_signal_hints[0] if context.high_signal_hints else ""
            tool_args = {"symbol_or_node_id": target, "limit": 10}
            missing = ["execution_chain"]
            reason = "Flow query needs caller/callee chain or dependency path."

        elif intent == "DEPENDENCY":
            file_path = ""
            if context.current_candidates_summary:
                file_path = str(context.current_candidates_summary[0].get("file_path", "") or "")
            next_tool = "fetch_file_context" if file_path else "dependency_lookup"
            tool_args = {"file_path": file_path, "limit": 5} if file_path else {"symbol_or_node_id": (context.high_signal_hints[0] if context.high_signal_hints else ""), "limit": 10}
            missing = ["file_context"] if file_path else ["dependency_relationships"]
            reason = "Dependency query should inspect the source file first." if file_path else "Dependency query needs direct relationships."

        elif intent == "OVERVIEW":
            next_tool = "module_summary_lookup"
            module_name = ""
            if context.current_candidates_summary:
                module_name = str(context.current_candidates_summary[0].get("module_name", "") or "")
            tool_args = {"module_name": module_name, "limit": 6}
            missing = ["module_summary"]
            reason = "Overview query needs module-level summaries."

        elif intent == "IMPLEMENTATION":
            file_path = ""
            if context.current_candidates_summary:
                file_path = str(context.current_candidates_summary[0].get("file_path", "") or "")
            next_tool = "fetch_file_context" if file_path else "semantic_retrieve"
            q = context.query_summary.split("Query:", 1)[-1].strip()
            tool_args = {"file_path": file_path, "limit": 5} if file_path else {"query": q, "top_k": 7}
            missing = ["implementation_details"]
            reason = "Implementation query should inspect the live code first." if file_path else "Implementation query needs more grounded code context."

        elif intent == "DEBUG":
            next_tool = "fetch_file_context"
            file_path = ""
            if context.current_candidates_summary:
                file_path = str(context.current_candidates_summary[0].get("file_path", "") or "")
            tool_args = {"file_path": file_path, "limit": 5}
            missing = ["failure_point"]
            reason = "Debug query needs local surrounding context."

        elif intent == "FUNCTION_DETAIL":
            file_path = ""
            if context.current_candidates_summary:
                file_path = str(context.current_candidates_summary[0].get("file_path", "") or "")
            next_tool = "fetch_file_context" if file_path else "fetch_exact_symbol"
            tool_args = {"file_path": file_path, "limit": 5} if file_path else {"symbol_query": (context.high_signal_hints[0] if context.high_signal_hints else ""), "top_k": 5}
            missing = ["file_context"] if file_path else ["function_definition"]
            reason = "Function detail should inspect the live file first." if file_path else "Function detail needs exact symbol context."

        else:
            file_path = ""
            if context.current_candidates_summary:
                file_path = str(context.current_candidates_summary[0].get("file_path", "") or "")
            next_tool = "fetch_file_context" if file_path else "semantic_retrieve"
            q = context.query_summary.split("Query:", 1)[-1].strip()
            tool_args = {"file_path": file_path, "limit": 5} if file_path else {"query": q, "top_k": 5}
            missing = ["file_context"] if file_path else ["more_context"]
            reason = "Default to direct file evidence before broader retrieval." if file_path else "Default to semantic retrieval for broader context."

        return PlannerDecision(
            status="NEED_MORE_CONTEXT",
            next_tool=next_tool,
            tool_args=tool_args,
            missing_information=missing,
            reason=reason,
            confidence=max(0.45, float(context.budget_status["remaining_budget"]["iterations"]) / max(1, budget.max_iterations)),
        )

    # =========================================================
    # Core retrieval tools
    # =========================================================

    def _faiss_search_rows(self, query: str, top_k: int) -> List[Dict[str, Any]]:
        try:
            rows = self.faiss_store.search(query, top_k=top_k)
            return rows or []
        except Exception:
            return []

    def _rows_to_candidates(
        self,
        rows: Sequence[Dict[str, Any]],
        intent: Optional[IntentResponse],
    ) -> List[CandidateChunk]:
        candidates: List[CandidateChunk] = []
        for row in rows:
            candidate = self._candidate_from_row(row)
            if candidate is None:
                continue
            if intent is not None and not self._intent_allows_documentation(intent) and self._is_documentation_chunk(candidate):
                continue
            candidates.append(candidate)
        return candidates

    def retrieve(self, query: str, intent: IntentResponse, *, top_k: Optional[int] = None) -> List[CandidateChunk]:
        """
        Backward-compatible semantic retrieval (returns just candidates).
        This is now a direct FAISS search. It does NOT call semantic_retrieve()
        to avoid recursion.
        """
        top_k = int(top_k or self._default_top_k(intent))
        rows = self._faiss_search_rows(query, top_k=top_k)
        candidates = self._rows_to_candidates(rows, intent)

        # If docs were filtered out and nothing remains, allow docs as fallback
        if not candidates and not self._intent_allows_documentation(intent):
            candidates = []
            for row in rows:
                cand = self._candidate_from_row(row)
                if cand is not None:
                    candidates.append(cand)

        return candidates

    def semantic_retrieve(
        self,
        query: str,
        intent: IntentResponse,
        top_k: int = 5,
    ) -> ToolResult:
        candidates = self.retrieve(query, intent, top_k=top_k)
        diagnostics = self._build_diagnostics(
            query=query,
            candidates=candidates,
            tool_name="semantic_retrieve",
            intent=intent,
        )
        return ToolResult(candidates=candidates, diagnostics=diagnostics)

    def _build_retrieval_variants(self, user_query: str, intent: IntentResponse) -> List[str]:
        scope = self._query_scope(intent)
        focus_terms = self._extract_focus_terms(user_query)
        head_terms = focus_terms[:3] if focus_terms else []
        head = " ".join(head_terms).strip() or user_query.strip()

        variants: List[str] = [user_query.strip()]
        if head and head.lower() != user_query.lower():
            variants.append(head)

        primary_focus = focus_terms[0] if focus_terms else head

        if scope == "FUNCTION_DETAIL":
            if primary_focus:
                variants.extend(
                    [
                        primary_focus,
                        f"{primary_focus} function",
                        f"{primary_focus} method",
                        f"what does {primary_focus} do",
                        f"how does {primary_focus} work",
                        f"implementation of {primary_focus}",
                        f"internal logic of {primary_focus}",
                        f"step by step explanation of {primary_focus}",
                        f"{primary_focus} source code",
                        f"{primary_focus} detailed walkthrough",
                    ]
                )

        elif scope == "FLOW":
            if primary_focus:
                variants.extend(
                    [
                        f"execution flow of {primary_focus}",
                        f"trace flow of {primary_focus}",
                        f"request lifecycle for {primary_focus}",
                        f"step by step execution of {primary_focus}",
                        f"call chain for {primary_focus}",
                        f"execution path of {primary_focus}",
                        f"how {primary_focus} moves through the system",
                        f"{primary_focus} processing pipeline",
                        f"{primary_focus} route controller service flow",
                        f"functions called by {primary_focus}",
                    ]
                )
            else:
                variants.extend(
                    [
                        "backend request lifecycle",
                        "application execution flow",
                        "main request processing pipeline",
                        "request flow through controllers services and database",
                        "route to service to database flow",
                        "entrypoint to response flow",
                        "api request lifecycle",
                        "full backend processing flow",
                        "call chain through application",
                    ]
                )

        elif scope == "DEPENDENCY":
            variants.extend(
                [
                    f"dependency graph for {head}",
                    f"imports and dependencies of {head}",
                    f"what depends on {head}",
                    f"modules using {head}",
                    f"functions calling {head}",
                    f"relationships involving {head}",
                    f"dependency chain for {head}",
                    f"linked modules and functions for {head}",
                ]
            )

        elif scope == "OVERVIEW":
            variants.extend(
                [
                    "project overview",
                    "application architecture",
                    "system design overview",
                    "high level architecture",
                    "repository summary",
                    "overall backend structure",
                    "major modules and responsibilities",
                    "how the application works end to end",
                    "complete system flow",
                    "core services and modules",
                    f"architecture summary for {head}",
                ]
            )

        elif scope == "IMPLEMENTATION":
            variants.extend(
                [
                    f"implementation of {head}",
                    f"internal implementation of {head}",
                    f"how {head} is implemented",
                    f"core logic of {head}",
                    f"backend logic for {head}",
                    f"actual code implementation of {head}",
                    f"service logic for {head}",
                    f"{head} architecture and implementation",
                ]
            )

        elif scope == "DEBUG":
            variants.extend(
                [
                    f"possible bug in {head}",
                    f"error handling in {head}",
                    f"failure points in {head}",
                    f"exception flow for {head}",
                    f"why {head} may fail",
                    f"edge cases in {head}",
                    f"validation logic for {head}",
                    f"debugging flow for {head}",
                    f"root cause related to {head}",
                ]
            )

        elif scope == "LOOKUP":
            variants.extend(
                [
                    f"where is {head} implemented",
                    f"find {head}",
                    f"locate {head}",
                    f"show code for {head}",
                    f"which file contains {head}",
                    f"which function is {head}",
                ]
            )

        else:
            variants.extend(
                [
                    f"explain {head}",
                    f"understand {head}",
                    f"code related to {head}",
                    f"logic behind {head}",
                    f"working of {head}",
                    f"how {head} works internally",
                ]
            )

        cleaned: List[str] = []
        seen = set()
        for variant in variants:
            variant = " ".join(str(variant).split()).strip()
            if variant and len(variant) >= 3 and variant.lower() not in seen:
                seen.add(variant.lower())
                cleaned.append(variant)
        return cleaned

    def _collect_variant_results(
        self,
        variants: Sequence[str],
        intent: IntentResponse,
        *,
        top_k_each: int = 3,
    ) -> Tuple[List[CandidateChunk], Dict[str, List[str]]]:
        merged: Dict[str, CandidateChunk] = {}
        agreements: Dict[str, List[str]] = {}

        for variant in variants:
            rows = self._faiss_search_rows(variant, top_k=top_k_each)
            for row in rows:
                candidate = self._candidate_from_row(row)
                if candidate is None:
                    continue

                if not self._intent_allows_documentation(intent) and self._is_documentation_chunk(candidate):
                    continue

                agreements.setdefault(candidate.chunk_id, []).append(variant)

                existing = merged.get(candidate.chunk_id)
                if existing is None:
                    merged[candidate.chunk_id] = candidate
                else:
                    merged[candidate.chunk_id] = self._merge_candidate(existing, candidate)

        for chunk_id, candidate in merged.items():
            candidate.query_agreement_score = float(len(agreements.get(chunk_id, [])))

        return list(merged.values()), agreements

    def multi_query_retrieve(
        self,
        query: str,
        intent: IntentResponse,
        max_variants: int = 3,
        top_k_each: int = 3,
    ) -> ToolResult:
        variants = self._build_retrieval_variants(query, intent)[:max_variants]
        if not variants:
            return ToolResult(
                candidates=[],
                diagnostics=RetrievalDiagnostics(
                    retrieval_quality=0.0,
                    exact_match_found=False,
                    symbol_hits=[],
                    coverage_summary="No variants generated",
                    missing_signals=["query_variants"],
                    retrieval_reason="Failed to generate query variants",
                ),
            )

        merged_candidates, agreements = self._collect_variant_results(
            variants, intent, top_k_each=top_k_each
        )
        diagnostics = self._build_diagnostics(
            query=query,
            candidates=merged_candidates,
            tool_name="multi_query_retrieve",
            intent=intent,
            extra_info={"variants_used": len(variants), "agreements": agreements},
        )
        return ToolResult(candidates=merged_candidates, diagnostics=diagnostics)

    def fallback_retrieve(self, query: str, intent: IntentResponse) -> ToolResult:
        """
        Backward-compatible alias for multi-query retrieval.
        """
        return self.multi_query_retrieve(query, intent, max_variants=self.MAX_MQR_CALLS + 2, top_k_each=3)

    def fetch_exact_symbol(
        self,
        symbol_query: str,
        intent: IntentResponse,
        top_k: int = 5,
    ) -> ToolResult:
        """
        Exact / near-exact symbol lookup.

        This should prefer direct symbol lookup if your app exposes:
        - self.symbol_index
        - graph node lookups
        - exact name matches
        """
        query = symbol_query.strip().lower()
        graph = getattr(self.graph_store, "G", None)
        candidates: List[CandidateChunk] = []

        # 1) Prefer exact symbol index if available.
        symbol_index = getattr(self, "symbol_index", None)
        if isinstance(symbol_index, dict) and query in symbol_index:
            node_ids = symbol_index[query]
            if not isinstance(node_ids, (list, tuple, set)):
                node_ids = [node_ids]
            for node_id in node_ids:
                try:
                    attrs = graph.nodes[node_id] if graph is not None and node_id in graph else {}
                except Exception:
                    attrs = {}
                candidate = CandidateChunk(
                    chunk_id=str(attrs.get("chunk_id") or node_id),
                    node_id=str(node_id),
                    content=str(attrs.get("source") or attrs.get("content") or attrs.get("summary") or ""),
                    metadata=dict(attrs),
                    similarity_score=1.0,
                )
                candidates.append(candidate)

        # 2) Graph exact match fallback.
        if not candidates and graph is not None:
            for node_id, attrs in graph.nodes(data=True):
                fn = str(attrs.get("function_name") or attrs.get("func_name") or attrs.get("name") or "").lower()
                cl = str(attrs.get("class_name") or "").lower()
                file_path = str(attrs.get("file_path") or attrs.get("file") or "").lower()
                module_name = str(attrs.get("module_name") or "").lower()

                exact = query == fn or query == cl
                near = (
                    query in fn
                    or query in cl
                    or query in file_path
                    or query in module_name
                )
                if exact or near:
                    candidate = CandidateChunk(
                        chunk_id=str(attrs.get("chunk_id") or node_id),
                        node_id=str(node_id),
                        content=str(attrs.get("source") or attrs.get("content") or attrs.get("summary") or ""),
                        metadata=dict(attrs),
                        similarity_score=1.0 if exact else 0.85,
                    )
                    candidates.append(candidate)

        # 3) Semantic fallback, then boost exact hits.
        if not candidates:
            candidates = self.retrieve(symbol_query, intent, top_k=max(top_k * 2, 8))

        boosted: List[CandidateChunk] = []
        for cand in candidates:
            meta = cand.metadata or {}
            function_name = str(meta.get("function_name") or meta.get("func_name") or meta.get("name") or "").lower()
            class_name = str(meta.get("class_name") or "").lower()
            file_path = str(meta.get("file_path") or meta.get("file") or "").lower()
            module_name = str(meta.get("module_name") or "").lower()

            if query == function_name or query == class_name:
                cand.similarity_score = max(cand.similarity_score, 1.0)
                cand.keyword_match_score = max(getattr(cand, "keyword_match_score", 0.0), 1.0)
            elif query in function_name or query in class_name or query in file_path or query in module_name:
                cand.keyword_match_score = max(getattr(cand, "keyword_match_score", 0.0), 0.85)
            boosted.append(cand)

        boosted = self._merge_candidates(boosted)[:top_k]
        diagnostics = self._build_diagnostics(
            query=symbol_query,
            candidates=boosted,
            tool_name="fetch_exact_symbol",
            intent=intent,
        )
        return ToolResult(candidates=boosted, diagnostics=diagnostics)

    def _graph_nodes_for_file(self, file_path: str) -> List[CandidateChunk]:
        graph = getattr(self.graph_store, "G", None)
        if graph is None:
            return []

        file_path_l = file_path.lower().strip()
        items: List[CandidateChunk] = []

        for node_id, attrs in graph.nodes(data=True):
            node_file = str(attrs.get("file_path") or attrs.get("file") or "").lower()
            if node_file != file_path_l:
                continue

            node_type = str(attrs.get("node_type") or "").lower()
            chunk_id = str(attrs.get("chunk_id") or node_id)
            content = str(attrs.get("source") or attrs.get("content") or attrs.get("summary") or "")

            items.append(
                CandidateChunk(
                    chunk_id=chunk_id,
                    node_id=str(node_id),
                    content=content,
                    metadata=dict(attrs),
                    similarity_score=0.0,
                    graph_score=1.0 if node_type == "function" else 0.3,
                )
            )

        items.sort(
            key=lambda c: (
                0 if str(c.metadata.get("node_type") or "").lower() == "function" else 1,
                int(c.metadata.get("start_line") or 10**9),
                str(c.metadata.get("function_name") or c.metadata.get("name") or ""),
            )
        )
        return items

    def fetch_file_context(
        self,
        file_path: str,
        limit: int = 8,
    ) -> ToolResult:
        candidates = self._graph_nodes_for_file(file_path)[:limit]
        diagnostics = self._build_diagnostics(
            query=file_path,
            candidates=candidates,
            tool_name="fetch_file_context",
            intent=None,
        )
        return ToolResult(candidates=candidates, diagnostics=diagnostics)

    def _module_summary_lookup_impl(self, module_name: str, limit: int = 6) -> List[CandidateChunk]:
        graph = getattr(self.graph_store, "G", None)
        if graph is None:
            return []

        module_lower = module_name.strip().lower()
        items: List[CandidateChunk] = []

        for node_id, attrs in graph.nodes(data=True):
            node_module = str(attrs.get("module_name") or "").lower()
            file_path = str(attrs.get("file_path") or attrs.get("file") or "").lower()
            node_type = str(attrs.get("node_type") or "").lower()
            summary = str(attrs.get("summary") or "").lower()

            if module_lower and (
                module_lower in node_module
                or module_lower in file_path
                or (node_type == "doc" and module_lower in summary)
            ):
                chunk_id = str(attrs.get("chunk_id") or node_id)
                items.append(
                    CandidateChunk(
                        chunk_id=chunk_id,
                        node_id=str(node_id),
                        content=str(attrs.get("source") or attrs.get("content") or attrs.get("summary") or ""),
                        metadata=dict(attrs),
                        similarity_score=0.5,
                    )
                )

        # Prefer function/code nodes over documentation nodes so code answers use
        # real implementation snippets first. Docs (README) are fallback evidence.
        items.sort(
            key=lambda c: (
                0 if str(c.metadata.get("node_type") or "").lower() == "function" else 1,
                0 if str(c.metadata.get("node_type") or "").lower() == "doc" else 1,
                int(c.metadata.get("start_line") or 10**9),
            )
        )
        return items[:limit]

    def module_summary_lookup(
        self,
        module_name: str,
        limit: int = 6,
    ) -> ToolResult:
        candidates = self._module_summary_lookup_impl(module_name, limit=limit)
        diagnostics = self._build_diagnostics(
            query=module_name,
            candidates=candidates,
            tool_name="module_summary_lookup",
            intent=None,
        )
        return ToolResult(candidates=candidates, diagnostics=diagnostics)

    def fetch_node_metadata(
        self,
        node_id: str,
        limit: int = 10,
    ) -> ToolResult:
        """
        Fetch comprehensive metadata for a specific graph node (function, class, module).
        
        Returns:
        - Node attributes (name, summary, file path, class, etc.)
        - Callees (what this function calls)
        - Callers (what calls this function)
        - Related nodes (imports, dependencies, etc.)
        
        This allows the planner to recursively understand individual symbols without
        blind graph expansion. Used when specific function/class behavior needs explanation.
        """
        graph = getattr(self.graph_store, "G", None)
        if graph is None:
            return ToolResult(
                candidates=[],
                diagnostics=RetrievalDiagnostics(
                    retrieval_quality=0.0,
                    exact_match_found=False,
                    symbol_hits=[],
                    coverage_summary="Graph unavailable",
                    missing_signals=["graph_store"],
                    retrieval_reason="No graph store loaded",
                ),
            )

        # Try direct node lookup first
        resolved_node_id = None
        if graph.has_node(node_id):
            resolved_node_id = node_id
        else:
            # Fallback: fuzzy match by name/symbol
            query_lower = node_id.strip().lower()
            for nid, attrs in graph.nodes(data=True):
                fn = str(attrs.get("function_name") or attrs.get("name") or "").lower()
                if query_lower == fn or query_lower in fn:
                    resolved_node_id = nid
                    break

        if resolved_node_id is None:
            return ToolResult(
                candidates=[],
                diagnostics=RetrievalDiagnostics(
                    retrieval_quality=0.0,
                    exact_match_found=False,
                    symbol_hits=[],
                    coverage_summary="Node not found in graph",
                    missing_signals=["node_resolution"],
                    retrieval_reason=f"Could not resolve node: {node_id}",
                ),
            )

        # Get the node's metadata
        try:
            node_attrs = dict(graph.nodes.get(resolved_node_id, {}))
        except Exception:
            node_attrs = {}

        # Create a primary candidate for the node itself
        chunk_id = node_attrs.get("chunk_id", resolved_node_id)
        summary = node_attrs.get("summary", f"{node_attrs.get('name')} - {node_attrs.get('function_type', 'function')}")
        source = node_attrs.get("source", "")

        primary_candidate = CandidateChunk(
            chunk_id=chunk_id,
            node_id=resolved_node_id,
            content=source if source else summary,
            metadata=node_attrs,
            similarity_score=1.0,
            graph_score=1.0,
        )
        primary_candidate.metadata["relation"] = "PRIMARY"

        candidates_dict = {chunk_id: primary_candidate}

        # Collect callees and callers
        def add_related(nid: str, relation: str, score: float = 0.85) -> None:
            try:
                attrs = graph.nodes.get(nid, {})
                if attrs is None:
                    return
            except Exception:
                return

            cid = str(attrs.get("chunk_id", nid))
            content = str(attrs.get("source") or attrs.get("summary") or "")
            
            candidate = CandidateChunk(
                chunk_id=cid,
                node_id=nid,
                content=content[:500],  # Limit content size
                metadata=dict(attrs),
                similarity_score=0.0,
                graph_score=score,
            )
            candidate.metadata["relation"] = relation

            if cid not in candidates_dict or candidates_dict[cid].graph_score < score:
                candidates_dict[cid] = candidate

        # Get callees (functions this node calls)
        try:
            if hasattr(self.graph_store, "callees_of"):
                for callee in list(self.graph_store.callees_of(resolved_node_id))[:limit // 2]:
                    add_related(callee, "CALLS", 0.9)
        except Exception:
            pass

        # Get callers (functions that call this node)
        try:
            if hasattr(self.graph_store, "callers_of"):
                for caller in list(self.graph_store.callers_of(resolved_node_id))[:limit // 2]:
                    add_related(caller, "CALLED_BY", 0.9)
        except Exception:
            pass

        # Sort by relation and score
        ordered = sorted(
            candidates_dict.values(),
            key=lambda c: (
                -(1.0 if c.metadata.get("relation") == "PRIMARY" else 0.0),
                -(float(getattr(c, "graph_score", 0.0) or 0.0)),
            ),
        )[:limit]

        diagnostics = self._build_diagnostics(
            query=node_id,
            candidates=ordered,
            tool_name="fetch_node_metadata",
            intent=None,
            extra_info={
                "node_id": resolved_node_id,
                "resolution_mode": "direct" if resolved_node_id == node_id else "fuzzy",
            },
        )
        return ToolResult(candidates=ordered, diagnostics=diagnostics)

    def dependency_lookup(
        self,
        symbol_or_node_id: str,
        limit: int = 12,
    ) -> ToolResult:
        graph = getattr(self.graph_store, "G", None)
        if graph is None:
            return ToolResult(
                candidates=[],
                diagnostics=RetrievalDiagnostics(
                    retrieval_quality=0.0,
                    exact_match_found=False,
                    symbol_hits=[],
                    coverage_summary="Graph unavailable",
                    missing_signals=["graph_store"],
                    retrieval_reason="No graph store loaded",
                ),
            )

        node_id = None
        query = symbol_or_node_id.strip().lower()

        # Direct node-id lookup first.
        if symbol_or_node_id in graph:
            node_id = symbol_or_node_id

        # Symbol lookup fallback.
        if node_id is None:
            for nid, attrs in graph.nodes(data=True):
                fn = str(attrs.get("function_name") or attrs.get("func_name") or attrs.get("name") or "").lower()
                cl = str(attrs.get("class_name") or "").lower()
                file_path = str(attrs.get("file_path") or attrs.get("file") or "").lower()
                if query == fn or query == cl or query in file_path or query in fn or query in cl:
                    node_id = nid
                    break

        if node_id is None:
            return ToolResult(
                candidates=[],
                diagnostics=RetrievalDiagnostics(
                    retrieval_quality=0.0,
                    exact_match_found=False,
                    symbol_hits=[],
                    coverage_summary="No matching node found",
                    missing_signals=["node_match"],
                    retrieval_reason="Dependency lookup failed to resolve node",
                ),
            )

        items: Dict[str, CandidateChunk] = {}

        def add_neighbor(nid: str, score: float, relation: str) -> None:
            try:
                attrs = graph.nodes.get(nid, {})
            except Exception:
                attrs = {}
            chunk_id = str(attrs.get("chunk_id") or nid)
            existing = items.get(chunk_id)
            candidate = CandidateChunk(
                chunk_id=chunk_id,
                node_id=str(nid),
                content=str(attrs.get("source") or attrs.get("content") or attrs.get("summary") or ""),
                metadata=dict(attrs),
                similarity_score=0.0,
                graph_score=score,
            )
            candidate.metadata["relation"] = relation
            if existing is None or self._candidate_rank_value(candidate) > self._candidate_rank_value(existing):
                items[chunk_id] = candidate

        # callers / callees
        try:
            if hasattr(self.graph_store, "callers_of"):
                for caller in self.graph_store.callers_of(node_id):
                    add_neighbor(caller, 0.95, "CALLER")
        except Exception:
            pass

        try:
            if hasattr(self.graph_store, "callees_of"):
                for callee in self.graph_store.callees_of(node_id):
                    add_neighbor(callee, 0.95, "CALLEE")
        except Exception:
            pass

        # direct edge-type neighbors
        for edge_type in ("CALLS", "IMPORTS", "DEPENDS_ON", "CONTAINS", "INHERITS"):
            try:
                if hasattr(self.graph_store, "neighbors"):
                    for neighbor in self.graph_store.neighbors(node_id, edge_type=edge_type):
                        add_neighbor(neighbor, 0.65, edge_type)
            except Exception:
                continue

        ordered = sorted(
            items.values(),
            key=lambda c: (
                -(float(getattr(c, "graph_score", 0.0) or 0.0)),
                int(c.metadata.get("start_line") or 10**9),
            ),
        )[:limit]

        diagnostics = self._build_diagnostics(
            query=symbol_or_node_id,
            candidates=ordered,
            tool_name="dependency_lookup",
            intent=None,
        )
        return ToolResult(candidates=ordered, diagnostics=diagnostics)

    def _edge_base_score(self, edge_type: str) -> float:
        edge_type = str(edge_type or "").upper()
        if edge_type == "CALLS":
            return 1.0
        if edge_type in {"DEPENDS_ON", "DEPENDENCY"}:
            return 0.9
        if edge_type == "IMPORTS":
            return 0.8
        if edge_type in {"INHERITS", "EXTENDS"}:
            return 0.75
        if edge_type == "CONTAINS":
            return 0.35
        return 0.5

    def expand_graph(
        self,
        seeds: Sequence[CandidateChunk],
        intent: IntentResponse,
        max_hops: int = 2,
        allowed_edge_types: Optional[Sequence[str]] = None,
        max_nodes: int = 10,
    ) -> ToolResult:
        """
        Selective, iterative graph expansion.

                                IMPORTANT:
                                - Graph traversal is planner-controlled. The planner decides whether expansion is needed,
                                    which seeds to expand, and how much local neighborhood to inspect.
                                - This method applies only the planner-provided hop budget; it does not impose a fixed
                                    conceptual traversal strategy.
        """
        if not seeds:
            return ToolResult(
                candidates=[],
                diagnostics=RetrievalDiagnostics(
                    retrieval_quality=0.0,
                    exact_match_found=False,
                    symbol_hits=[],
                    coverage_summary="No seeds provided",
                    missing_signals=["graph_seeds"],
                    retrieval_reason="No seed nodes for expansion",
                ),
            )

        graph = getattr(self.graph_store, "G", None)
        if graph is None:
            return ToolResult(
                candidates=[],
                diagnostics=RetrievalDiagnostics(
                    retrieval_quality=0.0,
                    exact_match_found=False,
                    symbol_hits=[],
                    coverage_summary="Graph unavailable",
                    missing_signals=["graph_store"],
                    retrieval_reason="No graph store loaded",
                ),
            )

        scope = self._query_scope(intent)
        policy = self._tool_policies_for_scope(scope)
        default_edge_priority = policy.get("edge_priority", [])
        allowed_types = [str(e).upper() for e in (allowed_edge_types or default_edge_priority or ["CALLS"])]
        max_hops = max(1, int(max_hops or 1))

        expanded: Dict[str, CandidateChunk] = {}
        seed_list = list(seeds)[: self.MAX_GRAPH_EXPANSION_SEEDS]

        for seed in seed_list:
            if seed.node_id in getattr(self, "dead_end_nodes", set()):
                continue

            try:
                traversed = self.graph_store.traverse(
                    seed.node_id,
                    max_hops=max_hops,
                    allowed_edge_types=allowed_types,
                )
            except Exception:
                traversed = []

            for item in traversed:
                metadata = dict(item.get("metadata", {}) or {})
                node_id = str(item.get("node_id") or metadata.get("chunk_id") or "")
                if not node_id:
                    continue

                chunk_id = str(metadata.get("chunk_id") or node_id)
                if chunk_id in expanded:
                    continue

                node_type = str(metadata.get("node_type") or metadata.get("chunk_type") or "").lower()
                content = str(
                    metadata.get("source")
                    or metadata.get("content")
                    or metadata.get("summary")
                    or ""
                )

                path_edges = list(item.get("path_edges", []) or [])
                depth = int(item.get("depth", 1) or 1)
                last_edge = path_edges[-1] if path_edges else {}
                edge_type = str(last_edge.get("type") or last_edge.get("edge_type") or "CONTAINS").upper()

                graph_score = self._edge_base_score(edge_type) / float(depth + 1)

                probe = CandidateChunk(
                    chunk_id=chunk_id,
                    node_id=str(node_id),
                    content=content,
                    metadata=metadata,
                    graph_score=graph_score,
                    edge_path=path_edges,
                )

                if not self._intent_allows_documentation(intent) and self._is_documentation_chunk(probe):
                    continue

                if node_type == "function":
                    graph_score += 0.08
                elif node_type == "doc" and self._intent_allows_documentation(intent):
                    graph_score += 0.04

                probe.graph_score = graph_score
                expanded[chunk_id] = probe

                if len(expanded) >= max_nodes:
                    break
            if len(expanded) >= max_nodes:
                break

        candidates = list(expanded.values())
        diagnostics = self._build_diagnostics(
            query=f"expand_from_{len(seed_list)}_seeds",
            candidates=candidates,
            tool_name="expand_graph",
            intent=intent,
            extra_info={"seeds_used": len(seed_list), "edges_allowed": allowed_types},
        )
        return ToolResult(candidates=candidates, diagnostics=diagnostics)

    # =========================================================
    # Rerank / Context / Confidence
    # =========================================================

    def rerank(
        self,
        query: str,
        candidates: Sequence[CandidateChunk],
        scope: Optional[str] = None,
        focus_terms: Optional[Sequence[str]] = None,
        planner_hints: Optional[Dict[str, Any]] = None,
        agreements: Optional[Dict[str, List[str]]] = None,
    ) -> ToolResult:
        """
        Intent-aware, simplified reranking.

        This method intentionally avoids huge multi-factor formulas.
        It uses a small set of stable priorities and then sorts deterministically.
        """
        agreements = agreements or {}
        planner_hints = planner_hints or {}
        scope = str(scope or "").upper()
        query_terms = set(self._query_terms(query))
        focus_terms_set = {str(t).lower() for t in (focus_terms or []) if t}

        if not candidates:
            return ToolResult(
                candidates=[],
                diagnostics=RetrievalDiagnostics(
                    retrieval_quality=0.0,
                    exact_match_found=False,
                    symbol_hits=[],
                    coverage_summary="No candidates to rerank",
                    missing_signals=["candidates"],
                    retrieval_reason="Empty candidate list",
                ),
            )

        ranked: List[CandidateChunk] = []
        priority_symbols = {str(x).lower() for x in (planner_hints.get("priority_symbols") or []) if x}
        priority_files = {str(x).lower() for x in (planner_hints.get("priority_files") or []) if x}
        priority_modules = {str(x).lower() for x in (planner_hints.get("priority_modules") or []) if x}

        for candidate in candidates:
            meta = candidate.metadata or {}
            function_name = str(meta.get("function_name") or meta.get("func_name") or meta.get("name") or "").lower()
            class_name = str(meta.get("class_name") or "").lower()
            file_path = str(meta.get("file_path") or meta.get("file") or "").lower()
            module_name = str(meta.get("module_name") or "").lower()
            node_type = str(meta.get("node_type") or meta.get("chunk_type") or "").lower()

            # Base semantic relevance
            semantic = float(getattr(candidate, "similarity_score", 0.0) or 0.0)
            graph_score = float(getattr(candidate, "graph_score", 0.0) or 0.0)
            agreement = float(len(agreements.get(candidate.chunk_id, [])))
            keyword_hits = sum(1 for t in query_terms if t in (candidate.content or "").lower())

            exact = 0.0
            if function_name and function_name in query_terms:
                exact += 0.30
            if class_name and class_name in query_terms:
                exact += 0.20
            if file_path and any(term in file_path for term in query_terms):
                exact += 0.10
            if function_name and function_name in focus_terms_set:
                exact += 0.25
            if class_name and class_name in focus_terms_set:
                exact += 0.15
            if function_name and function_name in priority_symbols:
                exact += 0.25
            if file_path and any(pf in file_path for pf in priority_files):
                exact += 0.15
            if module_name and any(pm in module_name for pm in priority_modules):
                exact += 0.15

            # Intent-aware emphasis
            if scope == "LOOKUP":
                score = (exact * 0.60) + (semantic * 0.30) + (agreement * 0.10)
            elif scope == "FLOW":
                flow_bonus = 0.0
                if node_type == "function":
                    flow_bonus += 0.12
                if str(meta.get("function_type") or "").lower() in {"controller", "service"}:
                    flow_bonus += 0.10
                if any(h in file_path for h in ["route", "controller", "service", "main", "pipeline"]):
                    flow_bonus += 0.10
                score = (semantic * 0.42) + (graph_score * 0.28) + (keyword_hits / max(1, len(query_terms)) * 0.15) + (agreement * 0.08) + exact + flow_bonus
            elif scope == "DEPENDENCY":
                dep_bonus = 0.0
                if node_type in {"module", "file"}:
                    dep_bonus += 0.08
                if any(h in module_name for h in ["auth", "db", "service", "util", "helper"]):
                    dep_bonus += 0.10
                score = (semantic * 0.40) + (graph_score * 0.30) + (keyword_hits / max(1, len(query_terms)) * 0.12) + (agreement * 0.08) + exact + dep_bonus
            elif scope == "OVERVIEW":
                overview_bonus = 0.0
                if node_type == "doc":
                    overview_bonus += 0.18
                if node_type in {"module", "file"}:
                    overview_bonus += 0.10
                score = (semantic * 0.40) + (graph_score * 0.15) + (keyword_hits / max(1, len(query_terms)) * 0.15) + (agreement * 0.07) + exact + overview_bonus
            elif scope == "FUNCTION_DETAIL":
                score = (semantic * 0.45) + (graph_score * 0.20) + (keyword_hits / max(1, len(query_terms)) * 0.15) + (agreement * 0.08) + exact
            elif scope == "DEBUG":
                debug_bonus = 0.0
                if any(h in file_path for h in ["error", "exception", "handler", "debug", "validation"]):
                    debug_bonus += 0.10
                score = (semantic * 0.42) + (graph_score * 0.23) + (keyword_hits / max(1, len(query_terms)) * 0.15) + (agreement * 0.08) + exact + debug_bonus
            else:
                score = (semantic * 0.48) + (graph_score * 0.18) + (keyword_hits / max(1, len(query_terms)) * 0.16) + (agreement * 0.08) + exact

            candidate.keyword_match_score = min(1.0, keyword_hits / max(1, len(query_terms)))
            candidate.query_agreement_score = max(float(getattr(candidate, "query_agreement_score", 0.0) or 0.0), agreement)
            candidate.composite_score = float(score)

            # Keep docs lower for non-overview queries.
            if self._is_documentation_chunk(candidate) and scope != "OVERVIEW":
                candidate.composite_score *= 0.2

            ranked.append(candidate)

        ranked = sorted(
            ranked,
            key=lambda c: (
                -(float(getattr(c, "composite_score", 0.0) or 0.0)),
                -(float(getattr(c, "similarity_score", 0.0) or 0.0)),
                str(c.chunk_id),
            ),
        )

        # Deduplicate while preserving order.
        seen = set()
        deduped: List[CandidateChunk] = []
        for c in ranked:
            if c.chunk_id in seen:
                continue
            seen.add(c.chunk_id)
            deduped.append(c)

        diagnostics = self._build_diagnostics(
            query=query,
            candidates=deduped,
            tool_name="rerank",
            intent=None,
        )
        return ToolResult(candidates=deduped, diagnostics=diagnostics)

    def _section_for_candidate(self, candidate: CandidateChunk, scope: str) -> str:
        meta = candidate.metadata or {}
        node_type = str(meta.get("node_type") or meta.get("chunk_type") or "").lower()
        function_type = str(meta.get("function_type") or "").lower()
        file_path = str(meta.get("file_path") or meta.get("file") or "").lower()

        if node_type == "doc" or file_path.endswith((".md", ".rst", ".txt")):
            return "DOCUMENTATION"

        if scope == "OVERVIEW":
            if node_type in {"module", "file"}:
                return "ENTRYPOINTS"
            if function_type in {"controller", "service"}:
                return "CORE FLOW"
            if any(h in file_path for h in ["main", "app", "route", "controller", "service"]):
                return "ENTRYPOINTS"
            return "MODULES"

        if scope == "FLOW":
            if function_type == "controller" or any(h in file_path for h in ["route", "main", "app"]):
                return "ENTRYPOINTS"
            if function_type == "service":
                return "CORE FLOW"
            if any(t in (candidate.content or "").lower() for t in ["call", "trace", "request", "flow"]):
                return "CORE FLOW"
            return "HELPERS"

        if scope == "DEPENDENCY":
            return "DEPENDENCIES"

        if scope == "DEBUG":
            return "DEBUG PATH"

        if scope == "FUNCTION_DETAIL":
            return "FUNCTION DETAIL"

        if scope == "IMPLEMENTATION":
            if function_type in {"controller", "service"}:
                return "CORE FLOW"
            return "HELPERS"

        if scope == "LOOKUP":
            return "LOOKUP"

        return "OTHER"

    def build_context(
        self,
        ranked_candidates: Sequence[CandidateChunk],
        max_chunks: int = MAX_CONTEXT_CHUNKS,
    ) -> ToolResult:
        """
        Build final answer context.

        The context is layered and readable instead of a raw dump.
        """
        if not ranked_candidates:
            return ToolResult(
                candidates=[],
                diagnostics=RetrievalDiagnostics(
                    retrieval_quality=0.0,
                    exact_match_found=False,
                    symbol_hits=[],
                    coverage_summary="No candidates for context building",
                    missing_signals=["ranked_candidates"],
                    retrieval_reason="Empty ranked candidate list",
                ),
            )

        selected = list(ranked_candidates[:max_chunks])
        scope = "EXPLANATION"
        if selected:
            # infer scope lightly from first candidate; caller typically already knows
            scope = str(selected[0].metadata.get("query_scope") or selected[0].metadata.get("scope") or "EXPLANATION").upper()

        section_order = {
            "OVERVIEW": ["ENTRYPOINTS", "CORE FLOW", "MODULES", "DEPENDENCIES", "HELPERS", "DOCUMENTATION", "OTHER"],
            "FLOW": ["ENTRYPOINTS", "CORE FLOW", "DEPENDENCIES", "HELPERS", "DOCUMENTATION", "OTHER"],
            "DEPENDENCY": ["DEPENDENCIES", "ENTRYPOINTS", "CORE FLOW", "HELPERS", "DOCUMENTATION", "OTHER"],
            "LOOKUP": ["LOOKUP", "FUNCTION DETAIL", "ENTRYPOINTS", "CORE FLOW", "HELPERS", "DOCUMENTATION", "OTHER"],
            "FUNCTION_DETAIL": ["FUNCTION DETAIL", "CORE FLOW", "HELPERS", "DOCUMENTATION", "OTHER"],
            "IMPLEMENTATION": ["CORE FLOW", "HELPERS", "DEPENDENCIES", "DOCUMENTATION", "OTHER"],
            "DEBUG": ["DEBUG PATH", "CORE FLOW", "DEPENDENCIES", "HELPERS", "DOCUMENTATION", "OTHER"],
        }.get(scope, ["ENTRYPOINTS", "CORE FLOW", "DEPENDENCIES", "HELPERS", "DOCUMENTATION", "OTHER"])

        sections: Dict[str, List[str]] = defaultdict(list)

        for candidate in selected:
            meta = candidate.metadata or {}
            file_path = str(meta.get("file_path") or meta.get("file") or "unknown")
            function_name = str(meta.get("function_name") or meta.get("func_name") or meta.get("name") or "<top-level>")
            class_name = str(meta.get("class_name") or "").strip()
            start_line = meta.get("start_line") or 0
            end_line = meta.get("end_line") or 0
            chunk_type = str(meta.get("chunk_type") or meta.get("node_type") or "function")
            summary = str(meta.get("summary") or meta.get("docstring") or "").strip()
            content = (candidate.content or "").strip()
            if len(content) > self.MAX_CONTEXT_CHARS_PER_CHUNK:
                content = content[: self.MAX_CONTEXT_CHARS_PER_CHUNK].rstrip() + "..."

            section = self._section_for_candidate(candidate, scope)
            header = f"[File: {file_path} | Function: {function_name} | Lines: {start_line}-{end_line} | Type: {chunk_type}]"
            if class_name:
                header = f"[Class: {class_name}] " + header

            block_lines = [header]
            if summary:
                block_lines.append(f"Summary: {summary}")
            block_lines.append(content)
            sections[section].append("\n".join(block_lines))

        chunks: List[str] = []
        chunks.append("================ RETRIEVED CODE CONTEXT ================")
        for section in section_order:
            if sections.get(section):
                chunks.append(f"\n## {section}")
                chunks.extend(sections[section])
        # Add any unclassified sections
        for section, blocks in sections.items():
            if section not in section_order:
                chunks.append(f"\n## {section}")
                chunks.extend(blocks)
        chunks.append("=========================================================")

        final_context = "\n\n".join(chunks)

        diagnostics = RetrievalDiagnostics(
            retrieval_quality=1.0,
            exact_match_found=any(
                str(c.metadata.get("function_name") or c.metadata.get("name") or "").strip() for c in selected
            ),
            symbol_hits=[
                str(c.metadata.get("function_name") or c.metadata.get("func_name") or c.metadata.get("name") or "")
                for c in selected
                if c.metadata.get("function_name") or c.metadata.get("func_name") or c.metadata.get("name")
            ][:8],
            coverage_summary=f"Built context from {len(selected)} chunks",
            missing_signals=[],
            retrieval_reason="Final context assembled for answer generation",
        )

        # Store final context on the object if caller later wants it.
        self._set_last_final_context(final_context, selected)
        return ToolResult(candidates=selected, diagnostics=diagnostics)

    def confidence_check(
        self,
        query: str,
        candidates: Sequence[CandidateChunk],
    ) -> ToolResult:
        if not candidates:
            return ToolResult(
                candidates=[],
                diagnostics=RetrievalDiagnostics(
                    retrieval_quality=0.0,
                    exact_match_found=False,
                    symbol_hits=[],
                    coverage_summary="No candidates to evaluate",
                    missing_signals=["candidates"],
                    retrieval_reason="Empty candidate list for confidence check",
                ),
            )

        top = list(candidates[:5])
        avg_similarity = sum(float(getattr(c, "similarity_score", 0.0) or 0.0) for c in top) / max(1, len(top))
        query_terms = set(self._query_terms(query))
        content = " ".join(c.content for c in top).lower()
        term_overlap = sum(1 for term in query_terms if term in content) / max(1, len(query_terms))

        exact_hits = 0
        for c in top:
            fn = str(c.metadata.get("function_name") or c.metadata.get("func_name") or c.metadata.get("name") or "").lower()
            cl = str(c.metadata.get("class_name") or "").lower()
            if any(term == fn or term == cl for term in query_terms if term):
                exact_hits += 1

        quality_score = (avg_similarity * 0.5) + (term_overlap * 0.3) + (min(exact_hits / 3, 1.0) * 0.2)

        diagnostics = RetrievalDiagnostics(
            retrieval_quality=round(quality_score, 3),
            exact_match_found=exact_hits > 0,
            symbol_hits=[
                str(c.metadata.get("function_name") or c.metadata.get("func_name") or c.metadata.get("name") or "")
                for c in top[:3]
                if c.metadata.get("function_name") or c.metadata.get("func_name") or c.metadata.get("name")
            ],
            coverage_summary=f"Quality: {quality_score:.2f}, Exact matches: {exact_hits}",
            missing_signals=["more_context"] if quality_score < 0.5 else [],
            retrieval_reason=f"Confidence check: {'PASS' if quality_score >= 0.5 else 'FALLBACK'}",
        )
        return ToolResult(candidates=list(candidates), diagnostics=diagnostics)

    def _set_last_final_context(self, context: str, selected: Sequence[CandidateChunk]) -> None:
        """
        Best-effort storage so the calling service can inspect the latest
        final context if it wants to.
        """
        try:
            setattr(self, "last_final_context", context)
        except Exception:
            pass
        try:
            setattr(self, "last_selected_chunks", list(selected))
        except Exception:
            pass

    # =========================================================
    # Planner loop orchestration
    # =========================================================

    def _tool_from_decision(self, decision: PlannerDecision) -> str:
        return str(getattr(decision, "next_tool", "semantic_retrieve") or "semantic_retrieve").strip()

    def _tool_args_from_decision(self, decision: PlannerDecision) -> Dict[str, Any]:
        return dict(getattr(decision, "tool_args", {}) or {})

    def _execute_tool(
        self,
        tool_name: str,
        tool_args: Dict[str, Any],
        state: RetrievalState,
        intent: IntentResponse,
    ) -> ToolResult:
        query = getattr(state, "original_query", "")
        scope = self._query_scope(intent)

        # Enforce policy softly.
        if not self._tool_policy_allows(scope, tool_name):
            tool_name = "semantic_retrieve"

        if tool_name == "semantic_retrieve":
            return self.semantic_retrieve(
                query=tool_args.get("query", query),
                intent=intent,
                top_k=int(tool_args.get("top_k", self._default_top_k(intent))),
            )

        if tool_name == "multi_query_retrieve":
            return self.multi_query_retrieve(
                query=tool_args.get("query", query),
                intent=intent,
                max_variants=int(tool_args.get("max_variants", self.MAX_MQR_CALLS + 2)),
                top_k_each=int(tool_args.get("top_k_each", self._variant_top_k(intent))),
            )

        if tool_name == "fetch_exact_symbol":
            return self.fetch_exact_symbol(
                symbol_query=str(tool_args.get("symbol_query", query) or query),
                intent=intent,
                top_k=int(tool_args.get("top_k", 5)),
            )

        if tool_name == "dependency_lookup":
            return self.dependency_lookup(
                symbol_or_node_id=str(tool_args.get("symbol_or_node_id", "") or ""),
                limit=int(tool_args.get("limit", 12)),
            )

        if tool_name == "fetch_file_context":
            return self.fetch_file_context(
                file_path=str(tool_args.get("file_path", "") or ""),
                limit=int(tool_args.get("limit", 8)),
            )

        if tool_name == "module_summary_lookup":
            return self.module_summary_lookup(
                module_name=str(tool_args.get("module_name", "") or ""),
                limit=int(tool_args.get("limit", 6)),
            )

        if tool_name == "fetch_node_metadata":
            return self.fetch_node_metadata(
                node_id=str(tool_args.get("node_id", "") or ""),
                limit=int(tool_args.get("limit", 10)),
            )

        if tool_name == "expand_graph":
            seeds = tool_args.get("seeds") or []
            if not seeds:
                # use current high-signal seeds if planner didn't specify explicit seeds
                high_signal = list(self._ensure_attr(state, "high_signal_nodes", set()))
                seed_map = {c.node_id: c for c in self._ensure_attr(state, "candidates", []) if getattr(c, "node_id", None)}
                seeds = [seed_map[n] for n in high_signal if n in seed_map][: self.MAX_GRAPH_EXPANSION_SEEDS]
                if not seeds:
                    seeds = list(self._ensure_attr(state, "candidates", []))[: self.MAX_GRAPH_EXPANSION_SEEDS]

            return self.expand_graph(
                seeds=seeds,
                intent=intent,
                max_hops=int(tool_args.get("max_hops", 1)),
                allowed_edge_types=tool_args.get("allowed_edge_types"),
                max_nodes=int(tool_args.get("max_nodes", 10)),
            )

        if tool_name == "confidence_check":
            return self.confidence_check(
                query=tool_args.get("query", query),
                candidates=list(self._ensure_attr(state, "candidates", [])),
            )

        # build_context is handled after loop, but allow a direct call.
        if tool_name == "build_context":
            ranked = list(self._ensure_attr(state, "candidates", []))
            return self.build_context(ranked)

        # Unknown tool => safe fallback
        return self.semantic_retrieve(query=query, intent=intent, top_k=self._default_top_k(intent))

    def run_retrieval_agent(
        self,
        query: str,
        intent: IntentResponse,
        state: Optional[RetrievalState] = None,
        budget: Optional[RetrievalBudget] = None,
    ) -> RetrievalState:
        """
        Main bounded retrieval loop.

        Returns a retrieval state with:
        - accumulated candidates
        - final_context
        - trace / history
        - planner decisions implicitly reflected in state
        """
        budget = budget or self._default_budget()
        state = state or self.build_retrieval_state(query, intent, budget)
        self._ensure_state_defaults(state)

        # -----------------------------------------------------
        # Bootstrap semantic retrieval
        # -----------------------------------------------------
        bootstrap = self.semantic_retrieve(query, intent, top_k=self._default_top_k(intent))
        self._update_state_from_result(state, "semantic_retrieve", bootstrap)

        quality = self.confidence_check(query, self._ensure_attr(state, "candidates", []))
        self._update_state_from_result(state, "confidence_check", quality)

        # -----------------------------------------------------
        # Planner loop
        # -----------------------------------------------------
        recent_diagnostics: List[RetrievalDiagnostics] = [
            bootstrap.diagnostics,
            quality.diagnostics,
        ]

        previous_quality = float(getattr(quality.diagnostics, "retrieval_quality", 0.0) or 0.0)
        stagnation_count = 0

        while True:
            iterations_used = int(self._ensure_attr(state, "budget_used", {}).get("iterations", 0))
            tool_calls_used = int(self._ensure_attr(state, "budget_used", {}).get("tool_calls", 0))

            if (
                iterations_used >= budget.max_iterations
                or tool_calls_used >= budget.max_tool_calls
            ):
                break

            # Build compact planner context.
            planner_context = self.create_planner_context(state, recent_diagnostics)
            decision = self.call_planner(planner_context, budget)

            status = str(getattr(decision, "status", "NEED_MORE_CONTEXT")).upper()
            next_tool = self._tool_from_decision(decision)
            tool_args = self._tool_args_from_decision(decision)

            if status in {"ENOUGH_CONTEXT", "STOP"} or next_tool == "build_context":
                break

            if status == "INSUFFICIENT_CONTEXT":
                break

            # Enforce max 1 multi-query call in the loop.
            if next_tool == "multi_query_retrieve":
                mqr_calls = sum(1 for x in self._ensure_attr(state, "tool_history", []) if x.get("tool") == "multi_query_retrieve")
                if mqr_calls >= self.MAX_MQR_CALLS:
                    break

            result = self._execute_tool(next_tool, tool_args, state, intent)
            self._update_state_from_result(state, next_tool, result)

            recent_diagnostics.append(result.diagnostics)
            if len(recent_diagnostics) > 5:
                recent_diagnostics = recent_diagnostics[-5:]

            # Update iteration/budget.
            budget_used = self._ensure_attr(state, "budget_used", {})
            budget_used["iterations"] = int(budget_used.get("iterations", 0)) + 1
            if next_tool == "expand_graph":
                budget_used["expansions"] = int(budget_used.get("expansions", 0)) + 1
            self._set_state_attr(state, "budget_used", budget_used)

            # Stagnation detection.
            current_quality = float(getattr(result.diagnostics, "retrieval_quality", 0.0) or 0.0)
            if current_quality - previous_quality < 0.05:
                stagnation_count += 1
            else:
                stagnation_count = 0
            previous_quality = current_quality

            if stagnation_count >= 2:
                break

            # If quality is now good enough, stop early.
            # Planner will decide whether more context is needed before answer generation.
            if current_quality >= 0.65 and len(self._ensure_attr(state, "candidates", [])) >= 4:
                break

        # -----------------------------------------------------
        # Final rerank + context build
        # -----------------------------------------------------
        focus_terms = self._extract_focus_terms(query)
        planner_hints = {
            "priority_symbols": list(self._ensure_attr(state, "high_signal_nodes", set()))[:5],
            "priority_files": [],
            "priority_modules": [],
        }

        reranked = self.rerank(
            query=query,
            candidates=list(self._ensure_attr(state, "candidates", [])),
            scope=self._query_scope(intent),
            focus_terms=focus_terms,
            planner_hints=planner_hints,
            agreements=None,
        )
        self._set_state_attr(state, "candidates", reranked.candidates)

        context_result = self.build_context(reranked.candidates, max_chunks=self.MAX_CONTEXT_CHUNKS)
        self._set_state_attr(state, "final_context", getattr(self, "last_final_context", ""))
        self._set_state_attr(state, "final_selected_chunks", list(context_result.candidates))

        # update budget and final trace
        budget_used = self._ensure_attr(state, "budget_used", {})
        budget_used["chunks"] = len(reranked.candidates)
        self._set_state_attr(state, "budget_used", budget_used)

        return state

    # =========================================================
    # Legacy compatibility / helpers for old callers
    # =========================================================

    def _generate_retrieval_diagnostics(
        self,
        query: str,
        candidates: List[CandidateChunk],
        tool_name: str,
        intent: Optional[IntentResponse] = None,
        extra_info: Optional[Dict[str, Any]] = None,
    ) -> RetrievalDiagnostics:
        return self._build_diagnostics(query, candidates, tool_name, intent=intent, extra_info=extra_info)

    def _simple_rerank(
        self,
        candidates: List[CandidateChunk],
        query: str,
        scope: str,
        focus_terms: Optional[List[str]],
        planner_hints: Optional[Dict[str, Any]],
    ) -> List[CandidateChunk]:
        """
        Legacy helper kept for backward compatibility.
        The new rerank() should be preferred.
        """
        result = self.rerank(
            query=query,
            candidates=candidates,
            scope=scope,
            focus_terms=focus_terms,
            planner_hints=planner_hints,
        )
        return result.candidates

    def _dependency_lookup_impl(self, symbol_or_node_id: str, limit: int = 12) -> List[CandidateChunk]:
        return self.dependency_lookup(symbol_or_node_id, limit=limit).candidates

    def _module_summary_lookup_legacy(self, module_name: str, limit: int = 6) -> List[CandidateChunk]:
        return self.module_summary_lookup(module_name, limit=limit).candidates

    def _planner_decision_to_result(self, decision: PlannerDecision) -> Dict[str, Any]:
        return {
            "status": getattr(decision, "status", "NEED_MORE_CONTEXT"),
            "next_tool": getattr(decision, "next_tool", "semantic_retrieve"),
            "tool_args": getattr(decision, "tool_args", {}) or {},
            "missing_information": getattr(decision, "missing_information", []) or [],
            "reason": getattr(decision, "reason", ""),
            "confidence": getattr(decision, "confidence", 0.5),
        }