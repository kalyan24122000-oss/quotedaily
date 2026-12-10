"""FastAPI authentication, authorization, and service dependency providers."""

from __future__ import annotations

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.db.models import Admin, User
from app.db.session import get_db
from app.services.email_service import BrevoEmailClient
from app.services.gemini_service import DailyQuoteGenerator, RedeemedQuoteGenerator

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    payload = decode_access_token(credentials.credentials, expected_role="user")
    user = db.get(User, payload["sub"])
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account not found.")
    if user.is_blocked:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account suspended. Contact administrator.",
        )
    return user


def get_current_admin(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Admin:
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Admin authentication required.",
        )
    payload = decode_access_token(credentials.credentials, expected_role="admin")
    admin = db.get(Admin, payload["sub"])
    if not admin or not admin.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Admin account unavailable.")
    return admin


def get_daily_quote_generator() -> DailyQuoteGenerator:
    """Dependency factory so tests can cleanly override Gemini client."""
    return DailyQuoteGenerator()


def get_redeemed_quote_generator() -> RedeemedQuoteGenerator:
    """Dependency factory so tests can cleanly override Gemini client."""
    return RedeemedQuoteGenerator()


def get_brevo_email_client() -> BrevoEmailClient:
    """Dependency factory so tests can cleanly override Brevo email client."""
    return BrevoEmailClient()
