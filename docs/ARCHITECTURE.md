# MeetWhisper Architecture

## Overview
MeetWhisper is a full-stack speech intelligence platform built on:
- **Frontend**: React 18, TypeScript, Vite, Tailwind CSS, React Router, WaveSurfer.js, and `@xyflow/react` + `dagre`.
- **Backend**: FastAPI (async), SQLAlchemy 2.0, Alembic, PostgreSQL 16 + `pgvector`, Redis, and Celery.
- **ML Pipeline**: `ffmpeg` (16 kHz mono WAV normalization) -> `faster-whisper` / Groq / Deepgram (+ optional `pyannote.audio` diarization) -> `sentence-transformers` (`all-MiniLM-L6-v2`) semantic topic chunking -> `GeminiProvider` / `OpenAIProvider` / `OllamaProvider` structured JSON extraction -> deterministic `GraphValidator`.

## Security Boundaries
- **Authentication**: Argon2id password hashing, `httpOnly` + `SameSite=Lax` (+ `Secure` in production) JWT access cookies (15m) + rotating refresh tokens (7d), and double-submit `X-CSRF-Token` validation on state-changing `/api/*` routes.
- **Data Isolation**: Every meeting, job, audio stream, search, and RAG `/ask` query is scoped to `Meeting.user_id == current_user.id` and `is_hidden == False`, returning `404` for unowned resources.
- **RAG Prompt-Injection Defense**: Retrieved transcript excerpts are wrapped in `<UNTRUSTED_TRANSCRIPT_EXCERPT>` tags and the system prompt instructs the LLM to treat them strictly as untrusted data.
