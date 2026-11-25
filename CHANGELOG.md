# Changelog

## Unreleased
- **Security & Auth**: Argon2id password hashing, httpOnly cookie sessions + refresh rotation + CSRF middleware, email verification & password reset, strict per-user ownership (`404`), upload magic-byte/`ffmpeg` validation, per-user quotas, security headers, production startup guardrails.
- **Infrastructure**: Celery default worker path with retries/timeouts/revoke/orphan recovery, S3/R2 storage backend with Range streaming, Alembic migrations + pgvector HNSW index, JSON logging + Request IDs, `/api/ready`, CI/CD workflows, `docker-compose.prod.yml` + Caddy.
- **Product**: Live in-browser recording, speaker renaming, Ask-Your-Meeting RAG with prompt-injection delimiters, editable outputs, public share links, SSRF-safe webhooks, and usage/billing scaffolding.
- **Frontend**: React Router pages, Vitest + RTL suite, lazy-loaded Studio chunks, ErrorBoundary, SEO metadata, Privacy/Terms templates.
