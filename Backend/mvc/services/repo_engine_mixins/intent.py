import re

from mvc.config import INTENT_CLASSIFIER_SYSTEM_PROMPT, INTENT_TYPES
from mvc.schemas import IntentResponse


class IntentMixin:

    # =========================================================
    # FLOW INTENT
    # =========================================================
    # Queries asking:
    # - execution order
    # - lifecycle
    # - step-by-step traversal
    # - internal request movement
    # =========================================================

    FLOW_KEYWORDS = {
        "flow",
        "execution flow",
        "request flow",
        "control flow",
        "data flow",
        "trace",
        "trace flow",
        "execution path",
        "path",
        "request lifecycle",
        "call chain",
        "how request moves",
        "how data flows",
        "step by step",
        "sequence",
        "workflow",
        "routing flow",
        "what happens when",
        "how does it flow",
        "how it moves",
        "how execution happens",
        "from start to end",
        "from entry point",
        "full flow",
        "complete flow",
        "walkthrough",
        "walk through",
        "request journey",
        "processing pipeline",
    }

    # =========================================================
    # LOOKUP INTENT
    # =========================================================
    # Queries asking:
    # - exact location
    # - specific function
    # - direct lookup
    # - implementation location
    # =========================================================

    LOOKUP_KEYWORDS = {
        "where is",
        "where are",
        "find",
        "locate",
        "definition",
        "defined",
        "implemented",
        "implementation",
        "which file",
        "which function",
        "which class",
        "show code",
        "show implementation",
        "show function",
        "show method",
        "show class",
        "where implemented",
        "where defined",
        "where located",
        "find function",
        "find class",
        "find method",
        "find api",
        "find route",
        "open function",
        "open file",
        "where does",
        "which module",
    }

    # =========================================================
    # DEPENDENCY INTENT
    # =========================================================
    # Queries asking:
    # - relationships
    # - imports
    # - couplings
    # - dependencies
    # =========================================================

    DEPENDENCY_KEYWORDS = {
        "dependency",
        "dependencies",
        "depends",
        "depends on",
        "relationship",
        "relationships",
        "linked",
        "connected",
        "coupled",
        "coupling",
        "imports",
        "imported",
        "uses",
        "used by",
        "called by",
        "calls",
        "references",
        "referenced",
        "interaction",
        "integrates",
        "integration",
        "communicates with",
        "dependency graph",
        "relations",
        "module dependency",
    }

    # =========================================================
    # DEBUG INTENT
    # =========================================================
    # Queries asking:
    # - why something fails
    # - issues
    # - incorrect behavior
    # =========================================================

    DEBUG_KEYWORDS = {
        "bug",
        "issue",
        "issues",
        "problem",
        "problems",
        "error",
        "errors",
        "exception",
        "exceptions",
        "traceback",
        "stack trace",
        "failing",
        "fails",
        "failure",
        "not working",
        "broken",
        "incorrect",
        "wrong",
        "unexpected",
        "why crashing",
        "crash",
        "debug",
        "debugging",
        "fix",
        "root cause",
        "why this fails",
        "why error occurs",
        "why issue happens",
        "fault",
    }

    # =========================================================
    # IMPLEMENTATION INTENT
    # =========================================================
    # Queries asking:
    # - how feature is implemented
    # - internal architecture
    # - internal working
    # =========================================================

    IMPLEMENTATION_KEYWORDS = {
        "implementation",
        "implemented",
        "implement",
        "how implemented",
        "how built",
        "built internally",
        "internally",
        "internal working",
        "internal logic",
        "core logic",
        "working internally",
        "architecture logic",
        "actual implementation",
        "under the hood",
        "backend logic",
        "service logic",
        "business logic",
        "how feature works internally",
        "how system works internally",
    }

    # =========================================================
    # OVERVIEW INTENT
    # =========================================================
    # Queries asking:
    # - system-level understanding
    # - high-level architecture
    # - project-wide explanation
    # =========================================================

    OVERVIEW_KEYWORDS = {
        "overview",
        "summary",
        "high level",
        "high-level",
        "architecture",
        "system architecture",
        "project architecture",
        "system design",
        "big picture",
        "whole project",
        "entire project",
        "full project",
        "complete project",
        "project overview",
        "repository overview",
        "repo overview",
        "about this project",
        "about the project",
        "what is this project",
        "what does this project do",
        "how does this project work",
        "how application works",
        "application architecture",
        "end to end",
        "overall working",
        "full system",
        "macro level",
        "top level",
        "complete system",
    }

    # =========================================================
    # FUNCTION DETAIL INTENT
    # =========================================================
    # Queries asking:
    # - deep explanation of one function
    # - code-level walkthrough
    # =========================================================

    FUNCTION_DETAIL_KEYWORDS = {
        "this function",
        "this method",
        "this class",
        "explain function",
        "explain method",
        "function detail",
        "line by line",
        "walk through function",
        "walk through method",
        "what does this function do",
        "what does this method do",
        "explain this code",
        "explain this method",
        "explain this function",
        "deep dive",
        "detailed explanation",
        "step through code",
        "code walkthrough",
        "explain snippet",
    }

    # =========================================================
    # GENERAL EXPLANATION INTENT
    # =========================================================
    # Generic understanding / conceptual queries
    # =========================================================

    CODE_EXPLANATION_KEYWORDS = {
        "explain",
        "understand",
        "why",
        "how",
        "logic",
        "working",
        "behavior",
        "purpose",
        "what happens",
        "how works",
        "how does",
        "reason",
        "concept",
        "meaning",
        "usage",
    }

    def classify_intent(self, normalized_query: str) -> IntentResponse:

        q = normalized_query.strip().lower()

        query_scope = self._infer_query_scope(normalized_query)

        # =====================================================
        # STRICT OVERVIEW FAST-PATH
        # =====================================================

        if (
            any(keyword in q for keyword in self.OVERVIEW_KEYWORDS)
            or (
                "project" in q
                and any(
                    cue in q
                    for cue in {
                        "overview",
                        "summary",
                        "architecture",
                        "whole",
                        "entire",
                        "full",
                        "high level",
                        "system",
                        "working",
                    }
                )
            )
        ):
            return IntentResponse(
                primary_intent="OVERVIEW",
                secondary_intent="EXPLANATION",
                confidence=0.93,
                query_scope="OVERVIEW",
            )

        # =====================================================
        # LLM CLASSIFIER
        # =====================================================

        system = INTENT_CLASSIFIER_SYSTEM_PROMPT
        user = f"Query: {normalized_query}"

        raw = None

        if self.groq.available:

            raw = self.groq.chat(
                self.groq.small_model,
                system,
                user,
                temperature=0.0,
            )

            if not raw or not raw.strip():

                raw = self.groq.chat(
                    self.groq.small_model,
                    system,
                    user,
                    temperature=0.0,
                )

        parsed = self._extract_json(raw or "")

        # =====================================================
        # STRICT PARSED VALIDATION
        # =====================================================

        if parsed:

            primary = str(
                parsed.get("primary_intent", "EXPLANATION")
            ).upper()

            secondary = parsed.get("secondary_intent")

            secondary = (
                str(secondary).upper()
                if secondary
                else None
            )

            confidence = float(
                parsed.get("confidence", 0.45)
            )

            if primary not in INTENT_TYPES:
                primary = "EXPLANATION"

            if secondary not in INTENT_TYPES:
                secondary = None

            # Deterministic override: if lightweight scope detection strongly
            # indicates a code question, prefer that over the LLM's weaker label.
            if query_scope in {"IMPLEMENTATION", "FUNCTION_DETAIL", "FLOW", "DEPENDENCY", "DEBUG", "OVERVIEW"}:
                if primary in {"LOOKUP", "EXPLANATION"}:
                    primary = query_scope
                    if secondary is None:
                        secondary = "EXPLANATION" if query_scope == "OVERVIEW" else None

            return IntentResponse(
                primary_intent=primary,
                secondary_intent=secondary,
                confidence=confidence,
                query_scope=query_scope,
            )

        # =====================================================
        # HEURISTIC FALLBACK
        # =====================================================

        primary = "EXPLANATION"
        confidence = 0.55

        # -----------------------------------------------------
        # FLOW
        # -----------------------------------------------------

        if any(keyword in q for keyword in self.FLOW_KEYWORDS):

            primary = "FLOW"
            confidence = 0.88

        # -----------------------------------------------------
        # IMPLEMENTATION
        # -----------------------------------------------------

        elif (
            any(keyword in q for keyword in self.IMPLEMENTATION_KEYWORDS)
            or re.search(
                r"how\s+(does|do|is|are)\s+.{1,120}\s+(work|implemented|built|defined|handled|processed)",
                q,
            )
        ):

            primary = "IMPLEMENTATION"
            confidence = 0.86

        # -----------------------------------------------------
        # LOOKUP
        # -----------------------------------------------------

        elif (
            any(keyword in q for keyword in self.LOOKUP_KEYWORDS)
            or (
                len(q.split()) <= 4
                and any(
                    token.isidentifier()
                    for token in q.split()
                )
            )
        ):

            primary = "LOOKUP"
            confidence = 0.84

        # -----------------------------------------------------
        # DEPENDENCY
        # -----------------------------------------------------

        elif any(
            keyword in q
            for keyword in self.DEPENDENCY_KEYWORDS
        ):

            primary = "DEPENDENCY"
            confidence = 0.86

        # -----------------------------------------------------
        # DEBUG
        # -----------------------------------------------------

        elif any(
            keyword in q
            for keyword in self.DEBUG_KEYWORDS
        ):

            primary = "DEBUG"
            confidence = 0.90

        # -----------------------------------------------------
        # FUNCTION DETAIL
        # -----------------------------------------------------

        elif any(
            keyword in q
            for keyword in self.FUNCTION_DETAIL_KEYWORDS
        ):

            primary = "FUNCTION_DETAIL"
            confidence = 0.82

        # -----------------------------------------------------
        # OVERVIEW
        # -----------------------------------------------------

        elif any(
            keyword in q
            for keyword in self.OVERVIEW_KEYWORDS
        ):

            primary = "OVERVIEW"
            confidence = 0.82

        # -----------------------------------------------------
        # GENERAL EXPLANATION
        # -----------------------------------------------------

        elif any(
            keyword in q
            for keyword in self.CODE_EXPLANATION_KEYWORDS
        ):

            primary = "EXPLANATION"
            confidence = 0.72

        # =====================================================
        # SECONDARY INTENT DETECTION
        # =====================================================

        secondary = None

        if primary == "EXPLANATION":

            if any(
                keyword in q
                for keyword in self.FLOW_KEYWORDS
            ):
                secondary = "FLOW"

            elif any(
                keyword in q
                for keyword in self.IMPLEMENTATION_KEYWORDS
            ):
                secondary = "IMPLEMENTATION"

            elif any(
                keyword in q
                for keyword in self.DEPENDENCY_KEYWORDS
            ):
                secondary = "DEPENDENCY"

        elif primary == "OVERVIEW":

            if any(
                keyword in q
                for keyword in self.FLOW_KEYWORDS
            ):
                secondary = "FLOW"

        # =====================================================
        # RETURN
        # =====================================================

        return IntentResponse(
            primary_intent=primary,
            secondary_intent=secondary,
            confidence=confidence,
            query_scope=query_scope,
        )
