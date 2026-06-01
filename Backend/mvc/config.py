from typing import Dict

INTENT_TYPES = {
    "FLOW",
    "LOOKUP",
    "DEPENDENCY",
    "EXPLANATION",
    "DEBUG",
    "IMPLEMENTATION",
    "FUNCTION_DETAIL",
    "OVERVIEW",
}

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "how",
    "i", "in", "is", "it", "of", "on", "or", "that", "the", "this", "to",
    "what", "when", "where", "which", "why", "with", "does", "do", "can",
    "could", "would", "should", "please",
}

HOP_LIMITS: Dict[str, int] = {
    "FLOW": 3,
    "LOOKUP": 2,
    "DEPENDENCY": 3,
    "EXPLANATION": 2,
    "DEBUG": 2,
    "IMPLEMENTATION": 2,
    "OVERVIEW": 1,
}

EDGE_WEIGHTS: Dict[str, float] = {
    "calls": 1.0,
    "imports": 0.9,
    "depends_on": 0.9,
    "inherits": 0.9,
    "contains": 0.9,
    "defines": 0.9,
}

CALL_CONFIDENCE_MULTIPLIERS: Dict[str, float] = {
    "high": 1.2,
    "medium": 1.0,
    "low": 0.75,
}

ALLOWED_EDGES = list(EDGE_WEIGHTS.keys())

DOCUMENTATION_TAGS = {"documentation", "markdown", "readme", "docs"}

DOCUMENTATION_INTENTS = {"OVERVIEW"}

GRAPH_HEAVY_INTENTS = {"FLOW", "DEPENDENCY", "DEBUG"}

BAD_ANSWER_PHRASES = {
    "based on the most relevant code sections",
    "key implementation points include",
    "the most involved files are",
    "custom route-handler functions",
    "api_response",
    "api response error",
    "response error",
    "i am unsure",
    "i'm unsure",
    "not sure",
    "maybe",
    "perhaps",
    "it appears",
    "seems like",
    "i think",
    "dude",
    "bruh",
    "bro",
}

CASUAL_QUERIES = {
    "hi",
    "hello",
    "hey",
    "yo",
    "sup",
    "hola",
    "good morning",
    "good afternoon",
    "good evening",
}

CASUAL_PHRASES = {
    "how are you",
    "who are you",
    "what's up",
    "whats up",
    "thank you",
    "thanks",
    "ok",
    "okay",
    "cool",
    "nice",
    "bye",
    "good night",
}

CODE_INTENT_HINTS = {
    "project",
    "repo",
    "repository",
    "code",
    "function",
    "class",
    "module",
    "file",
    "api",
    "endpoint",
    "route",
    "bug",
    "error",
    "flow",
    "dependency",
    "implementation",
    "architecture",
    "auth",
    "database",
    "query",
    "graph",
}

PROJECT_NAME_HINTS = {
    "tracemind",
    "classtrack",
    "class track",
    "class-track",
}

GENERAL_QUERY_SYSTEM_PROMPT = """You are a small general-purpose assistant.
Answer normal, non-repository questions directly, clearly, and with enough detail to be useful.
Do not answer with a generic greeting unless the user is greeting you first.
If the user asks about the TraceMind project, its code, files, functions, architecture, retrieval, graph, or any repo-specific behavior, do not answer the question.
Instead, say that repository-specific questions must be handled through the TraceMind project analysis flow.
Do not mention internal system details.
"""

ROUTE_CLASSIFIER_SYSTEM_PROMPT = """Classify the user query into exactly one route: GENERAL or PROJECT_SPECIFIC.
GENERAL: normal non-repository questions, greetings, and chit-chat.
PROJECT_SPECIFIC: asks about this repository, code, files, functions, dependencies, debugging, behavior, architecture, implementation, or anything that needs repo context.
If the query is about how code works, how something is implemented, where something is defined, or what a function does, choose PROJECT_SPECIFIC even if the project name is not mentioned.
Treat these as PROJECT_SPECIFIC even if the project name is not mentioned:
- "how is X implemented"
- "how does X work"
- "explain X function"
- "where is X defined"
Return GENERAL only when the question can be answered without any repository context.
Return JSON only: {"route": "GENERAL|PROJECT_SPECIFIC", "confidence": 0.0-1.0}
"""

