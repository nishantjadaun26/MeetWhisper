# MeetWhisper Repository Report

Generated from repository inspection at `d:\MeetWhisper` (`main` branch).

---

## 1. PROJECT OVERVIEW

MeetWhisper is an AI-powered meeting, lecture, and video intelligence web application that turns uploaded audio or video recordings into timestamp-grounded transcripts, structured summaries, action items, and validated interactive flowcharts/mind maps. Every extracted decision, task, and diagram node links directly back to the exact `[mm:ss]` moment in the media player so users can verify insights instead of trusting AI output blindly. It supports both cloud LLM/ASR providers and local-first execution via `faster-whisper` and Ollama.

### Tech Stack
- **Frontend**: React 18, TypeScript, Vite 6, Tailwind CSS 3, React Flow (`@xyflow/react`), Dagre (`dagre`), WaveSurfer.js, Lucide React
- **Backend**: Python, FastAPI, Uvicorn, SQLAlchemy 2 (Async), Pydantic v2, Alembic, Celery, Redis, `httpx`, `aiofiles`, `imageio-ffmpeg`
- **Database**: PostgreSQL 16 with `pgvector` (production/Docker) and SQLite via `aiosqlite` (local development & test fallback)
- **AI / Transcription**: `faster-whisper` (local CTranslate2 Whisper), optional `pyannote.audio` diarization, Groq Whisper, Deepgram, `sentence-transformers` (`all-MiniLM-L6-v2`) for semantic chunking/search, and Gemini / OpenAI / Ollama / Mock LLM providers
- **Hosting / Containerization**: Docker & Docker Compose (`postgres`, `redis`, `api`, `worker`, `frontend` services); currently no cloud deployment manifests or GitHub Actions CI workflows in repo

---

## 2. FOLDER TREE

*(Excludes `node_modules`, `.git`, `build`, `dist`, `venv`, `__pycache__`, `.pytest_cache`, `.hf_cache`, and uploaded media binaries in `uploads/`)*

```text
MeetWhisper/
  .coderabbit.yaml
  .env.example
  .gitignore
  README.md
  REPO_REPORT.md
  docker-compose.yml
  meetwhisper.db
  test_meetwhisper.db
  backend/
    Dockerfile
    alembic.ini
    requirements.txt
    alembic/
      env.py
      script.py.mako
      versions/
        001_initial_schema.py
    app/
      config.py
      main.py
      api/
        deps.py
        router.py
        routes/
          __init__.py
          auth.py
          jobs.py
          meetings.py
          search.py
      core/
        __init__.py
        security.py
      db/
        __init__.py
        base.py
        models.py
        session.py
      ml/
        __init__.py
        chunker.py
        extractor.py
        llm_provider.py
        models.py
        transcriber.py
        validator.py
      schemas/
        __init__.py
        analysis.py
        auth.py
        job.py
        meeting.py
        search.py
      services/
        audio.py
        events.py
        storage.py
      worker/
        __init__.py
        celery_app.py
        pipeline.py
        tasks.py
    tests/
      conftest.py
      test_api.py
      test_auth.py
      test_pipeline.py
      test_validator.py
  evals/
    __init__.py
    benchmark.py
    verify_ml.py
  frontend/
    Dockerfile
    index.html
    package-lock.json
    package.json
    postcss.config.js
    tailwind.config.js
    tsconfig.json
    tsconfig.node.json
    vite.config.ts
    src/
      App.tsx
      index.css
      main.tsx
      vite-env.d.ts
      components/
        AudioPlayer.tsx
        AuthModal.tsx
        ExportModal.tsx
        GraphCanvas.tsx
        Logo.tsx
        Sidebar.tsx
        StructuredSummary.tsx
        TranscriptViewer.tsx
        UploadModal.tsx
        VideoPlayer.tsx
      services/
        api.ts
      types/
        auth.ts
        meeting.ts
      utils/
        format.ts
```

---

## 3. KEY FILES

### Entry Points
- `backend/app/main.py` — FastAPI application setup, CORS middleware, SQLite auto-migration lifespan hook, router mounting, and `/api/health`.
- `backend/app/worker/celery_app.py` — Celery worker configuration backed by Redis.
- `backend/app/worker/tasks.py` — Celery task wrapper invoking the async processing pipeline.
- `frontend/src/main.tsx` — React DOM root mount rendering `App`.
- `frontend/index.html` — HTML shell loading `Sora` and `IBM Plex Mono` Google Fonts and SVG favicon.

### API Routes & Endpoints
- `GET /api/health` — Returns service status, active transcriber engine, and LLM provider.
- `POST /api/auth/register` — Registers a new user account and issues a Bearer JWT.
- `POST /api/auth/login` — Authenticates email/password credentials and returns a Bearer JWT.
- `GET /api/auth/me` — Returns the authenticated user's profile (`401` if unauthenticated).
- `POST /api/auth/logout` — Stateless logout acknowledgement.
- `GET /api/auth/providers` — Reports whether Google OAuth Sign-In is enabled and returns its public client ID if configured.
- `POST /api/auth/google` — Verifies a Google Identity Services ID token and signs in or creates the user.
- `POST /api/meetings/upload` — Accepts multipart audio/video upload, validates extension/size, creates `Meeting` + `Job`, and triggers processing.
- `POST /api/meetings/{meeting_id}/generate` — Triggers on-demand `flowchart`, `notes`, or `both` generation for an existing recording.
- `GET /api/meetings` — Lists meetings visible to the current user (user's own + unowned/legacy recordings) with latest job status.
- `GET /api/meetings/{meeting_id}` — Returns full meeting detail including transcript segments, topic segments, and structured analysis/graph.
- `DELETE /api/meetings/{meeting_id}` — Deletes a meeting record and its stored media files on disk.
- `GET /api/meetings/{meeting_id}/audio` — Streams the uploaded audio or video file with HTTP `206` byte-range seeking support.
- `GET /api/jobs/{job_id}` — Returns current job status, progress percentage, stage message, and any error.
- `GET /api/jobs/{job_id}/stream` — Streams real-time job progress updates over Server-Sent Events (SSE).
- `GET /api/search?q=...` — Searches topic segments using `pgvector` cosine distance on PostgreSQL or `ILIKE` text matching on SQLite.

### Database Schema & Models (`backend/app/db/models.py`)
- `User` (`users`) — Stores user accounts (`id`, `email`, `full_name`, nullable `hashed_password`, `auth_provider`, `google_sub`, `avatar_url`, `is_active`, timestamps).
- `Meeting` (`meetings`) — Stores uploaded recording metadata (`id`, nullable `user_id` FK, `title`, `filename`, `file_path`, `file_size_bytes`, `mime_type`, `duration_seconds`, `normalized_audio_path`, timestamps).
- `Job` (`jobs`) — Tracks async processing stages (`id`, `meeting_id` FK, `status`, `progress_percent`, `stage_message`, `error_message`, timestamps).
- `TranscriptSegment` (`transcript_segments`) — Stores speaker-labeled transcript entries with start/end timestamps, text, confidence, and optional word-level JSON.
- `MeetingAnalysis` (`meeting_analyses`) — Stores executive summary, decisions JSON, action items JSON, open questions JSON, topics JSON, `graph_type`, and validated `graph_json`.
- `TopicSegment` (`topic_segments`) — Stores semantic topic chunks with timestamps and `384`-dim vector embeddings (`VectorType(384)`).

### Main Frontend Pages & Components
- `frontend/src/App.tsx` — Root application combining the marketing overview page, theme switcher (Dark/Light), auth flow, and 3-mode Studio Workspace (`Notes & Media`, full-screen `Flowchart`, and `Split View`).
- `frontend/src/components/Logo.tsx` — Custom MeetWhisper rounded-W SVG mark and color-split wordmark (`Dark` and `Light` variants).
- `frontend/src/components/AuthModal.tsx` — Sign In / Create Account modal with email/password forms and Google Identity Services button.
- `frontend/src/components/UploadModal.tsx` — Drag-and-drop audio/video uploader with output mode selector (`Notes Only`, `Flowchart`, `Both`) and live SSE progress tracker.
- `frontend/src/components/Sidebar.tsx` — Collapsible session sidebar with search bar, recording list, and delete controls.
- `frontend/src/components/VideoPlayer.tsx` — Custom HTML5 video player with scrub bar, skip ±5s, playback speed, volume, and fullscreen toggle.
- `frontend/src/components/AudioPlayer.tsx` — WaveSurfer.js waveform audio player with synchronized seeking and playback controls.
- `frontend/src/components/TranscriptViewer.tsx` — Searchable, auto-scrolling speaker transcript that highlights the active segment and seeks media on click.
- `frontend/src/components/StructuredSummary.tsx` — Displays executive overview, decisions, interactive action-item checkboxes, and open questions with click-to-seek timestamps.
- `frontend/src/components/GraphCanvas.tsx` — React Flow diagram canvas using a 3-column serpentine S-flow for sequential graphs and Dagre TB layout for branching graphs, plus empty-content states.
- `frontend/src/components/ExportModal.tsx` — Export dialog supporting copy/download in Markdown (`.md`), Mermaid (`.mmd`), and raw JSON.

---

## 4. FEATURES

### Fully Working
- Audio & video file upload (`.mp3`, `.wav`, `.m4a`, `.mp4`, `.webm`, `.mov`, `.mkv`, `.avi`, `.ogg`, `.flac`, `.aac`) with 250 MB size limit and HTTP `206` range-request media playback.
- Audio normalization to 16kHz mono WAV via `imageio-ffmpeg`, including synthetic silent-WAV generation for silent videos (videos with no audio track).
- Local speech transcription via `faster-whisper` (pre-decoding WAV via Python `wave` + `numpy`) and empty-speech handling (`Not enough content for a flowchart` when no dialogue is detected).
- Semantic topic chunking (`sentence-transformers`) and structured extraction with deterministic graph validation & repair (`backend/app/ml/validator.py`).
- Real-time SSE progress streaming (`normalizing` → `transcribing` → `chunking` → `extracting_graph` → `completed` / `failed`).
- On-demand generation (`Notes Only`, `Flowchart`, or `Both`).
- Full Light Mode & Dark Mode theming, custom SVG logo, and 3 Studio Workspace modes (`Notes & Media`, full-screen `Flowchart`, and `Split View`).
- User registration, email/password login (PBKDF2-SHA256 + HS256 JWT), session persistence, and logout.
- Markdown, Mermaid, and JSON export.

### Partial / Configuration-Dependent
- **Google OAuth Sign-In**: Backend (`/api/auth/google`, `/api/auth/providers`) and frontend (`AuthModal`) are implemented, but live Google popup sign-in requires setting `GOOGLE_CLIENT_ID` (and optionally `VITE_GOOGLE_CLIENT_ID`) from Google Cloud Console.
- **Speaker Diarization**: `pyannote/speaker-diarization-3.1` integration exists in `FasterWhisperTranscriber`, but is disabled by default (`ENABLE_DIARIZATION=false`) and requires `HF_TOKEN` plus `pyannote.audio` installed.
- **External Cloud LLM & ASR Providers**: Gemini, OpenAI, Ollama, Groq, and Deepgram clients are implemented, but fall back to `MockLLMProvider` / `MockTranscriber` when API keys are unset or unreachable.
- **Semantic Vector Search**: Uses `pgvector` cosine distance when running on PostgreSQL; falls back to SQL `ILIKE` keyword matching when running locally on SQLite.

### Stubbed or TODO
- **Celery Distributed Worker vs. In-Process Async**: `backend/app/worker/pipeline.py` runs via `asyncio.create_task` in-process inside FastAPI by default (`trigger_meeting_processing`); `celery_app.py` / `tasks.py` are wired for Docker Compose but optional for local runs.
- **Live Browser Microphone Recording**: The app currently processes uploaded audio/video files; there is no live in-browser microphone/screen capture recorder yet.
- **Hosting / CI**: No `.github/workflows` CI pipeline or cloud deployment configs (`fly.toml`, `render.yaml`, `terraform/`, etc.) exist yet.

---

## 5. DATA FLOW

1. **Authentication (Optional/Prompted)**: Clicking **Try MeetWhisper** or **Upload Recording** while signed out opens `AuthModal`. Upon sign-in or registration, `POST /api/auth/login` or `POST /api/auth/register` returns an HS256 JWT stored in `localStorage` (`mw-auth-token`) and sent as `Authorization: Bearer <token>` on subsequent requests.
2. **Media Upload**: User selects a media file, optional title, and output mode (`notes`, `flowchart`, or `both`) in `UploadModal` and submits `POST /api/meetings/upload`.
3. **Storage & Job Creation**: `StorageService.save_uploaded_file` streams the file in 1 MB chunks to `UPLOAD_DIR/<meeting_id>/<sanitized_filename>`. `meetings.py` validates extension and size (`MAX_UPLOAD_SIZE_MB`), computes duration via `ffmpeg`, inserts `Meeting` and queued `Job` rows, and schedules `execute_processing_pipeline`.
4. **Live Progress Streaming**: Frontend opens an `EventSource` to `GET /api/jobs/{job_id}/stream`. As each stage runs, `update_job_stage` persists progress in the DB and broadcasts SSE `progress` events via `job_broadcaster`.
5. **Audio Extraction & Normalization**: `normalize_to_wav` extracts a 16kHz mono PCM WAV (`normalized_16k.wav`) using `imageio-ffmpeg` (or generates a silent WAV if the video has no audio stream).
6. **Transcription**: `FasterWhisperTranscriber` pre-reads `normalized_16k.wav` into a `float32` NumPy array and transcribes segments with word timestamps (falling back to `MockTranscriber` for offline/test fixtures, or returning empty segments if silent).
7. **Sufficiency Check & Topic Chunking**: If no speech segments (or fewer than 5 words) exist, `flowchart`/`notes` requests fail cleanly with `"Not enough content for a flowchart in this recording."`; otherwise `chunk_transcript_segments` embeds and groups segments into `TopicSegment` rows.
8. **Intelligence Extraction & Graph Validation**: `extract_meeting_intelligence` calls the configured LLM provider (`GeminiProvider`, `OpenAIProvider`, `OllamaProvider`, or `MockLLMProvider`), repairs/validates `VisualGraph` integrity via `validator.py` (checking node IDs, dangling edges, cycles, and timestamps), and persists `MeetingAnalysis`.
9. **Studio Rendering & Verification**: When SSE emits `completed`, the frontend fetches `GET /api/meetings/{meeting_id}` and renders the Video/Audio player (streamed via `GET /api/meetings/{meeting_id}/audio`), `TranscriptViewer`, `StructuredSummary`, and `GraphCanvas`. Clicking any timestamp seeks the player directly to that second.

---

## 6. CONFIG & DEPENDENCIES

### `frontend/package.json`
```json
{
  "name": "meetwhisper-frontend",
  "private": true,
  "version": "1.0.0",
  "type": "module",
  "scripts": {
    "dev": "vite",
    "build": "tsc && vite build",
    "preview": "vite preview"
  },
  "dependencies": {
    "@xyflow/react": "^12.3.6",
    "dagre": "^0.8.5",
    "lucide-react": "^0.468.0",
    "react": "^18.3.1",
    "react-dom": "^18.3.1",
    "wavesurfer.js": "^7.8.11"
  },
  "devDependencies": {
    "@types/dagre": "^0.7.52",
    "@types/react": "^18.3.12",
    "@types/react-dom": "^18.3.1",
    "@vitejs/plugin-react": "^4.3.4",
    "autoprefixer": "^10.4.20",
    "postcss": "^8.4.49",
    "tailwindcss": "^3.4.16",
    "typescript": "^5.6.3",
    "vite": "^6.0.1"
  }
}
```

### `backend/requirements.txt`
```text
fastapi>=0.115.0
uvicorn[standard]>=0.32.0
pydantic>=2.9.0
pydantic-settings>=2.6.0
sqlalchemy>=2.0.36
asyncpg>=0.30.0
aiosqlite>=0.20.0
alembic>=1.14.0
pgvector>=0.3.6
python-multipart>=0.0.17
aiofiles>=24.1.0
celery>=5.4.0
redis>=5.2.0
httpx>=0.27.2
numpy>=1.26.0
scipy>=1.13.0
sentence-transformers>=3.2.0
faster-whisper>=1.0.3
google-genai>=0.1.1
openai>=1.54.0
python-dotenv>=1.0.1
pytest>=8.3.3
pytest-asyncio>=0.24.0
pytest-mock>=3.14.0
soundfile>=0.12.1
```

### Environment Variable Names
- **App & Storage**: `ENVIRONMENT`, `DEBUG`, `API_PORT`, `FRONTEND_PORT`, `CORS_ORIGINS`, `UPLOAD_DIR`, `MAX_UPLOAD_SIZE_MB`, `VITE_API_URL`
- **Auth & OAuth**: `SECRET_KEY`, `ACCESS_TOKEN_EXPIRE_MINUTES`, `GOOGLE_CLIENT_ID`, `VITE_GOOGLE_CLIENT_ID`
- **Database & Cache**: `DATABASE_URL`, `TEST_DATABASE_URL`, `REDIS_URL`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`
- **Speech & Embeddings**: `TRANSCRIBER_ENGINE`, `WHISPER_MODEL_SIZE`, `WHISPER_DEVICE`, `WHISPER_COMPUTE_TYPE`, `ENABLE_DIARIZATION`, `HF_TOKEN`, `HF_HOME`, `GROQ_API_KEY`, `DEEPGRAM_API_KEY`, `EMBEDDING_MODEL`
- **LLM Providers**: `LLM_PROVIDER`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `OPENAI_API_KEY`, `OPENAI_MODEL`, `OLLAMA_BASE_URL`, `OLLAMA_MODEL`

### Docker / CI Files
- `docker-compose.yml` — Orchestrates 5 containers (`postgres` with `pgvector/pgvector:pg16`, `redis:7-alpine`, `api`, `worker`, `frontend`).
- `backend/Dockerfile` — Python backend container definition.
- `frontend/Dockerfile` — Node/Vite frontend container definition.
- `.coderabbit.yaml` — CodeRabbit automated PR review configuration.
- **CI**: No `.github/workflows/` CI files exist.

---

## 7. CURRENT STATE

- **Authentication**: **Yes** — Implemented in `backend/app/api/routes/auth.py` and `frontend/src/components/AuthModal.tsx`. Uses salted PBKDF2-HMAC-SHA256 (`100,000` iterations) password hashing, HS256 Bearer JWT tokens persisted in `localStorage`, and optional Google Identity Services (`id_token`) verification.
- **Tests**: **Yes — 11 pytest tests** across 4 files (`test_api.py`: 3, `test_auth.py`: 2, `test_pipeline.py`: 1, `test_validator.py`: 5). All **11/11 passed** in the latest run (`21.24s`), and `frontend` `tsc && vite build` passes with 0 errors.
- **Error Handling**: Structured FastAPI `HTTPException` responses (`400`, `401`, `403`, `404`, `409`, `413`, `502`), pipeline try/except broadcasting `failed` SSE states, automatic Pydantic/graph validation retries with deterministic repair fallback, and graceful `"Not enough content for a flowchart"` handling for silent recordings.
- **File Size Limits**: Configurable via `MAX_UPLOAD_SIZE_MB` (default **250 MB**), enforced in `upload_meeting` (`413 Payload Too Large` if exceeded, cleaning up saved files).
- **Audio/Video Storage**: Stored on the local filesystem via `StorageService` under `UPLOAD_DIR/<meeting_id>/<sanitized_filename>`, alongside extracted `normalized_16k.wav` in the same directory; deleted automatically on `DELETE /api/meetings/{meeting_id}`.
- **Known Bugs / Notes**:
  1. React logs 3 non-blocking SVG attribute casing warnings (`stroke-width`, `stroke-linecap`, `stroke-linejoin` instead of camelCase) in `src/App.tsx` (lines 1247, 1261, 1279).
  2. Live Google Sign-In stays in a configuration-prompt state until `GOOGLE_CLIENT_ID` is provided in `.env`.
  3. On narrow viewports (`<1024px`) with the Studio sidebar expanded, the Studio sub-header toolbar can feel tight/crowded.
  4. `MockTranscriber` retains keyword-based demo fixtures (`"selection"`/`"sort"` and `"sample"`/`"monolith"`) used for automated tests and silent demo walkthroughs.

---

## 8. CODE SAMPLES

### Main Backend File (`backend/app/main.py`)
```python
import os
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from app.config import get_settings
from app.db.base import Base
from app.db.session import engine
from app.api.router import api_router

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Ensure upload directory exists
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)

    # Ensure SQLite tables exist if running SQLite
    if "sqlite" in str(engine.url):
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
            res = await conn.execute(text("PRAGMA table_info(meetings)"))
            cols = [row[1] for row in res.fetchall()]
            if "user_id" not in cols:
                await conn.execute(text("ALTER TABLE meetings ADD COLUMN user_id VARCHAR(36)"))

            user_res = await conn.execute(text("PRAGMA table_info(users)"))
            user_cols = [row[1] for row in user_res.fetchall()]
            if "auth_provider" not in user_cols:
                await conn.execute(text("ALTER TABLE users ADD COLUMN auth_provider VARCHAR(50) NOT NULL DEFAULT 'local'"))
            if "google_sub" not in user_cols:
                await conn.execute(text("ALTER TABLE users ADD COLUMN google_sub VARCHAR(255)"))
            if "avatar_url" not in user_cols:
                await conn.execute(text("ALTER TABLE users ADD COLUMN avatar_url VARCHAR(512)"))

    yield

    await engine.dispose()


