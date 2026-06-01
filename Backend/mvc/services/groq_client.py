import os
from typing import Optional

from dotenv import load_dotenv

try:
    from groq import Groq
except Exception:
    Groq = None


class GroqClient:
    def __init__(self) -> None:
        load_dotenv()
        self.api_key = os.getenv("GROQ_API_KEY")
        self.client = Groq(api_key=self.api_key) if Groq and self.api_key else None
        self.small_model = "llama-3.1-8b-instant"
        self.main_model = "llama-3.3-70b-versatile"

        if not self.api_key:
            print("[GroqClient] WARNING: GROQ_API_KEY is not set in environment")
        if not Groq:
            print("[GroqClient] WARNING: groq package is not installed")

    @property
    def available(self) -> bool:
        return self.client is not None

    def check_connectivity(self) -> bool:
        if not self.client:
            return False
        try:
            _ = list(self.client.models.list())
            return True
        except Exception as exc:
            print(f"[GroqClient] Connectivity check failed: {exc}")
            return False

    def chat(
        self,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.2,
    ) -> Optional[str]:
        if not self.client:
            print("[GroqClient] Cannot call — client not initialized")
            return None
        try:
            response = self.client.chat.completions.create(
                model=model,
                temperature=temperature,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            )
            result = response.choices[0].message.content or ""
            if not result.strip():
                print(f"[GroqClient] WARNING: empty response from model={model}")
            return result
        except Exception as exc:
            print(f"[GroqClient] ERROR calling model={model}: {type(exc).__name__}: {exc}")
            return None
