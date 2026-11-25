import hashlib
import hmac
import ipaddress
import json
import logging
import socket
from urllib.parse import urlparse
import httpx

logger = logging.getLogger("meetwhisper.webhook")


def validate_webhook_url(url: str) -> str:
    """
    Validate webhook URL and block SSRF targets (private, loopback, link-local, reserved IPs).
    """
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("Webhook URL must be a valid http(s) URL")

    hostname = parsed.hostname.lower()
    if hostname in ("localhost", "127.0.0.1", "::1", "0.0.0.0"):
        raise ValueError("Webhook URL cannot target localhost or loopback addresses")

    try:
        infos = socket.getaddrinfo(hostname, None)
        for info in infos:
            ip_str = info[4][0]
            ip = ipaddress.ip_address(ip_str)
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
                raise ValueError("Webhook URL cannot target private or reserved IP ranges")
    except ValueError:
        raise
    except Exception:
        raise ValueError("Could not resolve webhook hostname")

    return url.strip()


async def send_completion_webhook(
    webhook_url: str,
    webhook_secret: str | None,
    payload: dict,
) -> bool:
    """Send an HMAC-SHA256 signed JSON webhook on job completion."""
    try:
        safe_url = validate_webhook_url(webhook_url)
    except ValueError as exc:
        logger.warning("Blocked unsafe webhook URL: %s", exc)
        return False

    body = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    headers = {"Content-Type": "application/json", "User-Agent": "MeetWhisper-Webhook/1.0"}
    if webhook_secret:
        sig = hmac.new(webhook_secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
        headers["X-MeetWhisper-Signature"] = f"sha256={sig}"

    try:
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=False) as client:
            resp = await client.post(safe_url, content=body, headers=headers)
            return 200 <= resp.status_code < 300
    except Exception as exc:
        logger.warning("Webhook delivery failed: %s", exc)
        return False