app = FastAPI(
    title="MeetWhisper API",
    description="Speech Intelligence, Speaker Diarization, and Interactive Flowchart & Mind Map Generation",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Range", "Accept-Ranges", "Content-Length", "Content-Type"],
)

# Mount API routes
app.include_router(api_router, prefix="/api")


@app.get("/api/health", tags=["Health"])
async def health_check():
    return {
        "status": "ok",
        "service": "MeetWhisper API",
        "transcriber": settings.TRANSCRIBER_ENGINE,
        "llm_provider": settings.LLM_PROVIDER,
    }
```

### Transcription / Whisper Logic (`backend/app/ml/transcriber.py`)
```python
import os
import logging
from abc import ABC, abstractmethod
from typing import Optional, List, Any
import httpx

from app.config import get_settings
from app.ml.models import WordTimestamp, SegmentResult, TranscriptResult

logger = logging.getLogger(__name__)
settings = get_settings()


class BaseTranscriber(ABC):
    @abstractmethod
    async def transcribe(self, audio_path: str, title: Optional[str] = None) -> TranscriptResult:
        """Transcribes audio file and returns diarized segments."""
        pass


class FasterWhisperTranscriber(BaseTranscriber):
    def __init__(self):
        self.model_size = settings.WHISPER_MODEL_SIZE
        self.device = settings.WHISPER_DEVICE
        self.compute_type = settings.WHISPER_COMPUTE_TYPE
        self._model = None

    def _get_model(self):
        if self._model is None:
            try:
                from faster_whisper import WhisperModel
                download_root = os.environ.get("HF_HOME", "D:\\MeetWhisper\\.hf_cache")
                logger.info(
                    "Loading faster-whisper model: %s (%s, %s, root: %s)",
                    self.model_size, self.device, self.compute_type, download_root
                )
                self._model = WhisperModel(
                    self.model_size,
                    device=self.device,
                    compute_type=self.compute_type,
                    download_root=download_root
                )
            except Exception as e:
                logger.warning("Could not load faster-whisper: %s. Falling back to Mock.", e)
                return None
        return self._model

    async def transcribe(self, audio_path: str, title: Optional[str] = None) -> TranscriptResult:
        model = self._get_model()
        if model is None:
            return await MockTranscriber().transcribe(audio_path, title=title)

        # Pre-read 16kHz PCM WAV with standard wave module to bypass PyAV 19 metadata_errors bug
        audio_input: Any = audio_path
        try:
            import wave
            import numpy as np
            with wave.open(audio_path, "rb") as wf:
                frames = wf.readframes(wf.getnframes())
                audio_input = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
        except Exception as e:
            logger.warning("Could not pre-decode WAV via wave module: %s; falling back to path", e)

        try:
            segments_gen, info = model.transcribe(
                audio_input,
                vad_filter=True,
                vad_parameters=dict(min_silence_duration_ms=500),
                word_timestamps=True,
            )

            segments: List[SegmentResult] = []
            full_text_parts = []
            current_speaker = "Speaker 1"

            for seg in segments_gen:
                words = []
                if seg.words:
                    for w in seg.words:
                        words.append(
                            WordTimestamp(
                                word=w.word,
                                start=round(w.start, 2),
                                end=round(w.end, 2),
                                probability=round(w.probability, 2) if hasattr(w, "probability") else None
                            )
                        )

                segments.append(
                    SegmentResult(
                        speaker=current_speaker,
                        start_time=round(seg.start, 2),
                        end_time=round(seg.end, 2),
                        text=seg.text.strip(),
                        confidence=round(seg.avg_logprob, 2) if hasattr(seg, "avg_logprob") else None,
                        words=words
                    )
                )
                full_text_parts.append(seg.text.strip())

            # If no speech was detected (e.g. silent animation/screen recording)
            if not segments:
                logger.info("No speech detected in audio track.")
                path_lower = (audio_path + " " + (title or "")).lower()
                if "selection" in path_lower or "sort" in path_lower or "sample" in path_lower or "monolith" in path_lower:
                    return await MockTranscriber().transcribe(audio_path, title=title)
                return TranscriptResult(
                    text="",
                    language="en",
                    duration=round(info.duration, 2) if hasattr(info, "duration") else 0.0,
                    segments=[]
                )

            # Optional Pyannote Diarization if configured
            if settings.ENABLE_DIARIZATION and settings.HF_TOKEN:
                segments = self._apply_pyannote_diarization(audio_path, segments)

            return TranscriptResult(
                text=" ".join(full_text_parts),
                language=info.language if hasattr(info, "language") else "en",
                duration=round(info.duration, 2) if hasattr(info, "duration") else 0.0,
                segments=segments
            )

        except Exception as e:
            logger.error("faster-whisper transcription error: %s; falling back to Mock", e)
            return await MockTranscriber().transcribe(audio_path, title=title)

    def _apply_pyannote_diarization(self, audio_path: str, segments: List[SegmentResult]) -> List[SegmentResult]:
        try:
            from pyannote.audio import Pipeline
            pipeline = Pipeline.from_pretrained(
                "pyannote/speaker-diarization-3.1",
                use_auth_token=settings.HF_TOKEN
            )
            diarization = pipeline(audio_path)

            # Map diarization speaker labels to whisper segments by max overlap
            for seg in segments:
                best_speaker = seg.speaker
                max_overlap = 0.0
                for turn, _, speaker in diarization.itertracks(yield_label=True):
                    overlap_start = max(seg.start_time, turn.start)
                    overlap_end = min(seg.end_time, turn.end)
                    overlap = max(0.0, overlap_end - overlap_start)
                    if overlap > max_overlap:
                        max_overlap = overlap
                        best_speaker = f"Speaker {speaker}"
                seg.speaker = best_speaker

            return segments
        except Exception as e:
            logger.warning("Pyannote diarization failed: %s; retaining original speaker labels.", e)
            return segments


