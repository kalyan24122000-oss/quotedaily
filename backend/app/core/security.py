"""Security helpers: JWT tokens, password hashing, license hashing/encryption, and rate limiting."""

from __future__ import annotations

import base64
import hashlib
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException, Request, status
from jose import JWTError, jwt

from app.core.config import get_settings


def hash_password(password: str) -> str:
    """Hash an admin password with bcrypt."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Verify an admin password against a bcrypt hash."""
    if not password or not password_hash:
        return False
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except Exception:
        return False


def create_access_token(
    subject: str,
    role: str,
    extra_claims: dict[str, Any] | None = None,
    expires_minutes: int | None = None,
) -> str:
    """Create a signed JWT token scoped strictly by role ('user' or 'admin')."""
    settings = get_settings()
    ttl = expires_minutes or (
        settings.admin_token_expire_minutes if role == "admin" else settings.user_token_expire_minutes
    )
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": subject,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=ttl)).timestamp()),
    }
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str, expected_role: str | None = None) -> dict[str, Any]:
    """Decode and validate a JWT token, optionally enforcing its role."""
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
    except JWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
        ) from exc

    role = payload.get("role")
    if expected_role and role != expected_role:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions for this resource.",
        )
    if not payload.get("sub"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed authentication token.",
        )
    return payload


def normalize_license_code(code: str) -> str:
    """Normalize user-entered license codes consistently."""
    return "".join(code.strip().upper().split())


def hash_license_code(code: str) -> str:
    """Return SHA-256 hex digest of a normalized license code."""
    normalized = normalize_license_code(code)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def mask_license_code(code: str) -> str:
    """Mask license code for display while keeping prefix/suffix identifiable."""
    norm = normalize_license_code(code)
    if len(norm) <= 8:
        return "*" * len(norm)
    return f"{norm[:6]}****{norm[-4:]}"


def _fernet_instance() -> Fernet:
    settings = get_settings()
    digest = hashlib.sha256(settings.jwt_secret_key.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_license_code(code: str) -> str:
    """Encrypt raw license code so admins can retrieve it for manual Gmail delivery."""
    norm = normalize_license_code(code)
    return _fernet_instance().encrypt(norm.encode("utf-8")).decode("utf-8")


def decrypt_license_code(token: str | None) -> str | None:
    """Decrypt license code for admin management/CSV export."""
    if not token:
        return None
    try:
        return _fernet_instance().decrypt(token.encode("utf-8")).decode("utf-8")
    except InvalidToken:
        return None


def generate_license_code(credits_amount: int, prefix: str = "QD") -> str:
    """Generate a high-entropy, human-readable license code like QD-250-ABCD-EFGH."""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    part1 = "".join(secrets.choice(alphabet) for _ in range(4))
    part2 = "".join(secrets.choice(alphabet) for _ in range(4))
    clean_prefix = "".join(ch for ch in prefix.upper() if ch.isalnum())[:4] or "QD"
    return f"{clean_prefix}-{credits_amount}-{part1}-{part2}"


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding window rate limiter for API protection."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, max_requests: int, window_seconds: int) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._hits[key]
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= max_requests:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many requests. Please slow down and try again shortly.",
                )
            bucket.append(now)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


rate_limiter = SlidingWindowRateLimiter()


def limit_requests(bucket_name: str, max_requests: int = 60, window_seconds: int = 60):
    """FastAPI dependency factory for per-IP rate limiting."""

    def _dependency(request: Request) -> None:
        settings = get_settings()
        if settings.app_env == "test":
            return
        client_ip = request.client.host if request.client else "unknown"
        rate_limiter.check(f"{bucket_name}:{client_ip}", max_requests, window_seconds)

    return _dependency
