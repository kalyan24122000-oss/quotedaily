"""Two completely independent Google Gemini quotation generation services:
1. DailyQuoteGenerator: One batch API call per calendar day (IST) -> exactly 5 quotations shared by all users.
2. RedeemedQuoteGenerator: One API call per redeemed credit consumed -> exactly 1 quotation owned by that user.
"""

from __future__ import annotations

import json
import threading
import time
from datetime import date, datetime, timezone
from typing import Protocol

from fastapi import HTTPException, status
from google import genai
from google.genai import types
from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings, today_ist
from app.db.models import (
    ApplicationSetting,
    CreditTransaction,
    DailyQuoteBatch,
    GenerationLog,
    Quotation,
    QuotationCategory,
    RedeemedBalance,
    User,
)


# In-process lock complements PostgreSQL advisory locks / unique date constraints.
_DAILY_BATCH_LOCK = threading.Lock()


class GeneratedQuoteItem(BaseModel):
    quotation_text: str = Field(..., min_length=12, max_length=600)
    author: str = Field(..., min_length=2, max_length=160)
    category: str = Field(..., min_length=2, max_length=80)
    language: str = Field(default="en", min_length=2, max_length=32)

    @field_validator("quotation_text", "author", "category", "language")
    @classmethod
    def _clean_text(cls, value: str) -> str:
        cleaned = " ".join(value.strip().split())
        if not cleaned:
            raise ValueError("Field cannot be empty")
        return cleaned


class DailyBatchPayload(BaseModel):
    quotations: list[GeneratedQuoteItem] = Field(..., min_length=5, max_length=5)

    @field_validator("quotations")
    @classmethod
    def _ensure_distinct_five(cls, items: list[GeneratedQuoteItem]) -> list[GeneratedQuoteItem]:
        if len(items) != 5:
            raise ValueError("Daily batch must contain exactly 5 quotations.")
        seen = {item.quotation_text.lower() for item in items}
        if len(seen) != 5:
            raise ValueError("Daily batch quotations must be distinct.")
        return items


class SingleQuotePayload(BaseModel):
    quotation_text: str = Field(..., min_length=12, max_length=600)
    author: str = Field(..., min_length=2, max_length=160)
    category: str = Field(..., min_length=2, max_length=80)
    language: str = Field(default="en", min_length=2, max_length=32)

    @field_validator("quotation_text", "author", "category", "language")
    @classmethod
    def _clean_text(cls, value: str) -> str:
        cleaned = " ".join(value.strip().split())
        if not cleaned:
            raise ValueError("Field cannot be empty")
        return cleaned


class GeminiClientProtocol(Protocol):
    """Protocol allowing clean dependency injection / mocking in automated tests."""

    def generate_daily_batch(self, target_date: date, model_name: str) -> DailyBatchPayload: ...
    def generate_single_quote(
        self, model_name: str, theme: str | None = None, avoid_texts: list[str] | None = None
    ) -> SingleQuotePayload: ...


