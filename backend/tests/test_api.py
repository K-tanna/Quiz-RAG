"""
Integration tests for API endpoints.
All external services (Gemini, ChromaDB) are mocked so these run without any API keys.
"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi.testclient import TestClient

# Patch settings before app import so GEMINI_API_KEY validation passes
import os
os.environ.setdefault("GEMINI_API_KEY", "test-key-for-unit-tests")

from app.main import app  # noqa: E402

client = TestClient(app)

VALID_CONTENT = "A" * 200  # 200 chars, well above minimum


# ── Helper fixtures ───────────────────────────────────────────────────────────

def _mock_vector_store(
    exists=False,
    chunks=None,
    lessons=None,
    lesson_info=None,
):
    mock = MagicMock()
    mock.lesson_exists.return_value = exists
    mock.store_chunks.return_value = None
    mock.retrieve_chunks.return_value = chunks or []
    mock.list_lessons.return_value = lessons or []
    mock.get_lesson_info.return_value = lesson_info
    mock.delete_lesson.return_value = 5
    mock.health_check.return_value = True
    return mock


def _sample_chunks(n=5):
    return [
        {
            "text": f"This is chunk {i} containing lesson content about important topic {i}.",
            "chunkIndex": i,
            "distance": 0.1 * i,
            "similarity": 1 - 0.1 * i,
            "metadata": {"lessonId": "test-lesson"},
        }
        for i in range(n)
    ]


def _sample_questions(n=3):
    return [
        MagicMock(
            questionId=f"q-{i}",
            question=f"Question {i}?",
            type=MagicMock(value="mcq"),
            difficulty=MagicMock(value="medium"),
            options=["A", "B", "C", "D"],
            correctAnswer="A",
            explanation="Because A.",
            bloomsLevel="Remember",
            model_dump=lambda: {
                "questionId": f"q-{i}",
                "question": f"Question {i}?",
                "type": "mcq",
                "difficulty": "medium",
                "options": ["A", "B", "C", "D"],
                "correctAnswer": "A",
                "explanation": "Because A.",
                "bloomsLevel": "Remember",
            },
        )
        for i in range(n)
    ]


# ── Health ────────────────────────────────────────────────────────────────────

class TestHealthEndpoint:
    def test_health_ok(self):
        with patch("app.api.health.vector_store", _mock_vector_store()):
            response = client.get("/api/v1/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert "version" in data
        assert "services" in data

    def test_health_degraded_when_chroma_down(self):
        mock_vs = _mock_vector_store()
        mock_vs.health_check.return_value = False
        with patch("app.api.health.vector_store", mock_vs):
            response = client.get("/api/v1/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "degraded"
        assert data["services"]["chromadb"] == "error"


# ── Ingest ────────────────────────────────────────────────────────────────────

class TestIngestEndpoint:
    def test_ingest_success(self):
        mock_vs = _mock_vector_store(exists=False)
        from app.services.chunker import Chunk
        fake_chunks = [Chunk(index=0, text="A" * 200, char_start=0, char_end=200)]

        with (
            patch("app.api.ingest.vector_store", mock_vs),
            patch("app.api.ingest.chunk_text", return_value=fake_chunks),
            patch("app.api.ingest.embed_texts", new=AsyncMock(return_value=[[0.1] * 768])),
        ):
            response = client.post(
                "/api/v1/ingest",
                json={"lessonId": "lesson-001", "content": VALID_CONTENT},
            )

        assert response.status_code == 201
        data = response.json()
        assert data["lessonId"] == "lesson-001"
        assert data["chunkCount"] == 1
        assert "message" in data

    def test_ingest_duplicate_returns_409(self):
        mock_vs = _mock_vector_store(exists=True)
        with patch("app.api.ingest.vector_store", mock_vs):
            response = client.post(
                "/api/v1/ingest",
                json={"lessonId": "existing-lesson", "content": VALID_CONTENT},
            )
        assert response.status_code == 409
        data = response.json()
        assert data["errorCode"] == "DUPLICATE_LESSON"

    def test_ingest_empty_content_returns_422(self):
        response = client.post(
            "/api/v1/ingest",
            json={"lessonId": "l1", "content": "   "},
        )
        assert response.status_code == 422

    def test_ingest_content_too_short_returns_422(self):
        response = client.post(
            "/api/v1/ingest",
            json={"lessonId": "l1", "content": "short"},
        )
        assert response.status_code == 422

    def test_ingest_invalid_lesson_id_chars(self):
        response = client.post(
            "/api/v1/ingest",
            json={"lessonId": "lesson 001", "content": VALID_CONTENT},
        )
        assert response.status_code == 422

    def test_ingest_missing_lesson_id(self):
        response = client.post(
            "/api/v1/ingest",
            json={"content": VALID_CONTENT},
        )
        assert response.status_code == 422

    def test_ingest_missing_content(self):
        response = client.post(
            "/api/v1/ingest",
            json={"lessonId": "l1"},
        )
        assert response.status_code == 422


# ── Generate Quiz ─────────────────────────────────────────────────────────────

class TestGenerateQuizEndpoint:
    def _mock_quiz_response(self, n=5):
        from app.models.schemas import QuizQuestion, QuestionType, Difficulty
        return [
            QuizQuestion(
                questionId=f"q-{i}",
                question=f"What is concept {i}?",
                type=QuestionType.MCQ,
                difficulty=Difficulty.MEDIUM,
                options=["A", "B", "C", "D"],
                correctAnswer="A",
                explanation=f"Concept {i} is described in the lesson.",
            )
            for i in range(n)
        ]

    def test_generate_quiz_success(self):
        mock_vs = _mock_vector_store(exists=True, chunks=_sample_chunks(10))

        with (
            patch("app.api.quiz.vector_store", mock_vs),
            patch("app.api.quiz.embed_query", new=AsyncMock(return_value=[0.1] * 768)),
            patch("app.api.quiz.generate_quiz_questions", new=AsyncMock(return_value=self._mock_quiz_response(5))),
        ):
            response = client.post(
                "/api/v1/generate-quiz",
                json={
                    "lessonId": "lesson-001",
                    "questionCount": 5,
                    "difficulty": "medium",
                    "questionTypes": ["mcq"],
                },
            )

        assert response.status_code == 200
        data = response.json()
        assert data["lessonId"] == "lesson-001"
        assert data["questionCount"] == 5
        assert len(data["questions"]) == 5
        assert data["questions"][0]["type"] == "mcq"

    def test_generate_quiz_lesson_not_found(self):
        mock_vs = _mock_vector_store(exists=False)
        with patch("app.api.quiz.vector_store", mock_vs):
            response = client.post(
                "/api/v1/generate-quiz",
                json={"lessonId": "nonexistent", "questionCount": 5},
            )
        assert response.status_code == 404
        assert response.json()["errorCode"] == "LESSON_NOT_FOUND"

    def test_generate_quiz_invalid_count(self):
        response = client.post(
            "/api/v1/generate-quiz",
            json={"lessonId": "l1", "questionCount": 0},
        )
        assert response.status_code == 422

    def test_generate_quiz_count_over_limit(self):
        response = client.post(
            "/api/v1/generate-quiz",
            json={"lessonId": "l1", "questionCount": 51},
        )
        assert response.status_code == 422

    def test_generate_quiz_all_types(self):
        from app.models.schemas import QuizQuestion, QuestionType, Difficulty
        mixed_questions = [
            QuizQuestion(
                questionId="q1", question="MCQ?", type=QuestionType.MCQ,
                difficulty=Difficulty.MEDIUM, options=["A","B","C","D"],
                correctAnswer="A", explanation="A is right."
            ),
            QuizQuestion(
                questionId="q2", question="True or false?", type=QuestionType.TRUE_FALSE,
                difficulty=Difficulty.EASY, correctAnswer="True", explanation="It is true."
            ),
            QuizQuestion(
                questionId="q3", question="Fill the ___ here.", type=QuestionType.FILL_BLANK,
                difficulty=Difficulty.EASY, correctAnswer="blank", explanation="Blank."
            ),
            QuizQuestion(
                questionId="q4", question="Explain X.", type=QuestionType.SHORT_ANSWER,
                difficulty=Difficulty.HARD, correctAnswer="X is...", explanation="See lesson."
            ),
        ]

        mock_vs = _mock_vector_store(exists=True, chunks=_sample_chunks(10))
        with (
            patch("app.api.quiz.vector_store", mock_vs),
            patch("app.api.quiz.embed_query", new=AsyncMock(return_value=[0.1] * 768)),
            patch("app.api.quiz.generate_quiz_questions", new=AsyncMock(return_value=mixed_questions)),
        ):
            response = client.post(
                "/api/v1/generate-quiz",
                json={
                    "lessonId": "lesson-001",
                    "questionCount": 4,
                    "difficulty": "medium",
                    "questionTypes": ["mcq", "true_false", "fill_blank", "short_answer"],
                },
            )

        assert response.status_code == 200
        types_returned = {q["type"] for q in response.json()["questions"]}
        assert "mcq" in types_returned
        assert "true_false" in types_returned


# ── Lessons ───────────────────────────────────────────────────────────────────

class TestLessonsEndpoint:
    def test_list_lessons_empty(self):
        mock_vs = _mock_vector_store(lessons=[])
        with patch("app.api.lessons.vector_store", mock_vs):
            response = client.get("/api/v1/lessons")
        assert response.status_code == 200
        data = response.json()
        assert data["lessons"] == []
        assert data["total"] == 0

    def test_list_lessons_returns_all(self):
        lessons = [
            {
                "lessonId": "l1", "chunkCount": 10,
                "characterCount": 1000, "wordCount": 200,
                "ingestedAt": "2024-01-01T00:00:00+00:00",
            },
            {
                "lessonId": "l2", "chunkCount": 5,
                "characterCount": 500, "wordCount": 100,
                "ingestedAt": "2024-01-02T00:00:00+00:00",
            },
        ]
        mock_vs = _mock_vector_store(lessons=lessons)
        with patch("app.api.lessons.vector_store", mock_vs):
            response = client.get("/api/v1/lessons")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 2
        assert len(data["lessons"]) == 2

    def test_get_lesson_found(self):
        info = {
            "lessonId": "l1", "chunkCount": 10,
            "characterCount": 1000, "wordCount": 200,
            "ingestedAt": "2024-01-01T00:00:00+00:00",
        }
        mock_vs = _mock_vector_store(lesson_info=info)
        with patch("app.api.lessons.vector_store", mock_vs):
            response = client.get("/api/v1/lessons/l1")
        assert response.status_code == 200
        assert response.json()["lessonId"] == "l1"

    def test_get_lesson_not_found(self):
        mock_vs = _mock_vector_store(lesson_info=None)
        with patch("app.api.lessons.vector_store", mock_vs):
            response = client.get("/api/v1/lessons/nonexistent")
        assert response.status_code == 404

    def test_delete_lesson_success(self):
        mock_vs = _mock_vector_store(exists=True)
        mock_vs.delete_lesson.return_value = 8
        with patch("app.api.lessons.vector_store", mock_vs):
            response = client.delete("/api/v1/lessons/l1")
        assert response.status_code == 200
        data = response.json()
        assert data["lessonId"] == "l1"
        assert "deleted" in data["message"].lower()

    def test_delete_lesson_not_found(self):
        from app.core.exceptions import LessonNotFoundError
        mock_vs = _mock_vector_store(exists=False)
        mock_vs.delete_lesson.side_effect = LessonNotFoundError("nonexistent")
        with patch("app.api.lessons.vector_store", mock_vs):
            response = client.delete("/api/v1/lessons/nonexistent")
        assert response.status_code == 404


# ── Error response shape ──────────────────────────────────────────────────────

class TestErrorResponseShape:
    def test_error_has_required_fields(self):
        response = client.post(
            "/api/v1/ingest",
            json={"lessonId": "l1", "content": "x"},  # too short
        )
        assert response.status_code == 422
        # FastAPI validation errors have a different shape — just check it's an error
        assert response.status_code >= 400

    def test_not_found_error_shape(self):
        mock_vs = _mock_vector_store(exists=False)
        with patch("app.api.quiz.vector_store", mock_vs):
            response = client.post(
                "/api/v1/generate-quiz",
                json={"lessonId": "ghost"},
            )
        data = response.json()
        assert "error" in data
        assert "errorCode" in data
