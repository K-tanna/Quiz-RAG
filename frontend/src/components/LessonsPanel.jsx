import React, { useState, useEffect } from "react";
import { Library, Trash2, Zap, RefreshCw, AlertCircle } from "lucide-react";
import { api } from "../lib/api.js";

export default function LessonsPanel({ refreshKey, onDeleted, onSelectLesson }) {
  const [lessons, setLessons] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [deletingId, setDeletingId] = useState(null);

  async function load() {
    setLoading(true);
    setError(null);
    try {
      const data = await api.listLessons();
      setLessons(data.lessons);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { load(); }, [refreshKey]);

  async function handleDelete(id) {
    if (!window.confirm(`Delete lesson "${id}"? This cannot be undone.`)) return;
    setDeletingId(id);
    try {
      await api.deleteLesson(id);
      setLessons((prev) => prev.filter((l) => l.lessonId !== id));
      onDeleted && onDeleted(id);
    } catch (err) {
      alert(`Failed to delete: ${err.message}`);
    } finally {
      setDeletingId(null);
    }
  }

  return (
    <div className="card">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
        <div className="card-title" style={{ marginBottom: 0 }}>
          <Library size={18} color="var(--teal)" />
          Ingested Lessons
        </div>
        <button className="btn btn-secondary btn-sm" onClick={load} disabled={loading}>
          <RefreshCw size={13} className={loading ? "spin" : ""} />
          Refresh
        </button>
      </div>
      <p className="card-desc">All lessons stored in the vector database.</p>

      {loading && (
        <div style={{ display: "flex", alignItems: "center", gap: 10, color: "var(--text-secondary)", fontSize: "0.85rem" }}>
          <span className="spinner" /> Loading lessons…
        </div>
      )}

      {error && (
        <div className="alert alert-error">
          <AlertCircle size={16} style={{ flexShrink: 0 }} />
          {error}
        </div>
      )}

      {!loading && !error && lessons.length === 0 && (
        <div style={{ textAlign: "center", padding: "40px 0", color: "var(--text-muted)" }}>
          <Library size={40} style={{ marginBottom: 12, opacity: 0.3 }} />
          <p>No lessons ingested yet.</p>
          <p style={{ fontSize: "0.82rem", marginTop: 4 }}>Go to the Ingest tab to add your first lesson.</p>
        </div>
      )}

      {!loading && lessons.length > 0 && (
        <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          {lessons.map((lesson) => (
            <div
              key={lesson.lessonId}
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                padding: "14px 16px",
                background: "var(--surface-2)",
                border: "1px solid var(--border)",
                borderRadius: "var(--radius-sm)",
                gap: 12,
                flexWrap: "wrap",
              }}
            >
              <div style={{ flex: 1, minWidth: 180 }}>
                <div style={{ fontWeight: 600, fontSize: "0.9rem", marginBottom: 4 }}>
                  {lesson.lessonId}
                </div>
                <div style={{ fontSize: "0.75rem", color: "var(--text-muted)", display: "flex", gap: 12, flexWrap: "wrap" }}>
                  <span>{lesson.chunkCount} chunks</span>
                  <span>{lesson.wordCount?.toLocaleString()} words</span>
                  <span>{new Date(lesson.ingestedAt).toLocaleString()}</span>
                </div>
              </div>
              <div style={{ display: "flex", gap: 8 }}>
                <button
                  className="btn btn-secondary btn-sm"
                  onClick={() => onSelectLesson(lesson.lessonId)}
                >
                  <Zap size={13} /> Generate Quiz
                </button>
                <button
                  className="btn btn-danger btn-sm"
                  onClick={() => handleDelete(lesson.lessonId)}
                  disabled={deletingId === lesson.lessonId}
                >
                  {deletingId === lesson.lessonId ? <span className="spinner" /> : <Trash2 size={13} />}
                  Delete
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
