import json

from ...querying.contracts import ROUTER_SYSTEM_PROMPT, RouterDecision, QueryIntent


class QueryRouter:
    def __init__(self, client, model: str):
        self.client = client
        self.model = model

    def route(self, query: str) -> RouterDecision:
        normalized = " ".join(query.strip().lower().split()).rstrip(".!?,")
        repository_references = (
            "this project", "the project", "this repo", "the repo", "this repository",
            "the repository", "this codebase", "the codebase", "in this project",
            "in this repo", "in this repository", "in the codebase",
        )
        repository_question_starts = (
            "what is project", "what's project", "what does project", "explain project",
            "describe project", "purpose of project", "what is repo", "what does repo",
            "explain repo", "describe repo", "what is repository", "what does repository",
            "explain repository", "describe repository", "what is codebase", "explain codebase",
            "how is the application structured", "how is this application structured",
            "how is application structured", "how is the app structured", "how is this app structured",
            "what is the application structure", "what is this application's structure",
            "what is the architecture", "what's the architecture", "describe the architecture",
            "give me an overview", "give an overview", "how is the code organized",
            "what does this application do", "what does the application do",
        )
        if (any(reference in normalized for reference in repository_references)
                or normalized.startswith(repository_question_starts)):
            return RouterDecision(route="REPOSITORY", intent=QueryIntent.OVERVIEW,
                                  cleaned_query=query.strip(), query_variants=[query.strip()], confidence=1.0)
        greetings = {
            "hi", "hello", "hey", "hiya", "good morning", "good afternoon",
            "good evening", "thanks", "thank you", "what can you do",
        }
        if normalized in greetings:
            return RouterDecision(route="GENERAL", intent=QueryIntent.GENERAL,
                                  cleaned_query=query.strip(), query_variants=[], confidence=1.0)
        if not self.client:
            # No model key: conservatively route only clear greetings as general.
            return RouterDecision(
                route="REPOSITORY",
                intent=QueryIntent.OVERVIEW,
                cleaned_query=query.strip(), query_variants=[query.strip()], confidence=0.5,
            )
        response = self.client.chat.completions.create(
            model=self.model,
            temperature=0,
            max_tokens=300,
            response_format={"type": "json_object"},
            messages=[{"role": "system", "content": ROUTER_SYSTEM_PROMPT +
                       " A repository has already been selected for this conversation. "
                       "Treat broad questions about the application, its structure, architecture, "
                       "features, or implementation as REPOSITORY questions about that selected codebase. "
                       "Choose GENERAL only for clearly standalone small talk or questions unrelated to code."},
                      {"role": "user", "content": query}],
        )
        try:
            return RouterDecision.model_validate(json.loads(response.choices[0].message.content or "{}"))
        except Exception:
            return RouterDecision(route="REPOSITORY", intent=QueryIntent.OVERVIEW,
                                  cleaned_query=query.strip(), query_variants=[query.strip()], confidence=0.0)