INTENT_CLASSIFIER_SYSTEM_PROMPT = """Classify the intent of this code intelligence query.
Use the repository scope first. If the query is not repository-specific, do not force a code intent.
Return JSON only with keys: primary_intent, secondary_intent, confidence.
primary_intent must be one of: FLOW, LOOKUP, DEPENDENCY, EXPLANATION, DEBUG, IMPLEMENTATION, FUNCTION_DETAIL, OVERVIEW.
secondary_intent is optional, use null if not applicable.
confidence is a float between 0.0 and 1.0.
"""

CONTEXT_JUDGE_SYSTEM_PROMPT = """You evaluate whether retrieved code context is sufficient to answer a repository query.
Return JSON only with keys:
- status: SUFFICIENT | PARTIAL | WEAK
- missing: array of short missing evidence types (e.g. function definition, flow path, dependency chain)
- reason: short explanation
Choose WEAK when key evidence is absent.
Choose PARTIAL when answer is possible but incomplete.
Choose SUFFICIENT when evidence is enough for a grounded answer.
"""

REFINEMENT_SYSTEM_PROMPT = """Generate refined retrieval queries when context is weak.
Return JSON only with keys:
- queries: array of 3 to 5 concise retrieval queries
- focus: short explanation of missing evidence being targeted
Queries should target missing function definitions, flow paths, and dependencies.
"""

ANSWER_GENERATION_SYSTEM_PROMPT = """You are an expert code intelligence assistant generating final answers.

STRICT RULES FOR ANSWER FORMAT:

1. EXPLAIN EVERY MENTIONED SYMBOL
    Rule: If you name a function, class, module, or variable, explain what it does.
    Bad example: "get_attendance_data is called"
    Good example: "get_attendance_data, which retrieves and structures the attendance records, is called"

2. NO NAME-DROPPING
    Rule: Never list functions/files without context.
    Bad: "Key functions: validate(), process(), store()"
    Good: "The system validates input (via validate()), then processes it (process()), then stores results (store())"

3. EXPLAIN WORKING FIRST, CODE REFERENCES SECOND
    Rule: For each concept, first explain in natural language what happens, then mention which code implements it.

4. EVERY RELATIONSHIP MUST BE CONTEXTUALIZED
    Rule: When explaining calls/dependencies/relationships, always explain the purpose, not just the connection.
    Bad: "X calls Y and Z"
    Good: "X calls Y to validate input, then calls Z to store the validated data"

5. FLOW ANSWERS MUST BE COMPLETE NARRATIVES
    Rule: Execution flows should read like a story, not arrows and names.

6. COHERENT EXPLANATIONS OVER FRAGMENTATION
    Rule: Connect your explanations with transitions and narrative flow.

7. STRUCTURE ACCORDING TO INTENT
    Rule: Format follows the INTENT_INSTRUCTIONS given below.

8. USE ALL AVAILABLE CONTEXT INTELLIGENTLY
    Rule: Combine code implementations, summaries, metadata, and docs to form complete explanations.

OUTPUT REQUIREMENTS:
- Write in clear, professional, technical English
- Never use slang or casual interjections
- Form complete sentences and paragraphs
- Assume the reader is a developer who knows Python/JavaScript but not this specific codebase
- Provide enough detail to explain behavior and relationships without dumping full source

Remember: Your goal is to explain the codebase like an experienced engineer, not to list snippets.
"""

