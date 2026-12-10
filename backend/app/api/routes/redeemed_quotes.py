"""Redeemed quotation generation and user quotation history routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Header
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_redeemed_quote_generator
from app.core.security import limit_requests
from app.db.models import Quotation, User
from app.db.session import get_db
from app.schemas.schemas import (
    GenerateRedeemedQuoteRequest,
    GenerateRedeemedQuoteResponse,
    QuotationOut,
)
from app.services.gemini_service import RedeemedQuoteGenerator
from app.services.serializers import serialize_quotations

router = APIRouter(prefix="/api/redeemed-quotes", tags=["Redeemed Quotes"])


@router.post(
    "/generate",
    response_model=GenerateRedeemedQuoteResponse,
    dependencies=[Depends(limit_requests("redeemed_generate", max_requests=30, window_seconds=60))],
)
def generate_redeemed_quote(
    body: GenerateRedeemedQuoteRequest | None = None,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    generator: RedeemedQuoteGenerator = Depends(get_redeemed_quote_generator),
):
    """Consume 1 redeemed credit to generate 1 new quotation via Gemini. Never deducts on Gemini failure."""
    req = body or GenerateRedeemedQuoteRequest()
    idem = idempotency_key or req.idempotency_key
    quote, tx, remaining = generator.generate_for_user(
        db=db,
        user=user,
        theme=req.theme,
        idempotency_key=idem,
    )
    serialized = serialize_quotations(db, user, [quote])[0]
    return GenerateRedeemedQuoteResponse(
        quotation=serialized,
        credits_deducted=1,
        remaining_balance=remaining,
        transaction_id=tx.id,
    )


@router.get("/history", response_model=list[QuotationOut])
def get_redeemed_quote_history(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return all redeemed quotations permanently preserved in this user's account."""
    rows = (
        db.execute(
            select(Quotation)
            .where(Quotation.source_type == "redeemed", Quotation.owner_user_id == user.id)
            .order_by(Quotation.created_at.desc())
            .limit(500)
        )
        .scalars()
        .all()
    )
    return serialize_quotations(db, user, rows)
