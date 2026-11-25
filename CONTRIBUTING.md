# Contributing to MeetWhisper

Thank you for contributing to MeetWhisper!

## Development Setup
1. Copy `.env.example` to `.env`.
2. Backend: `pip install -r backend/requirements.txt` and `python -m pytest backend/tests -v`.
3. Frontend: `cd frontend && npm ci && npm test && npm run build`.

## Pull Requests
- Keep PRs focused and include tests for new behavior.
- Never commit secrets or `.env` files.
- Ensure CI (`ruff`, `pytest`, `tsc`, `vitest`, `vite build`) passes.
