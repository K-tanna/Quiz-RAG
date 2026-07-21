from pydantic_settings import BaseSettings
from pydantic import Field, field_validator
from typing import Literal
import os


class Settings(BaseSettings):
    # ── API ──────────────────────────────────────────────────
    APP_NAME: str = "QuizRAG"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: Literal["development", "production", "test"] = "development"
    LOG_LEVEL: str = "INFO"

    # ── Gemini ───────────────────────────────────────────────
    GEMINI_API_KEY: str = Field(..., description="Google Gemini API key")
    GEMINI_LLM_MODEL: str = "gemini-2.5-flash"
    GEMINI_EMBED_MODEL: str = "models/gemini-embedding-001"

    # ── ChromaDB ─────────────────────────────────────────────
    CHROMA_PERSIST_DIR: str = "./chroma_data"
    CHROMA_COLLECTION_NAME: str = "lesson_chunks"

    # ── Chunking ─────────────────────────────────────────────
    CHUNK_SIZE: int = 600          # tokens / chars target
    CHUNK_OVERLAP: int = 100       # overlap between chunks
    MIN_CHUNK_SIZE: int = 50       # discard chunks smaller than this

    # ── Generation ───────────────────────────────────────────
    MAX_CONTEXT_CHUNKS: int = 20   # how many chunks to retrieve per quiz request
    LLM_TEMPERATURE: float = 0.7
    LLM_MAX_OUTPUT_TOKENS: int = 8192
    LLM_TIMEOUT_SECONDS: int = 120
    LLM_MAX_RETRIES: int = 3

    # ── Quiz ─────────────────────────────────────────────────
    MAX_QUESTION_COUNT: int = 50
    MIN_QUESTION_COUNT: int = 1
    DEFAULT_QUESTION_COUNT: int = 10

    # ── CORS ─────────────────────────────────────────────────
    CORS_ORIGINS: list[str] = ["*"]

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"

    @field_validator("GEMINI_API_KEY")
    @classmethod
    def api_key_must_not_be_empty(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("GEMINI_API_KEY must be set and non-empty")
        return v.strip()


settings = Settings()
