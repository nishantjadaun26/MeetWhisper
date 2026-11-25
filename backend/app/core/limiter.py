import logging
import socket
from urllib.parse import urlparse
from slowapi import Limiter
from slowapi.util import get_remote_address

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


def _resolve_rate_limit_storage() -> str:
    if settings.RATE_LIMIT_STORAGE_URI:
        return settings.RATE_LIMIT_STORAGE_URI

    # Use Redis when reachable; otherwise fall back to memory:// for local dev/tests
    if settings.REDIS_URL:
        try:
            parsed = urlparse(settings.REDIS_URL)
            host = parsed.hostname or "localhost"
            port = parsed.port or 6379
            with socket.create_connection((host, port), timeout=0.4):
                return settings.REDIS_URL
        except OSError:
            logger.info("Redis not reachable at %s; using in-memory rate limit storage.", settings.REDIS_URL)

    return "memory://"


limiter = Limiter(
    key_func=get_remote_address,
    storage_uri=_resolve_rate_limit_storage(),
    enabled=True,
)
