# Single-VPS Production Deployment Guide

This guide deploys MeetWhisper on a single Linux VPS using `docker-compose.prod.yml` and Caddy (automatic HTTPS).

## 1. Prerequisites
- Ubuntu 22.04+ / Debian 12+ with Docker & Docker Compose v2.
- A domain name (e.g. `meetwhisper.example.com`) with an `A` record pointing to your VPS IP.
- Ports `80` and `443` open in your firewall.

## 2. Configure Environment
```bash
cp .env.example .env
```
Set required production values in `.env`:
- `ENVIRONMENT=production`
- `DEBUG=false`
- `SECRET_KEY=<32+ random characters>`
- `POSTGRES_PASSWORD=<strong password>`
- `SITE_ADDRESS=meetwhisper.example.com`
- `FRONTEND_URL=https://meetwhisper.example.com`
- `CORS_ORIGINS=https://meetwhisper.example.com`
- `TRANSCRIBER_ENGINE=groq` (or `faster_whisper` / `deepgram`) + `GROQ_API_KEY=...`
- `LLM_PROVIDER=gemini` (or `openai`) + `GEMINI_API_KEY=...`

## 3. Boot & Verify
```bash
docker compose -f docker-compose.prod.yml up -d --build
./scripts/smoke_test.sh
```
The `api` container automatically runs `alembic upgrade head` on startup before serving traffic.
