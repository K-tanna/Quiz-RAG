from __future__ import annotations

from enum import Enum
from typing import Annotated

from pydantic import BaseModel, Field, field_validator, model_validator


# ── Enums ────────────────────────────────────────────────────────────────────

class QuestionType(str, Enum):
    MCQ = "mcq"
    TRUE_FALSE = "true_false"
    FILL_BLANK = "fill_blank"
    SHORT_ANSWER = "short_answer"


class Difficulty(str, Enum):
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


# ── Ingest ───────────────────────────────────────────────────────────────────

class IngestRequest(BaseModel):
    lessonId: Annotated[str, Field(
        min_length=1,
        max_length=128,
        pattern=r"^[a-zA-Z0-9_\-]+$",
        description="Unique identifier for the lesson.",
        examples=["lesson-001"],
    )]
    content: Annotated[str, Field(
        min_length=50,
        max_length=500_000,
        description="Full lesson transcript text.",
    )]

    @field_validator("lessonId")
    @classmethod
    def strip_lesson_id(cls, v: str) -> str:
        return v.strip()

    @field_validator("content")
    @classmethod
    def strip_content(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("content must not be blank or whitespace-only")
        return stripped


class IngestResponse(BaseModel):
    lessonId: str
    chunkCount: int
    message: str
    characterCount: int
    wordCount: int


# ── Quiz generation ───────────────────────────────────────────────────────────

class GenerateQuizRequest(BaseModel):
    lessonId: Annotated[str, Field(
        min_length=1,
        max_length=128,
        pattern=r"^[a-zA-Z0-9_\-]+$",
    )]
    questionCount: Annotated[int, Field(ge=1, le=50, default=10)]
    difficulty: Difficulty = Difficulty.MEDIUM
    questionTypes: Annotated[
        list[QuestionType],
        Field(min_length=1, max_length=4),
    ] = [QuestionType.MCQ, QuestionType.TRUE_FALSE, QuestionType.FILL_BLANK, QuestionType.SHORT_ANSWER]

    @field_validator("questionTypes")
    @classmethod
    def deduplicate_types(cls, v: list[QuestionType]) -> list[QuestionType]:
        seen, result = set(), []
        for t in v:
            if t not in seen:
                seen.add(t)
                result.append(t)
        return result

    @model_validator(mode="after")
    def validate_count_vs_types(self) -> "GenerateQuizRequest":
        # Soft cap: warn implicitly — hard cap is 50
        return self


# ── Question / Answer models ──────────────────────────────────────────────────

class MCQOption(BaseModel):
    """Single option for an MCQ question."""
    label: str    # "A", "B", "C", "D"
    text: str


class QuizQuestion(BaseModel):
    questionId: str
    question: str
    type: QuestionType
    difficulty: Difficulty
    options: list[str] | None = None       # MCQ only, 4 distinct strings
    correctAnswer: str
    explanation: str
    bloomsLevel: str | None = None         # bonus

    @model_validator(mode="after")
    def validate_mcq_options(self) -> "QuizQuestion":
        if self.type == QuestionType.MCQ:
            if not self.options or len(self.options) < 2:
                raise ValueError("MCQ questions must have at least 2 options")
            if len(set(self.options)) != len(self.options):
                raise ValueError("MCQ options must be unique")
            if self.correctAnswer not in self.options:
                raise ValueError("MCQ correctAnswer must be one of the options")
        if self.type == QuestionType.TRUE_FALSE:
            if self.correctAnswer not in ("True", "False"):
                raise ValueError("true_false correctAnswer must be 'True' or 'False'")
        return self


class GenerateQuizResponse(BaseModel):
    lessonId: str
    difficulty: Difficulty
    questionCount: int
    questionTypes: list[QuestionType]
    questions: list[QuizQuestion]
    retrievedChunks: int
    generationTimeMs: int


# ── Lesson management ─────────────────────────────────────────────────────────

class LessonInfo(BaseModel):
    lessonId: str
    chunkCount: int
    characterCount: int
    wordCount: int
    ingestedAt: str


class ListLessonsResponse(BaseModel):
    lessons: list[LessonInfo]
    total: int


class DeleteLessonResponse(BaseModel):
    lessonId: str
    message: str


# ── Health ────────────────────────────────────────────────────────────────────

class HealthResponse(BaseModel):
    status: str
    version: str
    environment: str
    services: dict[str, str]


# ── Error ─────────────────────────────────────────────────────────────────────

class ErrorResponse(BaseModel):
    error: str
    errorCode: str
    detail: str | None = None
    requestId: str | None = None