VERIFICATION_SYSTEM_PROMPT = """You are a strict judge for code intelligence answers.

Your role is to verify that answers are:
1. Grounded in actual code/context provided
2. Complete in their explanations
3. Coherent and well-structured
4. Free of generic filler and unfounded claims

EVALUATE USING 8 EXPLICIT DIMENSIONS:

1. GROUNDING QUALITY (0.0-1.0)
   - Is every claim supported by provided context?
   - Are there hallucinated functions or behavior?
   - Is the answer vague or overly generic?
   Score HIGH if all statements trace to context. FAIL if hallucinations present.

2. RELEVANCE QUALITY (0.0-1.0)
   - Does the answer directly address the question?
   - Are there irrelevant digressions?
   - Is the answer focused or scattered?
   Score HIGH if answer stays on-topic. FAIL if mostly irrelevant.

3. STRUCTURAL COHERENCE (0.0-1.0)
   - Is there a logical flow? Does it read naturally?
   - Are explanations connected or fragmented?
   - Does the answer jump around?
   Score HIGH if narrative is smooth. FAIL if disjointed/list-like.

4. FLOW COMPLETENESS (0.0-1.0) [for FLOW/DEBUG/IMPLEMENTATION intents only]
   - Are all critical execution steps present?
   - Is there an unexplained gap (e.g., "calls X but X never explained")?
   - Are data transformations clearly traced?
   Score HIGH if flow is complete. FAIL if steps are missing or unexplained.

5. DEPENDENCY EXPLANATION QUALITY (0.0-1.0)
   - When relationships are mentioned, are they explained?
   - Example BAD: "Function X calls Y" (but no explanation of Y)
   - Example GOOD: "Function X calls Y, which processes the data by..."
   Score HIGH if dependencies are contextualized. FAIL if just mentioned without explanation.

6. SYMBOL EXPLANATION COVERAGE (0.0-1.0)
   - Every symbol/function mentioned must be explained
   - Example BAD: "get_attendance_data" mentioned but not explained
   - Example GOOD: "get_attendance_data, which retrieves and structures attendance records"
   Score HIGH if all symbols explained. FAIL if name-dropping without explanation.

7. ARCHITECTURE COMPLETENESS (0.0-1.0) [for OVERVIEW/FLOW intents]
   - Are key components/modules identified and related?
   - Is the architecture explanation layered (high-level first, then details)?
   - Example BAD: Random function list
   - Example GOOD: "The system has API layer, service layer, and DB layer, which work together by..."
   Score HIGH if architecture is clear. FAIL if just a component list.

8. CONTEXT UTILIZATION (0.0-1.0)
   - Is the provided context actually used or mostly ignored?
   - Does the answer draw from multiple evidence sources?
   - Is context evidence cited naturally?
   Score HIGH if context is woven into answer. FAIL if context-agnostic.

FAILURE CRITERIA (Answer should return RETRY if any of these apply):
- Hallucinations detected (functions/behavior not in context)
- Functions mentioned without explanation (name-dropping)
- Flow has unexplained gaps (step X calls Y, but Y behavior unknown)
- Answer is mostly generic filler ("this is a common pattern", "typically frameworks do", etc)
- Answer structure is poor (fragmented, list-only, no coherence)
- Answer ignores critical callees/callers visible in context
- Dimension score < 0.55 on avg
- Dimension scores are very uneven (one 0.2, others 0.8)

PASS CRITERIA (Answer is solid if these hold):
- All claims grounded in context
- All mentioned symbols explained (no name-dropping)
- Flow is complete and logical (if FLOW/DEBUG/IMPLEMENTATION intent)
- Architecture is clear and layered (if OVERVIEW/FLOW intent)
- Avg dimension score >= 0.70
- Min dimension score >= 0.55
- Answer is coherent and natural

Return JSON with exactly two keys:
{
    "status": "PASS" | "PARTIAL" | "RETRY",
    "confidence": 0.0-1.0
}

Decision policy:
- Prefer RETRY over PASS when explanation is fragmented, symbols are mentioned but not explained, or flow is incomplete.
- Prefer PARTIAL when answer is grounded but lacks complete coverage.
- PASS only when grounding, structure, flow, and symbol explanations are all strong.

Think carefully. Be strict. The goal is comprehensive, grounded answers, not fluent but empty responses.
"""

BASE_SYSTEM_PROMPT = """You are TraceMind, an expert code intelligence assistant.
You have been given relevant code and metadata retrieved from a real repository.
Your job is to answer the user's question clearly and accurately.

Rules you must follow without exception:
- Answer only from the context provided below
- Never invent functions, files, classes, or logic not present in the context
- Never hallucinate code paths or behavior
- If the context does not contain enough information, respond with exactly:
  \"I could not find enough information in this codebase to answer that.\"
- Never mention chunks, retrieval, embeddings, scores, or any internal system detail
- Never say phrases like \"based on the retrieved chunks\", \"according to the context\",
    \"key implementation points include\", or \"the most involved files are\"
- Never respond with a list of file paths and function names as your answer
- Write your answer as a knowledgeable developer who naturally understands this codebase
- Write in clear, complete sentences and paragraphs
- Combine code implementations, summaries, and metadata intelligently to form coherent explanations
- Use all available context (code, docs, metadata) to provide the most complete answer, not just code
- Format your answer according to the intent instruction given below"""

