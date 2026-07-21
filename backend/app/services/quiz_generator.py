"""
Quiz generation service.

Pipeline:
  1. Build a detailed prompt from retrieved context chunks.
  2. Call Gemini with retry/backoff.
  3. Extract JSON from the raw response (handles markdown code blocks).
  4. Validate the structure against Pydantic models.
  5. Post-process: deduplicate questions and options, assign IDs.
  6. Return a clean list of QuizQuestion objects.
"""

import asyncio
import json
import re
import uuid
from typing import Any

import google.generativeai as genai
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from app.core.config import settings
from app.core.exceptions import (
    InvalidQuizOutputError,
    LLMError,
    LLMRateLimitError,
    LLMResponseParseError,
    LLMTimeoutError,
)
from app.core.logging import logger
from app.models.schemas import Difficulty, GenerateQuizRequest, QuestionType, QuizQuestion


# ── Prompt construction ───────────────────────────────────────────────────────

_TYPE_DESCRIPTIONS = {
    QuestionType.MCQ: (
        "Multiple Choice Question (mcq): 4 distinct, plausible options. "
        "Do NOT prefix options with letters (A, B, C, D) — return plain text strings. "
        "correctAnswer MUST match the exact string of the correct option."
    ),
    QuestionType.TRUE_FALSE: (
        "True/False (true_false): a clear declarative statement. "
        "correctAnswer must be exactly 'True' or 'False'."
    ),
    QuestionType.FILL_BLANK: (
        "Fill in the Blank (fill_blank): a sentence with one key term/phrase replaced by '___'. "
        "correctAnswer is the missing word or phrase (concise)."
    ),
    QuestionType.SHORT_ANSWER: (
        "Short Answer (short_answer): an open-ended question requiring a 1-3 sentence answer. "
        "correctAnswer is a model answer (1-3 sentences)."
    ),
}

_DIFFICULTY_DESCRIPTIONS = {
    Difficulty.EASY: "Recall/comprehension — test basic facts directly stated in the transcript.",
    Difficulty.MEDIUM: "Application/analysis — require understanding of concepts, not just recall.",
    Difficulty.HARD: "Synthesis/evaluation — require connecting ideas across the transcript or inferring implications.",
}

_BLOOMS_MAP = {
    Difficulty.EASY: ["Remember", "Understand"],
    Difficulty.MEDIUM: ["Apply", "Analyze"],
    Difficulty.HARD: ["Evaluate", "Create"],
}


def _build_prompt(
    context_chunks: list[dict],
    request: GenerateQuizRequest,
) -> str:
    context_text = "\n\n---\n\n".join(
        f"[Chunk {i+1}]\n{chunk['text']}"
        for i, chunk in enumerate(context_chunks)
    )

    type_instructions = "\n".join(
        f"  • {_TYPE_DESCRIPTIONS[t]}" for t in request.questionTypes
    )

    difficulty_desc = _DIFFICULTY_DESCRIPTIONS[request.difficulty]
    blooms_levels = ", ".join(_BLOOMS_MAP[request.difficulty])

    # Distribution hint
    n = request.questionCount
    n_types = len(request.questionTypes)
    per_type = n // n_types
    remainder = n % n_types
    dist_lines = []
    for i, t in enumerate(request.questionTypes):
        count = per_type + (1 if i < remainder else 0)
        dist_lines.append(f"  • {t.value}: {count}")
    distribution = "\n".join(dist_lines)

    prompt = f"""You are an expert quiz author and instructional designer. Your task is to generate a high-quality quiz STRICTLY based on the lesson transcript excerpts provided below.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
LESSON CONTEXT
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
{context_text}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
QUIZ REQUIREMENTS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
• Total questions: {n}
• Difficulty: {request.difficulty.value} — {difficulty_desc}
• Bloom's Taxonomy levels to target: {blooms_levels}
• Question types to include:
{type_instructions}

• Approximate distribution:
{distribution}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
STRICT RULES
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
1. ONLY use information from the provided lesson context. Do NOT invent facts.
2. No two questions may test the same fact or concept (no duplicates).
3. MCQ options must be distinct — no two options may be synonyms or near-identical.
4. MCQ options must all be plausible (avoid obviously wrong distractors).
5. The correct answer must be unambiguously supported by the lesson context.
6. Every question MUST include a clear, concise explanation (1-3 sentences) that cites the relevant lesson content.
7. For fill_blank: the blank '___' must replace exactly one key term.
8. For true_false: the statement must be clearly true or false based on the context; avoid ambiguity.
9. Vary sentence structure — don't start every question with the same phrase.
10. Do NOT include any commentary, preamble, or text outside the JSON.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
OUTPUT FORMAT
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Return ONLY a valid JSON array (no markdown, no code fences, no extra keys).
Each element must have EXACTLY these fields:

{{
  "question": "<question text>",
  "type": "<mcq | true_false | fill_blank | short_answer>",
  "difficulty": "{request.difficulty.value}",
  "options": ["<opt1>", "<opt2>", "<opt3>", "<opt4>"],   // MCQ only; omit or null for others
  "correctAnswer": "<correct answer>",
  "explanation": "<explanation citing lesson content>",
  "bloomsLevel": "<Remember|Understand|Apply|Analyze|Evaluate|Create>"
}}

For non-MCQ types, set "options" to null.
For true_false, correctAnswer must be exactly "True" or "False".

Begin the JSON array now:"""

    return prompt


