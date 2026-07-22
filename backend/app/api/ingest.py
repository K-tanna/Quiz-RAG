import io
import re
import time
from datetime import datetime, timezone

from fastapi import APIRouter, File, Form, UploadFile, status

from app.core.exceptions import (
    DuplicateLessonError,
    EmptyTranscriptError,
    IngestionError,
    TranscriptTooShortError,
)
from app.core.logging import logger
from app.models.schemas import IngestRequest, IngestResponse
from app.services.chunker import chunk_text
from app.services.embedder import embed_texts
from app.services.vector_store import vector_store

router = APIRouter()

MINIMUM_TRANSCRIPT_LENGTH = 100  # chars
MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB
ALLOWED_EXTENSIONS = {".txt", ".pdf", ".docx"}


# ── File text extraction helpers ──────────────────────────────────────────────

def _extract_txt(data: bytes) -> str:
    for enc in ("utf-8", "utf-16", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    raise IngestionError(message="Could not decode text file.", detail="Try saving as UTF-8.")


def _extract_pdf(data: bytes) -> str:
    try:
        import pypdf
        reader = pypdf.PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise IngestionError(
                message="PDF is encrypted/password-protected.",
                detail="Please provide an unencrypted PDF.",
            )
        pages = [page.extract_text() or "" for page in reader.pages]
        text = "\n\n".join(p.strip() for p in pages if p.strip())
        if not text:
            raise IngestionError(
                message="Could not extract text from PDF.",
                detail="The PDF may be scanned/image-based. Please provide a text-based PDF or paste the content manually.",
            )
        return text
    except IngestionError:
        raise
    except Exception as exc:
        raise IngestionError(message="Failed to parse PDF.", detail=str(exc)) from exc


def _extract_docx(data: bytes) -> str:
    try:
        import docx
        doc = docx.Document(io.BytesIO(data))
        paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        # Also extract tables
        for table in doc.tables:
            for row in table.rows:
                row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                if row_text:
                    paragraphs.append(row_text)
        text = "\n\n".join(paragraphs)
        if not text:
            raise IngestionError(
                message="DOCX file appears to be empty.",
                detail="No text paragraphs found in the document.",
            )
        return text
    except IngestionError:
        raise
    except Exception as exc:
        raise IngestionError(message="Failed to parse DOCX.", detail=str(exc)) from exc


def _extract_text_from_file(filename: str, data: bytes) -> str:
    """Route to the right extractor based on file extension."""
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise IngestionError(
            message=f"Unsupported file type '{ext}'.",
            detail=f"Allowed types: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )
    if ext == ".txt":
        return _clean_extracted_text(_extract_txt(data))
    if ext == ".pdf":
        return _clean_extracted_text(_extract_pdf(data))
    if ext == ".docx":
        return _clean_extracted_text(_extract_docx(data))
    raise IngestionError(message="Unknown file type.", detail=None)


def _clean_extracted_text(text: str) -> str:
    """
    Clean raw extracted text to remove noise that inflates chunk count
    and wastes embedding API quota:
      - Repeated page numbers / standalone numbers on their own line
      - Excessive blank lines (3+ → 2)
      - Lines that are only punctuation, dashes, or underscores
      - Duplicate consecutive lines (headers/footers repeated per page)
      - Leading/trailing whitespace per line
    """
    lines = text.splitlines()
    cleaned = []
    prev_line = None

    for line in lines:
        line = line.strip()

        # Drop standalone page numbers (e.g. "1", "- 2 -", "Page 3")
        if re.fullmatch(r"[-–—]?\s*[Pp]age\s*\d+\s*[-–—]?", line):
            continue
        if re.fullmatch(r"[-–—\s]*\d{1,4}[-–—\s]*", line):
            continue

        # Drop lines that are purely decorative (dashes, underscores, dots)
        if re.fullmatch(r"[=\-_\.\*~]{3,}", line):
            continue

        # Drop duplicate consecutive lines (repeated headers/footers)
        if line and line == prev_line:
            continue

        cleaned.append(line)
        if line:
            prev_line = line

    # Collapse 3+ consecutive blank lines into 2
    result = re.sub(r"\n{3,}", "\n\n", "\n".join(cleaned))
    return result.strip()


@router.post(
    "/ingest",
    response_model=IngestResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Ingest a lesson transcript",
    description=(
        "Chunks the transcript, generates embeddings via Gemini, "
        "and stores everything in ChromaDB. Returns chunk count and metadata."
    ),
)
async def ingest_lesson(request: IngestRequest) -> IngestResponse:
    t0 = time.perf_counter()
    lesson_id = request.lessonId
    content = request.content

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
    "/ingest/file",
    response_model=IngestResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Ingest a lesson from an uploaded file",
    description=(
        "Upload a .txt, .pdf, or .docx file. "
        "Text is extracted automatically, then chunked, embedded, and stored."
    ),
)
async def ingest_lesson_file(
    lessonId: str = Form(..., min_length=1, max_length=128, pattern=r"^[a-zA-Z0-9_\-]+$"),
    file: UploadFile = File(...),
) -> IngestResponse:
    t0 = time.perf_counter()

    # ── File validation ───────────────────────────────────────────────────
    filename = file.filename or "upload"
    data = await file.read()

    if len(data) == 0:
        raise IngestionError(message="Uploaded file is empty.", detail=None)

    if len(data) > MAX_FILE_SIZE_BYTES:
        raise IngestionError(
            message=f"File too large ({len(data) // 1024 // 1024} MB). Maximum is 10 MB.",
            detail=None,
        )

    logger.info("file_ingest_start", lesson_id=lessonId, filename=filename, size_bytes=len(data))

    # ── Extract text ──────────────────────────────────────────────────────
    content = _extract_text_from_file(filename, data)
    content = content.strip()

    if not content:
        raise EmptyTranscriptError()

    if len(content) < MINIMUM_TRANSCRIPT_LENGTH:
        raise TranscriptTooShortError(len(content), MINIMUM_TRANSCRIPT_LENGTH)

    # ── Duplicate check ───────────────────────────────────────────────────
    if vector_store.lesson_exists(lessonId):
        raise DuplicateLessonError(lessonId)

    # ── Chunking ──────────────────────────────────────────────────────────
    chunks = chunk_text(content)
    if not chunks:
        raise EmptyTranscriptError()

    # ── Embedding ─────────────────────────────────────────────────────────
    embeddings = await embed_texts([c.text for c in chunks])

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
        lesson_id=lessonId,
        chunks=chunks,
        embeddings=embeddings,
        lesson_meta=lesson_meta,
    )

    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    logger.info(
        "file_ingest_complete",
        lesson_id=lessonId,
        filename=filename,
        chunk_count=len(chunks),
        elapsed_ms=elapsed_ms,
    )

    return IngestResponse(
        lessonId=lessonId,
        chunkCount=len(chunks),
        message=f"'{filename}' ingested as '{lessonId}' in {elapsed_ms}ms.",
        characterCount=len(content),
        wordCount=word_count,
    )