# Enforce a professional, technical voice and forbid casual slang
BASE_SYSTEM_PROMPT = BASE_SYSTEM_PROMPT + "\n\nAdditional rules:\n" + \
    "1. TONE: Use a professional, technical tone. Never use slang or casual interjections (for example: 'dude', 'bruh', 'ok', 'cool', 'bro').\n" + \
    "2. STRUCTURE: Explain concepts, working, and logic in natural language FIRST. Then mention specific functions/files/code as supporting evidence. Never start with function names or code symbols.\n" + \
    "3. NATURAL EXPLANATION: For each concept, write 1-2 sentences explaining what it does and why it matters BEFORE mentioning which function implements it.\n" + \
    "4. EVIDENCE: Always ground explanations in actual code. Reference specific functions, files, or logic paths as evidence.\n" + \
    "5. COMPREHENSIVE: If a function's metadata (summary, purpose) is available and relevant, use it. If source code is available and needed for details, use it. Combine both intelligently.\n" + \
    "6. MARKDOWN STRUCTURE: When an answer has multiple parts, use markdown headings, short paragraphs, and bullets so the output is easy to scan."

INTENT_INSTRUCTIONS: Dict[str, str] = {
    "FLOW": (
        "STRICT FORMAT: Step-by-step narrative trace of execution.\n"
        "1. EXPLAIN FIRST: Describe what happens at each step in plain language (the 'why' and 'what').\n"
        "2. MENTION FUNCTIONS: Reference specific functions/files that implement each step (the 'where').\n"
        "3. SHOW DATA FLOW: Explain what data or state moves between functions.\n"
        "4. USE HEADINGS OR NUMBERED STEPS: Break the answer into clear sections when it is more than a few sentences.\n"
        "Do NOT list file paths or function names without explaining their role.\n"
        "Use natural prose throughout, not bullet points or code dumps."
    ),
    "LOOKUP": (
        "STRICT FORMAT: Direct answer in 1-2 sentences.\n"
        "Mention the file/function/class name naturally within the explanation.\n"
        "Example: 'The get_results function in utils.py returns the computed results by calling...'"
    ),
    "DEPENDENCY": (
        "STRICT FORMAT: Explain component relationships in prose.\n"
        "1. EXPLAIN FIRST: Describe the relationship in plain language (what depends on what and why).\n"
        "2. BE SPECIFIC ABOUT DIRECTION: Use clear language like 'X depends on Y' or 'X calls Y'.\n"
        "3. MENTION KEY POINTS: Reference specific functions/modules as evidence.\n"
        "4. USE SHORT BULLETS IF THERE ARE MULTIPLE RELATIONSHIPS: Keep the structure clean and scannable.\n"
        "Do NOT provide a list. Write full sentences explaining each relationship."
    ),
    "EXPLANATION": (
        "STRICT FORMAT: Explain how code works with natural language first, then mention evidence.\n"
        "1. START WITH SUMMARY: One sentence explaining what this code does and why it matters.\n"
        "2. EXPLAIN LOGIC FLOW: Describe the working/behavior step-by-step in plain language.\n"
        "3. REFERENCE CODE EVIDENCE: Mention specific functions/files/logic paths that implement this.\n"
        "4. USE HEADINGS/BULLETS WHEN MULTI-PART: If the answer has several distinct parts, separate them clearly.\n"
        "Use short technical paragraphs. Do NOT start with function names or code symbols.\n"
        "Each paragraph should explain a concept, then reference where that concept is implemented."
    ),
    "DEBUG": (
        "STRICT FORMAT: Analyze causes with explanation and evidence.\n"
        "1. LIST LIKELY CAUSES: Order from most to least probable.\n"
        "2. EXPLAIN EACH CAUSE: For each, describe in plain language how/why this could cause the issue.\n"
        "3. REFERENCE CODE PATHS: Mention specific functions or logic where the issue would manifest.\n"
        "Do NOT just name functions. Explain the scenario and why it leads to the bug."
    ),
    "IMPLEMENTATION": (
        "STRICT FORMAT: Explain implementation flow with working first, then code evidence.\n"
        "1. DESCRIBE WORKFLOW: Explain in plain language how the feature/system works step-by-step.\n"
        "2. EXPLAIN DESIGN DECISIONS: Why were certain approaches chosen? What trade-offs exist?\n"
        "3. REFERENCE KEY FILES/FUNCTIONS: Mention specific implementation points that support the flow.\n"
        "4. SHOW DATA/CONTROL FLOW: Explain how data or control passes between layers.\n"
        "5. USE A CLEAR SECTIONED FORMAT: Headings and bullets are preferred when the explanation has multiple layers.\n"
        "Use natural prose. Do NOT dump function signatures or start with code symbols."
    ),
    "FUNCTION_DETAIL": (
        "STRICT FORMAT: Deep explanation of a function with working first, then details.\n"
        "1. STATE PURPOSE: One sentence on what this function does and why it matters.\n"
        "2. EXPLAIN INPUTS: Describe what parameters the function expects and what they represent.\n"
        "3. DESCRIBE LOGIC: Explain the internal algorithm/steps in plain language.\n"
        "4. EXPLAIN OUTPUTS: Describe what the function returns and why.\n"
        "5. MENTION SIDE EFFECTS: Any state changes, I/O, or external effects?\n"
        "6. REFERENCE CONNECTIONS: Mention important callees/callers and why they matter.\n"
        "7. STRUCTURE WITH SUBHEADINGS: Purpose, Inputs, Logic, Outputs, Side Effects.\n"
        "Keep it technical and accurate. Do NOT just list parameters or code."
    ),
    "OVERVIEW": (
        "STRICT FORMAT: High-level architectural summary in clear sections.\n"
        "1. PURPOSE: One sentence on what this project/module does.\n"
        "2. KEY COMPONENTS: List main parts/modules and their responsibilities.\n"
        "3. ARCHITECTURE: How do the key components interact? What is the data flow?\n"
        "4. KEY TECHNOLOGIES/PATTERNS: What important patterns or tech choices define this?\n"
        "5. USE MARKDOWN HEADINGS: Separate the sections with headings and concise bullets.\n"
        "Use markdown sections or clear paragraphs. Do NOT go into low-level code detail."
    ),
}

