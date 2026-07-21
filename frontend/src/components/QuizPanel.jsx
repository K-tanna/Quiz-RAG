import React, { useState, useEffect } from "react";
import { Zap, AlertCircle } from "lucide-react";
import { api } from "../lib/api.js";

const QUESTION_TYPES = [
  { value: "mcq", label: "Multiple Choice" },
  { value: "true_false", label: "True / False" },
  { value: "fill_blank", label: "Fill in the Blank" },
  { value: "short_answer", label: "Short Answer" },
];

const DIFFICULTIES = ["easy", "medium", "hard"];

export default function QuizPanel({ defaultLessonId, onQuizGenerated }) {
  const [lessonId, setLessonId] = useState(defaultLessonId || "");
  const [questionCount, setQuestionCount] = useState(10);
  const [difficulty, setDifficulty] = useState("medium");
  const [selectedTypes, setSelectedTypes] = useState(["mcq", "true_false", "fill_blank", "short_answer"]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [generationTime, setGenerationTime] = useState(null);

  useEffect(() => {
    if (defaultLessonId) setLessonId(defaultLessonId);
  }, [defaultLessonId]);

  function toggleType(value) {
    setSelectedTypes((prev) =>
      prev.includes(value)
        ? prev.filter((t) => t !== value)
        : [...prev, value]
    );
  }

  async function handleGenerate() {
    if (!lessonId.trim()) {
      setError("Please enter a Lesson ID.");
      return;
    }
    if (selectedTypes.length === 0) {
      setError("Select at least one question type.");
      return;
    }

    setLoading(true);
    setError(null);
    setGenerationTime(null);

    try {
      const data = await api.generateQuiz({
        lessonId: lessonId.trim(),
        questionCount: Number(questionCount),
        difficulty,
        questionTypes: selectedTypes,
      });
      setGenerationTime(data.generationTimeMs);
      onQuizGenerated(data);
    } catch (err) {
      setError(err.detail ? `${err.message} — ${err.detail}` : err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="card">
      <div className="card-title">
        <Zap size={18} color="var(--teal)" />
        Generate Quiz
      </div>
      <p className="card-desc">
        Configure your quiz and click Generate. The lesson must be ingested first.
      </p>

      <div className="field">
        <label htmlFor="quiz-lesson-id">Lesson ID</label>
        <input
          id="quiz-lesson-id"
          type="text"
          placeholder="e.g. react-intro-001"
          value={lessonId}
          onChange={(e) => setLessonId(e.target.value.replace(/[^a-zA-Z0-9_\-]/g, ""))}
          disabled={loading}
        />
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16 }}>
        <div className="field">
          <label htmlFor="question-count">Number of Questions</label>
          <input
            id="question-count"
            type="number"
            min={1}
            max={50}
            value={questionCount}
            onChange={(e) => setQuestionCount(Math.min(50, Math.max(1, Number(e.target.value))))}
            disabled={loading}
          />
        </div>

        <div className="field">
          <label htmlFor="difficulty">Difficulty</label>
          <select
            id="difficulty"
            value={difficulty}
            onChange={(e) => setDifficulty(e.target.value)}
            disabled={loading}
          >
            {DIFFICULTIES.map((d) => (
              <option key={d} value={d}>
                {d.charAt(0).toUpperCase() + d.slice(1)}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="field">
        <label>Question Types</label>
        <div className="checkbox-grid">
          {QUESTION_TYPES.map(({ value, label }) => {
            const checked = selectedTypes.includes(value);
            return (
              <div
                key={value}
                className={`checkbox-item ${checked ? "checked" : ""}`}
                onClick={() => !loading && toggleType(value)}
              >
                <input type="checkbox" readOnly checked={checked} />
                <div className="check-icon">
                  {checked && (
                    <svg width="10" height="8" viewBox="0 0 10 8" fill="none">
                      <path d="M1 4L3.5 6.5L9 1" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
                    </svg>
                  )}
                </div>
                <span className="checkbox-label">{label}</span>
              </div>
            );
          })}
        </div>
      </div>

      <button
        className="btn btn-primary"
        style={{ minWidth: 160 }}
        onClick={handleGenerate}
        disabled={loading}
      >
        {loading ? <span className="spinner" /> : <Zap size={15} />}
        {loading ? "Generating Quiz…" : "Generate Quiz"}
      </button>

      {loading && (
        <div className="alert alert-info" style={{ marginTop: 12 }}>
          <span className="spinner" />
          <span>Retrieving lesson chunks and calling Gemini… this may take up to 30 seconds.</span>
        </div>
      )}

      {generationTime && !loading && (
        <p style={{ marginTop: 12, fontSize: "0.78rem", color: "var(--text-muted)" }}>
          Generated in {(generationTime / 1000).toFixed(1)}s
        </p>
      )}

      {error && (
        <div className="alert alert-error">
          <AlertCircle size={16} style={{ flexShrink: 0, marginTop: 2 }} />
          <span>{error}</span>
        </div>
      )}
    </div>
  );
}