# ── JSON extraction ───────────────────────────────────────────────────────────

def _extract_json(raw: str) -> str:
    """
    Try several strategies to extract a JSON array from LLM output:
    1. Strip markdown code fences.
    2. Find the first '[' and last ']'.
    3. Return as-is if already valid JSON.
    """
    raw = raw.strip()

    # Strip ```json ... ``` or ``` ... ```
    raw = re.sub(r"^```(?:json)?\s*", "", raw, flags=re.MULTILINE)
    raw = re.sub(r"\s*```$", "", raw, flags=re.MULTILINE)
    raw = raw.strip()

    # Find first '[' and last ']'
    start = raw.find("[")
    end = raw.rfind("]")
    if start != -1 and end != -1 and end > start:
        return raw[start : end + 1]

    return raw


# ── Validation and dedup ──────────────────────────────────────────────────────

def _validate_and_clean_questions(
    raw_list: list[Any],
    request: GenerateQuizRequest,
) -> list[QuizQuestion]:
    """
    Validate each raw question dict, clean common LLM mistakes,
    deduplicate, and return validated QuizQuestion objects.
    """
    valid_types = {t.value for t in request.questionTypes}
    seen_questions: set[str] = set()
    questions: list[QuizQuestion] = []

    for i, raw in enumerate(raw_list):
        if not isinstance(raw, dict):
            logger.warning("skipping_non_dict_question", index=i)
            continue

        try:
            # Normalize type
            q_type_str = str(raw.get("type", "")).strip().lower()
            if q_type_str not in valid_types:
                logger.warning("skipping_invalid_type", index=i, type=q_type_str)
                continue

            q_type = QuestionType(q_type_str)
            difficulty = Difficulty(str(raw.get("difficulty", request.difficulty.value)).lower())

            question_text = str(raw.get("question", "")).strip()
            if not question_text:
                logger.warning("skipping_empty_question", index=i)
                continue

            # Dedup by normalized question text
            normalized = re.sub(r"\s+", " ", question_text.lower())
            if normalized in seen_questions:
                logger.warning("deduplicating_question", index=i, text=question_text[:60])
                continue
            seen_questions.add(normalized)

            correct_answer = str(raw.get("correctAnswer", "")).strip()
            explanation = str(raw.get("explanation", "")).strip()
            blooms = raw.get("bloomsLevel")

            # Type-specific normalization
            options = None
            if q_type == QuestionType.MCQ:
                raw_opts = raw.get("options") or []
                clean_opts: list[str] = []
                seen_opts: set[str] = set()

                for opt in raw_opts:
                    opt_str = str(opt).strip()
                    # Strip leading prefixes like "A. ", "A) ", "(A) ", "1. ", "1) "
                    opt_clean = re.sub(r"^(?:[A-D1-4][\.\)]|\([A-D1-4]\))\s*", "", opt_str).strip()
                    if not opt_clean:
                        opt_clean = opt_str
                    opt_lower = opt_clean.lower()
                    if opt_clean and opt_lower not in seen_opts:
                        seen_opts.add(opt_lower)
                        clean_opts.append(opt_clean)

                if len(clean_opts) < 2:
                    logger.warning("skipping_mcq_too_few_options", index=i)
                    continue

                # Clean correct answer
                ca_clean = re.sub(r"^(?:[A-D1-4][\.\)]|\([A-D1-4]\))\s*", "", correct_answer).strip()
                if not ca_clean:
                    ca_clean = correct_answer

                # Match correct answer with options
                match = next((o for o in clean_opts if o.lower() == ca_clean.lower()), None)

                # Handle index answers like "A", "B", "C", "D"
                if not match and ca_clean.upper() in ["A", "B", "C", "D"]:
                    idx = ["A", "B", "C", "D"].index(ca_clean.upper())
                    if idx < len(clean_opts):
                        match = clean_opts[idx]

                if match:
                    correct_answer = match
                else:
                    # Fallback: keep correct answer and ensure it exists in options
                    if len(clean_opts) < 4:
                        clean_opts.append(ca_clean)
                        correct_answer = ca_clean
                    else:
                        clean_opts[0] = ca_clean
                        correct_answer = ca_clean

                options = clean_opts

            elif q_type == QuestionType.TRUE_FALSE:
                # Normalize to exactly "True" or "False"
                ca_lower = correct_answer.lower()
                if ca_lower in ("true", "yes", "correct", "1"):
                    correct_answer = "True"
                elif ca_lower in ("false", "no", "incorrect", "0"):
                    correct_answer = "False"
                else:
                    logger.warning("true_false_invalid_answer", index=i, answer=correct_answer)
                    continue

            if not correct_answer:
                logger.warning("skipping_empty_answer", index=i)
                continue
            if not explanation:
                explanation = "See the lesson content for details."

            q = QuizQuestion(
                questionId=str(uuid.uuid4()),
                question=question_text,
                type=q_type,
                difficulty=difficulty,
                options=options,
                correctAnswer=correct_answer,
                explanation=explanation,
                bloomsLevel=str(blooms) if blooms else None,
            )
            questions.append(q)

        except Exception as exc:
            logger.warning("question_validation_failed", index=i, error=str(exc))
            continue

    return questions