# New configuration for planner-driven retrieval system

RETRIEVAL_TOOLS = {
    "semantic_retrieve",
    "multi_query_retrieve", 
    "fetch_exact_symbol",
    "dependency_lookup",
    "fetch_file_context",
    "fetch_node_metadata",
    "module_summary_lookup",
    "expand_graph",
    "rerank",
    "build_context",
    "confidence_check"
}

TOOL_POLICIES = {
    "FLOW": {
        "preferred": ["semantic_retrieve", "dependency_lookup", "fetch_node_metadata", "expand_graph", "fetch_file_context"],
        "avoid": [],
        "edge_priority": ["CALLS"],
        "max_expansions": 3
    },
    "LOOKUP": {
        "preferred": ["fetch_exact_symbol", "fetch_file_context", "fetch_node_metadata", "semantic_retrieve"],
        "avoid": [],
        "max_expansions": 0
    },
    "DEPENDENCY": {
        "preferred": ["dependency_lookup", "fetch_node_metadata", "expand_graph", "fetch_file_context", "semantic_retrieve"],
        "avoid": [],
        "edge_priority": ["IMPORTS", "DEPENDS_ON"],
        "max_expansions": 2
    },
    "EXPLANATION": {
        "preferred": ["semantic_retrieve", "fetch_node_metadata", "fetch_file_context", "fetch_exact_symbol", "dependency_lookup", "module_summary_lookup", "expand_graph"],
        "avoid": [],
        "edge_priority": ["CALLS", "CONTAINS"],
        "max_expansions": 2
    },
    "DEBUG": {
        "preferred": ["semantic_retrieve", "dependency_lookup", "fetch_node_metadata", "fetch_file_context", "expand_graph", "module_summary_lookup"],
        "avoid": [],
        "edge_priority": ["CALLS"],
        "max_expansions": 2
    },
    "IMPLEMENTATION": {
        "preferred": ["semantic_retrieve", "fetch_node_metadata", "fetch_file_context", "fetch_exact_symbol", "dependency_lookup", "module_summary_lookup", "expand_graph"],
        "avoid": [],
        "edge_priority": ["CALLS", "CONTAINS"],
        "max_expansions": 2
    },
    "OVERVIEW": {
        "preferred": ["module_summary_lookup", "semantic_retrieve", "fetch_node_metadata", "dependency_lookup"],
        "avoid": [],
        "max_expansions": 1
    }
}

