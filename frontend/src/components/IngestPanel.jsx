import React, { useState } from "react";
import { BookOpen, CheckCircle, AlertCircle } from "lucide-react";
import { api } from "../lib/api.js";

const SAMPLE_TRANSCRIPT = `Introduction to React

React is a popular JavaScript library developed by Facebook for building user interfaces, particularly for single-page applications. It enables developers to create reusable UI components that manage their own state and compose them to build complex UIs.

Core Concepts

Components are the building blocks of any React application. A component is a self-contained module that renders some output. React has two types of components: Class Components, which are ES6 classes that extend React.Component, and Functional Components, which are simpler and now the preferred approach with the introduction of Hooks.

The Virtual DOM is one of React's most powerful features. When state or props change, React creates a new Virtual DOM tree and compares it with the previous one using a process called diffing. Only the actual differences are applied to the real DOM, making updates efficient and fast.

State and Props are fundamental to React. Props (short for properties) are read-only inputs passed from a parent component to a child. State is mutable data managed within a component. When state changes, React re-renders the component automatically.

React Hooks, introduced in React 16.8, allow functional components to use state and other React features. The most common hooks are useState for managing state, useEffect for side effects like data fetching, and useContext for accessing context values without prop drilling.

JSX (JavaScript XML) is a syntax extension that allows HTML-like code inside JavaScript. React compiles JSX into regular JavaScript using tools like Babel. JSX makes component templates more readable and familiar to developers with HTML experience.

The React ecosystem includes tools like React Router for client-side navigation and Redux or Context API for state management across large applications. Create React App and Vite are popular tools for scaffolding new React projects with a configured build pipeline.`;

export default function IngestPanel({ onIngested }) {
  const [lessonId, setLessonId] = useState("");
  const [content, setContent] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null); // { type: "success"|"error", message, detail? }

  const charCount = content.length;
  const wordCount = content.trim() ? content.trim().split(/\s+/).length : 0;

  async function handleSubmit() {
    if (!lessonId.trim()) {
      setResult({ type: "error", message: "Lesson ID is required." });
      return;
    }
    if (!content.trim()) {
      setResult({ type: "error", message: "Transcript content is required." });
      return;
    }
    if (content.trim().length < 100) {
      setResult({ type: "error", message: "Transcript is too short. Provide at least 100 characters." });
      return;
    }

    setLoading(true);
    setResult(null);

    try {
      const data = await api.ingest(lessonId.trim(), content.trim());
      setResult({
        type: "success",
        message: `✓ "${data.lessonId}" ingested — ${data.chunkCount} chunks created from ${data.wordCount.toLocaleString()} words.`,
      });
      onIngested(data.lessonId);
    } catch (err) {
      setResult({
        type: "error",
        message: err.message || "Ingestion failed.",
        detail: err.detail,
      });
    } finally {
      setLoading(false);
    }
  }

  function loadSample() {
    setLessonId("react-intro-001");
    setContent(SAMPLE_TRANSCRIPT);
    setResult(null);
  }

  return (
    <div className="card">
      <div className="card-title">
        <BookOpen size={18} color="var(--teal)" />
        Ingest a Lesson Transcript
      </div>
      <p className="card-desc">
        Paste your lesson transcript below. It will be chunked, embedded, and stored so quizzes can be generated from it.
      </p>

      <div className="field">
        <label htmlFor="lessonId">Lesson ID</label>
        <input
          id="lessonId"
          type="text"
          placeholder="e.g. react-intro-001"
          value={lessonId}
          onChange={(e) => setLessonId(e.target.value.replace(/[^a-zA-Z0-9_\-]/g, ""))}
          maxLength={128}
          disabled={loading}
        />
        <p style={{ fontSize: "0.75rem", color: "var(--text-muted)", marginTop: 4 }}>
          Alphanumeric, hyphens, underscores only.
        </p>
      </div>

      <div className="field">
        <label htmlFor="content">
          Transcript Content
          <span style={{ float: "right", fontWeight: 400, textTransform: "none", letterSpacing: 0 }}>
            {charCount.toLocaleString()} chars · {wordCount.toLocaleString()} words
          </span>
        </label>
        <textarea
          id="content"
          placeholder="Paste your lesson transcript here…"
          value={content}
          onChange={(e) => setContent(e.target.value)}
          disabled={loading}
        />
      </div>

      <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
        <button
          className="btn btn-primary"
          onClick={handleSubmit}
          disabled={loading}
        >
          {loading ? <span className="spinner" /> : null}
          {loading ? "Ingesting…" : "Ingest Lesson"}
        </button>
        <button
          className="btn btn-secondary"
          onClick={loadSample}
          disabled={loading}
        >
          Load Sample Transcript
        </button>
      </div>

      {result && (
        <div className={`alert alert-${result.type === "success" ? "success" : "error"}`}>
          {result.type === "success"
            ? <CheckCircle size={16} style={{ flexShrink: 0, marginTop: 2 }} />
            : <AlertCircle size={16} style={{ flexShrink: 0, marginTop: 2 }} />}
          <div>
            <div>{result.message}</div>
            {result.detail && (
              <div style={{ marginTop: 4, fontSize: "0.78rem", opacity: 0.8 }}>{result.detail}</div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
