from __future__ import annotations

import re
from collections import defaultdict
from typing import Any, Dict, List, Optional, Sequence, Tuple

from mvc.config import (
    BASE_SYSTEM_PROMPT,
    BAD_ANSWER_PHRASES,
    CODE_INTENT_HINTS,
    CASUAL_QUERIES,
    CASUAL_PHRASES,
    DEFAULT_RETRIEVAL_BUDGET,
    PROJECT_NAME_HINTS,
    ROUTE_CLASSIFIER_SYSTEM_PROMPT,
    VERIFICATION_SYSTEM_PROMPT,
)
from mvc.schemas import (
    CandidateChunk,
    EvidenceChunk,
    GraphEdge,
    GraphNode,
    GraphPayload,
    IntentResponse,
    QueryResponse,
    RetrievalBudget,
    RetrievalState,
    ToolResult,
)

# ---------------------------------------------------------------------------
# Optional config imports — guarded so the app doesn't crash if these
# prompts haven't been added to config.py yet.
# ---------------------------------------------------------------------------
try:
    from mvc.config import CONTEXT_JUDGE_SYSTEM_PROMPT
except ImportError:
    CONTEXT_JUDGE_SYSTEM_PROMPT = (
        "You judge retrieval context strength.\n"
        'Return STRICT JSON ONLY:\n{"status":"SUFFICIENT|PARTIAL|WEAK","missing":[],"reason":""}'
    )

try:
    from mvc.config import REFINEMENT_SYSTEM_PROMPT
except ImportError:
    REFINEMENT_SYSTEM_PROMPT = (
        "You generate refined retrieval queries.\n"
        'Return STRICT JSON ONLY:\n{"queries":["query1","query2"]}'
    )

try:
    from mvc.config import INTENT_INSTRUCTIONS
except ImportError:
    INTENT_INSTRUCTIONS: Dict[str, str] = {}

try:
    from mvc.config import GENERAL_QUERY_SYSTEM_PROMPT  # noqa: F401  (kept for API compat)
except ImportError:
    GENERAL_QUERY_SYSTEM_PROMPT = ""


