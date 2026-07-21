import React, { useState } from "react";
import { Download, ChevronDown, ChevronUp, CheckCircle2, XCircle, Eye, EyeOff, Send } from "lucide-react";
import "./QuizDisplay.css";

const TYPE_LABELS = {
  mcq: "MCQ",
  true_false: "T/F",
  fill_blank: "Fill",
  short_answer: "Short",
};

const TYPE_COLORS = {
  mcq: "var(--teal)",
  true_false: "var(--amber)",
  fill_blank: "var(--blue)",
  short_answer: "var(--rose)",
};

const BLOOMS_COLORS = {
  Remember: "#a78bfa",
  Understand: "#60a5fa",
  Apply: "#34d399",
  Analyze: "#fbbf24",
  Evaluate: "#fb923c",
  Create: "#f472b6",
};

function QuestionCard({ question, index }) {
  const [selectedOption, setSelectedOption] = useState(null);
  const [typedAnswer, setTypedAnswer] = useState("");
  const [submittedAnswer, setSubmittedAnswer] = useState(null);
  const [showAnswer, setShowAnswer] = useState(false);

  const isAnswered = selectedOption !== null || submittedAnswer !== null;
  const isCorrect = selectedOption
    ? selectedOption === question.correctAnswer
    : submittedAnswer
    ? submittedAnswer.trim().toLowerCase() === (question.correctAnswer || "").trim().toLowerCase()
    : false;

  function handleOptionClick(opt) {
    if (!isAnswered) setSelectedOption(opt);
  }

  function handleTextSubmit(e) {
    e?.preventDefault();
    if (!typedAnswer.trim()) return;
    setSubmittedAnswer(typedAnswer);
    setShowAnswer(true);
  }

  function getOptionClass(opt) {
    if (!isAnswered) return "option";
    if (opt === question.correctAnswer) return "option correct";
    if (opt === selectedOption && !isCorrect) return "option wrong";
    return "option";
  }

  return (
    <div className="q-card">
      <div className="q-meta">
        <span className="q-number">Q{index + 1}</span>
        <span className="q-type-badge" style={{ color: TYPE_COLORS[question.type] }}>
          {TYPE_LABELS[question.type]}
        </span>
        <span className="q-difficulty">{question.difficulty}</span>
        {question.bloomsLevel && (
          <span
            className="q-blooms"
            style={{ color: BLOOMS_COLORS[question.bloomsLevel] || "var(--text-muted)" }}
          >
            {question.bloomsLevel}
          </span>
        )}
      </div>

      <p className="q-text">{question.question}</p>

      {/* MCQ */}
      {question.type === "mcq" && question.options && (
        <div className="q-options">
          {question.options.map((opt) => (
            <button
              key={opt}
              className={getOptionClass(opt)}
              onClick={() => handleOptionClick(opt)}
            >
              {isAnswered && opt === question.correctAnswer && (
                <CheckCircle2 size={14} style={{ flexShrink: 0 }} />
              )}
              {isAnswered && opt === selectedOption && !isCorrect && (
                <XCircle size={14} style={{ flexShrink: 0 }} />
              )}
              {opt}
            </button>
          ))}
        </div>
      )}

      {/* True/False */}
      {question.type === "true_false" && (
        <div className="q-tf-options">
          {["True", "False"].map((opt) => (
            <button
              key={opt}
              className={getOptionClass(opt)}
              onClick={() => handleOptionClick(opt)}
            >
              {opt}
            </button>
          ))}
        </div>
      )}

      {/* Fill in the Blank Input */}
      {question.type === "fill_blank" && (
        <div style={{ marginTop: 12 }}>
          <form onSubmit={handleTextSubmit} style={{ display: "flex", gap: 10 }}>
            <input
              type="text"
              className="q-text-input"
              placeholder="Type your answer here..."
              value={typedAnswer}
              onChange={(e) => setTypedAnswer(e.target.value)}
              disabled={submittedAnswer !== null}
              style={{
                flex: 1,
                padding: "8px 14px",
                borderRadius: "var(--radius-sm)",
                border: `1px solid ${
                  submittedAnswer !== null
                    ? isCorrect
                      ? "var(--green)"
                      : "var(--rose)"
                    : "var(--border)"
                }`,
                background: "var(--surface-2)",
                color: "var(--text-primary)",
                fontSize: "0.88rem",
              }}
            />
            {submittedAnswer === null ? (
              <button
                type="submit"
                className="btn btn-primary btn-sm"
                disabled={!typedAnswer.trim()}
              >
                <Send size={13} /> Check Answer
              </button>
            ) : (
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => setShowAnswer((v) => !v)}
              >
                {showAnswer ? <EyeOff size={13} /> : <Eye size={13} />}
                {showAnswer ? "Hide Details" : "Show Details"}
              </button>
            )}
          </form>
          {submittedAnswer === null && (
            <button
              className="btn btn-secondary btn-sm"
              style={{ marginTop: 8 }}
              onClick={() => setShowAnswer((v) => !v)}
            >
              {showAnswer ? <EyeOff size={13} /> : <Eye size={13} />}
              {showAnswer ? "Hide Answer" : "Reveal Answer"}
            </button>
          )}
        </div>
      )}

      {/* Short Answer Input */}
      {question.type === "short_answer" && (
        <div style={{ marginTop: 12 }}>
          <form onSubmit={handleTextSubmit} style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <textarea
              className="q-textarea-input"
              placeholder="Write your answer here..."
              rows={3}
              value={typedAnswer}
              onChange={(e) => setTypedAnswer(e.target.value)}
              disabled={submittedAnswer !== null}
              style={{
                width: "100%",
                padding: "10px 14px",
                borderRadius: "var(--radius-sm)",
                border: "1px solid var(--border)",
                background: "var(--surface-2)",
                color: "var(--text-primary)",
                fontSize: "0.88rem",
                resize: "vertical",
              }}
            />
            <div style={{ display: "flex", gap: 10 }}>
              {submittedAnswer === null ? (
                <button
                  type="submit"
                  className="btn btn-primary btn-sm"
                  disabled={!typedAnswer.trim()}
                >
                  <Send size={13} /> Submit Response
                </button>
              ) : null}
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => setShowAnswer((v) => !v)}
              >
                {showAnswer ? <EyeOff size={13} /> : <Eye size={13} />}
                {showAnswer ? "Hide Model Answer" : "Reveal Model Answer"}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Answer reveal block */}
      {(showAnswer || isAnswered) && (
        <div className="q-answer-block" style={{ marginTop: 14 }}>
          {submittedAnswer !== null && question.type === "fill_blank" && (
            <div style={{ display: "flex", alignItems: "center", gap: 6, fontWeight: 600, color: isCorrect ? "var(--green)" : "var(--rose)", marginBottom: 4 }}>
              {isCorrect ? <CheckCircle2 size={16} /> : <XCircle size={16} />}
              <span>{isCorrect ? "Correct!" : "Incorrect"}</span>
            </div>
          )}
          <div className="q-answer">
            <span className="q-answer-label">Correct / Model Answer:</span>
            <span className="q-answer-value">{question.correctAnswer}</span>
          </div>
          <div className="q-explanation">
            <span className="q-answer-label">Explanation:</span>
            <span>{question.explanation}</span>
          </div>
        </div>
      )}
    </div>
  );
}

