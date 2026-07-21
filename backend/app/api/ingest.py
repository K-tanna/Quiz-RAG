import time
import re
from datetime import datetime, timezone

from fastapi import APIRouter, File, Form, UploadFile, status

from app.core.exceptions import DuplicateLessonError, EmptyTranscriptError, TranscriptTooShortError
from app.core.logging import logger
from app.models.schemas import IngestRequest, IngestResponse
from app.services.chunker import chunk_text
from app.services.embedder import embed_texts
from app.services.vector_store import vector_store

router = APIRouter()

MINIMUM_TRANSCRIPT_LENGTH = 100  # chars


async def _process_and_store_ingestion(lesson_id: str, content: str) -> IngestResponse:
    t0 = time.perf_counter()
    logger.info("ingest_start", lesson_id=lesson_id, content_length=len(content))

    # ── Validation ────────────────────────────────────────────────────────
    if not content.strip():
        raise EmptyTranscriptError()

    if len(content.strip()) < MINIMUM_TRANSCRIPT_LENGTH:
        raise TranscriptTooShortError(len(content.strip()), MINIMUM_TRANSCRIPT_LENGTH)

    # ── Duplicate check ───────────────────────────────────────────────────
    if vector_store.lesson_exists(lesson_id):
        raise DuplicateLessonError(lesson_id)

    # ── Chunking ──────────────────────────────────────────────────────────
    chunks = chunk_text(content)
    if not chunks:
        raise EmptyTranscriptError()

    logger.info("chunking_done", lesson_id=lesson_id, chunk_count=len(chunks))

    # ── Embedding ─────────────────────────────────────────────────────────
    chunk_texts_list = [c.text for c in chunks]
    embeddings = await embed_texts(chunk_texts_list)

    if len(embeddings) != len(chunks):
        from app.core.exceptions import EmbeddingError
        raise EmbeddingError(
            message="Embedding count mismatch.",
            detail=f"Expected {len(chunks)}, got {len(embeddings)}",
        )

    # ── Store ─────────────────────────────────────────────────────────────
    word_count = len(content.split())
    lesson_meta = {
        "ingestedAt": datetime.now(timezone.utc).isoformat(),
        "characterCount": len(content),
        "wordCount": word_count,
    }

    vector_store.store_chunks(
        lesson_id=lesson_id,
        chunks=chunks,
        embeddings=embeddings,
        lesson_meta=lesson_meta,
    )

    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    logger.info(
        "ingest_complete",
        lesson_id=lesson_id,
        chunk_count=len(chunks),
        elapsed_ms=elapsed_ms,
    )

    return IngestResponse(
        lessonId=lesson_id,
        chunkCount=len(chunks),
        message=f"Lesson '{lesson_id}' ingested successfully in {elapsed_ms}ms.",
        characterCount=len(content),
        wordCount=word_count,
    )


@router.post(
    "/ingest",
    response_model=IngestResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Ingest a lesson transcript from JSON payload",
    description=(
        "Chunks the transcript, generates embeddings via Gemini, "
        "and stores everything in ChromaDB. Returns chunk count and metadata."
    ),
)
async def ingest_lesson(request: IngestRequest) -> IngestResponse:
    return await _process_and_store_ingestion(request.lessonId, request.content)


@router.post(
    "/ingest/file",
    response_model=IngestResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Ingest a lesson transcript file",
    description="Upload a transcript file (.txt, .md, .pdf, .vtt, .srt, .json, etc.) for automatic ingestion.",
)
async def ingest_lesson_file(
    file: UploadFile = File(...),
    lessonId: str | None = Form(None),
) -> IngestResponse:
    raw_bytes = await file.read()
    filename = file.filename or "uploaded-lesson"

    if filename.lower().endswith(".pdf"):
        import io
        from pypdf import PdfReader
        try:
            reader = PdfReader(io.BytesIO(raw_bytes))
            pages = [page.extract_text() for page in reader.pages if page.extract_text()]
            content = "\n\n".join(pages)
        except Exception as exc:
            logger.error("pdf_extraction_failed", error=str(exc))
            raise EmptyTranscriptError()
    else:
        try:
            content = raw_bytes.decode("utf-8")
        except UnicodeDecodeError:
            content = raw_bytes.decode("latin-1", errors="replace")

    if not lessonId or not lessonId.strip():
        # Derive sanitized lesson ID from filename
        filename_without_ext = filename.rsplit(".", 1)[0]
        sanitized_id = re.sub(r"[^a-zA-Z0-9_\-]", "-", filename_without_ext).strip("-")
        lessonId = sanitized_id or "uploaded-lesson"

    return await _process_and_store_ingestion(lessonId.strip(), content)

