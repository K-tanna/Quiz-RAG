"""
Unit tests for quiz_generator helpers.
Tests JSON extraction and question validation without any LLM calls.
"""
import pytest

from app.models.schemas import Difficulty, GenerateQuizRequest, QuestionType
from app.services.quiz_generator import _extract_json, _validate_and_clean_questions


class TestExtractJson:
    def test_clean_array(self):
        raw = '[{"a": 1}]'
        assert _extract_json(raw) == '[{"a": 1}]'

    def test_strips_json_fence(self):
        raw = '```json\n[{"a": 1}]\n```'
        result = _extract_json(raw)
        assert result.startswith("[")
        assert result.endswith("]")

    def test_strips_plain_fence(self):
        raw = '```\n[{"a": 1}]\n```'
        result = _extract_json(raw)
        assert result.startswith("[")

    def test_finds_array_in_mixed_text(self):
        raw = 'Here is the quiz:\n[{"q": "test"}]\nEnd.'
        result = _extract_json(raw)
        assert result.startswith("[")
        assert result.endswith("]")

    def test_returns_raw_if_no_array_found(self):
        raw = "No array here at all."
        result = _extract_json(raw)
        assert result == raw


class TestValidateAndCleanQuestions:
    def _make_request(self, types=None):
        return GenerateQuizRequest(
            lessonId="test",
            questionCount=5,
            difficulty="medium",
            questionTypes=types or ["mcq", "true_false", "fill_blank", "short_answer"],
        )

    def test_valid_mcq(self):
        raw = [{
            "question": "What is Python?",
            "type": "mcq",
            "difficulty": "medium",
            "options": ["A language", "A database", "A framework", "A tool"],
            "correctAnswer": "A language",
            "explanation": "Python is a programming language.",
            "bloomsLevel": "Remember",
        }]
        questions = _validate_and_clean_questions(raw, self._make_request())
        assert len(questions) == 1
        assert questions[0].type == QuestionType.MCQ

    def test_valid_true_false(self):
        raw = [{
            "question": "Python is a language.",
            "type": "true_false",
            "difficulty": "medium",
            "options": None,
            "correctAnswer": "True",
            "explanation": "Yes.",
            "bloomsLevel": None,
        }]
        questions = _validate_and_clean_questions(raw, self._make_request())
        assert len(questions) == 1
        assert questions[0].correctAnswer == "True"

    def test_true_false_normalized_yes(self):
        """'yes' should be normalized to 'True'."""
        raw = [{
            "question": "Is this correct?",
            "type": "true_false",
            "difficulty": "easy",
            "options": None,
            "correctAnswer": "yes",
            "explanation": "Yes it is.",
        }]
        questions = _validate_and_clean_questions(raw, self._make_request())
        assert questions[0].correctAnswer == "True"

    def test_true_false_normalized_no(self):
        raw = [{
            "question": "Is this wrong?",
            "type": "true_false",
            "difficulty": "easy",
            "options": None,
            "correctAnswer": "false",
            "explanation": "No.",
        }]
        questions = _validate_and_clean_questions(raw, self._make_request())
        assert questions[0].correctAnswer == "False"

    def test_duplicate_questions_removed(self):
        q = {
            "question": "What is Python?",
            "type": "true_false",
            "difficulty": "easy",
            "correctAnswer": "True",
            "explanation": "It is a language.",
        }
        raw = [q, q]  # exact duplicate
        questions = _validate_and_clean_questions(raw, self._make_request())
        assert len(questions) == 1

    def test_duplicate_mcq_options_cleaned(self):
        raw = [{
            "question": "Pick one.",
            "type": "mcq",
            "difficulty": "easy",
            "options": ["A", "A", "B", "C"],  # duplicate A
            "correctAnswer": "A",
            "explanation": "A is correct.",
        }]
        questions = _validate_and_clean_questions(raw, self._make_request())
        assert len(questions) == 1
        opts = questions[0].options
        assert len(opts) == len(set(opts))

    def test_skips_non_dict(self):
        raw = ["not a dict", 42, None]
        questions = _validate_and_clean_questions(raw, self._make_request())
        assert len(questions) == 0

    def test_skips_empty_question_text(self):
        raw = [{
            "question": "",
            "type": "true_false",
            "difficulty": "easy",
            "correctAnswer": "True",
            "explanation": "Hmm.",
        }]
        questions = _validate_and_clean_questions(raw, self._make_request())
        assert len(questions) == 0

    def test_skips_disallowed_type(self):
        """If request only asks for MCQ but LLM returns true_false, skip it."""
        req = self._make_request(types=["mcq"])
        raw = [{
            "question": "Is Python a language?",
            "type": "true_false",
            "difficulty": "easy",
            "correctAnswer": "True",
            "explanation": "Yes.",
        }]
        questions = _validate_and_clean_questions(raw, req)
        assert len(questions) == 0

    def test_case_insensitive_correct_answer_match(self):
        """correctAnswer matching options should be case-insensitive."""
        raw = [{
            "question": "What is X?",
            "type": "mcq",
            "difficulty": "medium",
            "options": ["Alpha", "Beta", "Gamma", "Delta"],
            "correctAnswer": "alpha",  # wrong case
            "explanation": "Alpha is correct.",
        }]
        questions = _validate_and_clean_questions(raw, self._make_request())
        # Should fix the case
        assert len(questions) == 1
        assert questions[0].correctAnswer == "Alpha"

    def test_fill_blank_valid(self):
        raw = [{
            "question": "Python is a ___ language.",
            "type": "fill_blank",
            "difficulty": "easy",
            "options": None,
            "correctAnswer": "programming",
            "explanation": "Python is a programming language.",
        }]
        questions = _validate_and_clean_questions(raw, self._make_request())
        assert len(questions) == 1

    def test_missing_explanation_gets_default(self):
        raw = [{
            "question": "What is Python?",
            "type": "true_false",
            "difficulty": "easy",
            "correctAnswer": "True",
            "explanation": "",
        }]
        questions = _validate_and_clean_questions(raw, self._make_request())
        assert questions[0].explanation != ""

    def test_mixed_valid_and_invalid(self):
        raw = [
            {
                "question": "Valid MCQ question about Python.",
                "type": "mcq",
                "difficulty": "medium",
                "options": ["Lang", "DB", "OS", "Net"],
                "correctAnswer": "Lang",
                "explanation": "Python is a language.",
            },
            "not a dict",
            {
                "question": "",  # invalid — empty
                "type": "true_false",
                "difficulty": "easy",
                "correctAnswer": "True",
                "explanation": "Hmm.",
            },
        ]
        questions = _validate_and_clean_questions(raw, self._make_request())
        assert len(questions) == 1
