"""Sample Python module for NeuralSearch test fixtures."""

import hashlib
import hmac
from typing import Optional


def validate_jwt_token(token: str, secret: str) -> Optional[dict]:
    """Validate a JWT Bearer token and return the decoded payload.

    Args:
        token: Raw JWT string (without 'Bearer ' prefix)
        secret: HMAC secret key for signature verification

    Returns:
        Decoded payload dict or None if invalid.
    """
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return None
        header_b64, payload_b64, signature = parts
        expected_sig = hmac.new(
            secret.encode(),
            f"{header_b64}.{payload_b64}".encode(),
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(signature, expected_sig):
            return None
        import base64
        import json
        payload = json.loads(base64.b64decode(payload_b64 + "=="))
        return payload
    except Exception:
        return None


def hash_password(password: str, salt: Optional[str] = None) -> str:
    """Hash a plaintext password using PBKDF2-HMAC-SHA256.

    Args:
        password: Plaintext password to hash
        salt: Optional hex salt; generated if not provided

    Returns:
        Hex-encoded hash prefixed with the salt.
    """
    import os
    if salt is None:
        salt = os.urandom(16).hex()
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 260_000)
    return f"{salt}${dk.hex()}"


def send_email_notification(recipient: str, subject: str, body: str) -> bool:
    """Send a transactional email via SMTP.

    Returns True on success, False on failure.
    """
    import smtplib
    from email.mime.text import MIMEText
    try:
        msg = MIMEText(body)
        msg["Subject"] = subject
        msg["To"] = recipient
        with smtplib.SMTP("localhost", 25) as s:
            s.send_message(msg)
        return True
    except Exception:
        return False


def paginate_query(query, page: int = 1, page_size: int = 20) -> dict:
    """Apply pagination to an ORM query and return a pagination envelope.

    Args:
        query:     SQLAlchemy / Pony ORM query object
        page:      1-based page number
        page_size: Items per page (max 100)

    Returns:
        Dict with keys: items, page, page_size, total, total_pages
    """
    page_size = min(page_size, 100)
    offset = (page - 1) * page_size
    total = query.count()
    items = list(query.offset(offset).limit(page_size))
    return {
        "items": items,
        "page": page,
        "page_size": page_size,
        "total": total,
        "total_pages": (total + page_size - 1) // page_size,
    }


class RateLimiter:
    """Sliding-window rate limiter backed by Redis."""

    def __init__(self, redis_client, max_requests: int = 100, window_seconds: int = 60):
        self.redis = redis_client
        self.max_requests = max_requests
        self.window = window_seconds

    def is_allowed(self, key: str) -> bool:
        """Return True if the request is within the rate limit."""
        pipe = self.redis.pipeline()
        now = __import__("time").time()
        window_start = now - self.window
        pipe.zremrangebyscore(key, 0, window_start)
        pipe.zadd(key, {str(now): now})
        pipe.zcard(key)
        pipe.expire(key, self.window)
        results = pipe.execute()
        count = results[2]
        return count <= self.max_requests
