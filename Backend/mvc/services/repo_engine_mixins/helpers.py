import json
import os
import re
from typing import Any, Dict, List, Sequence

from mvc.config import (
    BAD_ANSWER_PHRASES,
    CALL_CONFIDENCE_MULTIPLIERS,
    CASUAL_PHRASES,
    CASUAL_QUERIES,
    CODE_INTENT_HINTS,
    STOPWORDS,
)
from mvc.schemas import CandidateChunk


class RepoEngineHelpersMixin:
    def _tokenize(self, text: str) -> List[str]:
        return re.findall(r"[A-Za-z_][A-Za-z0-9_.:-]*", text)

    def _query_terms(self, text: str) -> List[str]:
        return [t.lower() for t in self._tokenize(text) if t.lower() not in STOPWORDS]

    def _extract_focus_terms(self, text: str) -> List[str]:
        tokens = [token.lower() for token in self._tokenize(text)]
        noise_terms = {
            "explain",
            "explains",
            "whole",
            "full",
            "entire",
            "project",
            "backend",
            "frontend",
            "code",
            "flow",
            "function",
            "func",
            "method",
            "works",
            "work",
            "how",
            "does",
            "do",
            "step",
            "steps",
            "trace",
            "show",
            "tell",
            "what",
            "why",
            "please",
            "architecture",
            "overview",
            "summary",
            "logic",
            "implementation",
            "internally",
            "details",
        }
        focus_terms = [token for token in tokens if token not in STOPWORDS and token not in noise_terms and len(token) >= 3]
        return list(dict.fromkeys(focus_terms))

    def _infer_query_scope(self, query: str) -> str:
        q = query.strip().lower()

        if any(
            phrase in q
            for phrase in [
                "whole project",
                "entire project",
                "full project",
                "project overview",
                "overview of project",
                "about the project",
                "about this project",
                "what is the project about",
                "what does this project do",
                "project architecture",
                "high level",
                "overall flow",
            ]
        ):
            return "OVERVIEW"

        if any(phrase in q for phrase in ["trace the flow", "execution flow", "call chain", "step by step flow", "flow of"]):
            return "FLOW"

        if any(phrase in q for phrase in ["depends on", "dependency", "imports", "called by", "relationship"]):
            return "DEPENDENCY"

        if any(phrase in q for phrase in ["bug", "error", "fail", "traceback", "exception", "debug"]):
            return "DEBUG"

        if any(phrase in q for phrase in ["where is", "locate", "find the definition", "definition of"]):
            return "LOOKUP"

        if any(phrase in q for phrase in ["implemented", "implementation", "built", "how is", "how are"]):
            return "IMPLEMENTATION"

        focus_terms = self._extract_focus_terms(query)
        if focus_terms and any(
            cue in q
            for cue in ["how does", "how do", "works", "work", "function", "func", "method", "do", "does", "explain"]
        ):
            return "FUNCTION_DETAIL"

        return "GENERAL"

    def _resolve_repo_file_path(self, file_path: str) -> str:
        source_root = str(getattr(self, "source_root", "") or "").strip()
        if not source_root:
            return ""

        normalized = file_path.replace("\\", "/").lstrip("/")
        if not normalized:
            return ""

        candidate = os.path.abspath(os.path.join(source_root, normalized))
        root = os.path.abspath(source_root)

        if candidate != root and not candidate.startswith(root + os.sep):
            return ""
        if not os.path.isfile(candidate):
            return ""
        return candidate

    def _read_repo_file_excerpt(
        self,
        file_path: str,
        start_line: int = 0,
        end_line: int = 0,
        *,
        padding: int = 20,
        max_chars: int = 5000,
    ) -> str:
        resolved = self._resolve_repo_file_path(file_path)
        if not resolved:
            return ""

        try:
            with open(resolved, "r", encoding="utf-8", errors="ignore") as handle:
                lines = handle.readlines()
        except Exception:
            return ""

        if not lines:
            return ""

        total = len(lines)
        start = int(start_line or 0)
        end = int(end_line or 0)

        if start > 0:
            low = max(1, start - padding)
            if end <= 0:
                end = start
            high = min(total, end + padding)
        else:
            low = 1
            high = min(total, 220)

        snippet = "".join(lines[low - 1 : high]).strip()
        if not snippet:
            return ""

        if len(snippet) > max_chars:
            snippet = snippet[:max_chars].rstrip() + "\n..."

        return f"[LiveFile: {file_path} | Lines: {low}-{high}]\n{snippet}"

    def _build_live_code_context(
        self,
        selected_chunks: Sequence[CandidateChunk],
        *,
        max_files: int = 3,
    ) -> str:
        blocks: List[str] = []
        seen_files = set()

        for chunk in selected_chunks:
            file_path = str(chunk.metadata.get("file_path") or chunk.metadata.get("file") or "").strip()
            if not file_path or file_path in seen_files:
                continue

            block = self._read_repo_file_excerpt(
                file_path,
                start_line=int(chunk.metadata.get("start_line") or 0),
                end_line=int(chunk.metadata.get("end_line") or 0),
            )
            if not block:
                continue

            blocks.append(block)
            seen_files.add(file_path)
            if len(blocks) >= max_files:
                break

        if not blocks:
            return ""

        return (
            "--- LIVE FILE CONTEXT START ---\n"
            + "\n\n".join(blocks)
            + "\n--- LIVE FILE CONTEXT END ---"
        )

    def _normalize_query(self, query: str) -> str:
        normalized = " ".join(query.strip().split())
        normalized = re.sub(r"[!?]+$", "", normalized)
        return normalized.lower()

    def _extract_json(self, text: str):
        if not text:
            return None
        candidates = [text]
        if "```" in text:
            candidates.extend(
                re.findall(r"```(?:json)?\\s*(\{.*?\})\\s*```", text, flags=re.DOTALL | re.IGNORECASE)
            )
        candidates.extend(re.findall(r"\{.*\}", text, flags=re.DOTALL))
        for candidate in candidates:
            try:
                return json.loads(candidate)
            except Exception:
                continue
        return None

    def _is_casual_query(self, normalized_query: str) -> bool:
        q = normalized_query.strip().lower()
        if q in CASUAL_QUERIES:
            return True
        if q in CASUAL_PHRASES:
            return True
        if len(q.split()) <= 2 and any(g in q for g in ["hi", "hello", "hey"]):
            return True
        if len(q.split()) <= 4 and any(phrase in q for phrase in CASUAL_PHRASES):
            return True
        return False

    def _should_bypass_code_pipeline(self, normalized_query: str) -> bool:
        q = normalized_query.strip().lower()
        if self._is_casual_query(q):
            return True
        return False

    def _answer_quality_score(self, answer: str) -> float:
        text = (answer or "").strip()
        if not text:
            return 0.0

        lower = text.lower()
        score = 1.0
        for phrase in BAD_ANSWER_PHRASES:
            if phrase in lower:
                score -= 0.45

        path_like = re.findall(r"[A-Za-z0-9_.-]+(?:\\\\|/)[A-Za-z0-9_.\\/:-]+", text)
        if len(path_like) >= 3:
            score -= 0.35

        if len(text.split()) < 18:
            score -= 0.2

        if text.count("(") >= 3 and text.count(")") >= 3:
            score -= 0.15

        return max(0.0, min(1.0, score))

    def _heuristic_overview(self, selected_chunks: Sequence[CandidateChunk]) -> str:
        files: List[str] = []
        for chunk in selected_chunks[:10]:
            file_path = str(chunk.metadata.get("file_path") or chunk.metadata.get("file") or "")
            if file_path:
                files.append(file_path.replace("\\", "/"))

        top_roots: Dict[str, int] = {}
        for file_path in files:
            parts = [p for p in file_path.split("/") if p]
            root = "/".join(parts[:2]) if len(parts) >= 2 else (parts[0] if parts else "project")
            top_roots[root] = top_roots.get(root, 0) + 1

        ranked_roots = [root for root, _count in sorted(top_roots.items(), key=lambda x: x[1], reverse=True)[:3]]
        if not ranked_roots:
            return "This repository appears to contain multiple modules that work together, but I need more specific code context to summarize it accurately."

        roots_text = ", ".join(ranked_roots)
        return (
            "From the indexed code, this project is organized into a few core areas: "
            f"{roots_text}. "
            "These components appear to split responsibilities across application logic, supporting utilities, "
            "and user-facing flows, working together as one integrated system."
        )

    def _edge_confidence_multiplier(self, edge: Dict[str, Any]) -> float:
        edge_type = str(edge.get("type") or "").lower()
        if edge_type != "calls":
            return 1.0

        confidence = str(edge.get("resolution_confidence") or "medium").lower()
        multiplier = CALL_CONFIDENCE_MULTIPLIERS.get(confidence, 1.0)
        if bool(edge.get("resolution_ambiguous")):
            multiplier *= 0.8
        return multiplier

    def _verification_metric(self, answer: str, context: str, query: str) -> float:
        answer_text = (answer or "").lower()
        answer_terms = set(self._query_terms(answer))
        query_terms = set(self._query_terms(query))
        context_text = context.lower()
        support_hits = sum(1 for t in answer_terms if t in context_text)
        relevance_hits = sum(1 for t in query_terms if t in answer.lower())
        support = support_hits / max(1, len(answer_terms))
        relevance = relevance_hits / max(1, len(query_terms))
        score = 0.6 * support + 0.4 * relevance

        if any(phrase in answer_text for phrase in [
            "response error",
            "i am unsure",
            "i'm unsure",
            "not sure",
            "maybe",
            "perhaps",
            "it appears",
            "seems like",
            "i think",
            "unable to determine",
            "cannot determine",
        ]):
            score -= 0.45

        if len(answer_terms) <= 6:
            score -= 0.15

        if "error" in answer_text and "code" not in answer_text and "function" not in answer_text:
            score -= 0.1

        return max(0.0, min(1.0, score))
