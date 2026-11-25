# Security Policy

## Reporting a Vulnerability

If you discover a security vulnerability in MeetWhisper, please report it responsibly rather than opening a public GitHub issue.

- **Contact**: Email the maintainers or open a private GitHub Security Advisory (`Security` → `Advisories` → `Report a vulnerability`) on `https://github.com/nishantjadaun26/MeetWhisper`.
- **What to include**:
  - A clear description of the vulnerability and potential impact.
  - Steps to reproduce or a minimal proof-of-concept.
  - Affected endpoints, components, or configuration settings.
- **Response**: We aim to acknowledge reports within 48 hours and provide a remediation timeline once verified.

## Security Practices

- Never commit `.env` files, API keys, JWT secrets, or database snapshots.
- In production (`ENVIRONMENT=production`), MeetWhisper enforces a non-default `SECRET_KEY` (at least 32 characters), disables mock AI fallbacks, restricts CORS origins, sets `httpOnly` / `Secure` / `SameSite=Lax` auth cookies, and validates uploaded media by magic bytes / container inspection.
