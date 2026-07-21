"""
Vector store service backed by ChromaDB (persistent on disk).

Responsibilities:
  - Store chunk embeddings + metadata at ingestion time.
  - Retrieve top-k relevant chunks by cosine similarity.
  - Manage lesson lifecycle (exists check, delete, list).
  - Guard against ChromaDB failures with clean error propagation.
"""

import json
from datetime import datetime, timezone
from typing import Any

import chromadb
from chromadb.config import Settings as ChromaSettings

from app.core.config import settings
from app.core.exceptions import LessonNotFoundError, VectorDBError
from app.core.logging import logger
from app.services.chunker import Chunk


class VectorStore:
    def __init__(self) -> None:
        self._client: chromadb.ClientAPI | None = None
        self._collection: chromadb.Collection | None = None

    def _get_collection(self) -> chromadb.Collection:
        if self._collection is not None:
            return self._collection
        try:
            self._client = chromadb.PersistentClient(
                path=settings.CHROMA_PERSIST_DIR,
                settings=ChromaSettings(anonymized_telemetry=False),
            )
            self._collection = self._client.get_or_create_collection(
                name=settings.CHROMA_COLLECTION_NAME,
                metadata={"hnsw:space": "cosine"},
            )
            logger.info(
                "chroma_connected",
                collection=settings.CHROMA_COLLECTION_NAME,
                persist_dir=settings.CHROMA_PERSIST_DIR,
            )
            return self._collection
        except Exception as exc:
            raise VectorDBError(
                message="Failed to connect to ChromaDB.",
                detail=str(exc),
            ) from exc

    # ── Ingestion ──────────────────────────────────────────────────────────

    def lesson_exists(self, lesson_id: str) -> bool:
        try:
            col = self._get_collection()
            result = col.get(
                where={"lessonId": lesson_id},
                limit=1,
                include=[],
            )
            return len(result["ids"]) > 0
        except VectorDBError:
            raise
        except Exception as exc:
            raise VectorDBError(
                message="Failed to check lesson existence.",
                detail=str(exc),
            ) from exc

    def store_chunks(
        self,
        lesson_id: str,
        chunks: list[Chunk],
        embeddings: list[list[float]],
        lesson_meta: dict[str, Any],
    ) -> None:
        """
        Upsert all chunks for a lesson.
        IDs are deterministic: f"{lessonId}__chunk__{index}".
        """
        if not chunks:
            raise VectorDBError(message="No chunks to store.", detail=None)
        if len(chunks) != len(embeddings):
            raise VectorDBError(
                message=f"Chunk count ({len(chunks)}) != embedding count ({len(embeddings)}).",
                detail=None,
            )

        col = self._get_collection()
        ids = [f"{lesson_id}__chunk__{c.index}" for c in chunks]
        documents = [c.text for c in chunks]
        metadatas = [
            {
                "lessonId": lesson_id,
                "chunkIndex": c.index,
                "charStart": c.char_start,
                "charEnd": c.char_end,
                "chunkLength": len(c.text),
                "ingestedAt": lesson_meta.get("ingestedAt", datetime.now(timezone.utc).isoformat()),
                "characterCount": lesson_meta.get("characterCount", 0),
                "wordCount": lesson_meta.get("wordCount", 0),
            }
            for c in chunks
        ]

        try:
            col.upsert(
                ids=ids,
                documents=documents,
                embeddings=embeddings,
                metadatas=metadatas,
            )
            logger.info(
                "chunks_stored",
                lesson_id=lesson_id,
                chunk_count=len(chunks),
            )
        except Exception as exc:
            raise VectorDBError(
                message="Failed to store chunks in ChromaDB.",
                detail=str(exc),
            ) from exc

    # ── Retrieval ──────────────────────────────────────────────────────────

    def retrieve_chunks(
        self,
        lesson_id: str,
        query_embedding: list[float],
        n_results: int,
    ) -> list[dict[str, Any]]:
        """
        Return up to n_results chunks for lesson_id ordered by relevance.
        Each result: {text, chunkIndex, distance, metadata}
        """
        col = self._get_collection()

        # First verify lesson exists
        if not self.lesson_exists(lesson_id):
            raise LessonNotFoundError(lesson_id)

        # Get total chunks for this lesson so we don't over-request
        total = self._count_lesson_chunks(lesson_id)
        effective_n = min(n_results, total)
        if effective_n == 0:
            return []

        try:
            result = col.query(
                query_embeddings=[query_embedding],
                n_results=effective_n,
                where={"lessonId": lesson_id},
                include=["documents", "metadatas", "distances"],
            )
        except Exception as exc:
            raise VectorDBError(
                message="ChromaDB query failed.",
                detail=str(exc),
            ) from exc

        docs = result["documents"][0]
        metas = result["metadatas"][0]
        distances = result["distances"][0]

        chunks = []
        for doc, meta, dist in zip(docs, metas, distances):
            chunks.append(
                {
                    "text": doc,
                    "chunkIndex": meta.get("chunkIndex", -1),
                    "distance": round(dist, 6),
                    "similarity": round(1 - dist, 6),
                    "metadata": meta,
                }
            )

        logger.info(
            "chunks_retrieved",
            lesson_id=lesson_id,
            requested=n_results,
            returned=len(chunks),
        )
        return chunks

    # ── Management ─────────────────────────────────────────────────────────

    def delete_lesson(self, lesson_id: str) -> int:
        """Delete all chunks for a lesson. Returns number of deleted chunks."""
        col = self._get_collection()
        if not self.lesson_exists(lesson_id):
            raise LessonNotFoundError(lesson_id)
        try:
            existing = col.get(where={"lessonId": lesson_id}, include=[])
            ids_to_delete = existing["ids"]
            col.delete(ids=ids_to_delete)
            logger.info("lesson_deleted", lesson_id=lesson_id, chunks_removed=len(ids_to_delete))
            return len(ids_to_delete)
        except LessonNotFoundError:
            raise
        except Exception as exc:
            raise VectorDBError(
                message=f"Failed to delete lesson '{lesson_id}'.",
                detail=str(exc),
            ) from exc

    def list_lessons(self) -> list[dict[str, Any]]:
        """Return summary info for all ingested lessons."""
        col = self._get_collection()
        try:
            all_data = col.get(include=["metadatas"])
            if not all_data["ids"]:
                return []

            # Aggregate by lessonId
            lesson_map: dict[str, dict] = {}
            for meta in all_data["metadatas"]:
                lid = meta["lessonId"]
                if lid not in lesson_map:
                    lesson_map[lid] = {
                        "lessonId": lid,
                        "chunkCount": 0,
                        "characterCount": meta.get("characterCount", 0),
                        "wordCount": meta.get("wordCount", 0),
                        "ingestedAt": meta.get("ingestedAt", ""),
                    }
                lesson_map[lid]["chunkCount"] += 1

            return sorted(lesson_map.values(), key=lambda x: x["ingestedAt"], reverse=True)
        except Exception as exc:
            raise VectorDBError(
                message="Failed to list lessons.",
                detail=str(exc),
            ) from exc

    def get_lesson_info(self, lesson_id: str) -> dict[str, Any] | None:
        col = self._get_collection()
        try:
            result = col.get(where={"lessonId": lesson_id}, include=["metadatas"], limit=1)
            if not result["ids"]:
                return None
            meta = result["metadatas"][0]
            count = self._count_lesson_chunks(lesson_id)
            return {
                "lessonId": lesson_id,
                "chunkCount": count,
                "characterCount": meta.get("characterCount", 0),
                "wordCount": meta.get("wordCount", 0),
                "ingestedAt": meta.get("ingestedAt", ""),
            }
        except Exception as exc:
            raise VectorDBError(message="Failed to get lesson info.", detail=str(exc)) from exc

    def _count_lesson_chunks(self, lesson_id: str) -> int:
        col = self._get_collection()
        result = col.get(where={"lessonId": lesson_id}, include=[])
        return len(result["ids"])

    def health_check(self) -> bool:
        try:
            col = self._get_collection()
            col.count()
            return True
        except Exception:
            return False


# Singleton instance
vector_store = VectorStore()