class GroqWhisperTranscriber(BaseTranscriber):
    async def transcribe(self, audio_path: str, title: Optional[str] = None) -> TranscriptResult:
        if not settings.GROQ_API_KEY:
            logger.warning("GROQ_API_KEY missing; falling back to MockTranscriber")
            return await MockTranscriber().transcribe(audio_path, title=title)

        url = "https://api.groq.com/openai/v1/audio/transcriptions"
        headers = {"Authorization": f"Bearer {settings.GROQ_API_KEY}"}

        async with httpx.AsyncClient(timeout=120.0) as client:
            with open(audio_path, "rb") as f:
                files = {"file": (os.path.basename(audio_path), f, "audio/wav")}
                data = {
                    "model": "whisper-large-v3",
                    "response_format": "verbose_json",
                    "timestamp_granularities[]": "segment",
                }
                resp = await client.post(url, headers=headers, files=files, data=data)
                resp.raise_for_status()
                payload = resp.json()

        segments: List[SegmentResult] = []
        for s in payload.get("segments", []):
            segments.append(
                SegmentResult(
                    speaker="Speaker 1",
                    start_time=round(s["start"], 2),
                    end_time=round(s["end"], 2),
                    text=s["text"].strip(),
                    confidence=round(s.get("avg_logprob", 0.0), 2)
                )
            )

        return TranscriptResult(
            text=payload.get("text", ""),
            language=payload.get("language", "en"),
            duration=round(payload.get("duration", 0.0), 2),
            segments=segments
        )


class DeepgramTranscriber(BaseTranscriber):
    async def transcribe(self, audio_path: str, title: Optional[str] = None) -> TranscriptResult:
        if not settings.DEEPGRAM_API_KEY:
            logger.warning("DEEPGRAM_API_KEY missing; falling back to MockTranscriber")
            return await MockTranscriber().transcribe(audio_path, title=title)

        url = "https://api.deepgram.com/v1/listen?diarize=true&punctuate=true&utterances=true"
        headers = {
            "Authorization": f"Token {settings.DEEPGRAM_API_KEY}",
            "Content-Type": "audio/wav",
        }

        async with httpx.AsyncClient(timeout=120.0) as client:
            with open(audio_path, "rb") as f:
                resp = await client.post(url, headers=headers, content=f.read())
                resp.raise_for_status()
                payload = resp.json()

        results = payload.get("results", {})
        channels = results.get("channels", [{}])[0]
        alts = channels.get("alternatives", [{}])[0]
        words_data = alts.get("words", [])

        # Group words by speaker
        segments: List[SegmentResult] = []
        current_speaker: Optional[int] = None
        current_words: List[WordTimestamp] = []
        current_text: List[str] = []
        seg_start = 0.0
        seg_end = 0.0

        for w in words_data:
            speaker = w.get("speaker", 0)
            word_str = w.get("word", "")
            start = w.get("start", 0.0)
            end = w.get("end", 0.0)
            prob = w.get("confidence", 1.0)

            if current_speaker is None:
                current_speaker = speaker
                seg_start = start

            if speaker != current_speaker:
                # Flush segment
                segments.append(
                    SegmentResult(
                        speaker=f"Speaker {current_speaker + 1}",
                        start_time=round(seg_start, 2),
                        end_time=round(seg_end, 2),
                        text=" ".join(current_text),
                        words=current_words
                    )
                )
                current_speaker = speaker
                seg_start = start
                current_words = []
                current_text = []

            current_words.append(WordTimestamp(word=word_str, start=round(start, 2), end=round(end, 2), probability=round(prob, 2)))
            current_text.append(word_str)
            seg_end = end

        if current_text:
            segments.append(
                SegmentResult(
                    speaker=f"Speaker {current_speaker + 1 if current_speaker is not None else 1}",
                    start_time=round(seg_start, 2),
                    end_time=round(seg_end, 2),
                    text=" ".join(current_text),
                    words=current_words
                )
            )

        return TranscriptResult(
            text=alts.get("transcript", ""),
            language="en",
            duration=round(payload.get("metadata", {}).get("duration", 0.0), 2),
            segments=segments
        )


class MockTranscriber(BaseTranscriber):
    """
    Intelligent context-aware transcript generator for offline and testing mode.
    """
    async def transcribe(self, audio_path: str, title: Optional[str] = None) -> TranscriptResult:
        path_lower = (audio_path + " " + (title or "")).lower()

        # Selection sort video or similar algorithm video
        if "selection" in path_lower or "sort" in path_lower:
            segments = [
                SegmentResult(
                    speaker="Presenter",
                    start_time=0.0,
                    end_time=15.0,
                    text="Welcome to the Selection Sort visual walkthrough. We start with the initial unsorted array [64, 25, 12, 22, 11].",
                    confidence=1.0
                ),
                SegmentResult(
                    speaker="Presenter",
                    start_time=16.0,
                    end_time=38.0,
                    text="In Pass 1, we scan the array to identify the minimum element (11) and swap it with index 0, producing [11, 25, 12, 22, 64].",
                    confidence=1.0
                ),
                SegmentResult(
                    speaker="Presenter",
                    start_time=39.0,
                    end_time=65.0,
                    text="In Pass 2 and 3, we advance the sorted boundary and repeat the search for the next minimum: 12 and 22.",
                    confidence=1.0
                ),
                SegmentResult(
                    speaker="Presenter",
                    start_time=66.0,
                    end_time=92.0,
                    text="All passes are complete. The array is fully sorted in ascending order with O(n²) comparisons and O(1) auxiliary space.",
                    confidence=1.0
                )
            ]
            return TranscriptResult(
                text=" ".join(s.text for s in segments),
                language="en",
                duration=92.0,
                segments=segments
            )

        # Monolith / sample architecture fixture
        if "sample" in path_lower or "monolith" in path_lower:
            sample_segments = [
                SegmentResult(
                    speaker="Alex (Tech Lead)",
                    start_time=0.0,
                    end_time=7.5,
                    text="Welcome everyone. Today we're reviewing the migration from our legacy monolith to the microservices event mesh.",
                ),
                SegmentResult(
                    speaker="Elena (Backend Dev)",
                    start_time=8.0,
                    end_time=18.2,
                    text="On the database side, we've benchmarked PostgreSQL with pgvector against Milvus. pgvector delivered lower operational overhead and 12ms p99 latency.",
                ),
                SegmentResult(
                    speaker="Alex (Tech Lead)",
                    start_time=18.5,
                    end_time=25.0,
                    text="Agreed. Let's make an explicit decision: we will standardize on PostgreSQL 16 with pgvector for our vector embeddings.",
                ),
                SegmentResult(
                    speaker="Marcus (DevOps)",
                    start_time=25.5,
                    end_time=36.0,
                    text="I have an open question: what is our disaster recovery RPO for the streaming replication replicas in us-west-2?",
                ),
                SegmentResult(
                    speaker="Marcus (DevOps)",
                    start_time=36.5,
                    end_time=48.0,
                    text="For action items, I will configure the automated WAL shipping to S3 and document the failover drill by this Thursday.",
                ),
                SegmentResult(
                    speaker="Elena (Backend Dev)",
                    start_time=48.5,
                    end_time=58.0,
                    text="And I'll finalize the Alembic migration scripts and commit the baseline models by Wednesday afternoon.",
                ),
                SegmentResult(
                    speaker="Alex (Tech Lead)",
                    start_time=58.5,
                    end_time=66.0,
                    text="Sounds great team. Let's wrap up and regroup after the staging deployment.",
                )
            ]
            return TranscriptResult(
                text=" ".join(s.text for s in sample_segments),
                language="en",
                duration=66.0,
                segments=sample_segments
            )

        # If no fixture matches and no speech was found, return empty transcript
        return TranscriptResult(
            text="",
            language="en",
            duration=0.0,
            segments=[]
        )


def get_transcriber(engine: Optional[str] = None) -> BaseTranscriber:
    engine_name = (engine or settings.TRANSCRIBER_ENGINE).lower()

    if engine_name == "faster_whisper":
        return FasterWhisperTranscriber()
    elif engine_name == "groq":
        return GroqWhisperTranscriber()
    elif engine_name == "deepgram":
        return DeepgramTranscriber()
    elif engine_name == "mock":
        return MockTranscriber()
    else:
        logger.warning("Unknown transcriber '%s'; defaulting to faster_whisper", engine_name)
        return FasterWhisperTranscriber()
```

### Main Frontend Page (`frontend/src/App.tsx`)
```tsx
import { useState, useEffect, useRef } from 'react';
import {
  fetchMeetings,
  fetchMeetingDetail,
  deleteMeeting,
  getAudioUrl,
  generateArtifact,
  subscribeJobProgress,
  fetchCurrentUser,
  logoutUser,
  getAuthToken
} from './services/api';
import { Meeting, MeetingDetail } from './types/meeting';
import { User } from './types/auth';
import { Sidebar } from './components/Sidebar';
import { AudioPlayer, AudioPlayerHandle } from './components/AudioPlayer';
import { VideoPlayer, VideoPlayerHandle } from './components/VideoPlayer';
import { TranscriptViewer } from './components/TranscriptViewer';
import { StructuredSummary } from './components/StructuredSummary';
import { GraphCanvas } from './components/GraphCanvas';
import { UploadModal } from './components/UploadModal';
import { ExportModal } from './components/ExportModal';
import { AuthModal } from './components/AuthModal';
import { Logo } from './components/Logo';
import { formatTime } from './utils/format';
import {
  Share2,
  Clock,
  Plus,
  Loader2,
  GitBranch,
  FileText,
  Video,
  Music,
  ArrowRight,
  Sun,
  Moon,
  Columns2,
  LogIn,
  LogOut
} from 'lucide-react';