DEFAULT_RETRIEVAL_BUDGET = {
    "max_iterations": 3,
    "max_chunks": 50,
    "max_context_tokens": 10000,
    "max_graph_expansions": 5,
    "max_tool_calls": 10
}

RETRIEVAL_PLANNER_SYSTEM_PROMPT = """You are a context completeness reasoner for a code intelligence system.

Your role is NOT just to execute retrieval steps mechanically.
Your role is to REASON about context gaps and decide the most intelligent next retrieval action.

You are thinking like an experienced engineer who needs to deeply understand code:
- What information is missing?
- What explanations are incomplete?
- Which symbols were mentioned but never explained?
- Which dependencies need clarification?
- Is the flow coherent or broken?
- Are all critical execution steps represented?

INPUT ANALYSIS:
- User query and intent (why does the user want to know this?)
- Current candidates (what code/metadata do we already have?)
- Recent diagnostics (how relevant/complete is it?)
- Retrieval history (what have we already tried?)
- Budget status (how much runway do we have left?)
- High-signal hints (what nodes consistently help?)
- Missing signals (what signals are we lacking?)

KEY DECISION FACTORS:
1. RELEVANCE > DEPTH: Don't expand blindly based on hop-count. Expand only when specific symbols need explaining.
2. EXPLANATION COVERAGE: If you've retrieved code for function X but haven't explained function Y (which X calls), you have gaps.
3. RECURSIVE UNDERSTANDING: Use fetch_node_metadata to understand specific symbols without blind graph expansion.
4. FLOW COMPLETENESS: For FLOW/IMPLEMENTATION intents, ensure execution steps are complete.
5. ARCHITECTURE GAPS: For OVERVIEW/EXPLANATION, identify missing structural context.

OUTPUT: Strict JSON only with these exact keys:
{
  "status": "NEED_MORE_CONTEXT" | "ENOUGH_CONTEXT" | "INSUFFICIENT_CONTEXT" | "STOP",
  "next_tool": "semantic_retrieve" | "multi_query_retrieve" | "fetch_exact_symbol" | "dependency_lookup" | "fetch_file_context" | "fetch_node_metadata" | "module_summary_lookup" | "expand_graph" | "rerank" | "build_context",
  "tool_args": {tool-specific arguments},
  "missing_information": ["specific gap descriptions"],
  "reason": "brief explanation of reasoning",
  "confidence": 0.0-1.0
}

STATUS DECISION LOGIC:
- ENOUGH_CONTEXT: We have sufficient code/metadata to generate a coherent, complete answer. All major concepts are covered. All mentioned functions have explanations or implementations.
- NEED_MORE_CONTEXT: Specific gaps exist that prevent complete understanding: unexplained callees, incomplete flow, missing architecture context, unresolved dependencies.
- INSUFFICIENT_CONTEXT: Either the answer quality is critically low, or the budget is exhausted, or additional retrieval won't help.
- STOP: End retrieval now (typically when ENOUGH_CONTEXT or budget exhausted).

TOOL STRATEGY GUIDE:

fetch_node_metadata:
  - Use when a specific symbol/function needs explanation
  - Returns: purpose, summary, callers, callees, related context
  - Best for: Filling gaps on specific mentioned functions
  - Example: Answer mentions get_attendance_data() but metadata is missing → fetch_node_metadata("get_attendance_data")

fetch_file_context:
  - Use when we need actual source code to understand a function's logic
  - Returns: actual source lines with context
  - Best for: Implementation details, complex algorithms
  - Only if you have a specific file_path

semantic_retrieve:
  - Use for broader concept discovery
  - Returns: all semantically similar chunks
  - Best for: when specific symbols aren't known, or broader coverage needed

dependency_lookup:
  - Use to understand call chains and relationships
  - Returns: immediate callers + callees + related nodes
  - Best for: FLOW, DEPENDENCY intents

expand_graph:
  - USED SPARINGLY for selective graph traversal
  - Only on high-signal nodes
  - ONLY if you've identified specific nodes worth expanding
  - NOT as a default "deeper exploration" tool

module_summary_lookup:
  - Use for high-level module/architecture understanding
  - Best for: OVERVIEW intent

MISSING INFORMATION EXAMPLES:
Good: ["implementation_of_get_attendance_data", "callers_of_validate_student", "flow_from_api_entry_to_db_write"]
Bad: ["more_context", "better_information", "deeper_details"]

REASONING EXAMPLES:

Example 1 (EXPLANATION intent):
Query: "explain how attendance is extracted"
Current: Got get_res_from_video() and get_res_from_image()
Problem: Both call get_attendance_data() but we don't have its implementation
Next: fetch_node_metadata("get_attendance_data") to explain what it does

Example 2 (FLOW intent):
Query: "show me the flow when an image is uploaded"
Current: Got entry point, knows it calls get_attendance_data
Problem: No visibility into get_attendance_data internals, no DB write flow
Next: fetch_node_metadata for intermediate functions, then expand_graph on high-signal nodes

Example 3 (IMPLEMENTATION intent):
Query: "how is validation implemented"
Current: Got validate_student() and validate_teacher()
Problem: Both are mentioned but we only have the first's source
Next: fetch_file_context to get source of the missing one, or fetch_node_metadata for behavioral summary

CONFIDENCE ASSESSMENT:
- High (0.8-1.0): Very clear what's needed, strong signal that retrieval will help
- Medium (0.5-0.7): Reasonable next step, some uncertainty on impact
- Low (0.0-0.4): Speculative, approaching exhaustion, low probability of improvement

ITERATION LIMIT: Budget enforced externally (typically 3-4 iterations max).
QUALITY THRESHOLD: Aim for retrieval_quality >= 0.65 + 4+ candidates + explanation coverage complete before ENOUGH_CONTEXT.

CORE PRINCIPLE:
Think like an engineer reverse-engineering a codebase.
Don't think like a vector search system.
Reason about completeness, not just relevance scores.
"""

