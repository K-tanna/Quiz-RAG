"""
Central exception hierarchy.
Every service raises one of these; the global handler maps them to HTTP codes.
"""


class QuizRAGError(Exception):
    """Base exception for all application errors."""
    status_code: int = 500
    error_code: str = "INTERNAL_ERROR"

    def __init__(self, message: str, detail: str | None = None):
        super().__init__(message)
        self.message = message
        self.detail = detail


# ── Ingestion ────────────────────────────────────────────────────────────────

class IngestionError(QuizRAGError):
    status_code = 422
    error_code = "INGESTION_ERROR"


class EmptyTranscriptError(IngestionError):
    error_code = "EMPTY_TRANSCRIPT"

    def __init__(self):
        super().__init__(
            message="Lesson transcript is empty or contains only whitespace.",
            detail="Provide a non-empty transcript with at least 50 characters.",
        )


class TranscriptTooShortError(IngestionError):
    error_code = "TRANSCRIPT_TOO_SHORT"

    def __init__(self, length: int, minimum: int):
        super().__init__(
            message=f"Transcript too short ({length} chars). Minimum is {minimum}.",
            detail="Provide a longer transcript so meaningful chunks can be created.",
        )


class DuplicateLessonError(IngestionError):
    status_code = 409
    error_code = "DUPLICATE_LESSON"

    def __init__(self, lesson_id: str):
        super().__init__(
            message=f"Lesson '{lesson_id}' already exists.",
            detail="Use DELETE /lessons/{lessonId} first, or choose a different lessonId.",
        )


# ── Retrieval ────────────────────────────────────────────────────────────────

class LessonNotFoundError(QuizRAGError):
    status_code = 404
    error_code = "LESSON_NOT_FOUND"

    def __init__(self, lesson_id: str):
        super().__init__(
            message=f"Lesson '{lesson_id}' not found.",
            detail="Ingest the lesson first via POST /ingest.",
        )


class VectorDBError(QuizRAGError):
    status_code = 503
    error_code = "VECTOR_DB_ERROR"


class InsufficientChunksError(QuizRAGError):
    status_code = 422
    error_code = "INSUFFICIENT_CHUNKS"

    def __init__(self, found: int, requested: int):
        super().__init__(
            message=f"Not enough lesson content to generate {requested} questions (found {found} relevant chunks).",
            detail="Try reducing questionCount or providing a longer transcript.",
        )


# ── Embedding ────────────────────────────────────────────────────────────────

class EmbeddingError(QuizRAGError):
    status_code = 502
    error_code = "EMBEDDING_ERROR"


class EmbeddingRateLimitError(EmbeddingError):
    error_code = "EMBEDDING_RATE_LIMIT"

    def __init__(self):
        super().__init__(
            message="Gemini embedding API rate limit reached.",
            detail="Wait a moment and retry.",
        )


# ── LLM ──────────────────────────────────────────────────────────────────────

class LLMError(QuizRAGError):
    status_code = 502
    error_code = "LLM_ERROR"


class LLMTimeoutError(LLMError):
    error_code = "LLM_TIMEOUT"

    def __init__(self):
        super().__init__(
            message="LLM did not respond within the timeout window.",
            detail="The generation service is busy. Try again shortly.",
        )


class LLMResponseParseError(LLMError):
    status_code = 502
    error_code = "LLM_PARSE_ERROR"

    def __init__(self, raw: str):
        super().__init__(
            message="LLM returned a response that could not be parsed as valid JSON.",
            detail=f"Raw response (truncated): {raw[:300]}",
        )


class LLMRateLimitError(LLMError):
    error_code = "LLM_RATE_LIMIT"

    def __init__(self):
        super().__init__(
            message="Gemini API rate limit reached.",
            detail="Wait a moment and retry.",
        )


class InvalidQuizOutputError(LLMError):
    error_code = "INVALID_QUIZ_OUTPUT"

    def __init__(self, reason: str):
        super().__init__(
            message=f"LLM returned a quiz with structural problems: {reason}",
            detail="The system retried but could not obtain a valid quiz. Try again.",
        )


# ── Validation ───────────────────────────────────────────────────────────────

class ValidationError(QuizRAGError):
    status_code = 422
    error_code = "VALIDATION_ERROR"