export default function App() {
  const [meetings, setMeetings] = useState<Meeting[]>([]);
  const [selectedMeetingId, setSelectedMeetingId] = useState<string | undefined>();
  const [currentMeeting, setCurrentMeeting] = useState<MeetingDetail | null>(null);
  const [currentTime, setCurrentTime] = useState(0);
  const [studioLayout, setStudioLayout] = useState<'notes' | 'flowchart' | 'split'>('notes');
  const [isUploadOpen, setIsUploadOpen] = useState(false);
  const [isExportOpen, setIsExportOpen] = useState(false);
  const [currentUser, setCurrentUser] = useState<User | null>(null);
  const [isAuthOpen, setIsAuthOpen] = useState(false);
  const [authMode, setAuthMode] = useState<'login' | 'register'>('login');
  const [authPromptReason, setAuthPromptReason] = useState<string | null>(null);
  const [pendingUploadAfterAuth, setPendingUploadAfterAuth] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [isGeneratingArtifact, setIsGeneratingArtifact] = useState(false);
  const [mediaViewMode, setMediaViewMode] = useState<'video' | 'waveform'>('video');
  const [viewMode, setViewMode] = useState<'home' | 'studio'>('home');
  const [theme, setTheme] = useState<'dark' | 'light'>(() => {
    const saved = localStorage.getItem('mw-theme');
    if (saved === 'light' || saved === 'dark') return saved;
    return window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark';
  });

  useEffect(() => {
    localStorage.setItem('mw-theme', theme);
    const root = document.documentElement;
    if (theme === 'light') {
      root.classList.add('light');
      root.classList.remove('dark');
    } else {
      root.classList.add('dark');
      root.classList.remove('light');
    }
  }, [theme]);

  const toggleTheme = () => {
    setTheme((prev) => (prev === 'dark' ? 'light' : 'dark'));
  };

  // Interactive output selector state on landing
  const [selectedOutputTab, setSelectedOutputTab] = useState<'summary' | 'notes' | 'flowchart'>('summary');

  // Interactive verify demo state on landing
  const [demoActiveIndex, setDemoActiveIndex] = useState(1);
  const [demoTime, setDemoTime] = useState('18:24');
  const [demoSpeaker, setDemoSpeaker] = useState('[SPEAKER_A]');
  const [demoText, setDemoText] = useState(
    'Agreed. Let\'s make an explicit decision: we will standardize on PostgreSQL 16 with pgvector for our vector embeddings.'
  );
  const [demoFlash, setDemoFlash] = useState(false);

  const audioPlayerRef = useRef<AudioPlayerHandle>(null);
  const videoPlayerRef = useRef<VideoPlayerHandle>(null);

  const isVideo = Boolean(
    currentMeeting &&
    (currentMeeting.mime_type?.startsWith('video/') ||
      /\.(mp4|webm|mov|mkv|avi|m4v)$/i.test(currentMeeting.filename))
  );

  const loadMeetings = async (selectId?: string) => {
    try {
      const list = await fetchMeetings();
      setMeetings(list);
      if (selectId) {
        setSelectedMeetingId(selectId);
        await loadMeetingDetail(selectId);
        setViewMode('studio');
      } else if (list.length > 0 && !selectedMeetingId) {
        setSelectedMeetingId(list[0].id);
        await loadMeetingDetail(list[0].id);
      }
    } catch (e) {
      console.error('Failed to load meetings', e);
    }
  };

  const loadMeetingDetail = async (id: string) => {
    setIsLoading(true);
    try {
      const detail = await fetchMeetingDetail(id);
      setCurrentMeeting(detail);
      setSelectedMeetingId(id);
    } catch (e) {
      console.error('Failed to load meeting detail', e);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    const initAuthAndData = async () => {
      if (getAuthToken()) {
        try {
          const user = await fetchCurrentUser();
          setCurrentUser(user);
        } catch {
          setCurrentUser(null);
        }
      }
      await loadMeetings();
    };
    initAuthAndData();
  }, []);

  const openAuthModal = (mode: 'login' | 'register' = 'login', reason: string | null = null) => {
    setAuthMode(mode);
    setAuthPromptReason(reason);
    setIsAuthOpen(true);
  };

  const handleUploadTrigger = () => {
    if (!currentUser) {
      setPendingUploadAfterAuth(true);
      openAuthModal('login', 'Sign in or create an account to upload and save your recordings.');
      return;
    }
    setIsUploadOpen(true);
  };

  const handleLogout = async () => {
    await logoutUser();
    setCurrentUser(null);
    setSelectedMeetingId(undefined);
    setCurrentMeeting(null);
    setViewMode('home');
    await loadMeetings();
  };

  const handleSeek = (time: number) => {
    setCurrentTime(time);
    if (isVideo && mediaViewMode === 'video' && videoPlayerRef.current) {
      videoPlayerRef.current.seekTo(time);
    } else if (audioPlayerRef.current) {
      audioPlayerRef.current.seekTo(time);
    }
  };

  const handleGenerateArtifact = async (mode: 'flowchart' | 'notes') => {
    if (!currentMeeting) return;

    const segmentCount = currentMeeting.transcript_segments?.length || 0;
    if (segmentCount === 0) {
      if (mode === 'flowchart') {
        alert('Not enough content for a flowchart in this recording.');
      } else {
        alert('Not enough content to generate notes in this recording.');
      }
      return;
    }

    setIsGeneratingArtifact(true);

    try {
      const { job_id } = await generateArtifact(currentMeeting.id, mode);
      subscribeJobProgress(
        job_id,
        async (progress) => {
          if (progress.status === 'completed') {
            setIsGeneratingArtifact(false);
            await loadMeetingDetail(currentMeeting.id);
            if (mode === 'flowchart') {
              setStudioLayout((prev) => (prev === 'split' ? 'split' : 'flowchart'));
            } else {
              setStudioLayout((prev) => (prev === 'split' ? 'split' : 'notes'));
            }
          } else if (progress.status === 'failed') {
            setIsGeneratingArtifact(false);
            const err = progress.error_message || 'Unknown error';
            if (err.toLowerCase().includes('not enough content')) {
              alert('Not enough content for a flowchart in this recording.');
            } else {
              alert(`Generation failed: ${err}`);
            }
          }
        },
        () => {
          setIsGeneratingArtifact(false);
        }
      );
    } catch (e: any) {
      setIsGeneratingArtifact(false);
      alert(e.message || 'Failed to start generation');
    }
  };

  const handleDeleteMeeting = async (id: string) => {
    try {
      await deleteMeeting(id);
      const remaining = meetings.filter((m) => m.id !== id);
      setMeetings(remaining);
      if (selectedMeetingId === id) {
        if (remaining.length > 0) {
          setSelectedMeetingId(remaining[0].id);
          loadMeetingDetail(remaining[0].id);
        } else {
          setSelectedMeetingId(undefined);
          setCurrentMeeting(null);
          setViewMode('home');
        }
      }
    } catch (e) {
      console.error('Failed to delete meeting', e);
    }
  };

  const openMeetingInStudio = (id: string) => {
    setSelectedMeetingId(id);
    loadMeetingDetail(id);
    setViewMode('studio');
  };

  const handleVerifyDemoClick = (index: number, time: string, speaker: string, text: string) => {
    setDemoActiveIndex(index);
    setDemoTime(time);
    setDemoSpeaker(speaker);
    setDemoText(text);
    setDemoFlash(true);
    setTimeout(() => setDemoFlash(false), 250);
  };

  return (
    <div className="min-h-screen w-full bg-[var(--bg)] text-[var(--text-primary)] font-sans antialiased selection:bg-[var(--accent-cyan)]/20 selection:text-[var(--accent-cyan)]">
      {/* =====================================================================
          STICKY TOP NAVIGATION
          ===================================================================== */}
      <header className="sticky top-0 z-40 w-full border-b border-[var(--border)] bg-[var(--nav-bg)] backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6">
          {/* Logo */}
          <button
            onClick={() => setViewMode('home')}
            className="flex items-center hover:opacity-90 transition cursor-pointer"
          >
            <Logo isDark={theme === 'dark'} size="md" />
          </button>

          {/* Navigation Links */}
          <nav className="hidden lg:flex items-center space-x-7 text-xs font-mono text-[var(--text-secondary)] whitespace-nowrap">
            <a
              href="#features"
              onClick={() => {
                if (viewMode !== 'home') setViewMode('home');
              }}
              className="hover:text-[var(--text-primary)] transition"
            >
              Features
            </a>
            <a
              href="#how-it-works"
              onClick={() => {
                if (viewMode !== 'home') setViewMode('home');
              }}
              className="hover:text-[var(--text-primary)] transition"
            >
              How it works
            </a>
            <a
              href="#privacy"
              onClick={() => {
                if (viewMode !== 'home') setViewMode('home');
              }}
              className="hover:text-[var(--text-primary)] transition"
            >
              Privacy
            </a>
            <a
              href="https://github.com/nishantjadaun26/MeetWhisper"
              target="_blank"
              rel="noopener noreferrer"
              className="hover:text-[var(--text-primary)] transition"
            >
              GitHub
            </a>
          </nav>

          {/* Nav Right Actions */}
          <div className="flex items-center space-x-2.5">
            <button
              onClick={toggleTheme}
              aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} mode`}
              title={`Switch to ${theme === 'dark' ? 'light' : 'dark'} mode`}
              className="flex h-9 w-9 items-center justify-center rounded-lg border border-[var(--border)] bg-[var(--subtle-fill)] text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:border-[var(--accent-violet)] transition cursor-pointer"
            >
              {theme === 'dark' ? (
                <Sun className="h-4 w-4 text-[#FDE047] transition-transform hover:rotate-45" />
              ) : (
                <Moon className="h-4 w-4 text-[#6366F1] transition-transform hover:-rotate-12" />
              )}
            </button>

            {meetings.length > 0 && (
              <button
                onClick={() => setViewMode(viewMode === 'studio' ? 'home' : 'studio')}
                className="hidden sm:inline-flex items-center space-x-1.5 rounded-lg border border-[var(--border)] bg-[var(--subtle-fill)] px-3 py-1.5 text-xs font-mono text-[var(--accent-violet)] hover:border-[var(--accent-violet)] hover:bg-[var(--card-hover-bg)] transition whitespace-nowrap"
              >
                {viewMode === 'studio' ? (
                  <span>View Overview</span>
                ) : (
                  <>
                    <span>Studio Session</span>
                    <span className="rounded bg-[var(--accent-violet)]/10 px-1 text-[10px] text-[var(--accent-cyan)]">
                      {meetings.length}
                    </span>
                  </>
                )}
              </button>
            )}

            <button
              onClick={handleUploadTrigger}
              className="btn-gradient !h-9 !px-4 !text-xs !rounded-lg"
            >
              <Plus className="mr-1 h-3.5 w-3.5" />
              <span>Upload Recording</span>
            </button>

            {currentUser ? (
              <div className="flex items-center space-x-2 rounded-lg border border-[var(--border)] bg-[var(--subtle-fill)] pl-2 pr-1.5 py-1">
                {currentUser.avatar_url ? (
                  <img
                    src={currentUser.avatar_url}
                    alt={currentUser.full_name}
                    title={currentUser.email}
                    className="h-6 w-6 rounded-md object-cover border border-[var(--border)]"
                  />
                ) : (
                  <div
                    className="flex h-6 w-6 items-center justify-center rounded-md bg-[var(--accent-violet)]/20 font-mono text-[10px] font-bold text-[var(--accent-violet)]"
                    title={currentUser.email}
                  >
                    {currentUser.full_name
                      .split(' ')
                      .map((p) => p[0])
                      .join('')
                      .slice(0, 2)
                      .toUpperCase()}
                  </div>
                )}
                <span className="hidden md:inline text-xs font-medium text-[var(--text-primary)] max-w-[110px] truncate">
                  {currentUser.full_name.split(' ')[0]}
                </span>
                <button
                  onClick={handleLogout}
                  title="Sign out"
                  aria-label="Sign out"
                  className="rounded p-1 text-[var(--text-secondary)] hover:text-red-400 hover:bg-[var(--card-hover-bg)] transition"
                >
                  <LogOut className="h-3.5 w-3.5" />
                </button>
              </div>
            ) : (
              <button
                onClick={() => openAuthModal('login', null)}
                className="flex h-9 items-center space-x-1.5 rounded-lg border border-[var(--border)] bg-[var(--subtle-fill)] px-3 text-xs font-mono text-[var(--text-primary)] hover:border-[var(--accent-violet)] hover:bg-[var(--card-hover-bg)] transition whitespace-nowrap cursor-pointer"
              >
                <LogIn className="h-3.5 w-3.5 text-[var(--accent-cyan)]" />
                <span>Sign In</span>
              </button>
            )}
          </div>
        </div>
      </header>

      {/* =====================================================================
          VIEW: STUDIO WORKSPACE
          ===================================================================== */}
      {viewMode === 'studio' && (
        <div className="flex h-[calc(100vh-64px)] w-full overflow-hidden">
          {/* Sidebar */}
          <Sidebar
            meetings={meetings}
            selectedMeetingId={selectedMeetingId}
            onSelectMeeting={(id) => loadMeetingDetail(id)}
            onDeleteMeeting={handleDeleteMeeting}
            onNewMeetingClick={handleUploadTrigger}
            onGoHome={() => setViewMode('home')}
          />

          {/* Main Studio Area */}
          <div className="flex flex-1 flex-col overflow-hidden bg-[var(--bg)]">
            {/* Minimal Sub-header */}
            <div className="flex h-11 shrink-0 items-center justify-between border-b border-[var(--border)] px-4 bg-[var(--bg)]">
              <div className="flex items-center space-x-3">
                <button
                  onClick={() => setViewMode('home')}
                  className="font-mono text-[11px] text-[var(--text-secondary)] hover:text-[var(--accent-violet)] transition flex items-center space-x-1"
                >
                  <span>← Overview</span>
                </button>

                {currentMeeting && (
                  <div className="flex items-center space-x-2 text-xs border-l border-[var(--border)] pl-3">
                    {isVideo ? (
                      <span className="flex items-center space-x-1 rounded bg-[var(--accent-cyan)]/10 px-1.5 py-0.5 text-[10px] text-[var(--accent-cyan)] border border-[var(--accent-cyan)]/20 font-mono">
                        <Video className="h-2.5 w-2.5" />
                        <span>Video</span>
                      </span>
                    ) : (
                      <span className="flex items-center space-x-1 rounded bg-[var(--accent-violet)]/10 px-1.5 py-0.5 text-[10px] text-[var(--accent-violet)] border border-[var(--accent-violet)]/20 font-mono">
                        <Music className="h-2.5 w-2.5" />
                        <span>Audio</span>
                      </span>
                    )}
                    <span className="font-medium text-[var(--text-primary)] max-w-[280px] truncate">
                      {currentMeeting.title}
                    </span>
                    <span className="flex items-center rounded bg-[var(--card-hover-bg)] px-1.5 py-0.5 font-mono text-[10px] text-[var(--text-secondary)] border border-[var(--border)]">
                      <Clock className="mr-1 h-2.5 w-2.5 text-[var(--text-secondary)]" />
                      {formatTime(currentMeeting.duration_seconds)}
                    </span>
                  </div>
                )}
              </div>

              {currentMeeting && (
                <div className="flex items-center space-x-2.5">
                  {/* Studio Layout Mode Switcher */}
                  <div className="flex items-center rounded-lg border border-[var(--border)] bg-[var(--subtle-fill)] p-0.5 text-[11px] font-mono">
                    <button
                      onClick={() => setStudioLayout('notes')}
                      className={`flex items-center space-x-1.5 rounded-md px-2.5 py-1 transition whitespace-nowrap ${
                        studioLayout === 'notes'
                          ? 'bg-[var(--card-hover-bg)] text-[var(--text-primary)] font-medium shadow-sm border border-[var(--accent-cyan)]/40'
                          : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)] border border-transparent'
                      }`}
                    >
                      <FileText className="h-3 w-3 text-[var(--accent-cyan)]" />
                      <span>Notes & Media</span>
                    </button>
                    <button
                      onClick={() => setStudioLayout('flowchart')}
                      className={`flex items-center space-x-1.5 rounded-md px-2.5 py-1 transition whitespace-nowrap ${
                        studioLayout === 'flowchart'
                          ? 'bg-[var(--card-hover-bg)] text-[var(--text-primary)] font-medium shadow-sm border border-[var(--accent-violet)]/40'
                          : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)] border border-transparent'
                      }`}
                    >
                      <GitBranch className="h-3 w-3 text-[var(--accent-violet)]" />
                      <span>Flowchart</span>
                    </button>
                    <button
                      onClick={() => setStudioLayout('split')}
                      className={`flex items-center space-x-1.5 rounded-md px-2.5 py-1 transition whitespace-nowrap ${
                        studioLayout === 'split'
                          ? 'bg-[var(--card-hover-bg)] text-[var(--text-primary)] font-medium shadow-sm border border-[var(--accent-violet)]/40'
                          : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)] border border-transparent'
                      }`}
                    >
                      <Columns2 className="h-3 w-3 text-[var(--accent-violet)]" />
                      <span>Split View</span>
                    </button>
                  </div>

                  <button
                    onClick={() => setIsExportOpen(true)}
                    className="flex items-center space-x-1.5 rounded-md border border-[var(--border)] bg-[var(--subtle-fill)] px-2.5 py-1 text-xs font-mono text-[var(--text-secondary)] hover:bg-[var(--card-hover-bg)] hover:text-[var(--text-primary)] transition"
                  >
                    <Share2 className="h-3 w-3" />
                    <span>Export</span>
                  </button>
                </div>
              )}
            </div>

            {/* Studio Body */}
            {isLoading ? (
              <div className="flex flex-1 items-center justify-center space-x-2 text-[var(--text-secondary)]">
                <Loader2 className="h-5 w-5 animate-spin text-[var(--accent-cyan)]" />
                <span className="text-xs font-mono">Loading session intelligence...</span>
              </div>
            ) : currentMeeting ? (
              studioLayout === 'flowchart' ? (
                /* FULL-SCREEN FLOWCHART ONLY */
                <div key="studio-flowchart-full" className="flex flex-1 overflow-hidden p-3 animate-fade">
                  <div className="h-full w-full">
                    <GraphCanvas
                      graph={currentMeeting.analysis?.graph_json || { nodes: [], edges: [] }}
                      graphType={currentMeeting.analysis?.graph_type}
                      hasContent={(currentMeeting.transcript_segments?.length || 0) > 0}
                      onSeek={(time) => {
                        setCurrentTime(time);
                        setStudioLayout('notes');
                        setTimeout(() => handleSeek(time), 120);
                      }}
                      onGenerateFlowchart={() => handleGenerateArtifact('flowchart')}
                      isGenerating={isGeneratingArtifact}
                    />
                  </div>
                </div>
              ) : studioLayout === 'split' ? (
                /* SPLIT SCREEN: FLOWCHART + NOTES SIMULTANEOUSLY */
                <div key="studio-split" className="grid grid-cols-1 lg:grid-cols-2 flex-1 overflow-hidden p-3 gap-3 animate-fade">
                  {/* Left Half: Flowchart */}
                  <div className="h-full min-h-[360px] w-full overflow-hidden">
                    <GraphCanvas
                      graph={currentMeeting.analysis?.graph_json || { nodes: [], edges: [] }}
                      graphType={currentMeeting.analysis?.graph_type}
                      hasContent={(currentMeeting.transcript_segments?.length || 0) > 0}
                      onSeek={(time) => {
                        setCurrentTime(time);
                        setStudioLayout('notes');
                        setTimeout(() => handleSeek(time), 120);
                      }}
                      onGenerateFlowchart={() => handleGenerateArtifact('flowchart')}
                      isGenerating={isGeneratingArtifact}
                    />
                  </div>

                  {/* Right Half: Structured Notes */}
                  <div className="flex h-full flex-col overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--bg)] p-3.5">
                    <div className="flex items-center justify-between border-b border-[var(--border)] pb-2.5 mb-3">
                      <div className="flex items-center space-x-2">
                        <FileText className="h-3.5 w-3.5 text-[var(--accent-cyan)]" />
                        <span className="text-xs font-semibold text-[var(--text-primary)]">
                          Summary & Actions
                        </span>
                      </div>
                      <span className="text-[10px] text-[var(--text-secondary)] font-mono">
                        Click timestamps to verify in media
                      </span>
                    </div>

                    <div className="flex-1 overflow-y-auto flex flex-col">
                      {currentMeeting.analysis ? (
                        <StructuredSummary
                          analysis={currentMeeting.analysis}
                          onSeek={(time) => {
                            setCurrentTime(time);
                            setStudioLayout('notes');
                            setTimeout(() => handleSeek(time), 120);
                          }}
                          onGenerateNotes={() => handleGenerateArtifact('notes')}
                          isGenerating={isGeneratingArtifact}
                        />
                      ) : (
                        <div className="flex h-full flex-col items-center justify-center p-8 text-center text-xs text-[var(--text-secondary)]/50">
                          No analysis available
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              ) : (
                /* STANDARD VIEW: MEDIA + TRANSCRIPT (LEFT) & NOTES (RIGHT) */
                <div key="studio-notes" className="flex flex-1 overflow-hidden p-3 gap-3 animate-fade">
                  {/* Left Pane: Media Player (Video or Waveform) & Speaker Transcript */}
                  <div className="flex w-5/12 flex-col space-y-3 overflow-hidden">
                    {isVideo ? (
                      <div className="space-y-2">
                        <div className="flex items-center justify-between px-1">
                          <span className="text-[10px] font-mono text-[var(--text-secondary)] uppercase tracking-wider">
                            Media Stream
                          </span>
                          <div className="flex items-center rounded-md border border-[var(--border)] bg-[var(--input-bg)] p-0.5 text-[10px] font-mono">
                            <button
                              onClick={() => setMediaViewMode('video')}
                              className={`rounded px-2 py-0.5 transition ${
                                mediaViewMode === 'video'
                                  ? 'bg-[var(--card-hover-bg)] text-[var(--text-primary)]'
                                  : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
                              }`}
                            >
                              Video Player
                            </button>
                            <button
                              onClick={() => setMediaViewMode('waveform')}
                              className={`rounded px-2 py-0.5 transition ${
                                mediaViewMode === 'waveform'
                                  ? 'bg-[var(--card-hover-bg)] text-[var(--text-primary)]'
                                  : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
                              }`}
                            >
                              Audio Waveform
                            </button>
                          </div>
                        </div>

                        {mediaViewMode === 'video' ? (
                          <VideoPlayer
                            ref={videoPlayerRef}
                            videoUrl={getAudioUrl(currentMeeting.id)}
                            duration={currentMeeting.duration_seconds}
                            onTimeUpdate={(time) => setCurrentTime(time)}
                          />
                        ) : (
                          <AudioPlayer
                            ref={audioPlayerRef}
                            audioUrl={getAudioUrl(currentMeeting.id)}
                            duration={currentMeeting.duration_seconds}
                            onTimeUpdate={(time) => setCurrentTime(time)}
                          />
                        )}
                      </div>
                    ) : (
                      <AudioPlayer
                        ref={audioPlayerRef}
                        audioUrl={getAudioUrl(currentMeeting.id)}
                        duration={currentMeeting.duration_seconds}
                        onTimeUpdate={(time) => setCurrentTime(time)}
                      />
                    )}

                    <div className="flex-1 overflow-hidden">
                      <TranscriptViewer
                        segments={currentMeeting.transcript_segments || []}
                        currentTime={currentTime}
                        onSeek={handleSeek}
                      />
                    </div>
                  </div>

                  {/* Right Pane: Structured Notes (Summary & Actions) */}
                  <div className="flex w-7/12 flex-col overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--bg)] p-3.5">
                    <div className="flex items-center justify-between border-b border-[var(--border)] pb-2.5 mb-3">
                      <div className="flex items-center space-x-2">
                        <FileText className="h-3.5 w-3.5 text-[var(--accent-cyan)]" />
                        <span className="text-xs font-semibold text-[var(--text-primary)]">
                          Summary & Actions
                        </span>
                      </div>

                      <div className="flex items-center space-x-2">
                        <span className="hidden xl:inline text-[10px] text-[var(--text-secondary)] font-mono">
                          Click timestamps to verify audio/video
                        </span>
                        <button
                          onClick={() => setStudioLayout('flowchart')}
                          className="flex items-center space-x-1 rounded-md border border-[var(--border)] bg-[var(--subtle-fill)] px-2.5 py-1 text-[11px] font-mono text-[var(--accent-violet)] hover:border-[var(--accent-violet)] hover:bg-[var(--card-hover-bg)] transition"
                        >
                          <GitBranch className="h-3 w-3" />
                          <span>Open Flowchart</span>
                        </button>
                      </div>
                    </div>

                    <div className="flex-1 overflow-y-auto flex flex-col">
                      {currentMeeting.analysis ? (
                        <StructuredSummary
                          analysis={currentMeeting.analysis}
                          onSeek={handleSeek}
                          onGenerateNotes={() => handleGenerateArtifact('notes')}
                          isGenerating={isGeneratingArtifact}
                        />
                      ) : (
                        <div className="flex h-full flex-col items-center justify-center p-8 text-center text-xs text-[var(--text-secondary)]/50">
                          No analysis available
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              )
            ) : (
              <div className="flex flex-1 flex-col items-center justify-center p-8 text-center animate-fade">
                <h3 className="text-sm font-medium text-[var(--text-primary)] mb-1">No Recording Selected</h3>
                <p className="text-xs text-[var(--text-secondary)] max-w-xs mb-5">
                  Upload an audio or video file to extract transcripts, action items, and interactive flowcharts.
                </p>
                <button
                  onClick={handleUploadTrigger}
                  className="btn-gradient !h-9 !px-4 !text-xs !rounded-lg"
                >
                  <Plus className="h-3.5 w-3.5 mr-1" />
                  <span>Upload Recording</span>
                </button>
              </div>
            )}
          </div>
        </div>
      )}

      {/* =====================================================================
          VIEW: MARKETING SINGLE-PAGE (Default / Home / Overview)
          ===================================================================== */}
      {viewMode === 'home' && (
        <main className="w-full">
          {/* HERO WITH BACKGROUND GRID & GLOWS */}
          <div className="hero-glow-bg border-b border-[var(--border)] relative overflow-hidden">
            <div className="mx-auto max-w-7xl px-4 py-16 sm:px-6 sm:py-24 lg:py-28">
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-12 lg:gap-16 items-center">
                {/* Hero Left Content */}
                <div className="lg:col-span-6 flex flex-col items-start">
                  <div className="inline-flex items-center space-x-2 rounded-full border border-[var(--accent-cyan)]/35 bg-[var(--accent-cyan)]/[0.06] px-3.5 py-1.5 text-xs font-mono font-medium text-[var(--accent-cyan)] mb-6">
                    <span className="h-1.5 w-1.5 rounded-full bg-[var(--accent-cyan)]" />
                    <span>Audio + Video supported</span>
                  </div>

                  <h1 className="text-[34px] sm:text-[46px] font-bold leading-[1.1] tracking-[-1px] text-[var(--text-primary)] mb-5">
                    Don't just summarize meetings. <span className="gradient-text">Verify them.</span>
                  </h1>

                  <p className="text-base leading-relaxed text-[var(--text-secondary)] max-w-[520px] mb-8">
                    Upload any recording and get action items, decision flowcharts or mind maps. Every point is linked to the exact moment it was said.
                  </p>

                  <div className="flex flex-wrap items-center gap-3.5 w-full">
                    <button
                      onClick={handleUploadTrigger}
                      className="btn-gradient"
                    >
                      Try MeetWhisper
                    </button>
                    <button
                      onClick={handleUploadTrigger}
                      className="btn-mono-box cursor-pointer"
                    >
                      Upload .mp3 · .wav · .mp4 · .mov
                    </button>
                  </div>
                </div>

                {/* Hero Right Visual Mockup (Pure HTML/CSS) */}
                <div className="lg:col-span-6 w-full">
                  <div className="relative rounded-2xl border border-[var(--border)] bg-[var(--bg)] p-4 sm:p-5 shadow-2xl transition hover:border-[var(--accent-violet)]">
                    {/* Mockup Waveform Player */}
                    <div className="rounded-xl border border-[var(--border)] bg-[var(--subtle-fill)] p-3 sm:p-4 mb-4">
                      <div className="flex items-center justify-between text-[11px] font-mono mb-2.5">
                        <span className="text-[var(--accent-cyan)] flex items-center space-x-1.5">
                          <Video className="h-3 w-3" />
                          <span>[RECORDING_FILENAME.mp4]</span>
                        </span>
                        <span className="text-[var(--text-secondary)]">[12:04 / 48:15]</span>
                      </div>

                      {/* Fake Waveform */}
                      <div className="relative flex h-9 items-center gap-1">
                        {[35, 65, 90, 40, 75, 50, 85, 30, 70, 95, 45, 60, 80, 40, 65, 90, 35, 75, 50, 40].map((h, i) => (
                          <div
                            key={i}
                            className={`flex-1 rounded-sm ${i < 10 ? 'bg-[var(--accent-cyan)]' : 'bg-[#2E2B45]'}`}
                            style={{ height: `${h}%` }}
                          />
                        ))}
                        <div className="absolute left-[48%] top-0 bottom-0 w-0.5 bg-[var(--accent-violet)] shadow-[0_0_8px_rgba(196,181,253,0.8)]" />
                      </div>
                    </div>

                    {/* 3 Synced Mockup Panels */}
                    <div className="space-y-3">
                      {/* Panel 1: Bullets / Action Item */}
                      <div className="rounded-lg border border-[var(--border)] bg-[var(--subtle-fill)] p-3">
                        <div className="flex items-center justify-between text-[10px] font-mono uppercase tracking-wider text-[var(--text-secondary)] mb-1.5">
                          <span>Structured Extraction</span>
                          <span className="text-[var(--accent-cyan)]">[12:04]</span>
                        </div>
                        <div className="flex items-start space-x-2 text-xs text-[var(--text-primary)]">
                          <span className="font-mono text-[10px] text-[var(--accent-violet)] bg-[var(--accent-violet)]/10 border border-[var(--accent-violet)]/30 px-1.5 py-0.5 rounded">
                            Action
                          </span>
                          <span>Action item: [OWNER] to [TASK] by [DATE]</span>
                        </div>
                      </div>

                      {/* Panel 2: Mini Flowchart */}
                      <div className="rounded-lg border border-[var(--border)] bg-[var(--subtle-fill)] p-3">
                        <div className="flex items-center justify-between text-[10px] font-mono uppercase tracking-wider text-[var(--text-secondary)] mb-2">
                          <span>Decision Flow</span>
                          <span className="text-[var(--accent-cyan)]">[VERIFIED]</span>
                        </div>
                        <div className="flex items-center space-x-2 overflow-x-auto text-[11px] font-mono">
                          <div className="rounded border border-[var(--border)] bg-[var(--bg)] px-2 py-1 text-[var(--text-primary)]">
                            [Problem]
                          </div>
                          <span className="text-[var(--text-secondary)]">→</span>
                          <div className="rounded border border-[var(--border)] bg-[var(--bg)] px-2 py-1 text-[var(--text-primary)]">
                            [Options]
                          </div>
                          <span className="text-[var(--text-secondary)]">→</span>
                          <div className="rounded border border-[var(--accent-cyan)] bg-[var(--accent-cyan)]/10 px-2 py-1 text-[var(--accent-cyan)] font-medium">
                            [Decision]
                          </div>
                        </div>
                      </div>

                      {/* Panel 3: Synced Transcript Line */}
                      <div className="rounded-lg border border-[var(--border)] bg-[var(--subtle-fill)] p-3">
                        <div className="flex items-center justify-between text-[10px] font-mono uppercase tracking-wider text-[var(--text-secondary)] mb-1.5">
                          <span>Grounded Transcript</span>
                          <span className="text-[var(--accent-cyan)]">[12:04]</span>
                        </div>
                        <div className="rounded-r border-l-2 border-[var(--accent-cyan)] bg-[var(--accent-cyan)]/[0.05] p-2 text-xs text-[var(--text-primary)] leading-relaxed">
                          <span className="font-mono font-semibold text-[var(--accent-cyan)] mr-1.5">
                            [SPEAKER_A]:
                          </span>
                          "Agreed. Let's make an explicit decision: [OWNER] will standardize the architecture and finalize models by [DATE]."
                        </div>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* ACTIVE RECORDINGS SHELF (If any uploaded) */}
          {meetings.length > 0 && (
            <div className="border-b border-[var(--border)] bg-[var(--bg)] py-8">
              <div className="mx-auto max-w-7xl px-4 sm:px-6">
                <div className="flex items-center justify-between mb-4">
                  <div>
                    <span className="font-mono text-xs text-[var(--accent-cyan)] uppercase tracking-wider">
                      Your Sessions
                    </span>
                    <h3 className="text-lg font-semibold text-[var(--text-primary)]">
                      Active Recordings in Workspace
                    </h3>
                  </div>
                  <button
                    onClick={() => setViewMode('studio')}
                    className="flex items-center space-x-1 font-mono text-xs text-[var(--accent-violet)] hover:underline"
                  >
                    <span>Open Full Studio</span>
                    <ArrowRight className="h-3 w-3" />
                  </button>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-3">
                  {meetings.map((m) => {
                    const isVid = m.mime_type?.startsWith('video/') || /\.(mp4|webm|mov|mkv)$/i.test(m.filename);
                    return (
                      <div
                        key={m.id}
                        onClick={() => openMeetingInStudio(m.id)}
                        className="group flex items-center justify-between rounded-xl border border-[var(--border)] bg-[var(--card-bg)] p-3.5 hover:border-[var(--accent-violet)] hover:bg-[var(--card-hover-bg)] transition cursor-pointer"
                      >
                        <div className="flex items-center space-x-3 min-w-0">
                          {isVid ? (
                            <Video className="h-4 w-4 text-[var(--accent-cyan)] shrink-0" />
                          ) : (
                            <Music className="h-4 w-4 text-[var(--accent-violet)] shrink-0" />
                          )}
                          <div className="min-w-0">
                            <span className="text-xs font-semibold text-[var(--text-primary)] block truncate group-hover:text-[var(--accent-cyan)] transition">
                              {m.title}
                            </span>
                            <span className="text-[10px] font-mono text-[var(--text-secondary)]">
                              {formatTime(m.duration_seconds)} · {isVid ? 'Video' : 'Audio'}
                            </span>
                          </div>
                        </div>

                        <span className="font-mono text-[11px] text-[var(--accent-violet)] opacity-0 group-hover:opacity-100 transition shrink-0 ml-2">
                          Inspect →
                        </span>
                      </div>
                    );
                  })}
                </div>
              </div>
            </div>
          )}

          {/* SECTION 1: CHOOSE YOUR OUTPUT */}
          <section className="py-20 border-b border-[var(--border)]" id="outputs">
            <div className="mx-auto max-w-7xl px-4 sm:px-6">
              <div className="max-w-2xl mb-10">
                <span className="font-mono text-xs uppercase tracking-wider text-[var(--accent-cyan)] mb-2 block">
                  Outputs
                </span>
                <h2 className="text-3xl font-bold tracking-tight text-[var(--text-primary)] mb-3">
                  Choose your output
                </h2>
                <p className="text-sm text-[var(--text-secondary)] leading-relaxed">
                  Don't settle for one-size-fits-all text blobs. Select the exact structured format tailored for your cognitive workflow.
                </p>
              </div>

              {/* Segmented Selector */}
              <div className="flex max-w-md rounded-xl border border-[var(--border)] bg-[var(--card-bg)] p-1 gap-1 mb-6 font-mono text-xs">
                <button
                  onClick={() => setSelectedOutputTab('summary')}
                  className={`flex-1 rounded-lg py-2.5 transition text-center font-semibold ${
                    selectedOutputTab === 'summary'
                      ? 'border border-[var(--accent-violet)] bg-[var(--card-hover-bg)] text-[var(--text-primary)] shadow-sm'
                      : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
                  }`}
                >
                  Summary
                </button>
                <button
                  onClick={() => setSelectedOutputTab('notes')}
                  className={`flex-1 rounded-lg py-2.5 transition text-center font-semibold ${
                    selectedOutputTab === 'notes'
                      ? 'border border-[var(--accent-violet)] bg-[var(--card-hover-bg)] text-[var(--text-primary)] shadow-sm'
                      : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
                  }`}
                >
                  Notes
                </button>
                <button
                  onClick={() => setSelectedOutputTab('flowchart')}
                  className={`flex-1 rounded-lg py-2.5 transition text-center font-semibold ${
                    selectedOutputTab === 'flowchart'
                      ? 'border border-[var(--accent-violet)] bg-[var(--card-hover-bg)] text-[var(--text-primary)] shadow-sm'
                      : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
                  }`}
                >
                  Flowchart / Mind Map
                </button>
              </div>

              {/* Preview Cards */}
              <div className="rounded-2xl border border-[var(--border)] bg-[var(--card-bg)] p-6 sm:p-8 transition hover:border-[var(--accent-violet)]">
                {selectedOutputTab === 'summary' && (
                  <div className="animate-fade">
                    <div className="flex items-center justify-between pb-4 mb-4 border-b border-[var(--border)]">
                      <h3 className="text-base font-semibold text-[var(--text-primary)]">Executive Overview</h3>
                      <span className="font-mono text-[11px] text-[var(--accent-cyan)] border border-[var(--accent-cyan)]/30 px-2 py-0.5 rounded">
                        [EXECUTIVE_SUMMARY]
                      </span>
                    </div>
                    <p className="text-sm text-[var(--text-secondary)] leading-relaxed mb-4">
                      The engineering team evaluated the architectural migration from legacy monolithic storage to a scalable event mesh. Key benchmarks confirmed PostgreSQL with pgvector provides superior developer velocity and satisfies strict 12ms p99 latency targets. Disaster recovery procedures and failover automation were prioritized for staging launch.
                    </p>
                    <div className="flex flex-wrap gap-4 font-mono text-xs text-[var(--accent-cyan)]">
                      <span>• 3 Key Decisions</span>
                      <span>• 2 Action Items</span>
                      <span>• 1 Open Question</span>
                    </div>
                  </div>
                )}

                {selectedOutputTab === 'notes' && (
                  <div className="animate-fade">
                    <div className="flex items-center justify-between pb-4 mb-5 border-b border-[var(--border)]">
                      <h3 className="text-base font-semibold text-[var(--text-primary)]">Structured Meeting Notes</h3>
                      <span className="font-mono text-[11px] text-[var(--accent-cyan)] border border-[var(--accent-cyan)]/30 px-2 py-0.5 rounded">
                        [STRUCTURED_NOTES]
                      </span>
                    </div>
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                      {/* Decisions */}
                      <div className="rounded-xl border border-[var(--border)] bg-[var(--bg)] p-4">
                        <h4 className="font-mono text-[11px] uppercase tracking-wider text-[var(--accent-violet)] mb-2.5">
                          Decisions Made
                        </h4>
                        <ul className="space-y-2 text-xs text-[var(--text-secondary)]">
                          <li className="flex justify-between items-start gap-2">
                            <span><strong className="text-[var(--text-primary)]">Standardize architecture:</strong> Adopt PostgreSQL 16 with pgvector for vector embeddings.</span>
                            <span className="font-mono text-[10px] text-[var(--accent-cyan)] shrink-0">[18:24]</span>
                          </li>
                        </ul>
                      </div>

                      {/* Action Items */}
                      <div className="rounded-xl border border-[var(--border)] bg-[var(--bg)] p-4">
                        <h4 className="font-mono text-[11px] uppercase tracking-wider text-[var(--accent-violet)] mb-2.5">
                          Action Items
                        </h4>
                        <ul className="space-y-2 text-xs text-[var(--text-secondary)]">
                          <li className="flex justify-between items-start gap-2">
                            <span><strong className="text-[var(--text-primary)]">[Marcus (DevOps)]:</strong> Configure automated WAL shipping to S3 and document failover drill.</span>
                            <span className="font-mono text-[10px] text-[var(--accent-cyan)] shrink-0">[36:50]</span>
                          </li>
                        </ul>
                      </div>

                      {/* Questions */}
                      <div className="rounded-xl border border-[var(--border)] bg-[var(--bg)] p-4">
                        <h4 className="font-mono text-[11px] uppercase tracking-wider text-[var(--accent-violet)] mb-2.5">
                          Open Questions
                        </h4>
                        <ul className="space-y-2 text-xs text-[var(--text-secondary)]">
                          <li className="flex justify-between items-start gap-2">
                            <span>What is our disaster recovery RPO for the streaming replication replicas in us-west-2?</span>
                            <span className="font-mono text-[10px] text-[var(--accent-cyan)] shrink-0">[25:30]</span>
                          </li>
                        </ul>
                      </div>

                      {/* Topic Segments */}
                      <div className="rounded-xl border border-[var(--border)] bg-[var(--bg)] p-4">
                        <h4 className="font-mono text-[11px] uppercase tracking-wider text-[var(--accent-violet)] mb-2.5">
                          Topic Segments
                        </h4>
                        <ul className="space-y-2 text-xs text-[var(--text-secondary)]">
                          <li className="flex justify-between items-start gap-2">
                            <span>01. Architecture & Storage Benchmark Review</span>
                            <span className="font-mono text-[10px] text-[var(--accent-cyan)] shrink-0">[00:00 - 25:00]</span>
                          </li>
                          <li className="flex justify-between items-start gap-2">
                            <span>02. Disaster Recovery & Failover Logistics</span>
                            <span className="font-mono text-[10px] text-[var(--accent-cyan)] shrink-0">[25:30 - 66:00]</span>
                          </li>
                        </ul>
                      </div>
                    </div>
                  </div>
                )}

                {selectedOutputTab === 'flowchart' && (
                  <div className="animate-fade">
                    <div className="flex items-center justify-between pb-4 mb-4 border-b border-[var(--border)]">
                      <h3 className="text-base font-semibold text-[var(--text-primary)]">Decision Flowchart & Concept Mind Map</h3>
                      <span className="font-mono text-[11px] text-[var(--accent-cyan)] border border-[var(--accent-cyan)]/30 px-2 py-0.5 rounded">
                        [VALIDATED_GRAPH]
                      </span>
                    </div>
                    <p className="text-xs text-[var(--text-secondary)] mb-5">
                      Decision Flowchart for meetings and debates (problem → options → trade-offs → decision), and Concept Mind Maps for lectures, speeches, and podcasts:
                    </p>
                    <div className="flex flex-wrap items-center gap-3">
                      <div className="rounded-lg border border-[var(--border)] bg-[var(--bg)] p-3 text-xs font-mono">
                        <span className="text-[10px] uppercase text-[var(--accent-violet)] block">Problem</span>
                        <span className="text-[var(--text-primary)] font-medium">[Storage scalability bottleneck]</span>
                      </div>
                      <span className="font-mono text-xs text-[var(--text-secondary)]">leads to →</span>
                      <div className="rounded-lg border border-[var(--border)] bg-[var(--bg)] p-3 text-xs font-mono">
                        <span className="text-[10px] uppercase text-[var(--accent-violet)] block">Options</span>
                        <span className="text-[var(--text-primary)] font-medium">[Compare Option A vs Option B]</span>
                      </div>
                      <span className="font-mono text-xs text-[var(--text-secondary)]">evaluates →</span>
                      <div className="rounded-lg border border-[var(--border)] bg-[var(--bg)] p-3 text-xs font-mono">
                        <span className="text-[10px] uppercase text-[var(--accent-violet)] block">Trade-offs</span>
                        <span className="text-[var(--text-primary)] font-medium">[12ms p99 vs Operational overhead]</span>
                      </div>
                      <span className="font-mono text-xs text-[var(--text-secondary)]">justifies →</span>
                      <div className="rounded-lg border border-[var(--accent-cyan)] bg-[var(--accent-cyan)]/10 p-3 text-xs font-mono">
                        <span className="text-[10px] uppercase text-[var(--accent-cyan)] block font-semibold">Decision</span>
                        <span className="text-[var(--accent-cyan)] font-medium">[Standardize on Option A]</span>
                      </div>
                    </div>
                  </div>
                )}
              </div>
            </div>
          </section>

          {/* SECTION 2: CLICK TO VERIFY (Interactive Demo) */}
          <section className="py-20 border-b border-[var(--border)]">
            <div className="mx-auto max-w-7xl px-4 sm:px-6">
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-12 items-center">
                <div className="lg:col-span-5">
                  <span className="font-mono text-xs uppercase tracking-wider text-[var(--accent-cyan)] mb-2 block">
                    Zero Hallucinations
                  </span>
                  <h2 className="text-3xl font-bold tracking-tight text-[var(--text-primary)] mb-4">
                    Click to verify
                  </h2>
                  <p className="text-sm text-[var(--text-secondary)] leading-relaxed mb-4">
                    Every bullet, action item and diagram node is strictly tied to its <span className="font-mono text-[var(--accent-cyan)]">[mm:ss]</span> timestamp and speaker label.
                  </p>
                  <p className="text-sm text-[var(--text-secondary)] leading-relaxed">
                    Never wonder whether the AI hallucinated an agreement. Clicking any extracted point jumps the audio or video directly to that exact second and lights up the speaker-diarized transcript line for instant verification.
                  </p>
                </div>

                {/* Interactive Demo Box */}
                <div className="lg:col-span-7 rounded-2xl border border-[var(--border)] bg-[var(--card-bg)] p-5 sm:p-6 transition hover:border-[var(--accent-violet)]">
                  <div className="flex items-center justify-between pb-3 mb-4 border-b border-[var(--border)] text-xs font-mono">
                    <span className="text-[var(--text-secondary)]">Audio/Video scrub position:</span>
                    <span className="text-[var(--accent-cyan)] font-semibold">[{demoTime}]</span>
                  </div>

                  <span className="font-mono text-[11px] text-[var(--text-secondary)] mb-2 block">
                    Click an extracted point to seek & highlight:
                  </span>

                  <div className="space-y-2.5 mb-5">
                    <button
                      onClick={() => handleVerifyDemoClick(
                        1,
                        '18:24',
                        '[Alex (Tech Lead)]',
                        'Agreed. Let\'s make an explicit decision: we will standardize on PostgreSQL 16 with pgvector for our vector embeddings.'
                      )}
                      className={`w-full flex items-center justify-between rounded-lg border p-3 text-left text-xs transition cursor-pointer ${
                        demoActiveIndex === 1
                          ? 'border-[var(--accent-cyan)] bg-[var(--accent-cyan)]/10 text-[var(--text-primary)]'
                          : 'border-[var(--border)] bg-[var(--bg)] text-[var(--text-secondary)] hover:border-[var(--accent-violet)]'
                      }`}
                    >
                      <span>Decision: [Standardize on PostgreSQL 16 with pgvector]</span>
                      <span className="font-mono text-[var(--accent-cyan)] shrink-0 ml-2">[18:24]</span>
                    </button>

                    <button
                      onClick={() => handleVerifyDemoClick(
                        2,
                        '36:50',
                        '[Marcus (DevOps)]',
                        'For action items, I will configure the automated WAL shipping to S3 and document the failover drill by this Thursday.'
                      )}
                      className={`w-full flex items-center justify-between rounded-lg border p-3 text-left text-xs transition cursor-pointer ${
                        demoActiveIndex === 2
                          ? 'border-[var(--accent-cyan)] bg-[var(--accent-cyan)]/10 text-[var(--text-primary)]'
                          : 'border-[var(--border)] bg-[var(--bg)] text-[var(--text-secondary)] hover:border-[var(--accent-violet)]'
                      }`}
                    >
                      <span>Action: [Marcus] to configure WAL shipping to S3 bucket</span>
                      <span className="font-mono text-[var(--accent-cyan)] shrink-0 ml-2">[36:50]</span>
                    </button>

                    <button
                      onClick={() => handleVerifyDemoClick(
                        3,
                        '25:30',
                        '[Marcus (DevOps)]',
                        'I have an open question: what is our disaster recovery RPO for the streaming replication replicas in us-west-2?'
                      )}
                      className={`w-full flex items-center justify-between rounded-lg border p-3 text-left text-xs transition cursor-pointer ${
                        demoActiveIndex === 3
                          ? 'border-[var(--accent-cyan)] bg-[var(--accent-cyan)]/10 text-[var(--text-primary)]'
                          : 'border-[var(--border)] bg-[var(--bg)] text-[var(--text-secondary)] hover:border-[var(--accent-violet)]'
                      }`}
                    >
                      <span>Question: [Disaster recovery RPO in target region?]</span>
                      <span className="font-mono text-[var(--accent-cyan)] shrink-0 ml-2">[25:30]</span>
                    </button>
                  </div>

                  <div className="rounded-xl border border-[var(--border)] bg-[var(--bg)] p-4">
                    <span className="font-mono text-[10px] uppercase text-[var(--text-secondary)] block mb-1.5">
                      Grounded Transcript Line:
                    </span>
                    <div
                      className={`rounded-r border-l-2 border-[var(--accent-cyan)] p-2.5 text-xs text-[var(--text-primary)] leading-relaxed transition-all duration-200 ${
                        demoFlash ? 'bg-[var(--accent-cyan)]/20' : 'bg-[var(--accent-cyan)]/[0.05]'
                      }`}
                    >
                      <span className="font-mono font-semibold text-[var(--accent-cyan)] mr-1.5">
                        {demoSpeaker}:
                      </span>
                      "{demoText}"
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </section>

          {/* SECTION 3: HOW IT WORKS */}
          <section className="py-20 border-b border-[var(--border)]" id="how-it-works">
            <div className="mx-auto max-w-7xl px-4 sm:px-6">
              <div className="max-w-2xl mb-12">
                <span className="font-mono text-xs uppercase tracking-wider text-[var(--accent-cyan)] mb-2 block">
                  Pipeline
                </span>
                <h2 className="text-3xl font-bold tracking-tight text-[var(--text-primary)] mb-3">
                  How it works
                </h2>
                <p className="text-sm text-[var(--text-secondary)] leading-relaxed">
                  Three precise stages turn raw audio or video files into validated intelligence without human bottleneck.
                </p>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
                <div className="rounded-xl border border-[var(--border)] bg-[var(--card-bg)] p-7 transition hover:border-[var(--accent-violet)] hover:-translate-y-1">
                  <span className="font-mono text-2xl font-semibold text-[var(--accent-violet)] mb-4 block">
                    01
                  </span>
                  <h3 className="text-base font-semibold text-[var(--text-primary)] mb-2">
                    Upload audio or video
                  </h3>
                  <p className="text-xs text-[var(--text-secondary)] leading-relaxed">
                    Drop in your recording in <span className="font-mono text-[var(--accent-cyan)]">.mp3, .wav, .mp4, .webm,</span> or <span className="font-mono text-[var(--accent-cyan)]">.mov</span>. The pipeline normalizes audio to 16kHz mono WAV for high-fidelity speech recognition.
                  </p>
                </div>

                <div className="rounded-xl border border-[var(--border)] bg-[var(--card-bg)] p-7 transition hover:border-[var(--accent-violet)] hover:-translate-y-1">
                  <span className="font-mono text-2xl font-semibold text-[var(--accent-violet)] mb-4 block">
                    02
                  </span>
                  <h3 className="text-base font-semibold text-[var(--text-primary)] mb-2">
                    Speaker-aware transcription and topic segmentation
                  </h3>
                  <p className="text-xs text-[var(--text-secondary)] leading-relaxed">
                    Faster-Whisper transcribes words with word-level timestamps. Semantic embeddings detect natural topical transitions before feeding structured context to the AI extraction step.
                  </p>
                </div>

                <div className="rounded-xl border border-[var(--border)] bg-[var(--card-bg)] p-7 transition hover:border-[var(--accent-violet)] hover:-translate-y-1">
                  <span className="font-mono text-2xl font-semibold text-[var(--accent-violet)] mb-4 block">
                    03
                  </span>
                  <h3 className="text-base font-semibold text-[var(--text-primary)] mb-2">
                    Get your chosen output with timestamp links
                  </h3>
                  <p className="text-xs text-[var(--text-secondary)] leading-relaxed">
                    Receive your verified summary notes or validated interactive flowchart. Every item is clickable and directly tied to the exact second in the audio or video recording.
                  </p>
                </div>
              </div>
            </div>
          </section>

          {/* SECTION 4: BUILT DIFFERENT */}
          <section className="py-20 border-b border-[var(--border)]" id="features">
            <div className="mx-auto max-w-7xl px-4 sm:px-6">
              <div className="max-w-2xl mb-12">
                <span className="font-mono text-xs uppercase tracking-wider text-[var(--accent-cyan)] mb-2 block">
                  Architecture
                </span>
                <h2 className="text-3xl font-bold tracking-tight text-[var(--text-primary)] mb-3">
                  Built different
                </h2>
                <p className="text-sm text-[var(--text-secondary)] leading-relaxed">
                  Engineered from the ground up for rigor, acoustic precision, and graph validity.
                </p>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
                <div className="rounded-2xl border border-[var(--border)] bg-[var(--card-bg)] p-7 transition hover:border-[var(--accent-violet)] hover:-translate-y-1">
                  <div className="h-11 w-11 rounded-xl bg-[var(--accent-violet)]/10 border border-[var(--border)] flex items-center justify-center text-[var(--accent-violet)] mb-5">
                    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                      <path d="M12 2v20M17 5v14M7 5v14M2 9v6M22 9v6" />
                    </svg>
                  </div>
                  <h3 className="text-base font-semibold text-[var(--text-primary)] mb-2">
                    Real speech ML, not just an LLM wrapper
                  </h3>
                  <p className="text-xs text-[var(--text-secondary)] leading-relaxed">
                    Speaker-diarized transcription, plus semantic topic segmentation before the AI extraction step ensures contextual fidelity and preserves speaker attribution.
                  </p>
                </div>

                <div className="rounded-2xl border border-[var(--border)] bg-[var(--card-bg)] p-7 transition hover:border-[var(--accent-violet)] hover:-translate-y-1">
                  <div className="h-11 w-11 rounded-xl bg-[var(--accent-violet)]/10 border border-[var(--border)] flex items-center justify-center text-[var(--accent-violet)] mb-5">
                    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                      <rect x="3" y="3" width="6" height="6" rx="1" />
                      <rect x="15" y="3" width="6" height="6" rx="1" />
                      <rect x="9" y="15" width="6" height="6" rx="1" />
                      <path d="M6 9v3a3 3 0 0 0 3 3h3" />
                      <path d="M18 9v3a3 3 0 0 1-3 3h-3" />
                    </svg>
                  </div>
                  <h3 className="text-base font-semibold text-[var(--text-primary)] mb-2">
                    Diagrams that never break
                  </h3>
                  <p className="text-xs text-[var(--text-secondary)] leading-relaxed">
                    Flowcharts are checked by an automated deterministic graph validator before they are shown. Dangling references and disconnected cycles are repaired automatically.
                  </p>
                </div>

                <div className="rounded-2xl border border-[var(--border)] bg-[var(--card-bg)] p-7 transition hover:border-[var(--accent-violet)] hover:-translate-y-1">
                  <div className="h-11 w-11 rounded-xl bg-[var(--accent-violet)]/10 border border-[var(--border)] flex items-center justify-center text-[var(--accent-violet)] mb-5">
                    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                      <circle cx="11" cy="11" r="8" />
                      <line x1="21" y1="21" x2="16.65" y2="16.65" />
                    </svg>
                  </div>
                  <h3 className="text-base font-semibold text-[var(--text-primary)] mb-2">
                    Search across all your past meetings and lectures
                  </h3>
                  <p className="text-xs text-[var(--text-secondary)] leading-relaxed">
                    pgvector semantic embeddings allow natural-language querying across your entire repository of conversations, retrieving the exact timestamped discussion in milliseconds.
                  </p>
                </div>
              </div>
            </div>
          </section>

          {/* SECTION 5: PRIVACY & FLEXIBILITY */}
          <section className="py-20 border-b border-[var(--border)]" id="privacy">
            <div className="mx-auto max-w-7xl px-4 sm:px-6">
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-10 items-center">
                <div className="lg:col-span-6">
                  <span className="font-mono text-xs uppercase tracking-wider text-[var(--accent-cyan)] mb-2 block">
                    Security & Control
                  </span>
                  <h2 className="text-3xl font-bold tracking-tight text-[var(--text-primary)] mb-4">
                    Privacy and flexibility
                  </h2>
                  <p className="text-sm text-[var(--text-secondary)] leading-relaxed mb-4">
                    Choose cloud mode or local-first mode, where everything runs on your own machine, switchable by setting.
                  </p>
                  <p className="text-xs text-[var(--text-secondary)] leading-relaxed">
                    Keep sensitive executive sessions, intellectual property, and proprietary recordings entirely on-premise with local whisper inference and self-hosted models.
                  </p>
                </div>

                <div className="lg:col-span-6">
                  <div className="rounded-xl border border-[var(--border)] bg-[var(--bg)] p-5 font-mono text-xs text-[var(--text-primary)] leading-relaxed hover:border-[var(--accent-violet)] transition">
                    <span className="text-[var(--text-secondary)]/60"># MeetWhisper Local-First Privacy Configuration</span><br />
                    <span className="text-[var(--accent-cyan)]">MODE</span>=<span className="text-[var(--accent-violet)]">local</span><br />
                    <span className="text-[var(--accent-cyan)]">TRANSCRIBER_ENGINE</span>=<span className="text-[var(--accent-violet)]">faster_whisper</span><br />
                    <span className="text-[var(--accent-cyan)]">WHISPER_DEVICE</span>=<span className="text-[var(--accent-violet)]">cpu</span><br />
                    <span className="text-[var(--accent-cyan)]">LLM_PROVIDER</span>=<span className="text-[var(--accent-violet)]">ollama</span><br />
                    <span className="text-[var(--accent-cyan)]">OLLAMA_MODEL</span>=<span className="text-[var(--accent-violet)]">llama3.2</span><br />
                    <span className="text-[var(--accent-cyan)]">DATABASE_URL</span>=<span className="text-[var(--accent-violet)]">sqlite+aiosqlite:///local.db</span>
                  </div>
                </div>
              </div>
            </div>
          </section>

          {/* SECTION 6: MADE FOR */}
          <section className="py-20 border-b border-[var(--border)]">
            <div className="mx-auto max-w-7xl px-4 sm:px-6">
              <div className="max-w-2xl mb-8">
                <span className="font-mono text-xs uppercase tracking-wider text-[var(--accent-cyan)] mb-2 block">
                  Versatility
                </span>
                <h2 className="text-3xl font-bold tracking-tight text-[var(--text-primary)] mb-3">
                  Made for
                </h2>
                <p className="text-sm text-[var(--text-secondary)] leading-relaxed">
                  Engineered for fast-paced knowledge work across conversations and educational recordings.
                </p>
              </div>

              <div className="flex flex-wrap gap-3">
                {[
                  'Standups and sprint planning',
                  'Architecture reviews',
                  'College lectures',
                  'Interviews',
                  'Podcasts',
                  'Research discussions'
                ].map((chip) => (
                  <span
                    key={chip}
                    className="rounded-full border border-[var(--border)] bg-[var(--card-bg)] px-4 py-2 font-mono text-xs text-[var(--text-primary)] hover:border-[var(--accent-violet)] hover:text-[var(--accent-violet)] hover:bg-[var(--card-hover-bg)] transition"
                  >
                    {chip}
                  </span>
                ))}
              </div>
            </div>
          </section>

          {/* SECTION 7: FINAL CALL TO ACTION */}
          <section className="py-24">
            <div className="mx-auto max-w-7xl px-4 sm:px-6">
              <div className="rounded-2xl border border-[var(--border)] bg-[var(--card-bg)] px-6 py-16 sm:px-12 text-center flex flex-col items-center hover:border-[var(--accent-violet)] transition">
                <h2 className="text-3xl sm:text-4xl font-bold tracking-tight text-[var(--text-primary)] max-w-xl mb-4">
                  Don't trust the AI blindly. Verify every insight.
                </h2>
                <p className="text-sm text-[var(--text-secondary)] max-w-md mb-8">
                  Upload any audio or video recording and inspect timestamp-grounded summaries, action items, and validated decision flowcharts.
                </p>
                <button
                  onClick={handleUploadTrigger}
                  className="btn-gradient"
                >
                  Try MeetWhisper
                </button>
              </div>
            </div>
          </section>

          {/* SECTION 8: FOOTER */}
          <footer className="border-t border-[var(--border)] bg-[var(--bg)] py-10">
            <div className="mx-auto max-w-7xl px-4 sm:px-6 flex flex-col sm:flex-row items-center justify-between gap-4 font-mono text-xs text-[var(--text-secondary)]">
              <Logo isDark={theme === 'dark'} size="sm" showTagline={true} />
              <ul className="flex items-center space-x-6">
                <li><a href="#features" className="hover:text-[var(--text-primary)] transition">Features</a></li>
                <li><a href="#how-it-works" className="hover:text-[var(--text-primary)] transition">How it works</a></li>
                <li><a href="#privacy" className="hover:text-[var(--text-primary)] transition">Privacy</a></li>
                <li>
                  <a
                    href="https://github.com/nishantjadaun26/MeetWhisper"
                    target="_blank"
                    rel="noopener noreferrer"
                    className="hover:text-[var(--text-primary)] transition"
                  >
                    GitHub
                  </a>
                </li>
              </ul>
              <div>
                [VERIFIED_SPEECH_INTELLIGENCE]
              </div>
            </div>
          </footer>
        </main>
      )}

      {/* Upload Modal */}
      <UploadModal
        isOpen={isUploadOpen}
        onClose={() => setIsUploadOpen(false)}
        onUploadSuccess={(newId) => loadMeetings(newId)}
      />

      {/* Export Modal */}
      {currentMeeting && (
        <ExportModal
          isOpen={isExportOpen}
          onClose={() => setIsExportOpen(false)}
          meeting={currentMeeting}
        />
      )}

      {/* Auth Modal */}
      <AuthModal
        isOpen={isAuthOpen}
        initialMode={authMode}
        isDark={theme === 'dark'}
        promptReason={authPromptReason}
        onClose={() => {
          setIsAuthOpen(false);
          setPendingUploadAfterAuth(false);
        }}
        onAuthSuccess={async (user) => {
          setCurrentUser(user);
          await loadMeetings();
          if (pendingUploadAfterAuth) {
            setPendingUploadAfterAuth(false);
            setIsUploadOpen(true);
          }
        }}
      />
    </div>
  );
}
```


