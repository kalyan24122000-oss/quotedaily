"""Shared ORM-to-Pydantic serialization helpers."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import today_ist
from app.db.models import Favorite, Quotation, User
from app.schemas.schemas import QuotationOut, UserSummary
from app.services.quota_service import (
    get_accessed_quote_ids,
    get_or_create_daily_usage,
    get_or_create_redeemed_balance,
)


def build_user_summary(db: Session, user: User) -> UserSummary:
    target = today_ist()
    usage = get_or_create_daily_usage(db, user.id, target)
    bal = get_or_create_redeemed_balance(db, user.id)
    remaining = max(0, usage.free_limit - usage.free_used_count)
    return UserSummary(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_blocked=user.is_blocked,
        daily_quota_limit=usage.free_limit,
        daily_used=usage.free_used_count,
        daily_remaining=remaining,
        redeemed_balance=bal.balance,
        total_granted=bal.total_granted,
        total_consumed=bal.total_consumed,
        created_at=user.created_at,
    )


def serialize_quotations(db: Session, user: User, quotes: list[Quotation]) -> list[QuotationOut]:
    if not quotes:
        return []
    quote_ids = [q.id for q in quotes]
    fav_ids = set(
        db.execute(
            select(Favorite.quotation_id).where(
                Favorite.user_id == user.id,
                Favorite.quotation_id.in_(quote_ids),
            )
        ).scalars()
    )
    accessed_ids = set(get_accessed_quote_ids(db, user.id, today_ist()))
    return [
        QuotationOut(
            id=q.id,
            source_type=q.source_type,
            quotation_text=q.quotation_text,
            author=q.author,
            category=q.category,
            language=q.language,
            approval_status=q.approval_status,
            is_manual=q.is_manual,
            gemini_model=q.gemini_model,
            is_favorite=q.id in fav_ids,
            is_accessed_today=q.id in accessed_ids,
            created_at=q.created_at,
        )
        for q in quotes
    ]
