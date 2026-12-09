"""Application configuration and OpenAI-compatible LLM factory."""

from __future__ import annotations

import os
from dataclasses import dataclass
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

load_dotenv()


@dataclass(frozen=True)
class Settings:
    llm_api_key: str = os.getenv("LLM_API_KEY", "").strip()
    llm_base_url: str = os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1").strip()
    llm_model: str = os.getenv("LLM_MODEL", "deepseek-chat").strip()
    llm_temperature: float = float(os.getenv("LLM_TEMPERATURE", "0.1"))
    checkpoint_db_path: str = os.getenv("CHECKPOINT_DB_PATH", "codeguard_checkpoints.db").strip()

    @property
    def has_live_llm(self) -> bool:
        return bool(self.llm_api_key)


def get_settings() -> Settings:
    return Settings(
        llm_api_key=os.getenv("LLM_API_KEY", "").strip(),
        llm_base_url=os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1").strip(),
        llm_model=os.getenv("LLM_MODEL", "deepseek-chat").strip(),
        llm_temperature=float(os.getenv("LLM_TEMPERATURE", "0.1")),
        checkpoint_db_path=os.getenv("CHECKPOINT_DB_PATH", "codeguard_checkpoints.db").strip(),
    )


def get_llm() -> ChatOpenAI | None:
    """Return an OpenAI-compatible ChatOpenAI instance (DeepSeek/Qwen/OpenAI), or None in mock mode."""
    settings = get_settings()
    if not settings.has_live_llm:
        return None
    return ChatOpenAI(
        api_key=settings.llm_api_key,
        base_url=settings.llm_base_url,
        model=settings.llm_model,
        temperature=settings.llm_temperature,
    )