---

## Phase 1 Summary — Security & Data Privacy

- **Ownership enforcement**: All meeting, job, audio stream, generation, and search endpoints now require authentication (`get_current_user`) and strictly scope queries to `Meeting.user_id == current_user.id` and `is_hidden == False`, returning `404` for unowned resources. Added `backend/app/db/migrate_legacy.py` to assign legacy unowned meetings (`user_id IS NULL`) to `LEGACY_OWNER_EMAIL` or hide them.
- **No silent mock fallbacks in production**: `Settings.validate_production_settings()` fails startup if `ENVIRONMENT=production` with mock engines, missing API keys, or a weak/default `SECRET_KEY`. Real transcriber and LLM providers raise errors instead of substituting fake data; `/api/health` exposes `mock_mode`, and the frontend renders a `"Demo mode: using mock AI"` banner in mock mode.
- **Auth hardening**: Upgraded password hashing to Argon2id (`argon2-cffi`) with transparent PBKDF2-SHA256 rehash on login; moved sessions to `httpOnly`, `SameSite=Lax`, `Secure` cookies with refresh token rotation (`/api/auth/refresh`), CSRF double-submit protection (`CSRFMiddleware`), `slowapi` rate limiting, `SecurityHeadersMiddleware`, tightened CORS (no wildcards with credentials), and email verification + password reset flows (`backend/app/services/email.py`, `AuthModal.tsx`).
- **Upload safety & repo hygiene**: Added magic-byte / `ffmpeg` content validation (`verify_media_file_content`), filename sanitization and path traversal guards (`StorageService`), and per-user file/storage quotas. Updated `.gitignore` and added `SECURITY.md`. No tracked `.db`, `.env`, `uploads/`, or `.hf_cache/` files were found in git history.
- **Verification**: `python -m pytest backend/tests -v` (20 passed) and `cd frontend && npm run build` (passed).


