from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Sequence

from dotenv import load_dotenv
from openai import OpenAI

from ....querying.contracts import EvidenceItem, JudgeResult, QueryLimits


class GenerationService:
    """Generate a grounded answer and judge it with bounded regeneration."""

    def __init__(self, limits: QueryLimits | None = None) -> None:
        self.limits = limits or QueryLimits()
        load_dotenv(Path(__file__).resolve().parents[3] / ".env")
        api_key = os.getenv("OPENAI_API_KEY", "").strip()
        self.client = OpenAI(api_key=api_key) if api_key else None
        self.model = os.getenv("OPENAI_GENERATION_MODEL", "gpt-4o-mini")

    def general_reply(self, query: str) -> str:
        if not self.client:
            return "Hi! I can answer questions about an indexed repository."
        return self._complete(
            "You are TraceMind, a friendly assistant for software developers. Respond naturally and briefly. "
            "For repository-specific questions, invite the user to select or index a repository.", query,
        )

    def generate(self, query: str, evidence: Sequence[EvidenceItem]) -> dict:
        if not self.client:
            raise RuntimeError("OPENAI_API_KEY is required for generation")
        if not evidence:
            return {'answer': 'No repository evidence was found.', 'citations': [],
                    'judge': JudgeResult(supported=False, confidence=0.0,
                    weakness='no_evidence', missing_context=['relevant source code']).model_dump()}

        context = "\n\n".join(
            f"SOURCE {i}: {item.file_path}:{item.start_line}-{item.end_line}\n{item.source_code}"
            for i, item in enumerate(evidence, 1)
        )
        answer = self._complete(
            "You are a thoughtful senior developer explaining a source repository to another developer. "
            "Use only the supplied evidence. Start with a direct, natural answer in 1-2 sentences, "
            "then explain the relevant code in a few concise paragraphs or bullets. "
            "Mention file paths and line ranges naturally, for example `src/auth.js:12-25`. "
            "Do not use a table unless the user asks for one. Do not mention embeddings, retrieval, "
            "prompts, chunks, scores, or internal system details. Never call something 'implied' or "
            "'presumably' when it is not shown in the evidence; say clearly that it could not be confirmed. "
            "Do not invent configuration, middleware, behavior, or relationships.",
            f"Question: {query}\n\nEvidence:\n{context}",
        )
        judge = self._judge(query, answer, context)
        if not judge.supported and self.limits.max_regenerations:
            answer = self._complete(
                "Rewrite the answer as a clear, human developer explanation using only the evidence. "
                "Start with the direct conclusion, cite relevant files and lines naturally, and address "
                "the missing context without guessing. Do not use a table unless requested. "
                "Do not mention the judge, retrieval, embeddings, or internal system details.",
                f"Question: {query}\nJudge feedback: {judge.weakness}\nMissing: {judge.missing_context}\n\nEvidence:\n{context}",
            )
            judge = self._judge(query, answer, context)
        return {
            'answer': answer,
            'citations': [item.model_dump(exclude={'source_code', 'relationships'}) for item in evidence],
            'judge': judge.model_dump(),
        }

    def _complete(self, system: str, user: str) -> str:
        response = self.client.chat.completions.create(
            model=self.model,
            temperature=0.1,
            max_tokens=1200,
            messages=[{'role': 'system', 'content': system}, {'role': 'user', 'content': user}],
        )
        return (response.choices[0].message.content or '').strip()

    def _judge(self, query: str, answer: str, context: str) -> JudgeResult:
        raw = self._complete(
            "Judge whether the answer is supported and honestly written from the evidence. "
            "Treat unsupported claims, invented relationships, and statements that missing code is "
            "'implied' or 'presumably' as weaknesses. Return JSON only with keys "
            "supported (boolean), confidence (0 to 1), weakness (string or null), "
            "missing_context (array of strings).",
            f"Question: {query}\nAnswer: {answer}\nEvidence:\n{context}",
        )
        try:
            data = json.loads(raw)
            return JudgeResult.model_validate(data)
        except Exception:
            return JudgeResult(supported=False, confidence=0.0,
                                weakness='judge_returned_invalid_json',
                                missing_context=['valid judge result'])
