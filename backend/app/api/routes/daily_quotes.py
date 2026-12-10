"""Daily shared quotation routes (5 quotations/day generated once via DailyQuoteGenerator)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_daily_quote_generator
from app.core.config import next_midnight_ist, today_ist
from app.db.models import Quotation, User
from app.db.session import get_db
from app.schemas.schemas import DailyQuoteAccessResponse, DailyQuotesResponse
from app.services.gemini_service import DailyQuoteGenerator
from app.services.quota_service import (
    get_or_create_daily_usage,
    get_or_create_redeemed_balance,
    record_daily_quote_access,
)
from app.services.serializers import serialize_quotations

router = APIRouter(prefix="/api/daily-quotes", tags=["Daily Quotes"])


@router.get("/today", response_model=DailyQuotesResponse)
def get_today_daily_quotes(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    generator: DailyQuoteGenerator = Depends(get_daily_quote_generator),
):
    """Return today's (IST) five shared daily quotations. Triggers one Gemini batch if not yet generated."""
    target = today_ist()
    batch = generator.get_or_generate_for_date(db=db, target_date=target, triggered_by_user_id=user.id)

    quotes = (
        db.execute(
            select(Quotation)
            .where(
                Quotation.batch_id == batch.id,
                Quotation.source_type == "daily",
                Quotation.approval_status != "rejected",
            )
            .order_by(Quotation.position_in_batch.asc(), Quotation.created_at.asc())
        )
        .scalars()
        .all()
    )
    if batch.status == "pending_review":
        visible_quotes = [q for q in quotes if q.approval_status == "approved"]
    else:
        visible_quotes = quotes

    usage = get_or_create_daily_usage(db, user.id, target)
    bal = get_or_create_redeemed_balance(db, user.id)

    return DailyQuotesResponse(
        batch_id=batch.id,
        batch_date=batch.batch_date,
        status=batch.status,
        gemini_model=batch.gemini_model,
        daily_quota_limit=usage.free_limit,
        daily_used=usage.free_used_count,
        daily_remaining=max(0, usage.free_limit - usage.free_used_count),
        redeemed_balance=bal.balance,
        resets_at_ist=next_midnight_ist(),
        quotations=serialize_quotations(db, user, visible_quotes),
    )


@router.post("/{quotation_id}/access", response_model=DailyQuoteAccessResponse)
def access_daily_quote(
    quotation_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Record 1 daily free quotation access for today (IST), idempotent per quotation per day."""
    target = today_ist()
    quote = db.get(Quotation, quotation_id)
    if not quote or quote.source_type != "daily":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Daily quotation not found.")

    usage, newly_counted = record_daily_quote_access(db, user, quotation_id, target)
    bal = get_or_create_redeemed_balance(db, user.id)
    return DailyQuoteAccessResponse(
        quotation_id=quotation_id,
        newly_counted=newly_counted,
        daily_quota_limit=usage.free_limit,
        daily_used=usage.free_used_count,
        daily_remaining=max(0, usage.free_limit - usage.free_used_count),
        redeemed_balance=bal.balance,
    )
