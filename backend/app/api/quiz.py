import time

from fastapi import APIRouter, status

from app.core.config import settings
from app.core.exceptions import InsufficientChunksError, LessonNotFoundError
from app.core.logging import logger
from app.models.schemas import GenerateQuizRequest, GenerateQuizResponse
from app.services.embedder import embed_query
from app.services.quiz_generator import generate_quiz_questions
from app.services.vector_store import vector_store

router = APIRouter()

# Query used for retrieval — we request the full lesson context
_RETRIEVAL_QUERY = (
    "Generate comprehensive quiz questions covering the key concepts, "
    "definitions, examples, and important facts from this lesson."
)


@router.post(
    "/generate-quiz",
    response_model=GenerateQuizResponse,
    status_code=status.HTTP_200_OK,
    summary="Generate a quiz from an ingested lesson",
    description=(
        "Retrieves relevant chunks from the vector DB for the given lessonId, "
        "then uses Gemini to generate structured quiz questions."
    ),
)
async def generate_quiz(request: GenerateQuizRequest) -> GenerateQuizResponse:
    t0 = time.perf_counter()
    lesson_id = request.lessonId

    logger.info(
        "quiz_generation_start",
        lesson_id=lesson_id,
        question_count=request.questionCount,
        difficulty=request.difficulty,
        types=[t.value for t in request.questionTypes],
    )

    # ── Verify lesson exists ───────────────────────────────────────────────
    if not vector_store.lesson_exists(lesson_id):
        raise LessonNotFoundError(lesson_id)

    # ── Embed retrieval query ──────────────────────────────────────────────
    query_embedding = await embed_query(_RETRIEVAL_QUERY)

    # ── Retrieve chunks ────────────────────────────────────────────────────
    # Fetch more chunks than questionCount to give the LLM rich context.
    # Rule of thumb: 2× questions or MAX_CONTEXT_CHUNKS, whichever is smaller.
    n_retrieve = min(
        max(request.questionCount * 2, 10),
        settings.MAX_CONTEXT_CHUNKS,
    )

    chunks = vector_store.retrieve_chunks(
        lesson_id=lesson_id,
        query_embedding=query_embedding,
        n_results=n_retrieve,
    )

    if not chunks:
        raise InsufficientChunksError(found=0, requested=request.questionCount)

    # Sort chunks by their original position for narrative coherence
    chunks.sort(key=lambda c: c["chunkIndex"])

    logger.info(
        "chunks_for_generation",
        lesson_id=lesson_id,
        retrieved=len(chunks),
        avg_similarity=round(sum(c["similarity"] for c in chunks) / len(chunks), 4),
    )

    # ── Generate quiz ──────────────────────────────────────────────────────
    questions = await generate_quiz_questions(chunks, request)

    # Trim to requested count (LLM may over-generate)
    questions = questions[: request.questionCount]

    elapsed_ms = int((time.perf_counter() - t0) * 1000)

    logger.info(
        "quiz_generation_complete",
        lesson_id=lesson_id,
        question_count=len(questions),
        elapsed_ms=elapsed_ms,
    )

    return GenerateQuizResponse(
        lessonId=lesson_id,
        difficulty=request.difficulty,
        questionCount=len(questions),
        questionTypes=request.questionTypes,
        questions=questions,
        retrievedChunks=len(chunks),
        generationTimeMs=elapsed_ms,
    )