class OfficialGeminiClient:
    """Official Google Gemini API client using backend-only GEMINI_API_KEY."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def _build_sdk_client(self) -> genai.Client:
        api_key = self.settings.gemini_api_key.strip()
        if not api_key or api_key.startswith("your-"):
            raise RuntimeError("GEMINI_API_KEY is not configured on the backend.")
        return genai.Client(api_key=api_key)

    def generate_daily_batch(self, target_date: date, model_name: str) -> DailyBatchPayload:
        client = self._build_sdk_client()
        prompt = (
            f"Generate EXACTLY 5 original, thoughtful, culturally respectful, distinct quotations for {target_date.isoformat()}.\n"
            "Requirements:\n"
            "- Return a single JSON object with key `quotations` containing an array of exactly 5 items.\n"
            "- Each item must have fields: `quotation_text`, `author`, `category`, `language`.\n"
            "- Cover diverse categories across the 5 items (e.g., Inspiration, Discipline, Leadership, Mindfulness, Resilience).\n"
            "- Use `en` for `language`. Attribute accurately (or use an appropriate original attribution like `QuoteDaily Editorial` if original).\n"
            "- Keep each quotation_text concise, memorable, and free of markdown formatting."
        )
        response = client.models.generate_content(
            model=model_name,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=DailyBatchPayload,
                temperature=0.8,
                http_options=types.HttpOptions(timeout=self.settings.gemini_timeout_seconds * 1000),
            ),
        )
        raw_text = (response.text or "").strip()
        if not raw_text:
            raise RuntimeError("Gemini returned an empty response for daily batch.")
        data = json.loads(raw_text)
        return DailyBatchPayload.model_validate(data)

    def generate_single_quote(
        self,
        model_name: str,
        theme: str | None = None,
        avoid_texts: list[str] | None = None,
    ) -> SingleQuotePayload:
        client = self._build_sdk_client()
        theme_hint = f" Focus on the category/theme: {theme}." if theme else ""
        avoid_hint = ""
        if avoid_texts:
            snippet = " | ".join(t[:80] for t in avoid_texts[:5])
            avoid_hint = f" Avoid repeating or paraphrasing these recent quotes: {snippet}."
        prompt = (
            "Generate EXACTLY ONE unique, inspiring, high-impact quotation."
            f"{theme_hint}{avoid_hint}\n"
            "Return a JSON object with fields: `quotation_text`, `author`, `category`, `language` (use `en`).\n"
            "Keep quotation_text crisp, meaningful, and free of markdown."
        )
        response = client.models.generate_content(
            model=model_name,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=SingleQuotePayload,
                temperature=0.9,
                http_options=types.HttpOptions(timeout=self.settings.gemini_timeout_seconds * 1000),
            ),
        )
        raw_text = (response.text or "").strip()
        if not raw_text:
            raise RuntimeError("Gemini returned an empty response for redeemed quotation.")
        data = json.loads(raw_text)
        return SingleQuotePayload.model_validate(data)


def _acquire_pg_date_lock(db: Session, target_date: date) -> None:
    """Acquire a transaction-scoped PostgreSQL advisory lock keyed by calendar date."""
    dialect = db.bind.dialect.name if db.bind is not None else ""
    if dialect == "postgresql":
        lock_key = int(target_date.strftime("%Y%m%d"))
        db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": lock_key})


def _match_category_id(db: Session, category_name: str) -> str | None:
    slug = category_name.strip().lower().replace(" ", "-")
    cat = db.execute(
        select(QuotationCategory).where(
            (QuotationCategory.slug == slug) | (QuotationCategory.name.ilike(category_name.strip()))
        )
    ).scalar_one_or_none()
    return cat.id if cat else None


def _require_approval_setting(db: Session) -> bool:
    setting = db.get(ApplicationSetting, "require_admin_approval_before_publish")
    return (setting.value.lower() == "true") if setting else False


class DailyQuoteGenerator:
    """Handles once-per-day IST batch generation of exactly 5 shared daily quotations."""

    def __init__(
        self,
        gemini_client: GeminiClientProtocol | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.gemini_client = gemini_client or OfficialGeminiClient(self.settings)

    def get_or_generate_for_date(
        self,
        db: Session,
        target_date: date | None = None,
        triggered_by_user_id: str | None = None,
        force_regenerate: bool = False,
    ) -> DailyQuoteBatch:
        """Return today's 5-quotation batch; generate once via Gemini if absent or safely retryable."""
        target = target_date or today_ist(self.settings)

        # Fast-path read without lock when already ready and not regenerating
        if not force_regenerate:
            existing = db.execute(
                select(DailyQuoteBatch).where(DailyQuoteBatch.batch_date == target)
            ).scalar_one_or_none()
            if existing and existing.status in ("published", "pending_review"):
                return existing

        with _DAILY_BATCH_LOCK:
            _acquire_pg_date_lock(db, target)

            batch = db.execute(
                select(DailyQuoteBatch).where(DailyQuoteBatch.batch_date == target)
            ).scalar_one_or_none()

            if batch and not force_regenerate:
                if batch.status in ("published", "pending_review"):
                    return batch
                if batch.status == "failed" and batch.retry_count >= self.settings.gemini_max_retries:
                    raise HTTPException(
                        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                        detail="Daily quotations are temporarily unavailable after generation retries. Please try again later or contact support.",
                    )

            if not batch:
                batch = DailyQuoteBatch(
                    batch_date=target,
                    status="generating",
                    gemini_model=self.settings.gemini_model,
                    triggered_by_user_id=triggered_by_user_id,
                    retry_count=0,
                )
                db.add(batch)
                try:
                    db.flush()
                except IntegrityError:
                    db.rollback()
                    existing_after_race = db.execute(
                        select(DailyQuoteBatch).where(DailyQuoteBatch.batch_date == target)
                    ).scalar_one_or_none()
                    if existing_after_race and existing_after_race.status in ("published", "pending_review"):
                        return existing_after_race
                    batch = existing_after_race

            if force_regenerate:
                # Delete prior quotes for this batch only on explicit admin regeneration
                for old_q in list(batch.quotations):
                    db.delete(old_q)
                batch.retry_count = 0
                batch.error_message = None

            batch.status = "generating"
            batch.gemini_model = self.settings.gemini_model
            attempt = batch.retry_count + 1
            start_ms = time.monotonic()

            try:
                payload = self.gemini_client.generate_daily_batch(target, self.settings.gemini_model)
                latency = int((time.monotonic() - start_ms) * 1000)

                require_approval = _require_approval_setting(db)
                batch_status = "pending_review" if require_approval else "published"
                quote_approval = "pending" if require_approval else "approved"

                for idx, item in enumerate(payload.quotations, start=1):
                    db.add(
                        Quotation(
                            source_type="daily",
                            batch_id=batch.id,
                            position_in_batch=idx,
                            owner_user_id=None,
                            category_id=_match_category_id(db, item.category),
                            quotation_text=item.quotation_text,
                            author=item.author,
                            category=item.category,
                            language=item.language,
                            approval_status=quote_approval,
                            is_manual=False,
                            gemini_model=self.settings.gemini_model,
                        )
                    )

                batch.status = batch_status
                batch.retry_count = attempt
                batch.error_message = None
                if batch_status == "published":
                    batch.approved_at = datetime.now(timezone.utc)

                db.add(
                    GenerationLog(
                        generator_type="daily_batch",
                        batch_id=batch.id,
                        user_id=triggered_by_user_id,
                        gemini_model=self.settings.gemini_model,
                        status="success",
                        attempt_number=attempt,
                        latency_ms=latency,
                    )
                )
                db.commit()
                db.refresh(batch)
                return batch

            except (ValidationError, Exception) as exc:
                latency = int((time.monotonic() - start_ms) * 1000)
                err_msg = str(exc)[:1000]
                batch.status = "failed"
                batch.retry_count = attempt
                batch.error_message = err_msg
                db.add(
                    GenerationLog(
                        generator_type="daily_batch",
                        batch_id=batch.id,
                        user_id=triggered_by_user_id,
                        gemini_model=self.settings.gemini_model,
                        status="failed",
                        attempt_number=attempt,
                        latency_ms=latency,
                        error_message=err_msg,
                    )
                )
                db.commit()
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Daily quotations could not be generated right now. Please try again shortly.",
                ) from exc