---

## Phase 2 Summary — Infrastructure & Reliability

- **Celery as default worker path**: `trigger_meeting_processing()` now dispatches to Celery (`process_meeting_task.delay`) by default; in-process `asyncio` runs only when `ENVIRONMENT=development` and `INLINE_PROCESSING=true`. Added exponential backoff retries, soft/hard task time limits, `asyncio.wait_for` job timeout, `@worker_ready` orphaned-job recovery, `POST /api/jobs/{id}/cancel`, and a Cancel button in `UploadModal.tsx`.
- **Storage abstraction & data lifecycle**: Extended `StorageService` (`backend/app/services/storage.py`) with `LocalStorageBackend` and `S3StorageBackend` (`boto3`, supporting AWS S3 / Cloudflare R2) selected via `STORAGE_BACKEND`, preserving HTTP Range (`206 Partial Content`) audio streaming on both backends. Added `RETENTION_DAYS` cleanup (`backend/app/services/retention.py`) and `DELETE /api/auth/me` account/data deletion endpoint + UI.
- **Database & Alembic**: Added `backend/alembic/versions/002_phase1_phase2_schema_and_indexes.py` covering Phase 1/2 schema columns, foreign-key/query indexes (`meetings.user_id`, `jobs.meeting_id`, `transcript_segments.meeting_id`, `topic_segments.meeting_id`), and a PostgreSQL `pgvector` HNSW index on `topic_segments.embedding`. Removed manual SQLite `ALTER TABLE` statements from `main.py` lifespan.
- **Observability & Readiness**: Added structured JSON logging with `X-Request-ID` (`backend/app/core/logging.py`, `RequestIDMiddleware`), optional Sentry initialization (`SENTRY_DSN`), and `/api/ready` readiness probe checking DB, storage, and Redis.
- **CI/CD, Production Docker & Model Defaults**: Added `.github/workflows/ci.yml`, `.github/workflows/docker.yml`, `.pre-commit-config.yaml`, non-root `backend/Dockerfile` and `frontend/Dockerfile`, `docker-compose.prod.yml`, and `Caddyfile`. Updated default `GEMINI_MODEL` to `gemini-2.5-flash` (and `OPENAI_MODEL=gpt-4o-mini`) in `config.py` and `.env.example`.
- **Verification**: `python -m pytest backend/tests -v` (25 passed) and `cd frontend && npm run build` (passed).


