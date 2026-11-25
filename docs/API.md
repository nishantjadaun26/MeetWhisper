# MeetWhisper API Reference

All `/api/*` endpoints (except `/api/health`, `/api/ready`, `/api/auth/{register,login,google,forgot-password,reset-password,verify-email,providers}`, and `/api/share/{token}*`) require authentication via `mw_access_token` httpOnly cookie or `Authorization: Bearer <token>`. State-changing cookie-authenticated requests require `X-CSRF-Token`.

## Health & Readiness
- `GET /api/health` — Liveness probe (`status`, `transcriber`, `llm_provider`, `mock_mode`, `diarization_enabled`).
- `GET /api/ready` — Readiness probe checking PostgreSQL, storage backend, and Redis (`200` or `503`).

## Auth (`/api/auth`)
- `POST /api/auth/register` — Create account, set session cookies.
- `POST /api/auth/login` — Authenticate, upgrade legacy PBKDF2 hashes to Argon2id, set session cookies.
- `POST /api/auth/refresh` — Rotate refresh token and issue fresh access cookie.
- `POST /api/auth/logout` — Revoke refresh token and clear cookies.
- `GET /api/auth/me` / `DELETE /api/auth/me` — Get profile or permanently delete account and all data.
- `POST /api/auth/verify-email`, `POST /api/auth/resend-verification`, `POST /api/auth/forgot-password`, `POST /api/auth/reset-password`
- `PUT /api/auth/webhook` — Configure completion webhook URL (SSRF-protected) and HMAC secret.

## Meetings (`/api/meetings`)
- `POST /api/meetings/upload` — Multipart upload (`file`, `title`, `output_mode`), magic-byte/`ffmpeg` validated, quota-checked.
- `GET /api/meetings?limit=50&offset=0` — List user's meetings.
- `GET /api/meetings/{id}` — Meeting detail with transcript, topics, analysis, and `speaker_map_json`.
- `PATCH /api/meetings/{id}` — Update meeting title.
- `PATCH /api/meetings/{id}/speakers` — Rename speakers across transcript, summary, action items, and graph nodes.
- `PATCH /api/meetings/{id}/segments/{segment_id}` — Edit transcript segment text (preserves timestamps, marks `is_edited`).
- `PATCH /api/meetings/{id}/analysis` — Edit summary, decisions, action items, or open questions.
- `POST /api/meetings/{id}/generate` — On-demand generation (`flowchart`, `notes`, `both`).
- `GET /api/meetings/{id}/audio` — HTTP Range (`206 Partial Content`) audio/video stream.
- `DELETE /api/meetings/{id}` / `POST /api/meetings/bulk-delete` — Delete single or multiple meetings.

## Jobs, Search, Ask RAG, Share & Billing
- `GET /api/jobs/{id}`, `GET /api/jobs/{id}/stream` (SSE), `POST /api/jobs/{id}/cancel` (revokes Celery task).
- `GET /api/search?q=...` — Semantic topic search scoped to user.
- `POST /api/meetings/{id}/ask`, `POST /api/ask` — Grounded RAG Q&A with timestamped citations (JSON or SSE).
- `POST /api/meetings/{id}/share`, `DELETE /api/meetings/{id}/share`, `GET /api/share/{token}`, `GET /api/share/{token}/audio`.
- `GET /api/billing/usage`, `POST /api/billing/checkout`, `POST /api/billing/webhook`.
