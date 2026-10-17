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
        self._resolve_models()

        if not self.api_key:
            print("[GroqClient] WARNING: GROQ_API_KEY is not set in environment")
        if not Groq:
            print("[GroqClient] WARNING: groq package is not installed")

    def _resolve_models(self) -> None:
        env_small = os.getenv("GROQ_SMALL_MODEL")
        env_main = os.getenv("GROQ_MAIN_MODEL")

        default_small = env_small or "llama-3.1-8b-instant"
        default_main = env_main or "llama-3.3-70b-versatile"

        if not self.client:
            self.small_model = default_small
            self.main_model = default_main
            return

        try:
            available_ids = {m.id for m in self.client.models.list().data}

            # Select small model
            if env_small and env_small in available_ids:
                self.small_model = env_small
            elif "llama-3.1-8b-instant" in available_ids:
                self.small_model = "llama-3.1-8b-instant"
            elif "openai/gpt-oss-20b" in available_ids:
                self.small_model = "openai/gpt-oss-20b"
            elif "qwen/qwen3.8-27b" in available_ids:
                self.small_model = "qwen/qwen3.8-27b"
            else:
                self.small_model = default_small

            # Select main model
            if env_main and env_main in available_ids:
                self.main_model = env_main
            elif "llama-3.3-70b-versatile" in available_ids:
                self.main_model = "llama-3.3-70b-versatile"
            elif "openai/gpt-oss-120b" in available_ids:
                self.main_model = "openai/gpt-oss-120b"
            elif "openai/gpt-oss-20b" in available_ids:
                self.main_model = "openai/gpt-oss-20b"
            else:
                self.main_model = default_main
        except Exception:
            self.small_model = default_small
            self.main_model = default_main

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
