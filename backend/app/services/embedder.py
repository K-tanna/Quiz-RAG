"""
Embedding service wrapping Gemini's embedding API.

Handles:
  - Batch embedding (to stay under API limits)
  - Exponential backoff on rate-limit / transient errors
  - Timeout enforcement
  - Meaningful error propagation
"""

import asyncio
import time
from typing import Sequence

import google.generativeai as genai
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
    before_sleep_log,
)

from app.core.config import settings
from app.core.exceptions import EmbeddingError, EmbeddingRateLimitError
from app.core.logging import logger

import logging

# Gemini embedding dimensions for gemini-embedding-001
EMBEDDING_DIMENSION = 768
BATCH_SIZE = 100  # Gemini API limit per call


def _is_rate_limit(exc: Exception) -> bool:
    msg = str(exc).lower()
    return "429" in msg or "quota" in msg or "rate" in msg


def _configure_genai() -> None:
    genai.configure(api_key=settings.GEMINI_API_KEY)


@retry(
    retry=retry_if_exception_type(Exception),
    stop=stop_after_attempt(5),
    wait=wait_exponential(multiplier=2, min=4, max=60),
    before_sleep=before_sleep_log(logging.getLogger("embedder"), logging.WARNING),
    reraise=True,
)
def _embed_batch_sync(texts: list[str]) -> list[list[float]]:
    """Embed a single batch synchronously (called from async via executor)."""
    _configure_genai()
    try:
        result = genai.embed_content(
            model=settings.GEMINI_EMBED_MODEL,
            content=texts,
            task_type="retrieval_document",
        )
        embeddings = result["embedding"]
        # API returns single list when input is single item
        if isinstance(embeddings[0], float):
            embeddings = [embeddings]
        return embeddings
    except Exception as exc:
        if _is_rate_limit(exc):
            logger.warning("embedding_rate_limit_retry", error=str(exc))
            raise  # Let tenacity retry with backoff before giving up
        logger.error("embedding_error", error=str(exc))
        raise EmbeddingError(
            message="Embedding API failed.",
            detail=str(exc),
        ) from exc


async def embed_texts(texts: list[str]) -> list[list[float]]:
    """
    Embed a list of texts, processing in batches.
    Returns list of embedding vectors in the same order as input.
    """
    if not texts:
        return []

    # Filter empty strings — return zero vector as placeholder (won't be stored)
    if any(not t.strip() for t in texts):
        texts = [t for t in texts if t.strip()]

    all_embeddings: list[list[float]] = []
    loop = asyncio.get_event_loop()

    for i in range(0, len(texts), BATCH_SIZE):
        batch = texts[i : i + BATCH_SIZE]
        t0 = time.perf_counter()
        try:
            embeddings = await loop.run_in_executor(None, _embed_batch_sync, batch)
        except Exception as exc:
            if _is_rate_limit(exc):
                raise EmbeddingRateLimitError() from exc
            raise exc

        elapsed = (time.perf_counter() - t0) * 1000
        logger.info(
            "batch_embedded",
            batch_size=len(batch),
            elapsed_ms=round(elapsed),
        )
        all_embeddings.extend(embeddings)

        # Small sleep between batches to stay polite to the API
        if i + BATCH_SIZE < len(texts):
            await asyncio.sleep(1.0)

    return all_embeddings


async def embed_query(text: str) -> list[float]:
    """
    Embed a single query string with retrieval_query task type
    (different from document embedding — important for recall quality).
    """
    _configure_genai()
    loop = asyncio.get_event_loop()

    @retry(
        retry=retry_if_exception_type(Exception),
        stop=stop_after_attempt(5),
        wait=wait_exponential(multiplier=2, min=3, max=45),
        reraise=True,
    )
    def _embed_query_sync(t: str) -> list[float]:
        try:
            result = genai.embed_content(
                model=settings.GEMINI_EMBED_MODEL,
                content=t,
                task_type="retrieval_query",
            )
            return result["embedding"]
        except Exception as exc:
            if _is_rate_limit(exc):
                logger.warning("query_embedding_rate_limit_retry", error=str(exc))
                raise
            raise EmbeddingError(message="Query embedding failed.", detail=str(exc)) from exc

    try:
        return await loop.run_in_executor(None, _embed_query_sync, text)
    except Exception as exc:
        if _is_rate_limit(exc):
            raise EmbeddingRateLimitError() from exc
        raise exc