# ── Main generation function ──────────────────────────────────────────────────

def _call_gemini_sync(prompt: str) -> str:
    """Synchronous Gemini call (run in executor)."""
    genai.configure(api_key=settings.GEMINI_API_KEY)
    model = genai.GenerativeModel(
        model_name=settings.GEMINI_LLM_MODEL,
        generation_config=genai.GenerationConfig(
            temperature=settings.LLM_TEMPERATURE,
            max_output_tokens=settings.LLM_MAX_OUTPUT_TOKENS,
        ),
    )
    response = model.generate_content(prompt)
    if not response.text:
        raise LLMError(message="LLM returned empty response.", detail=None)
    return response.text


async def generate_quiz_questions(
    context_chunks: list[dict],
    request: GenerateQuizRequest,
) -> list[QuizQuestion]:
    """
    Full pipeline: prompt → LLM → parse → validate → deduplicate.
    Retries up to LLM_MAX_RETRIES times on parse/validation failure.
    """
    prompt = _build_prompt(context_chunks, request)
    loop = asyncio.get_event_loop()

    last_error: Exception | None = None

    for attempt in range(1, settings.LLM_MAX_RETRIES + 1):
        try:
            logger.info("llm_generation_attempt", attempt=attempt)
            raw_text = await asyncio.wait_for(
                loop.run_in_executor(None, _call_gemini_sync, prompt),
                timeout=settings.LLM_TIMEOUT_SECONDS,
            )
        except asyncio.TimeoutError:
            raise LLMTimeoutError()
        except Exception as exc:
            msg = str(exc).lower()
            if "429" in msg or "quota" in msg or "rate" in msg:
                logger.warning("llm_rate_limit_attempt", attempt=attempt, error=str(exc))
                if attempt < settings.LLM_MAX_RETRIES:
                    await asyncio.sleep(6 * attempt)
                    continue
                raise LLMRateLimitError()
            raise LLMError(message="LLM call failed.", detail=str(exc)) from exc

        logger.debug("llm_raw_response", length=len(raw_text), preview=raw_text[:200])

        # Extract JSON
        try:
            json_str = _extract_json(raw_text)
            raw_list = json.loads(json_str)
        except json.JSONDecodeError:
            logger.warning("json_parse_failed", attempt=attempt, raw=raw_text[:300])
            last_error = LLMResponseParseError(raw_text)
            if attempt < settings.LLM_MAX_RETRIES:
                await asyncio.sleep(2 ** attempt)
                continue
            raise LLMResponseParseError(raw_text)

        if not isinstance(raw_list, list):
            logger.warning("llm_not_a_list", attempt=attempt, type=type(raw_list).__name__)
            last_error = InvalidQuizOutputError("Response is not a JSON array")
            if attempt < settings.LLM_MAX_RETRIES:
                await asyncio.sleep(2 ** attempt)
                continue
            raise InvalidQuizOutputError("Response is not a JSON array")

        questions = _validate_and_clean_questions(raw_list, request)

        if not questions:
            logger.warning("no_valid_questions_after_validation", attempt=attempt)
            last_error = InvalidQuizOutputError("All questions failed validation")
            if attempt < settings.LLM_MAX_RETRIES:
                await asyncio.sleep(2 ** attempt)
                continue
            raise InvalidQuizOutputError("All questions failed validation")

        logger.info(
            "quiz_generation_complete",
            attempt=attempt,
            requested=request.questionCount,
            generated=len(questions),
        )
        return questions

    raise last_error or InvalidQuizOutputError("Unknown error after retries")
