from fastapi import APIRouter, status

from app.core.logging import logger
from app.models.schemas import DeleteLessonResponse, LessonInfo, ListLessonsResponse
from app.services.vector_store import vector_store

router = APIRouter()


@router.get(
    "/lessons",
    response_model=ListLessonsResponse,
    summary="List all ingested lessons",
)
async def list_lessons() -> ListLessonsResponse:
    lessons_data = vector_store.list_lessons()
    lessons = [LessonInfo(**l) for l in lessons_data]
    return ListLessonsResponse(lessons=lessons, total=len(lessons))


@router.get(
    "/lessons/{lesson_id}",
    response_model=LessonInfo,
    summary="Get info about a specific lesson",
)
async def get_lesson(lesson_id: str) -> LessonInfo:
    from app.core.exceptions import LessonNotFoundError
    info = vector_store.get_lesson_info(lesson_id)
    if info is None:
        raise LessonNotFoundError(lesson_id)
    return LessonInfo(**info)


@router.delete(
    "/lessons/{lesson_id}",
    response_model=DeleteLessonResponse,
    summary="Delete all chunks for a lesson",
    description="Removes the lesson from the vector store. Ingest again to re-add.",
)
async def delete_lesson(lesson_id: str) -> DeleteLessonResponse:
    deleted = vector_store.delete_lesson(lesson_id)
    logger.info("api_lesson_deleted", lesson_id=lesson_id, chunks_removed=deleted)
    return DeleteLessonResponse(
        lessonId=lesson_id,
        message=f"Lesson '{lesson_id}' deleted ({deleted} chunks removed).",
    )
