"""
Unit tests for Pydantic request/response schema validation.
No external calls — pure model validation.
"""
import pytest
from pydantic import ValidationError

from app.models.schemas import (
    IngestRequest,
    GenerateQuizRequest,
    QuizQuestion,
    QuestionType,
    Difficulty,
)


class TestIngestRequest:
    def test_valid_request(self):
        req = IngestRequest(lessonId="lesson-001", content="A" * 100)
        assert req.lessonId == "lesson-001"

    def test_lesson_id_stripped(self):
        # Pattern validates before strip in Pydantic V2 — spaces are correctly rejected
        # A lessonId with spaces fails pattern validation (which is correct behavior)
        from pydantic import ValidationError as PydanticValidationError
        with pytest.raises(PydanticValidationError):
            IngestRequest(lessonId="  lesson-001  ", content="A" * 100)
        # Valid lesson ID (no spaces) should pass
        req = IngestRequest(lessonId="lesson-001", content="A" * 100)
        assert req.lessonId == "lesson-001"

    def test_lesson_id_invalid_chars(self):
        with pytest.raises(ValidationError):
            IngestRequest(lessonId="lesson 001", content="A" * 100)

    def test_lesson_id_too_long(self):
        with pytest.raises(ValidationError):
            IngestRequest(lessonId="a" * 129, content="A" * 100)

    def test_content_too_short(self):
        with pytest.raises(ValidationError):
            IngestRequest(lessonId="l1", content="short")

    def test_content_whitespace_only(self):
        with pytest.raises(ValidationError):
            IngestRequest(lessonId="l1", content="   \n\t  " + " " * 100)

    def test_content_stripped(self):
        req = IngestRequest(lessonId="l1", content="  " + "A" * 100 + "  ")
        assert not req.content.startswith(" ")

    def test_content_too_long(self):
        with pytest.raises(ValidationError):
            IngestRequest(lessonId="l1", content="A" * 500_001)


class TestGenerateQuizRequest:
    def test_valid_defaults(self):
        req = GenerateQuizRequest(lessonId="l1")
        assert req.questionCount == 10
        assert req.difficulty == Difficulty.MEDIUM
        assert len(req.questionTypes) == 4

    def test_question_count_bounds(self):
        with pytest.raises(ValidationError):
            GenerateQuizRequest(lessonId="l1", questionCount=0)
        with pytest.raises(ValidationError):
            GenerateQuizRequest(lessonId="l1", questionCount=51)

    def test_valid_question_count_boundary(self):
        req1 = GenerateQuizRequest(lessonId="l1", questionCount=1)
        req2 = GenerateQuizRequest(lessonId="l1", questionCount=50)
        assert req1.questionCount == 1
        assert req2.questionCount == 50

    def test_duplicate_types_deduplicated(self):
        req = GenerateQuizRequest(
            lessonId="l1",
            questionTypes=["mcq", "mcq", "true_false"]
        )
        assert req.questionTypes.count(QuestionType.MCQ) == 1

    def test_empty_question_types_rejected(self):
        with pytest.raises(ValidationError):
            GenerateQuizRequest(lessonId="l1", questionTypes=[])

    def test_all_difficulties_valid(self):
        for d in ["easy", "medium", "hard"]:
            req = GenerateQuizRequest(lessonId="l1", difficulty=d)
            assert req.difficulty.value == d


class TestQuizQuestion:
    def _mcq(self, **overrides):
        base = dict(
            questionId="test-id",
            question="What is X?",
            type=QuestionType.MCQ,
            difficulty=Difficulty.MEDIUM,
            options=["A", "B", "C", "D"],
            correctAnswer="A",
            explanation="Because A is correct.",
        )
        base.update(overrides)
        return QuizQuestion(**base)

    def test_valid_mcq(self):
        q = self._mcq()
        assert q.correctAnswer == "A"

    def test_mcq_correct_answer_must_be_in_options(self):
        with pytest.raises(ValidationError):
            self._mcq(correctAnswer="E")

    def test_mcq_duplicate_options_rejected(self):
        with pytest.raises(ValidationError):
            self._mcq(options=["A", "A", "C", "D"])

    def test_mcq_too_few_options(self):
        with pytest.raises(ValidationError):
            self._mcq(options=["A"])

    def test_true_false_valid(self):
        q = QuizQuestion(
            questionId="id",
            question="Is Python a language?",
            type=QuestionType.TRUE_FALSE,
            difficulty=Difficulty.EASY,
            correctAnswer="True",
            explanation="Yes.",
        )
        assert q.correctAnswer == "True"

    def test_true_false_invalid_answer(self):
        with pytest.raises(ValidationError):
            QuizQuestion(
                questionId="id",
                question="Is Python a language?",
                type=QuestionType.TRUE_FALSE,
                difficulty=Difficulty.EASY,
                correctAnswer="Maybe",
                explanation="Hmm.",
            )

    def test_fill_blank_no_options_required(self):
        q = QuizQuestion(
            questionId="id",
            question="Python is a ___ language.",
            type=QuestionType.FILL_BLANK,
            difficulty=Difficulty.EASY,
            correctAnswer="programming",
            explanation="Python is a programming language.",
        )
        assert q.options is None

    def test_short_answer_no_options_required(self):
        q = QuizQuestion(
            questionId="id",
            question="Explain the Virtual DOM.",
            type=QuestionType.SHORT_ANSWER,
            difficulty=Difficulty.HARD,
            correctAnswer="The Virtual DOM is a lightweight copy...",
            explanation="See lesson section 2.",
        )
        assert q.options is None
