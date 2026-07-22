"""
Embedding service wrapping Gemini's embedding API.

Rate limit reality on free tier:
  - gemini-embedding-001: 1500 RPM but also a per-minute TOKEN limit
  - Large files produce many chunks → many API calls in quick succession
  - Strategy: smaller batches + longer inter-batch sleep + rate-limit aware retry
    that waits the full 60s window before retrying (not just exponential backoff)
"""

import asyncio
import logging
import time

import google.generativeai as genai
from tenacity import (
    before_sleep_log,
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_chain,
    wait_exponential,
    wait_fixed,
)

from app.core.config import settings
from app.core.exceptions import EmbeddingError, EmbeddingRateLimitError
from app.core.logging import logger

EMBEDDING_DIMENSION = 768
BATCH_SIZE = 20          # Reduced from 100 — fewer tokens per request, less quota burn
INTER_BATCH_SLEEP = 1.5  # seconds between batches — prevents burst rate limiting
RATE_LIMIT_WAIT = 62     # seconds to wait after a 429 before retrying


def _is_rate_limit(exc: Exception) -> bool:
    msg = str(exc).lower()
    return "429" in msg or "quota" in msg or "rate limit" in msg or "resource_exhausted" in msg


def _configure_genai() -> None:
    genai.configure(api_key=settings.GEMINI_API_KEY)


def _embed_batch_sync_with_retry(texts: list[str]) -> list[list[float]]:
    """
    Embed one batch synchronously with manual retry logic that handles
    rate limits correctly — waits a full minute before retrying on 429.
    """
    _configure_genai()
    max_attempts = 4

    for attempt in range(1, max_attempts + 1):
        try:
            result = genai.embed_content(
                model=settings.GEMINI_EMBED_MODEL,
                content=texts,
                task_type="retrieval_document",
            )
            embeddings = result["embedding"]
            # Single-item input returns a flat list, not list-of-lists
            if embeddings and isinstance(embeddings[0], float):
                embeddings = [embeddings]
            return embeddings

        except Exception as exc:
            if _is_rate_limit(exc):
                if attempt < max_attempts:
                    wait = RATE_LIMIT_WAIT * attempt  # 62s, 124s, 186s
                    logger.warning(
                        "embedding_rate_limit_waiting",
                        attempt=attempt,
                        wait_seconds=wait,
                        batch_size=len(texts),
                    )
                    time.sleep(wait)
                    continue
                # Exhausted retries
                raise EmbeddingRateLimitError() from exc
            else:
                logger.error("embedding_error", attempt=attempt, error=str(exc))
                raise EmbeddingError(
                    message="Embedding API failed.",
                    detail=str(exc),
                ) from exc

    raise EmbeddingError(message="Embedding failed after all retries.", detail=None)


async def embed_texts(texts: list[str]) -> list[list[float]]:
    """
    Embed a list of texts in small batches with inter-batch sleep.
    Handles rate limits gracefully — waits and retries instead of crashing.
    """
    if not texts:
        return []

    # Remove empty strings
    texts = [t for t in texts if t.strip()]
    if not texts:
        return []

    all_embeddings: list[list[float]] = []
    loop = asyncio.get_event_loop()
    total_batches = (len(texts) + BATCH_SIZE - 1) // BATCH_SIZE

    for batch_num, i in enumerate(range(0, len(texts), BATCH_SIZE), start=1):
        batch = texts[i : i + BATCH_SIZE]
        t0 = time.perf_counter()

        logger.info(
            "embedding_batch",
            batch=f"{batch_num}/{total_batches}",
            batch_size=len(batch),
            total_texts=len(texts),
        )

        embeddings = await loop.run_in_executor(
            None, _embed_batch_sync_with_retry, batch
        )

        elapsed = round((time.perf_counter() - t0) * 1000)
        logger.info("batch_embedded", batch=f"{batch_num}/{total_batches}", elapsed_ms=elapsed)
        all_embeddings.extend(embeddings)

        # Sleep between batches to avoid bursting the rate limit
        if i + BATCH_SIZE < len(texts):
            await asyncio.sleep(INTER_BATCH_SLEEP)

    return all_embeddings


async def embed_query(text: str) -> list[float]:
    """
    Embed a single query string for retrieval.
    Uses retrieval_query task type (different from retrieval_document).
    """
    _configure_genai()
    loop = asyncio.get_event_loop()
    max_attempts = 4

    def _embed_sync(t: str) -> list[float]:
        for attempt in range(1, max_attempts + 1):
            try:
                result = genai.embed_content(
                    model=settings.GEMINI_EMBED_MODEL,
                    content=t,
                    task_type="retrieval_query",
                )
                return result["embedding"]
            except Exception as exc:
                if _is_rate_limit(exc):
                    if attempt < max_attempts:
                        wait = RATE_LIMIT_WAIT * attempt
                        logger.warning("query_rate_limit_waiting", attempt=attempt, wait_seconds=wait)
                        time.sleep(wait)
                        continue
                    raise EmbeddingRateLimitError() from exc
                raise EmbeddingError(message="Query embedding failed.", detail=str(exc)) from exc
        raise EmbeddingError(message="Query embedding failed after all retries.", detail=None)

    return await loop.run_in_executor(None, _embed_sync, text)
