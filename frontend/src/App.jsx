import React, { useState, useCallback } from "react";
import IngestPanel from "./components/IngestPanel.jsx";
import QuizPanel from "./components/QuizPanel.jsx";
import QuizDisplay from "./components/QuizDisplay.jsx";
import LessonsPanel from "./components/LessonsPanel.jsx";
import { BookOpen, Zap, Library } from "lucide-react";
import "./App.css";

const TABS = [
  { id: "ingest", label: "Ingest Lesson", icon: BookOpen },
  { id: "quiz", label: "Generate Quiz", icon: Zap },
  { id: "lessons", label: "My Lessons", icon: Library },
];

export default function App() {
  const [activeTab, setActiveTab] = useState("ingest");
  const [quiz, setQuiz] = useState(null);
  const [ingestedLessonId, setIngestedLessonId] = useState(null);
  const [lessonRefresh, setLessonRefresh] = useState(0);

  const handleQuizGenerated = useCallback((result) => {
    setQuiz(result);
  }, []);

  const handleIngested = useCallback((lessonId) => {
    setIngestedLessonId(lessonId);
    setLessonRefresh((n) => n + 1);
    setActiveTab("quiz");
  }, []);

  const handleLessonDeleted = useCallback(() => {
    setLessonRefresh((n) => n + 1);
  }, []);

  return (
    <div className="app">
      {/* ── Header ──────────────────────────────────────────── */}
      <header className="app-header">
        <div className="header-inner">
          <div className="logo">
            <span className="logo-icon">⚡</span>
            <span className="logo-text">QuizRAG</span>
            <span className="logo-sub">AI Quiz Generator</span>
          </div>
          <nav className="nav-tabs">
            {TABS.map(({ id, label, icon: Icon }) => (
              <button
                key={id}
                className={`nav-tab ${activeTab === id ? "active" : ""}`}
                onClick={() => setActiveTab(id)}
              >
                <Icon size={15} />
                {label}
              </button>
            ))}
          </nav>
        </div>
      </header>

      {/* ── Main ────────────────────────────────────────────── */}
      <main className="app-main">
        {activeTab === "ingest" && (
          <IngestPanel onIngested={handleIngested} />
        )}
        {activeTab === "quiz" && (
          <div className="quiz-workspace">
            <QuizPanel
              defaultLessonId={ingestedLessonId}
              onQuizGenerated={handleQuizGenerated}
            />
            {quiz && <QuizDisplay quiz={quiz} />}
          </div>
        )}
        {activeTab === "lessons" && (
          <LessonsPanel
            refreshKey={lessonRefresh}
            onDeleted={handleLessonDeleted}
            onSelectLesson={(id) => {
              setIngestedLessonId(id);
              setActiveTab("quiz");
            }}
          />
        )}
      </main>

      {/* ── Footer ──────────────────────────────────────────── */}
      <footer className="app-footer">
        <span>Powered by Gemini · ChromaDB · FastAPI</span>
      </footer>
    </div>
  );
}
