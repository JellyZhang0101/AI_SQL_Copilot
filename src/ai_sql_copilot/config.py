from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class LLMSettings:
    api_key: str = ""
    base_url: str = "https://api.openai.com/v1"
    model: str = "gpt-4.1-mini"
    provider: str = "openai-compatible"
    prompt_version: str = "schema_guard_v2"
    timeout_seconds: float = 45.0
    cache_enabled: bool = True
    cache_path: Path = Path("runtime/generation_cache.db")

    @property
    def enabled(self) -> bool:
        return bool(self.api_key.strip())

    @classmethod
    def from_env(cls) -> "LLMSettings":
        cache_enabled = os.getenv("LLM_CACHE_ENABLED", "true").strip().lower() not in {
            "0",
            "false",
            "no",
            "off",
        }
        return cls(
            api_key=os.getenv("OPENAI_API_KEY", ""),
            base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"),
            model=os.getenv("OPENAI_MODEL", "gpt-4.1-mini"),
            provider=os.getenv("LLM_PROVIDER", "openai-compatible"),
            prompt_version=os.getenv("PROMPT_VERSION", "schema_guard_v2"),
            timeout_seconds=float(os.getenv("OPENAI_TIMEOUT_SECONDS", "45")),
            cache_enabled=cache_enabled,
            cache_path=Path(os.getenv("LLM_CACHE_PATH", "runtime/generation_cache.db")),
        )


@dataclass(frozen=True)
class AppSettings:
    max_rows: int = 500
    query_timeout_seconds: float = 5.0
    history_path: Path = Path("runtime/query_history.db")

    @classmethod
    def from_env(cls) -> "AppSettings":
        return cls(
            max_rows=int(os.getenv("MAX_QUERY_ROWS", "500")),
            query_timeout_seconds=float(os.getenv("QUERY_TIMEOUT_SECONDS", "5")),
            history_path=Path(os.getenv("QUERY_HISTORY_PATH", "runtime/query_history.db")),
        )