class AnsweringMixin:
    """
    Answering layer for the TraceMind code intelligence system.

    Responsibilities:
    - Route general vs project-specific queries
    - Build strict intent-aware prompts
    - Run the planner-driven retrieval pipeline
    - Generate the final answer
    - Verify answer grounding
    - Serialize evidence and graph payloads

    This mixin does NOT change endpoint input/output contracts.
    """

    # =========================================================
    # Small text helpers
    # =========================================================

    def _normalize_query(self, text: str) -> str:
        return " ".join((text or "").strip().split())

    def _tokenize(self, text: str) -> List[str]:
        return re.findall(r"[A-Za-z_][A-Za-z0-9_]*", text or "")

    def _query_terms(self, text: str) -> List[str]:
        stopwords = {
            "a", "an", "and", "are", "as", "at", "be", "by", "for", "from",
            "how", "i", "in", "is", "it", "of", "on", "or", "that", "the",
            "this", "to", "what", "when", "where", "which", "why", "with",
            "does", "do", "can", "could", "would", "should", "please",
            "tell", "show", "explain", "help", "me", "my", "your", "our",
            "their", "they", "them", "we", "you", "i'm", "im",
        }
        return [t.lower() for t in self._tokenize(text) if t.lower() not in stopwords]

    def _extract_focus_terms(self, text: str) -> List[str]:
        noise = {
            "explain", "whole", "full", "entire", "project", "backend", "frontend",
            "code", "flow", "function", "func", "method", "works", "work", "working",
            "architecture", "overview", "summary", "system", "logic", "implementation",
            "internally", "details", "deep", "high", "level", "how", "what", "why",
            "please", "show", "tell", "help", "find", "where", "which", "does", "do",
        }
        terms = self._query_terms(text)
        focus = [t for t in terms if t not in noise and len(t) >= 3]
        deduped: List[str] = []
        seen: set = set()
        for t in focus:
            if t not in seen:
                seen.add(t)
                deduped.append(t)
        return deduped

    def _wants_detailed_answer(self, query: str, intent: Optional[IntentResponse] = None) -> bool:
        q = self._normalize_query(query).lower()
        detailed_cues = {
            "in detail",
            "detailed",
            "deep dive",
            "step by step",
            "end to end",
            "full explanation",
            "complete flow",
            "walk through",
            "explain fully",
            "internals",
            "under the hood",
        }
        if any(cue in q for cue in detailed_cues):
            return True

        # If user wrote multiple numbered or separated questions, prefer detailed
        if q.count('?') >= 2 or re.search(r"\b(\d+\.|\d+\))", q):
            return True

        token_len = len(self._query_terms(q))
        scope = str(getattr(intent, "query_scope", None) or getattr(intent, "primary_intent", "")).upper()
        if scope in {"FLOW", "IMPLEMENTATION", "FUNCTION_DETAIL", "DEPENDENCY"} and token_len >= 6:
            return True
        # lower the free-text threshold so reasonably sized code questions trigger detail
        return token_len >= 8

    def _is_project_specific_query(self, normalized_query: str) -> bool:
        q = self._normalize_query(normalized_query).lower()
        if not q:
            return False

        if any(hint in q for hint in PROJECT_NAME_HINTS):
            return True

        code_cues = {
            "how is",
            "how are",
            "how does",
            "how do",
            "implemented",
            "implementation",
            "function",
            "method",
            "class",
            "module",
            "route",
            "endpoint",
            "flow",
            "call chain",
            "dependency",
            "imports",
            "where is",
            "defined",
            "debug",
            "error",
            "traceback",
        }

        focus_terms = self._extract_focus_terms(q)

        # If explicit code cues are present and there are focus terms, it's project-specific
        if focus_terms and any(cue in q for cue in code_cues):
            return True

        # If the query matches common patterns like "how is X implemented" treat as project-specific
        if re.search(r"how\s+(does|do|is|are)\s+.{1,120}\s+(work|implemented|built|defined|function|method|class|route|endpoint)", q):
            return True

        # If code cue exists and the query contains an identifier-like token, consider it project-specific
        if any(cue in q for cue in code_cues) and re.search(r"\w{3,}", q):
            return True

        inferred = ""
        if hasattr(self, "_infer_query_scope"):
            try:
                inferred = str(self._infer_query_scope(q) or "").upper()  # type: ignore[attr-defined]
            except Exception:
                inferred = ""

        if inferred in {
            "OVERVIEW",
            "FLOW",
            "DEPENDENCY",
            "DEBUG",
            "LOOKUP",
            "IMPLEMENTATION",
            "FUNCTION_DETAIL",
        }:
            return True

        return any(hint in q for hint in CODE_INTENT_HINTS)

    def _extract_json(self, text: str) -> Optional[Dict[str, Any]]:
        try:
            if not text:
                return None
            start = text.find("{")
            end = text.rfind("}")
            if start == -1 or end == -1 or end <= start:
                return None
            return __import__("json").loads(text[start : end + 1])
        except Exception:
            return None

    def _is_casual_query(self, q: str) -> bool:
        q = (q or "").strip().lower()
        if q in {"hi", "hello", "hey", "yo", "sup", "hola", "ok", "okay", "cool", "nice"}:
            return True
        for phrase in {
            "how are you",
            "what's up",
            "whats up",
            "thank you",
            "thanks",
            "good morning",
            "good afternoon",
            "good evening",
            "good night",
            "bye",
        }:
            if phrase in q:
                return True
        return False

    def _generate_general_answer(self, normalized_query: str) -> str:
        groq = getattr(self, "groq", None)
        if not groq or not groq.available:
            return "I can help with general questions as well as repository-specific questions."

        system = GENERAL_QUERY_SYSTEM_PROMPT
        user = (
            f"User question: {normalized_query}\n\n"
            "Answer the question directly and naturally."
        )
        raw = groq.chat(groq.main_model, system, user, temperature=0.2)
        if raw and raw.strip():
            return raw.strip()

        return "I can help with general questions as well as repository-specific questions."

    def _normalize_text_score(self, text: str) -> float:
        if not text:
            return 0.0
        lower = text.lower()
        bad_hits = sum(1 for phrase in BAD_ANSWER_PHRASES if phrase in lower)
        casual_hits = 0
        try:
            casual_hits = sum(1 for phrase in (CASUAL_PHRASES | CASUAL_QUERIES) if phrase in lower)
        except Exception:
            casual_hits = 0

        penalty = bad_hits * 0.05 + casual_hits * 0.07
        return max(0.0, 1.0 - min(0.6, penalty))

    def _answer_quality_score(self, answer: str) -> float:
        answer = (answer or "").strip()
        if not answer:
            return 0.0

        length_score = min(1.0, len(answer) / 1200.0)
        sentence_score = min(1.0, answer.count(".") / 4.0 + 0.2)
        generic_penalty = 0.0
        lower = answer.lower()
        for phrase in BAD_ANSWER_PHRASES:
            if phrase in lower:
                generic_penalty += 0.08
        if any(x in lower for x in ["i think", "maybe", "perhaps", "seems like", "appears to"]):
            generic_penalty += 0.1

        score = 0.55 * length_score + 0.45 * sentence_score - generic_penalty
        return max(0.0, min(1.0, score))

    def _sanitize_answer_text(self, answer: str) -> str:
        text = (answer or "").strip()
        if not text:
            return text

        replacements = {
            r"\b(dude|bruh|bro)\b[\s,!.:-]*": "",
            r"\b(ok|okay|cool)\b[\s,!.:-]*": "",
        }
        for pattern, replacement in replacements.items():
            text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)

        text = re.sub(r"\s{2,}", " ", text).strip()
        text = re.sub(r"^[,;:\-\s]+", "", text).strip()
        text = re.sub(r"\b(uh|um)\b[\s,!.:-]*", "", text, flags=re.IGNORECASE).strip()
        return text

    def _heuristic_overview(self, selected_chunks: Sequence[CandidateChunk]) -> str:
        if not selected_chunks:
            return "I could not find enough information in this codebase to answer that."

        modules: List[str] = []
        functions: List[str] = []
        file_paths: List[str] = []

        for chunk in selected_chunks[:7]:
            meta = chunk.metadata or {}
            file_path = str(meta.get("file_path") or meta.get("file") or "").strip()
            function_name = str(
                meta.get("function_name")
                or meta.get("func_name")
                or meta.get("name")
                or ""
            ).strip()
            module_name = str(meta.get("module_name") or "").strip()

            if module_name and module_name not in modules:
                modules.append(module_name)
            if file_path and file_path not in file_paths:
                file_paths.append(file_path)
            if function_name and function_name not in functions:
                functions.append(function_name)

        parts = []
        if modules:
            parts.append(
                f"The project appears to be organized around modules such as {', '.join(modules[:4])}."
            )
        if functions:
            parts.append(
                f"Important entry points or behaviors include {', '.join(functions[:4])}."
            )
        if file_paths:
            parts.append(
                f"Relevant files are concentrated in {', '.join(file_paths[:3])}."
            )
        if not parts:
            parts.append(
                "The retrieved code suggests a layered repository, but the available evidence "
                "is not enough for a full overview."
            )

        return " ".join(parts)

    def _build_fallback_context_from_chunks(self, selected: Sequence[CandidateChunk]) -> str:
        if not selected:
            return ""

        blocks: List[str] = []
        for chunk in selected[:7]:
            meta = chunk.metadata or {}
            file_path = str(meta.get("file_path") or meta.get("file") or "unknown")
            function_name = str(
                meta.get("function_name")
                or meta.get("func_name")
                or meta.get("name")
                or "<top-level>"
            )
            class_name = str(meta.get("class_name") or "").strip()
            start_line = meta.get("start_line") or 0
            end_line = meta.get("end_line") or 0
            chunk_type = str(meta.get("chunk_type") or meta.get("node_type") or "function")
            content = (chunk.content or "").strip()
            if len(content) > 1200:
                content = content[:1200].rstrip() + "..."

            header = (
                f"[File: {file_path} | Function: {function_name} | "
                f"Lines: {start_line}-{end_line} | Type: {chunk_type}]"
            )
            if class_name:
                header = f"[Class: {class_name}] " + header

            blocks.append(f"{header}\n{content}")

        return (
            "================ RETRIEVED CODE CONTEXT ================\n"
            + "\n\n".join(blocks)
            + "\n========================================================="
        )

    def _build_live_code_context(
        self, selected: Sequence[CandidateChunk], max_files: int = 4
    ) -> str:
        """
        Best-effort extra file-local context.
        Stays intentionally lightweight and never breaks the answer path
        if graph/store data is missing.
        """
        graph = getattr(self, "graph_store", None)
        if graph is None or not selected:
            return ""

        try:
            g = getattr(graph, "G", None)
        except Exception:
            g = None
        if g is None:
            return ""

        file_paths: List[str] = []
        for chunk in selected:
            file_path = str(
                (chunk.metadata or {}).get("file_path")
                or (chunk.metadata or {}).get("file")
                or ""
            ).strip()
            if file_path and file_path not in file_paths:
                file_paths.append(file_path)
            if len(file_paths) >= max_files:
                break

        if not file_paths:
            return ""

        blocks: List[str] = []
        for file_path in file_paths:
            items: List[Tuple[int, str]] = []
            for node_id, attrs in g.nodes(data=True):
                node_file = str(attrs.get("file_path") or attrs.get("file") or "").strip()
                if node_file != file_path:
                    continue
                start_line = int(attrs.get("start_line") or 0)
                function_name = str(
                    attrs.get("function_name")
                    or attrs.get("func_name")
                    or attrs.get("name")
                    or "<top-level>"
                )
                source = str(
                    attrs.get("source") or attrs.get("content") or attrs.get("summary") or ""
                )
                if source:
                    items.append(
                        (
                            start_line,
                            (
                                f"[File: {file_path} | Function: {function_name} | "
                                f"Lines: {attrs.get('start_line', 0)}-{attrs.get('end_line', 0)}]\n"
                                f"{source[:1000]}"
                            ),
                        )
                    )
            items.sort(key=lambda x: x[0])
            if items:
                blocks.append(
                    f"## File: {file_path}\n"
                    + "\n\n".join(block for _, block in items[:3])
                )

        return "\n\n".join(blocks)

    def _serialize_evidence_chunks(
        self, selected: Sequence[CandidateChunk]
    ) -> List[EvidenceChunk]:
        evidence: List[EvidenceChunk] = []
        for chunk in selected:
            meta = chunk.metadata or {}
            evidence.append(
                EvidenceChunk(
                    chunk_id=str(chunk.chunk_id),
                    node_id=str(chunk.node_id),
                    file_path=str(meta.get("file_path") or meta.get("file") or None) or None,
                    function_name=(
                        str(
                            meta.get("function_name")
                            or meta.get("func_name")
                            or meta.get("name")
                            or ""
                        )
                        or None
                    ),
                    class_name=str(meta.get("class_name") or "") or None,
                    module_name=str(meta.get("module_name") or "") or None,
                    start_line=int(meta.get("start_line") or 0),
                    end_line=int(meta.get("end_line") or 0),
                    chunk_type=str(meta.get("chunk_type") or meta.get("node_type") or "") or None,
                    summary=str(meta.get("summary") or meta.get("docstring") or "") or None,
                    score=float(getattr(chunk, "composite_score", 0.0) or 0.0),
                )
            )
        return evidence

    def _serialize_graph_payload(
        self, selected: Sequence[CandidateChunk]
    ) -> GraphPayload:
        nodes: List[GraphNode] = []
        edges: List[GraphEdge] = []
        highlighted_path: List[str] = []

        seen_nodes: set = set()
        seen_edges: set = set()

        for chunk in selected:
            meta = chunk.metadata or {}
            node_id = str(chunk.node_id or chunk.chunk_id)
            if node_id not in seen_nodes:
                seen_nodes.add(node_id)
                nodes.append(
                    GraphNode(
                        id=node_id,
                        label=str(
                            meta.get("function_name")
                            or meta.get("func_name")
                            or meta.get("name")
                            or meta.get("module_name")
                            or meta.get("file_path")
                            or node_id
                        ),
                        type=str(meta.get("node_type") or meta.get("chunk_type") or "function"),
                        file=str(meta.get("file_path") or meta.get("file") or "") or None,
                        line_start=int(meta.get("start_line") or 0),
                        line_end=int(meta.get("end_line") or 0),
                    )
                )
                highlighted_path.append(node_id)

            for edge in chunk.edge_path or []:
                source = str(
                    edge.get("source") or edge.get("from") or edge.get("src") or ""
                )
                target = str(
                    edge.get("target") or edge.get("to") or edge.get("dst") or ""
                )
                edge_type = str(
                    edge.get("type") or edge.get("edge_type") or "CALLS"
                ).upper()
                if not source or not target:
                    continue
                key = (source, target, edge_type)
                if key in seen_edges:
                    continue
                seen_edges.add(key)
                edges.append(
                    GraphEdge(
                        source=source,
                        target=target,
                        type=edge_type,
                        confidence=(
                            float(edge.get("confidence") or 0.0)
                            if edge.get("confidence") is not None
                            else None
                        ),
                        resolution_mode=str(edge.get("resolution_mode") or "") or None,
                        ambiguous=(
                            bool(edge.get("ambiguous"))
                            if edge.get("ambiguous") is not None
                            else None
                        ),
                    )
                )

        return GraphPayload(nodes=nodes, edges=edges, highlighted_path=highlighted_path)

    def _verification_metric(self, answer: str, context: str, query: str) -> float:
        answer = (answer or "").strip()
        context = (context or "").strip()
        query = (query or "").strip()

        if not answer:
            return 0.0
        if not context:
            return 0.15

        query_terms = set(self._query_terms(query))
        answer_terms = set(self._query_terms(answer))
        context_terms = set(self._query_terms(context))

        overlap_with_query = len(query_terms & answer_terms) / max(1, len(query_terms))
        overlap_with_context = len(answer_terms & context_terms) / max(1, len(answer_terms))
        length_score = min(1.0, len(answer) / 800.0)

        penalty = 0.0
        lower = answer.lower()
        for phrase in BAD_ANSWER_PHRASES:
            if phrase in lower:
                penalty += 0.08

        score = (
            0.45 * overlap_with_query
            + 0.35 * overlap_with_context
            + 0.20 * length_score
            - penalty
        )
        return max(0.0, min(1.0, score))

    def _compose_context(
        self,
        ranked: Sequence[CandidateChunk],
        intent: IntentResponse,
    ) -> Tuple[str, List[CandidateChunk]]:
        """
        Compose final answer context from retrieval results.

        build_context() from RetrievalMixin returns a ToolResult, and stores the
        latest final context on the object. This method safely falls back if that
        storage is unavailable.
        """
        context = ""
        selected: List[CandidateChunk] = list(ranked)

        try:
            result = self.build_context(ranked)  # type: ignore[attr-defined]
            if isinstance(result, ToolResult):
                selected = list(result.candidates or [])
                context = str(getattr(self, "last_final_context", "") or "")
        except Exception:
            selected = list(ranked)

        if not context:
            context = self._build_fallback_context_from_chunks(selected)

        scope = str(
            getattr(intent, "query_scope", None) or intent.primary_intent
        ).upper()
        max_files = (
            4 if scope in {"FUNCTION_DETAIL", "FLOW", "DEPENDENCY", "IMPLEMENTATION"} else 2
        )
        live_context = self._build_live_code_context(selected, max_files=max_files)
        if live_context:
            context = f"{context}\n\n{live_context}" if context else live_context

        return context, selected

    # =========================================================
    # Routing
    # =========================================================

    def _route_query(self, normalized_query: str) -> Dict[str, Any]:
        q = self._normalize_query(normalized_query).lower()

        if any(
            phrase in q
            for phrase in {
                "what is the project about",
                "what is this project about",
                "what does this project do",
                "what does the project do",
                "about this project",
                "project overview",
                "overview of this project",
                "overview of the project",
                "how does this project work",
                "how does the application work",
                "project architecture",
            }
        ):
            return {
                "route": "PROJECT_SPECIFIC",
                "confidence": 0.95,
                "reason": "Repository overview requires project context",
                "cleaned_query": normalized_query,
            }

        if self._is_casual_query(q):
            answer = self._generate_general_answer(normalized_query)
            return {
                "route": "GENERAL",
                "answer": answer,
                "confidence": 0.99,
            }

        if self._is_project_specific_query(normalized_query):
            return {
                "route": "PROJECT_SPECIFIC",
                "confidence": 0.92,
                "reason": "Query has code/project specific intent",
                "cleaned_query": normalized_query,
            }

        if any(hint in q for hint in PROJECT_NAME_HINTS):
            return {
                "route": "PROJECT_SPECIFIC",
                "confidence": 0.90,
                "reason": "Query mentions project-specific terms",
                "cleaned_query": normalized_query,
            }

        tokens = self._query_terms(q)
        if len(tokens) <= 2:
            if any(
                token.isidentifier()
                and token[0].isalpha()
                and (
                    "_" in token
                    or token.startswith(
                        ("get", "set", "is", "has", "do", "find", "load", "save", "fetch")
                    )
                )
                for token in tokens
            ):
                return {
                    "route": "PROJECT_SPECIFIC",
                    "confidence": 0.85,
                    "reason": "Query appears to reference code functions or methods",
                    "cleaned_query": normalized_query,
                }

            if (
                len(tokens) == 1
                and len(tokens[0]) >= 4
                and tokens[0]
                not in {
                    "what", "how", "why", "where", "when", "who", "help",
                    "explain", "define", "summarize", "overview", "general",
                    "hello", "thanks", "okay", "ok",
                }
            ):
                return {
                    "route": "PROJECT_SPECIFIC",
                    "confidence": 0.80,
                    "reason": "Query seems to reference specific code or functionality",
                    "cleaned_query": normalized_query,
                }

        # LLM-based routing for ambiguous queries
        if getattr(self, "groq", None) and self.groq.available:
            system = ROUTE_CLASSIFIER_SYSTEM_PROMPT
            user = f"Query: {normalized_query}"
            raw = self.groq.chat(self.groq.small_model, system, user, temperature=0.0)
            if not raw or not raw.strip():
                raw = self.groq.chat(self.groq.small_model, system, user, temperature=0.0)

            parsed = self._extract_json(raw or "")
            if parsed and "route" in parsed:
                route = str(parsed.get("route", "GENERAL")).upper()
                if route in {"GENERAL", "PROJECT_SPECIFIC"}:
                    confidence = float(parsed.get("confidence", 0.5))
                    if route == "GENERAL":
                        answer = str(parsed.get("answer", "")).strip()
                        if not answer:
                            answer = self._generate_general_answer(normalized_query)
                        return {"route": route, "answer": answer, "confidence": confidence}
                    reason = str(
                        parsed.get("reason", "Requires repository context")
                    ).strip()
                    cleaned_query = (
                        str(parsed.get("cleaned_query", normalized_query)).strip()
                        or normalized_query
                    )
                    return {
                        "route": route,
                        "confidence": confidence,
                        "reason": reason,
                        "cleaned_query": cleaned_query,
                    }

        # Fallback heuristic
        if any(hint in q for hint in CODE_INTENT_HINTS):
            return {
                "route": "PROJECT_SPECIFIC",
                "confidence": 0.75,
                "reason": "Query contains code-related intent hints",
                "cleaned_query": normalized_query,
            }

        return {
            "route": "GENERAL",
            "answer": self._generate_general_answer(normalized_query),
            "confidence": 0.5,
        }

    # =========================================================
    # Retrieval variant generation
    # =========================================================

    def _build_retrieval_variants(
        self, user_query: str, intent: IntentResponse
    ) -> List[str]:
        scope = str(
            getattr(intent, "query_scope", None) or intent.primary_intent
        ).upper()
        focus_terms = self._extract_focus_terms(user_query)
        head = " ".join(focus_terms[:3]).strip() or user_query.strip()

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
                        f"{primary_focus} function flow",
                        f"callers and callees of {primary_focus}",
                        f"{primary_focus} detailed walkthrough",
                    ]
                )
                for term in focus_terms[1:3]:
                    variants.append(f"{primary_focus} {term}")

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
                        f"flow starting from {primary_focus}",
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
                    f"services connected to {head}",
                    f"relationships involving {head}",
                    f"dependency chain for {head}",
                    f"integration points of {head}",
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
                    "high level request lifecycle",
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
                    f"internal workflow of {head}",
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
                    f"important functions related to {head}",
                    f"how {head} works internally",
                ]
            )

        cleaned: List[str] = []
        seen: set = set()
        for variant in variants:
            variant = " ".join(variant.split()).strip()
            if variant and len(variant) >= 3 and variant.lower() not in seen:
                seen.add(variant.lower())
                cleaned.append(variant)

        return cleaned

    # =========================================================
    # Answer scope instructions
    # =========================================================

    def _answer_scope_instruction(self, intent: IntentResponse) -> str:
        scope = str(
            getattr(intent, "query_scope", None) or intent.primary_intent
        ).upper()

        if scope == "FUNCTION_DETAIL":
            return (
                "The user is asking about a specific function, method, class, or symbol. "
                "Explain the implementation itself. Start with purpose, then inputs, validations, "
                "branches, transformations, side effects, external calls, and outputs. "
                "Mention callers or callees only if they affect behavior. "
                "Do not give generic programming theory."
            )
        if scope == "FLOW":
            return (
                "The user wants execution-flow reasoning. Trace the runtime path in chronological order "
                "from entry point to final output. Cover transitions, validations, branches, and return flow. "
                "Do not skip important steps. If context is incomplete, say where the trace stops."
            )
        if scope == "DEPENDENCY":
            return (
                "The user wants dependency and relationship analysis. Explain how modules, files, classes, "
                "and functions depend on each other. Focus on imports, calls, coupling, and boundaries. "
                "Do not convert this into flow tracing unless necessary."
            )
        if scope == "OVERVIEW":
            return (
                "The user wants a high-level system explanation. Summarize the major modules, layers, and "
                "responsibilities first. Focus on architecture and collaboration between components. "
                "Do not enumerate every function."
            )
        if scope == "DEBUG":
            return (
                "The user wants debugging or failure analysis. Identify likely failure points, edge cases, "
                "validation gaps, unsafe logic, or state inconsistencies. Separate confirmed issues from hypotheses."
            )
        if scope == "IMPLEMENTATION":
            return (
                "The user wants implementation understanding. Explain how the feature is built internally, "
                "including architecture decisions, important functions, data flow, and external integrations."
            )
        if scope == "LOOKUP":
            return (
                "The user wants a direct lookup. Answer concisely and precisely using the retrieved context. "
                "Do not over-explain."
            )
        return (
            "Answer using only the retrieved code evidence. Avoid unsupported assumptions, generic theory, "
            "and vague filler."
        )

    # =========================================================
    # Prompt construction
    # =========================================================

    def build_prompt(
        self,
        intent: IntentResponse,
        context: str,
        user_query: str,
    ) -> Tuple[str, str]:
        # Bug fix: INTENT_INSTRUCTIONS.get() with a chained fallback so a missing
        # key never raises KeyError even when the dict itself is empty.
        instruction = INTENT_INSTRUCTIONS.get(
            intent.primary_intent,
            INTENT_INSTRUCTIONS.get(
                "EXPLANATION",
                "Answer based on the retrieved code context.",
            ),
        )
        scope_instruction = self._answer_scope_instruction(intent)
        detailed_mode = self._wants_detailed_answer(user_query, intent)

        if detailed_mode:
            intent_policy = (
                "STRICT ANSWERING POLICY (DETAILED MODE):\n"
                "- Answer ONLY what the user asked.\n"
                "- Be detailed and explicit, not generic.\n"
                "- Explain the function chain used, in logical execution order.\n"
                "- Include a brief local overview of how components connect.\n"
                "- Mention key function names when relevant and explain each role.\n"
                "- Do NOT add unrelated architecture commentary.\n"
                "- Do NOT invent missing logic.\n"
                "- Do NOT use vague phrases like 'it seems', 'maybe', 'perhaps'.\n"
                "- Do NOT list file paths as the answer.\n"
                "- For OVERVIEW, README/markdown can support the answer.\n"
                "- For all other intents, code evidence is primary.\n"
                "- If the code does not support the answer, say so plainly.\n"
            )
        else:
            intent_policy = (
                "STRICT ANSWERING POLICY:\n"
                "- Answer ONLY what the user asked.\n"
                "- Stay tight and direct.\n"
                "- Do NOT add unrelated architecture commentary.\n"
                "- Do NOT give generic theory unless explicitly requested.\n"
                "- Do NOT invent missing logic.\n"
                "- Do NOT use vague phrases like 'it seems', 'maybe', 'perhaps'.\n"
                "- Do NOT list file paths as the answer.\n"
                "- Mention file/function names only when they are directly relevant.\n"
                "- For OVERVIEW, README/markdown can support the answer.\n"
                "- For all other intents, code evidence is primary.\n"
                "- If the code does not support the answer, say so plainly.\n"
            )

        user_prompt = (
            f"================ CONTEXT ================\n{context}\n\n"
            f"================ METADATA ================\n"
            f"Primary Intent: {intent.primary_intent}\n"
            f"Query Scope: {getattr(intent, 'query_scope', None) or intent.primary_intent}\n\n"
            f"Detail Mode: {'DETAILED' if detailed_mode else 'CONCISE'}\n\n"
            f"================ SCOPE INSTRUCTION ================\n{scope_instruction}\n\n"
            f"================ INTENT INSTRUCTION ================\n{instruction}\n\n"
            f"================ ANSWERING POLICY ================\n{intent_policy}\n\n"
            f"================ USER QUESTION ================\n{user_query}\n\n"
            "Final rules:\n"
            "- Answer the actual question directly.\n"
            "- Do not be roundabout.\n"
            "- Do not repeat the prompt.\n"
            "- Do not mention internal retrieval details.\n"
            "- If code is needed, include only the relevant snippet.\n"
        )
        return BASE_SYSTEM_PROMPT, user_prompt

    # =========================================================
    # Answer generation / rewrite / verification
    # =========================================================

    def generate_answer(
        self,
        intent: IntentResponse,
        context: str,
        user_query: str,
        selected_chunks: Sequence[CandidateChunk],
    ) -> str:
        groq = getattr(self, "groq", None)
        if not groq or not groq.available:
            return (
                "I was unable to generate an answer because the language model is not available. "
                "Please check that the API key is configured correctly."
            )

        system_prompt, user_prompt = self.build_prompt(intent, context, user_query)
        result = groq.chat(
            groq.main_model,
            system_prompt,
            user_prompt,
            temperature=0.2,
        )

        if result and result.strip():
            return self._sanitize_answer_text(result)

        return (
            "I was unable to generate a response at this time. "
            "The language model did not return an answer."
        )

    def _rewrite_low_quality_answer(
        self,
        *,
        answer: str,
        intent: IntentResponse,
        context: str,
        user_query: str,
        selected_chunks: Sequence[CandidateChunk],
    ) -> str:
        groq = getattr(self, "groq", None)
        if not groq or not groq.available:
            if intent.primary_intent == "OVERVIEW":
                return self._heuristic_overview(selected_chunks)
            return answer

        system = (
            "Rewrite the draft answer to be direct, grounded, and natural. "
            "Do not add fluff. Do not mention internal retrieval. "
            "Do not use template phrases."
        )
        user = (
            f"User question: {user_query}\n"
            f"Intent: {intent.primary_intent}\n\n"
            f"Code context:\n{context}\n\n"
            f"Draft answer:\n{answer}\n\n"
            "Return only the improved final answer."
        )

        rewritten = groq.chat(groq.main_model, system, user, temperature=0.15)
        if rewritten and rewritten.strip():
            candidate = self._sanitize_answer_text(rewritten)
            if self._answer_quality_score(candidate) >= self._answer_quality_score(answer):
                return candidate

        if intent.primary_intent == "OVERVIEW":
            return self._heuristic_overview(selected_chunks)
        return answer

    def _judge_context_strength(
        self,
        *,
        query: str,
        intent: IntentResponse,
        context: str,
    ) -> Tuple[str, List[str], str]:
        if not context.strip():
            return "WEAK", ["missing context"], "No retrieved context was available."

        groq = getattr(self, "groq", None)
        if not groq or not groq.available:
            rough = (
                "SUFFICIENT"
                if len(context) >= 900
                else ("PARTIAL" if len(context) >= 400 else "WEAK")
            )
            return rough, [], "Groq unavailable; using heuristic context strength."

        user = f"Query: {query}\nIntent: {intent.primary_intent}\n\nContext:\n{context}"
        raw = groq.chat(groq.small_model, CONTEXT_JUDGE_SYSTEM_PROMPT, user, temperature=0.0)
        if not raw or not raw.strip():
            raw = groq.chat(groq.small_model, CONTEXT_JUDGE_SYSTEM_PROMPT, user, temperature=0.0)

        parsed = self._extract_json(raw or "")
        if parsed:
            status = str(parsed.get("status", "PARTIAL")).upper()
            if status not in {"SUFFICIENT", "PARTIAL", "WEAK"}:
                status = "PARTIAL"
            missing_raw = parsed.get("missing") or []
            missing = (
                [str(x) for x in missing_raw] if isinstance(missing_raw, list) else []
            )
            reason = str(parsed.get("reason") or "")
            return status, missing, reason

        heuristic = (
            "SUFFICIENT"
            if len(context) >= 1200
            else ("PARTIAL" if len(context) >= 500 else "WEAK")
        )
        return heuristic, [], "Failed to parse context judge response."

    def _generate_refined_queries(
        self,
        *,
        query: str,
        intent: IntentResponse,
        context: str,
        missing: Sequence[str],
        reason: str,
    ) -> List[str]:
        groq = getattr(self, "groq", None)
        if not groq or not groq.available:
            return []

        missing_text = ", ".join(missing) if missing else "unknown gaps"
        user = (
            f"Original query: {query}\n"
            f"Intent: {intent.primary_intent}\n"
            f"Missing evidence: {missing_text}\n"
            f"Reason: {reason}\n\n"
            f"Current context snapshot:\n{context[:1800]}"
        )
        raw = groq.chat(groq.small_model, REFINEMENT_SYSTEM_PROMPT, user, temperature=0.1)
        if not raw or not raw.strip():
            raw = groq.chat(groq.small_model, REFINEMENT_SYSTEM_PROMPT, user, temperature=0.1)

        parsed = self._extract_json(raw or "")
        if not parsed:
            return []
        values = parsed.get("queries") or []
        if not isinstance(values, list):
            return []
        return [str(v).strip() for v in values if str(v).strip()][:5]

    def verify(self, answer: str, context: str, query: str) -> Tuple[str, str, float]:
        """
        Returns: (answer, status, confidence)
        status: PASS | PARTIAL | RETRY
        """
        metric = self._verification_metric(answer, context, query)

        groq = getattr(self, "groq", None)
        if groq and groq.available:
            system = VERIFICATION_SYSTEM_PROMPT
            user = (
                f"Question:\n{query}\n\n"
                f"Answer:\n{answer}\n\n"
                f"Context:\n{context}\n\n"
                'Return strict JSON only:\n{"status":"PASS|PARTIAL|RETRY","confidence":0.0}'
            )
            raw = groq.chat(groq.small_model, system, user, temperature=0.0)
            parsed = self._extract_json(raw or "")
            if parsed:
                status = str(parsed.get("status", "PASS")).upper()
                if status not in {"PASS", "PARTIAL", "RETRY"}:
                    status = "PASS"
                confidence = float(parsed.get("confidence", metric))
                if metric < 0.55 and status == "PASS":
                    status = "PARTIAL"
                if (
                    any(
                        phrase in answer.lower()
                        for phrase in [
                            "i am unsure",
                            "i'm unsure",
                            "not sure",
                            "maybe",
                            "perhaps",
                            "it appears",
                            "seems like",
                            "i think",
                        ]
                    )
                    and status == "PASS"
                ):
                    status = "RETRY"
                return answer, status, confidence

        status = "PASS" if metric >= 0.65 else ("PARTIAL" if metric >= 0.45 else "RETRY")
        return answer, status, metric

    # =========================================================
    # Graph / evidence serialization
    # =========================================================

    def serialize_evidence(
        self, selected_chunks: Sequence[CandidateChunk]
    ) -> List[EvidenceChunk]:
        return self._serialize_evidence_chunks(selected_chunks)

    def serialize_graph(
        self, selected_chunks: Sequence[CandidateChunk]
    ) -> GraphPayload:
        return self._serialize_graph_payload(selected_chunks)

    # =========================================================
    # Retrieval pipeline integration
    # =========================================================

    def _run_retrieval_pipeline(
        self,
        query: str,
        intent: IntentResponse,
    ) -> Tuple[str, List[CandidateChunk], RetrievalState]:
        """
        Prefer planner-driven retrieval if available.
        Fall back safely if the retrieval mixin is not attached.
        """
        budget: RetrievalBudget
        try:
            budget = self._default_budget()  # type: ignore[attr-defined]
        except Exception:
            budget = RetrievalBudget(
                max_iterations=int(DEFAULT_RETRIEVAL_BUDGET.get("max_iterations", 3)),
                max_chunks=int(DEFAULT_RETRIEVAL_BUDGET.get("max_chunks", 50)),
                max_context_tokens=int(
                    DEFAULT_RETRIEVAL_BUDGET.get("max_context_tokens", 10000)
                ),
                max_graph_expansions=int(
                    DEFAULT_RETRIEVAL_BUDGET.get("max_graph_expansions", 3)
                ),
                max_tool_calls=int(DEFAULT_RETRIEVAL_BUDGET.get("max_tool_calls", 8)),
            )

        if hasattr(self, "build_retrieval_state") and hasattr(self, "run_retrieval_agent"):
            state = self.build_retrieval_state(query, intent, budget)  # type: ignore[attr-defined]
            state = self.run_retrieval_agent(query, intent, state=state, budget=budget)  # type: ignore[attr-defined]
            context = str(
                getattr(state, "final_context", "")
                or getattr(self, "last_final_context", "")
                or ""
            )
            selected = list(getattr(state, "final_selected_chunks", []) or [])
            if not selected:
                selected = list(getattr(state, "candidates", []) or [])[: budget.max_chunks]
            if not context and selected:
                context = self._build_fallback_context_from_chunks(selected)
            return context, selected, state

        # -------------------------------------------------------
        # Safe fallback when RetrievalMixin is not present.
        #
        # Bugs fixed here (vs original):
        #   1. `original_query=user_query`  → `original_query=query`
        #      (`user_query` is not in scope; the parameter is `query`)
        #   2. `cleaned_query=cleaned_query` removed — that field does not
        #      exist on RetrievalState; `normalized_query` is the correct field.
        #   3. Added `normalized_query=query.strip()` which is required by the
        #      Pydantic schema (caused the ValidationError seen in the traceback).
        #   4. Added `tool_calls` and `context_tokens` keys to `budget_used` so
        #      the dict matches what the rest of the system expects.
        # -------------------------------------------------------
        state = RetrievalState(
            original_query=query,
            normalized_query=query.strip(),
            intent=intent,
            candidates=[],
            tool_history=[],
            budget_used={
                "iterations": 0,
                "expansions": 0,
                "chunks": 0,
                "tool_calls": 0,
                "context_tokens": 0,
            },
            high_signal_nodes=set(),
            dead_end_nodes=set(),
            final_context="",
        )

        if hasattr(self, "semantic_retrieve"):
            result = self.semantic_retrieve(query, intent, top_k=5)  # type: ignore[attr-defined]
            if isinstance(result, ToolResult):
                state.candidates = list(result.candidates or [])
                context, selected = self._compose_context(state.candidates, intent)
                return context, selected, state

        return "", [], state

    # =========================================================
    # Main answer entrypoint
    # =========================================================

    def answer(self, user_query: str, include_graph: bool) -> QueryResponse:
        """
        Endpoint-facing answer method.
        Keeps the same input/output contract.
        """
        normalized_query = self._normalize_query(user_query)

        # Route first
        route_result = self._route_query(normalized_query)
        if route_result.get("route") == "GENERAL":
            answer_text = str(route_result.get("answer") or "").strip()
            if not answer_text:
                answer_text = "Hello! How can I help with your codebase today?"
            return QueryResponse(
                answer=answer_text,
                intent=IntentResponse(
                    primary_intent="OVERVIEW",
                    secondary_intent="GENERAL",
                    confidence=float(route_result.get("confidence", 0.99)),
                    query_scope="GENERAL",
                ),
                verification_status="PASS",
                graph=None,
                used_chunks=[],
                retrieval_quality=1.0,
                planner_status="GENERAL",
                trace_log=[],
            )

        cleaned_query = (
            str(route_result.get("cleaned_query", normalized_query) or normalized_query).strip()
        )

        # Intent classification
        if hasattr(self, "classify_intent"):
            intent = self.classify_intent(cleaned_query)  # type: ignore[attr-defined]
        else:
            intent = IntentResponse(
                primary_intent="EXPLANATION",
                secondary_intent=None,
                confidence=0.5,
                query_scope="EXPLANATION",
            )

        # Retrieval + planning
        context, selected_chunks, state = self._run_retrieval_pipeline(
            cleaned_query, intent
        )

        if not context:
            context = self._build_fallback_context_from_chunks(selected_chunks)

        # Build the answer
        raw_answer = self.generate_answer(intent, context, cleaned_query, selected_chunks)

        # Quality rewrite if the answer is weak
        quality = self._answer_quality_score(raw_answer)
        if quality < 0.65:
            raw_answer = self._rewrite_low_quality_answer(
                answer=raw_answer,
                intent=intent,
                context=context,
                user_query=cleaned_query,
                selected_chunks=selected_chunks,
            )

        # Verification
        final_answer, verification_status, confidence = self.verify(
            raw_answer, context, cleaned_query
        )

        if verification_status != "PASS":
            final_answer = (
                f"{final_answer}\n\n"
                "Answer is based on partial context and may be incomplete."
            )

        # Optional graph serialization
        graph = self.serialize_graph(selected_chunks) if include_graph else None

        return QueryResponse(
            answer=final_answer,
            intent=intent,
            verification_status=verification_status,
            graph=graph,
            used_chunks=self.serialize_evidence(selected_chunks),
            retrieval_quality=float(confidence),
            planner_status=str(getattr(state, "iteration_count", 0)),
            trace_log=list(getattr(state, "tool_history", []) or []),
        )