class RedeemedQuoteGenerator:
    """Generates exactly 1 bespoke quotation per consumed redeemed credit, atomically and idempotently."""

    def __init__(
        self,
        gemini_client: GeminiClientProtocol | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.gemini_client = gemini_client or OfficialGeminiClient(self.settings)

    def generate_for_user(
        self,
        db: Session,
        user: User,
        theme: str | None = None,
        idempotency_key: str | None = None,
    ) -> tuple[Quotation, CreditTransaction, int]:
        """Verify balance >= 1, call Gemini for 1 quote, store quote, and atomically deduct 1 credit."""
        if user.is_blocked:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your account is currently suspended.",
            )

        clean_idem = idempotency_key.strip()[:128] if idempotency_key else None
        if clean_idem:
            existing_tx = db.execute(
                select(CreditTransaction).where(
                    CreditTransaction.user_id == user.id,
                    CreditTransaction.idempotency_key == clean_idem,
                )
            ).scalar_one_or_none()
            if existing_tx and existing_tx.quotation_id:
                existing_quote = db.get(Quotation, existing_tx.quotation_id)
                bal = db.execute(
                    select(RedeemedBalance).where(RedeemedBalance.user_id == user.id)
                ).scalar_one()
                if existing_quote:
                    return existing_quote, existing_tx, bal.balance

        bal = db.execute(
            select(RedeemedBalance).where(RedeemedBalance.user_id == user.id)
        ).scalar_one_or_none()
        if not bal or bal.balance < 1:
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail="Insufficient redeemed quotation credits. Please redeem a license code.",
            )

        # Avoid recent duplicates for this user
        recent_texts = [
            row[0]
            for row in db.execute(
                select(Quotation.quotation_text)
                .where(Quotation.source_type == "redeemed", Quotation.owner_user_id == user.id)
                .order_by(Quotation.created_at.desc())
                .limit(5)
            ).all()
        ]

        start_ms = time.monotonic()
        try:
            payload = self.gemini_client.generate_single_quote(
                model_name=self.settings.gemini_model,
                theme=theme,
                avoid_texts=recent_texts,
            )
        except (ValidationError, Exception) as exc:
            latency = int((time.monotonic() - start_ms) * 1000)
            db.add(
                GenerationLog(
                    generator_type="redeemed_single",
                    user_id=user.id,
                    gemini_model=self.settings.gemini_model,
                    status="failed",
                    attempt_number=1,
                    latency_ms=latency,
                    error_message=str(exc)[:1000],
                )
            )
            db.commit()
            # CRITICAL: Do NOT deduct credits if Gemini generation fails!
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Failed to generate quotation. No redeemed credits were deducted.",
            ) from exc

        latency = int((time.monotonic() - start_ms) * 1000)

        # Atomic lock + balance check + deduction + quote persistence
        dialect = db.bind.dialect.name if db.bind is not None else ""
        stmt = select(RedeemedBalance).where(RedeemedBalance.user_id == user.id)
        if dialect == "postgresql":
            stmt = stmt.with_for_update()
        locked_bal = db.execute(stmt).scalar_one()

        if locked_bal.balance < 1:
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail="Insufficient redeemed quotation credits.",
            )

        quote = Quotation(
            source_type="redeemed",
            batch_id=None,
            owner_user_id=user.id,
            category_id=_match_category_id(db, payload.category),
            quotation_text=payload.quotation_text,
            author=payload.author,
            category=payload.category,
            language=payload.language,
            approval_status="approved",
            is_manual=False,
            gemini_model=self.settings.gemini_model,
        )
        db.add(quote)
        db.flush()

        locked_bal.balance -= 1
        locked_bal.total_consumed += 1

        tx = CreditTransaction(
            user_id=user.id,
            transaction_type="consume",
            delta=-1,
            balance_after=locked_bal.balance,
            quotation_id=quote.id,
            idempotency_key=clean_idem,
            description="Generated 1 redeemed quotation",
        )
        db.add(tx)
        db.add(
            GenerationLog(
                generator_type="redeemed_single",
                user_id=user.id,
                quotation_id=quote.id,
                gemini_model=self.settings.gemini_model,
                status="success",
                attempt_number=1,
                latency_ms=latency,
            )
        )
        try:
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            if clean_idem:
                existing_tx = db.execute(
                    select(CreditTransaction).where(
                        CreditTransaction.user_id == user.id,
                        CreditTransaction.idempotency_key == clean_idem,
                    )
                ).scalar_one_or_none()
                if existing_tx and existing_tx.quotation_id:
                    existing_quote = db.get(Quotation, existing_tx.quotation_id)
                    cur_bal = db.execute(
                        select(RedeemedBalance).where(RedeemedBalance.user_id == user.id)
                    ).scalar_one()
                    if existing_quote:
                        return existing_quote, existing_tx, cur_bal.balance
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Concurrent credit transaction conflict. Please retry.",
            ) from exc

        db.refresh(quote)
        db.refresh(tx)
        return quote, tx, locked_bal.balance