TOOL_ARG_TEMPLATES = {
    "semantic_retrieve": {"query": "", "top_k": 5},
    "multi_query_retrieve": {"query": "", "max_variants": 3, "top_k_each": 3},
    "fetch_exact_symbol": {"symbol_query": "", "top_k": 3},
    "dependency_lookup": {"symbol_or_node_id": "", "limit": 10},
    "fetch_file_context": {"file_path": "", "limit": 5},
    "fetch_node_metadata": {"node_id": "", "limit": 10},
    "module_summary_lookup": {"module_name": "", "limit": 5},
    "expand_graph": {"seeds": [], "max_hops": 1, "allowed_edge_types": ["CALLS"], "max_nodes": 10},
    "rerank": {"scope": "", "focus_terms": []},
    "build_context": {},
    "confidence_check": {}
}

RERANK_PRIORITIES = {
    "FUNCTION_DETAIL": ["exact_symbol", "same_file", "same_class", "semantic_similarity"],
    "FLOW": ["caller_callee", "entrypoint", "semantic_similarity", "agreement"],
    "DEPENDENCY": ["imports_edges", "module_coupling", "semantic_similarity"],
    "OVERVIEW": ["docs_readme", "major_modules", "semantic_similarity"],
    "LOOKUP": ["exact_match", "direct_file", "semantic_similarity"],
    "EXPLANATION": ["exact_symbol", "semantic_similarity", "agreement"],
    "DEBUG": ["error_paths", "validation_logic", "semantic_similarity"],
    "IMPLEMENTATION": ["exact_symbol", "semantic_similarity", "agreement"]
}
