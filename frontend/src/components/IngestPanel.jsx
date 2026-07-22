import React, { useState, useRef } from "react";
import { BookOpen, CheckCircle, AlertCircle, Upload, FileText, X } from "lucide-react";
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
  const [mode, setMode] = useState("text"); // "text" | "file"
  const [lessonId, setLessonId] = useState("");
  const [content, setContent] = useState("");
  const [file, setFile] = useState(null);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const fileInputRef = useRef(null);

  const charCount = content.length;
  const wordCount = content.trim() ? content.trim().split(/\s+/).length : 0;

  function handleFileChange(e) {
    const f = e.target.files?.[0];
    if (!f) return;
    const allowed = [".txt", ".pdf", ".docx"];
    const ext = "." + f.name.split(".").pop().toLowerCase();
    if (!allowed.includes(ext)) {
      setResult({ type: "error", message: `Unsupported file type "${ext}". Use .txt, .pdf, or .docx.` });
      return;
    }
    if (f.size > 10 * 1024 * 1024) {
      setResult({ type: "error", message: "File too large. Maximum size is 10 MB." });
      return;
    }
    setFile(f);
    setResult(null);
    // Auto-fill lesson ID from filename if empty
    if (!lessonId) {
      const name = f.name.replace(/\.[^.]+$/, "").replace(/[^a-zA-Z0-9_\-]/g, "-").replace(/-+/g, "-").replace(/^-|-$/g, "");
      setLessonId(name.slice(0, 128));
    }
  }

  function removeFile() {
    setFile(null);
    if (fileInputRef.current) fileInputRef.current.value = "";
  }

  async function handleSubmit() {
    if (!lessonId.trim()) {
      setResult({ type: "error", message: "Lesson ID is required." });
      return;
    }

    if (mode === "text") {
      if (!content.trim()) {
        setResult({ type: "error", message: "Transcript content is required." });
        return;
      }
      if (content.trim().length < 100) {
        setResult({ type: "error", message: "Transcript is too short. Provide at least 100 characters." });
        return;
      }
    } else {
      if (!file) {
        setResult({ type: "error", message: "Please select a file to upload." });
        return;
      }
    }

    setLoading(true);
    setResult(null);

    try {
      let data;
      if (mode === "text") {
        data = await api.ingest(lessonId.trim(), content.trim());
      } else {
        data = await api.ingestFile(lessonId.trim(), file);
      }
      setResult({
        type: "success",
        message: `✓ "${data.lessonId}" ingested — ${data.chunkCount} chunks from ${data.wordCount.toLocaleString()} words.`,
      });
      onIngested(data.lessonId);
    } catch (err) {
      setResult({ type: "error", message: err.message || "Ingestion failed.", detail: err.detail });
    } finally {
      setLoading(false);
    }
  }

  function loadSample() {
    setMode("text");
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
        Paste your transcript as text or upload a .txt, .pdf, or .docx file.
      </p>

      {/* Mode toggle */}
      <div style={{ display: "flex", gap: 4, marginBottom: 20, background: "var(--surface-2)", padding: 4, borderRadius: "var(--radius-sm)", width: "fit-content", border: "1px solid var(--border)" }}>
        {[{ id: "text", label: "Paste Text" }, { id: "file", label: "Upload File" }].map(({ id, label }) => (
          <button
            key={id}
            onClick={() => { setMode(id); setResult(null); }}
            style={{
              padding: "6px 16px",
              border: "none",
              borderRadius: "var(--radius-sm)",
              fontSize: "0.82rem",
              fontWeight: 500,
              cursor: "pointer",
              fontFamily: "var(--font)",
              background: mode === id ? "var(--teal)" : "transparent",
              color: mode === id ? "#0a0e14" : "var(--text-secondary)",
              transition: "all 0.15s",
            }}
            disabled={loading}
          >
            {label}
          </button>
        ))}
      </div>

      {/* Lesson ID */}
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

      {/* Text mode */}
      {mode === "text" && (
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
      )}

      {/* File mode */}
      {mode === "file" && (
        <div className="field">
          <label>File Upload</label>
          {!file ? (
            <div
              onClick={() => !loading && fileInputRef.current?.click()}
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault();
                const f = e.dataTransfer.files?.[0];
                if (f) {
                  // reuse handleFileChange logic
                  const fakeEvent = { target: { files: [f] } };
                  handleFileChange(fakeEvent);
                }
              }}
              style={{
                border: "2px dashed var(--border-hover)",
                borderRadius: "var(--radius)",
                padding: "40px 20px",
                textAlign: "center",
                cursor: loading ? "not-allowed" : "pointer",
                background: "var(--surface-2)",
                transition: "border-color 0.15s",
              }}
            >
              <Upload size={32} color="var(--text-muted)" style={{ marginBottom: 10 }} />
              <p style={{ color: "var(--text-secondary)", fontSize: "0.88rem", marginBottom: 4 }}>
                Click to browse or drag & drop
              </p>
              <p style={{ color: "var(--text-muted)", fontSize: "0.75rem" }}>
                .txt, .pdf, .docx — max 10 MB
              </p>
            </div>
          ) : (
            <div style={{
              display: "flex", alignItems: "center", gap: 12,
              padding: "12px 16px",
              background: "var(--teal-glow)",
              border: "1px solid var(--teal-dim)",
              borderRadius: "var(--radius-sm)",
            }}>
              <FileText size={20} color="var(--teal)" style={{ flexShrink: 0 }} />
              <div style={{ flex: 1, minWidth: 0 }}>
                <p style={{ fontSize: "0.88rem", fontWeight: 500, color: "var(--text-primary)", marginBottom: 2, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                  {file.name}
                </p>
                <p style={{ fontSize: "0.75rem", color: "var(--text-muted)" }}>
                  {(file.size / 1024).toFixed(1)} KB
                </p>
              </div>
              {!loading && (
                <button onClick={removeFile} style={{ background: "none", border: "none", cursor: "pointer", color: "var(--text-muted)", padding: 4 }}>
                  <X size={16} />
                </button>
              )}
            </div>
          )}
          <input ref={fileInputRef} type="file" accept=".txt,.pdf,.docx" onChange={handleFileChange} style={{ display: "none" }} />
        </div>
      )}

      <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
        <button className="btn btn-primary" onClick={handleSubmit} disabled={loading}>
          {loading ? <span className="spinner" /> : null}
          {loading ? "Ingesting…" : mode === "file" ? "Upload & Ingest" : "Ingest Lesson"}
        </button>
        <button className="btn btn-secondary" onClick={loadSample} disabled={loading}>
          Load Sample
        </button>
      </div>

      {result && (
        <div className={`alert alert-${result.type === "success" ? "success" : "error"}`}>
          {result.type === "success"
            ? <CheckCircle size={16} style={{ flexShrink: 0, marginTop: 2 }} />
            : <AlertCircle size={16} style={{ flexShrink: 0, marginTop: 2 }} />}
          <div>
            <div>{result.message}</div>
            {result.detail && <div style={{ marginTop: 4, fontSize: "0.78rem", opacity: 0.8 }}>{result.detail}</div>}
          </div>
        </div>
      )}
    </div>
  );
}