export default function QuizDisplay({ quiz }) {
  const [collapsed, setCollapsed] = useState(false);

  function exportJSON() {
    const blob = new Blob([JSON.stringify(quiz, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `quiz-${quiz.lessonId}-${quiz.difficulty}.json`;
    a.click();
    URL.revokeObjectURL(url);
  }

  function exportCSV() {
    const rows = [
      ["#", "Type", "Difficulty", "Blooms", "Question", "Options", "Correct Answer", "Explanation"],
      ...quiz.questions.map((q, i) => [
        i + 1,
        q.type,
        q.difficulty,
        q.bloomsLevel || "",
        `"${q.question.replace(/"/g, '""')}"`,
        q.options ? `"${q.options.join(" | ")}"` : "",
        `"${q.correctAnswer.replace(/"/g, '""')}"`,
        `"${q.explanation.replace(/"/g, '""')}"`,
      ]),
    ];
    const csv = rows.map((r) => r.join(",")).join("\n");
    const blob = new Blob([csv], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `quiz-${quiz.lessonId}-${quiz.difficulty}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }

  const typeCounts = quiz.questions.reduce((acc, q) => {
    acc[q.type] = (acc[q.type] || 0) + 1;
    return acc;
  }, {});

  return (
    <div className="quiz-display">
      {/* Header */}
      <div className="qd-header">
        <div>
          <h2 className="qd-title">
            Quiz — <span style={{ color: "var(--teal)" }}>{quiz.lessonId}</span>
          </h2>
          <div className="qd-stats">
            <span>{quiz.questionCount} questions</span>
            <span className="dot">·</span>
            <span style={{ textTransform: "capitalize" }}>{quiz.difficulty}</span>
            <span className="dot">·</span>
            <span>{quiz.retrievedChunks} context chunks</span>
            <span className="dot">·</span>
            <span>{(quiz.generationTimeMs / 1000).toFixed(1)}s</span>
          </div>
          <div className="qd-type-dist">
            {Object.entries(typeCounts).map(([type, count]) => (
              <span
                key={type}
                className="type-pill"
                style={{ borderColor: TYPE_COLORS[type], color: TYPE_COLORS[type] }}
              >
                {TYPE_LABELS[type]} × {count}
              </span>
            ))}
          </div>
        </div>
        <div className="qd-actions">
          <button className="btn btn-secondary btn-sm" onClick={exportJSON}>
            <Download size={13} /> JSON
          </button>
          <button className="btn btn-secondary btn-sm" onClick={exportCSV}>
            <Download size={13} /> CSV
          </button>
          <button
            className="btn btn-secondary btn-sm"
            onClick={() => setCollapsed((v) => !v)}
          >
            {collapsed ? <ChevronDown size={13} /> : <ChevronUp size={13} />}
            {collapsed ? "Expand" : "Collapse"}
          </button>
        </div>
      </div>

      {/* Questions */}
      {!collapsed && (
        <div className="qd-questions">
          {quiz.questions.map((q, i) => (
            <QuestionCard key={q.questionId || i} question={q} index={i} />
          ))}
        </div>
      )}
    </div>
  );
}