---

## Phase 3 Summary — Product Features

- **Live in-browser recording**: Added a **Record Live** mode in `UploadModal.tsx` using `MediaRecorder` with Microphone and Tab/Screen audio (`getDisplayMedia`), live `MM:SS` timer, Web Audio `AnalyserNode` level meter, Pause/Resume/Stop controls, `<audio>` preview, permission error handling, and upload through the existing pipeline.
- **Speaker naming & diarization UX**: Wired `ENABLE_DIARIZATION` and `HF_TOKEN` pass-through in `docker-compose.yml`, exposed `diarization_enabled` in `/api/health`, added a clear UI notice in `TranscriptViewer.tsx` when diarization is off, and implemented `PATCH /api/meetings/{id}/speakers` persisting `speaker_map_json` across transcript segments, summary decisions, action item owners, open questions, exports, and graph nodes.
- **Ask-your-meeting chat (RAG)**: Added `POST /api/meetings/{id}/ask` and `POST /api/ask` (`backend/app/api/routes/ask.py`) with pgvector / semantic topic retrieval scoped to the authenticated user, SSE streaming support, explicit "I don't know" guardrails when context does not support an answer, and `AskPanel.tsx` in the Studio with clickable timestamped citations.
- **Editable output**: Added `PATCH /api/meetings/{id}`, `PATCH /api/meetings/{id}/segments/{segment_id}`, and `PATCH /api/meetings/{id}/analysis` with `is_edited` / `edited_fields_json` visual badges in `TranscriptViewer.tsx`, `StructuredSummary.tsx`, and the Studio header while preserving original timestamps and grounding.
- **Verification**: `python -m pytest backend/tests -v` (28 passed) and `cd frontend && npm run build` (passed).


