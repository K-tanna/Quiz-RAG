# QuizRAG — AI-Powered Quiz Generator

A production-ready backend service that generates contextually accurate quizzes from lesson transcripts using a Retrieval-Augmented Generation (RAG) pipeline.

**Stack:** FastAPI · Gemini 2.5 Flash · ChromaDB · React (Vite)

---

## Table of Contents

1. [Architecture](#architecture)
2. [Quick Start (Local)](#quick-start-local)
3. [Docker Setup](#docker-setup)
4. [API Reference](#api-reference)
5. [Sample Requests & Responses](#sample-requests--responses)
6. [Deployment (Render.com)](#deployment-rendercom)
7. [Design Decisions & Trade-offs](#design-decisions--trade-offs)
8. [Error Handling](#error-handling)
9. [Project Structure](#project-structure)

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                        React Frontend                        │
│   Ingest Panel │ Quiz Config Panel │ Quiz Display │ Lessons  │
└────────────────────────┬────────────────────────────────────┘
                         │  HTTP / REST
┌────────────────────────▼────────────────────────────────────┐
│                   FastAPI Backend                            │
│                                                              │
│  POST /api/v1/ingest          POST /api/v1/generate-quiz    │
│  GET  /api/v1/lessons         DELETE /api/v1/lessons/{id}   │
│  GET  /api/v1/health                                         │
└──────────┬───────────────────────────┬──────────────────────┘
           │                           │
    ┌──────▼──────┐            ┌───────▼──────────┐
    │  Chunker    │            │  Vector Store    │
    │  (sentence- │            │  (ChromaDB       │
    │  boundary   │            │   persistent)    │
    │  overlap)   │            └───────┬──────────┘
    └──────┬──────┘                    │
           │                    cosine similarity
    ┌──────▼──────┐            ┌───────▼──────────┐
    │  Embedder   │            │  Quiz Generator  │
    │  Gemini     │            │  Gemini 2.5 Flash│
    │  embedding- │            │  + prompt eng.   │
    │  001        │            │  + validation    │
    └─────────────┘            └──────────────────┘
```

### RAG Pipeline

**Ingestion:**
1. Receive transcript → validate length & duplicate check
2. Split on sentence boundaries with configurable overlap (`CHUNK_SIZE=600`, `CHUNK_OVERLAP=100`)
3. Batch-embed chunks via `gemini-embedding-001` (task_type: `retrieval_document`)
4. Upsert to ChromaDB with full metadata (lessonId, chunkIndex, positions, timestamps)

**Generation:**
1. Embed a broad "quiz generation" query (task_type: `retrieval_query`) — maximises recall
2. Query ChromaDB for top-K chunks (2× question count, capped at 20)
3. Sort retrieved chunks by original position for narrative coherence
4. Build a structured prompt with difficulty, Bloom's Taxonomy, type distributions
5. Call Gemini 2.5 Flash with retry/backoff (up to 3 attempts)
6. Extract JSON (handles markdown fences, partial arrays)
7. Validate each question against Pydantic models, deduplicate, normalize
8. Return structured response

---

## Quick Start (Local)

### Prerequisites
- Python 3.11+
- Node.js 20+
- A free Gemini API key from [aistudio.google.com](https://aistudio.google.com)

### 1. Clone & configure

```bash
git clone <your-repo-url>
cd quiz-rag
cp .env.example .env
# Edit .env and set GEMINI_API_KEY=your_key_here
```

### 2. Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Backend is now at `http://localhost:8000`  
API docs: `http://localhost:8000/docs`

### 3. Frontend (development)

```bash
cd frontend
npm install
npm run dev
```

Frontend dev server: `http://localhost:5173` (proxies `/api` to `:8000`)

### 4. Frontend (production build served by FastAPI)

```bash
cd frontend
npm install
npm run build          # outputs to backend/static/
# Now FastAPI serves the UI at http://localhost:8000/
```

---

## Docker Setup

```bash
# Build and run everything in one container
cp .env.example .env
# Set GEMINI_API_KEY in .env

docker compose up --build
```

App available at `http://localhost:8000`

---

## API Reference

### `POST /api/v1/ingest`

Chunks, embeds, and stores a lesson transcript.

**Request:**
```json
{
  "lessonId": "lesson-001",
  "content": "Your lesson transcript..."
}
```

**Constraints:**
- `lessonId`: alphanumeric + hyphens/underscores, max 128 chars
- `content`: 100–500,000 characters
- Returns `409 Conflict` if `lessonId` already exists (use DELETE first)

**Response `201`:**
```json
{
  "lessonId": "lesson-001",
  "chunkCount": 12,
  "message": "Lesson 'lesson-001' ingested successfully in 3240ms.",
  "characterCount": 4821,
  "wordCount": 832
}
```

---

### `POST /api/v1/generate-quiz`

Retrieves context and generates a structured quiz.

**Request:**
```json
{
  "lessonId": "lesson-001",
  "questionCount": 10,
  "difficulty": "medium",
  "questionTypes": ["mcq", "true_false", "fill_blank", "short_answer"]
}
```

**Response `200`:**
```json
{
  "lessonId": "lesson-001",
  "difficulty": "medium",
  "questionCount": 10,
  "questionTypes": ["mcq", "true_false", "fill_blank", "short_answer"],
  "retrievedChunks": 14,
  "generationTimeMs": 8421,
  "questions": [
    {
      "questionId": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
      "question": "What is React?",
      "type": "mcq",
      "difficulty": "easy",
      "options": ["A JavaScript library", "A database", "A CSS framework", "A backend language"],
      "correctAnswer": "A JavaScript library",
      "explanation": "According to the transcript, React is a JavaScript library developed by Facebook for building user interfaces.",
      "bloomsLevel": "Remember"
    }
  ]
}
```

---

### `GET /api/v1/lessons`

Lists all ingested lessons.

---

### `GET /api/v1/lessons/{lessonId}`

Gets metadata for a specific lesson.

---

### `DELETE /api/v1/lessons/{lessonId}`

Removes all chunks for a lesson from the vector store.

---

### `GET /api/v1/health`

Returns service health status including ChromaDB and Gemini configuration check.

---

## Sample Requests & Responses

### Ingest

```bash
curl -X POST http://localhost:8000/api/v1/ingest \
  -H "Content-Type: application/json" \
  -d '{
    "lessonId": "react-intro-001",
    "content": "React is a JavaScript library for building user interfaces. It was developed by Facebook and released in 2013. React uses a component-based architecture where UIs are built from small, reusable pieces called components. The Virtual DOM is a key feature that makes React fast — it creates a lightweight copy of the real DOM and only updates what has actually changed. React introduced Hooks in version 16.8, which allow functional components to use state and lifecycle features previously only available in class components. useState is the most basic hook for managing local state, while useEffect handles side effects like data fetching and subscriptions."
  }'
```

### Generate Quiz

```bash
curl -X POST http://localhost:8000/api/v1/generate-quiz \
  -H "Content-Type: application/json" \
  -d '{
    "lessonId": "react-intro-001",
    "questionCount": 5,
    "difficulty": "medium",
    "questionTypes": ["mcq", "true_false", "fill_blank"]
  }'
```

---

## Deployment (Render.com)

1. Push the repository to GitHub.
2. Go to [render.com](https://render.com) → New → Web Service → Connect repo.
3. Render auto-detects `render.yaml`. Review the config.
4. Add the environment variable: `GEMINI_API_KEY = your_key`.
5. Click **Deploy**. A free persistent disk is provisioned for ChromaDB data.

Alternatively use **Railway**, **Fly.io**, or any Docker-capable host.

---

## Design Decisions & Trade-offs

### Why ChromaDB over FAISS/Qdrant?
ChromaDB offers persistent storage out of the box, a simple Python API, and no external service dependency. FAISS is faster but requires manual persistence; Qdrant needs a separate container. For a production-but-single-instance deployment, ChromaDB is the cleanest choice.

### Why sentence-boundary chunking?
Splitting on sentence endings instead of fixed character counts preserves semantic units. A chunk that cuts mid-sentence loses meaning for both embedding quality and LLM prompting. The 100-char overlap ensures context isn't lost at chunk boundaries.

### Why embed a generic retrieval query instead of the user's exact question?
The goal is to retrieve as much relevant lesson context as possible, not answer a specific question. A broad "comprehensive quiz covering key concepts" query retrieves more diverse chunks, which gives the LLM a richer context to generate varied questions from.

### Why sort retrieved chunks by original position before prompting?
Narrative order helps the LLM understand the lesson's logical flow — concepts build on each other. Ordering only by similarity score scrambles that structure.

### Why 2× question count for retrieval?
Each question ideally draws from a different part of the lesson. Fetching 2× the requested count ensures enough unique content for each question. Capped at `MAX_CONTEXT_CHUNKS=20` to keep prompt size manageable.

### Why validate inside a retry loop?
LLMs occasionally generate structurally invalid JSON or fail MCQ option uniqueness checks. Rather than surface these as user errors, the system retries generation up to 3 times with exponential backoff, producing better output in practice.

### Bonus features implemented
- **Bloom's Taxonomy** — every question includes a `bloomsLevel` field, and the prompt explicitly targets the appropriate Bloom's level for the chosen difficulty.
- **Export** — JSON and CSV export directly from the UI.
- **Streaming** — not implemented; Gemini's streaming API is supported but adds complexity. The timeout is set to 120s which is sufficient for 50 questions.

### Known limitations
- ChromaDB in single-process mode is not suitable for horizontal scaling. For multi-instance deployments, switch to Qdrant (via Docker) or pgvector.
- Free Gemini tier has rate limits: ~2 RPM for embedding, ~10 RPM for generation. The retry/backoff logic handles this gracefully.
- ChromaDB persistent disk on Render free tier may be slow; consider upgrading for production workloads.

---

## Error Handling

All errors return a consistent shape:

```json
{
  "error": "Human-readable message",
  "errorCode": "MACHINE_READABLE_CODE",
  "detail": "Additional context",
  "requestId": "uuid"
}
```

| Error Code | HTTP | When |
|---|---|---|
| `EMPTY_TRANSCRIPT` | 422 | Content is blank |
| `TRANSCRIPT_TOO_SHORT` | 422 | Content < 100 chars |
| `DUPLICATE_LESSON` | 409 | lessonId already ingested |
| `LESSON_NOT_FOUND` | 404 | lessonId not in vector DB |
| `INSUFFICIENT_CHUNKS` | 422 | No chunks retrieved |
| `EMBEDDING_ERROR` | 502 | Gemini embedding API failed |
| `EMBEDDING_RATE_LIMIT` | 502 | Gemini 429 on embedding |
| `LLM_ERROR` | 502 | Gemini generation failed |
| `LLM_TIMEOUT` | 502 | Generation took > 120s |
| `LLM_PARSE_ERROR` | 502 | Response not valid JSON |
| `LLM_RATE_LIMIT` | 502 | Gemini 429 on generation |
| `INVALID_QUIZ_OUTPUT` | 502 | All questions failed validation |
| `VECTOR_DB_ERROR` | 503 | ChromaDB read/write failed |
| `INTERNAL_ERROR` | 500 | Unexpected error |

---

## Project Structure

```
quiz-rag/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   ├── health.py       # GET /health
│   │   │   ├── ingest.py       # POST /ingest
│   │   │   ├── quiz.py         # POST /generate-quiz
│   │   │   └── lessons.py      # GET/DELETE /lessons
│   │   ├── core/
│   │   │   ├── config.py       # Pydantic settings
│   │   │   ├── exceptions.py   # Exception hierarchy
│   │   │   └── logging.py      # Structured logging
│   │   ├── models/
│   │   │   └── schemas.py      # All request/response models
│   │   ├── services/
│   │   │   ├── chunker.py      # Sentence-boundary chunking
│   │   │   ├── embedder.py     # Gemini embedding with retry
│   │   │   ├── vector_store.py # ChromaDB operations
│   │   │   └── quiz_generator.py # LLM prompt + validation
│   │   └── main.py             # FastAPI app factory
│   ├── requirements.txt
│   └── static/                 # Built frontend (generated)
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   │   ├── IngestPanel.jsx
│   │   │   ├── QuizPanel.jsx
│   │   │   ├── QuizDisplay.jsx
│   │   │   └── LessonsPanel.jsx
│   │   ├── lib/api.js          # API client
│   │   ├── App.jsx
│   │   └── index.css
│   ├── index.html
│   ├── package.json
│   └── vite.config.js          # Builds to backend/static
├── Dockerfile                  # Multi-stage: node build + python serve
├── docker-compose.yml
├── render.yaml                 # One-click Render deployment
├── .env.example
└── README.md
```