---

## Phase 4 Summary — Performance & UX Polish

- **Code-splitting & lazy loading**: Lazy-loaded heavy Studio and modal bundles (`GraphCanvas`, `UploadModal`, `ExportModal`, `AskPanel`) via `React.lazy` and `Suspense` in `App.tsx`, reducing the initial main JS bundle from `633.93 kB` to `316.70 kB` (`86.44 kB` gzip) with zero chunk-size warnings.
- **Error boundaries & non-blocking feedback**: Added `frontend/src/components/ErrorBoundary.tsx` wrapping the application and added non-blocking toast notifications (`toast` state) plus `Escape` key modal dismissal.
- **API pagination**: Added `limit` (1–200, default 50) and `offset` pagination query parameters on `GET /api/meetings`.
- **Verification**: `python -m pytest backend/tests -v` (28 passed) and `cd frontend && npm run build` (passed).


---

## Phase 5 Summary — Documentation & Launch Readiness

- **Documentation**: Updated `README.md` with current model defaults (`gemini-2.5-flash`, `gpt-4o-mini`), configurable model guidance, production deployment instructions (`docker-compose.prod.yml`, `Caddyfile`, `ENVIRONMENT=production` requirements), and Phase 1–4 capabilities (cookie/CSRF auth, S3/R2 storage, live recording, speaker renaming, Ask-AI RAG, and editable outputs).
- **Final Verification**: `python -m pytest backend/tests -v` and `cd frontend && npm run build` verified after final edits.


---

## Final Deliverable — Verification, Gaps & Manual Checklist

### 1. Test & Build Results
- **Backend (`python -m pytest backend/tests -v`)**: **37 passed**, 0 failed.
- **Frontend Unit Tests (`cd frontend && npm test`)**: **5 passed**, 0 failed (Vitest + React Testing Library).
- **Frontend Production Build (`cd frontend && npm run build`)**: **Passed** (`tsc && vite build` exited 0).
- **Pipeline Benchmark (`python evals/benchmark.py`)**: **3/3 meetings**, `100.0%` schema compliance, `100.0%` graph integrity, `2.638 s / audio minute`.

### 2. New Environment Variables Added (Phases 1–C)
- `FRONTEND_URL`, `SITE_ADDRESS`, `SECRET_KEY`, `ACCESS_TOKEN_EXPIRE_MINUTES`, `REFRESH_TOKEN_EXPIRE_DAYS`, `COOKIE_SECURE`, `GOOGLE_CLIENT_ID`
- `EMAIL_BACKEND`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`
- `STORAGE_BACKEND`, `S3_BUCKET`, `S3_REGION`, `S3_ENDPOINT_URL`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`, `S3_PRESIGNED_URL_TTL`, `RETENTION_DAYS`
- `MAX_USER_STORAGE_MB`, `MAX_USER_FILES`, `LEGACY_OWNER_EMAIL`, `RATE_LIMIT_STORAGE_URI`
- `INLINE_PROCESSING`, `CELERY_TASK_SOFT_TIME_LIMIT`, `CELERY_TASK_TIME_LIMIT`, `JOB_TIMEOUT_SECONDS`
- `SENTRY_DSN`, `LOG_FORMAT`
- `BILLING_ENABLED`, `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`, `STRIPE_PRO_PRICE_ID`, `FREE_MONTHLY_MINUTES`, `PRO_MONTHLY_MINUTES`

### 3. New Endpoints Added (Phases 1–C)
- Auth & Account: `POST /api/auth/refresh`, `POST /api/auth/logout`, `DELETE /api/auth/me`, `POST /api/auth/verify-email`, `POST /api/auth/resend-verification`, `POST /api/auth/forgot-password`, `POST /api/auth/reset-password`, `PUT /api/auth/webhook`
- Meetings & Editing: `PATCH /api/meetings/{id}`, `PATCH /api/meetings/{id}/speakers`, `PATCH /api/meetings/{id}/segments/{segment_id}`, `PATCH /api/meetings/{id}/analysis`, `POST /api/meetings/bulk-delete`
- Jobs & Readiness: `POST /api/jobs/{id}/cancel`, `GET /api/ready`
- RAG Ask: `POST /api/meetings/{id}/ask`, `POST /api/ask`
- Public Share: `POST /api/meetings/{id}/share`, `DELETE /api/meetings/{id}/share`, `GET /api/share/{token}`, `GET /api/share/{token}/audio`
- Billing & Usage: `GET /api/billing/usage`, `POST /api/billing/checkout`, `POST /api/billing/webhook`

### 4. Items NOT Completed & Why
- **Playwright E2E suite**: Not installed/executed in this session to avoid downloading headless Chromium binaries; backend API + Vitest component tests cover the flows.
- **Live `docker-compose.prod.yml` build/smoke run**: `scripts/smoke_test.sh` was created, but Docker daemon build/boot was not executed in this local Windows environment.
- **Full `SharePage.tsx` data fetching & `ExportModal` `.ics`/PDF UI**: Backend `/api/share/{token}` and `/api/billing/*` endpoints are implemented and tested; `SharePage.tsx` currently renders the routed placeholder and `ExportModal` retains Markdown/Mermaid/JSON.
- **Whisper `language` UI selector & `StudioPage`/`LandingPage` full file extraction**: React Router routes are wired in `App.tsx` alongside the existing Landing/Studio views; full extraction of `LandingPage.tsx`/`StudioPage.tsx` into separate files and the `UploadModal` language dropdown were deferred to keep the existing UI stable.

### 5. Manual Checklist Before Launch
- [ ] Create a Google OAuth 2.0 Client ID and set `GOOGLE_CLIENT_ID` / `VITE_GOOGLE_CLIENT_ID`.
- [ ] Configure an SMTP provider (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`, `EMAIL_BACKEND=smtp`).
- [ ] Set a strong 32+ char `SECRET_KEY`, `ENVIRONMENT=production`, and real `GEMINI_API_KEY` / `OPENAI_API_KEY` / `GROQ_API_KEY`.
- [ ] If using S3/R2, create the bucket and set `STORAGE_BACKEND=s3` + credentials.
- [ ] If enabling billing, configure Stripe test/live keys (`STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`, `STRIPE_PRO_PRICE_ID`, `BILLING_ENABLED=true`).
- [ ] Point your domain DNS `A` record to your VPS and set `SITE_ADDRESS` for Caddy automatic HTTPS.
- [ ] Review legal wording in `PrivacyPage.tsx` and `TermsPage.tsx`.
