"""Pydantic request and response schemas for QuoteDaily API."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field


# --- Auth ---
class EmailLoginRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(default="", max_length=120)


class UserSummary(BaseModel):
    id: str
    email: str
    full_name: str
    is_blocked: bool
    daily_quota_limit: int
    daily_used: int
    daily_remaining: int
    redeemed_balance: int
    total_granted: int
    total_consumed: int
    created_at: datetime


class EmailLoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    is_new_user: bool
    auth_disclosure: str
    user: UserSummary


class AdminLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=4, max_length=128)


class AdminLoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    admin_id: str
    email: str
    full_name: str


# --- User Profile ---
class UpdateProfileRequest(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=120)


# --- Quotations ---
class QuotationOut(BaseModel):
    id: str
    source_type: str
    quotation_text: str
    author: str
    category: str
    language: str
    approval_status: str
    is_manual: bool
    gemini_model: str
    is_favorite: bool = False
    is_accessed_today: bool = False
    created_at: datetime


class DailyQuotesResponse(BaseModel):
    batch_id: str
    batch_date: date
    timezone: str = "Asia/Kolkata"
    status: str
    gemini_model: str
    daily_quota_limit: int
    daily_used: int
    daily_remaining: int
    redeemed_balance: int
    resets_at_ist: datetime
    quotations: list[QuotationOut]


class DailyQuoteAccessResponse(BaseModel):
    quotation_id: str
    newly_counted: bool
    daily_quota_limit: int
    daily_used: int
    daily_remaining: int
    redeemed_balance: int


class GenerateRedeemedQuoteRequest(BaseModel):
    theme: str | None = Field(default=None, max_length=80)
    idempotency_key: str | None = Field(default=None, max_length=128)


class GenerateRedeemedQuoteResponse(BaseModel):
    quotation: QuotationOut
    credits_deducted: int = 1
    remaining_balance: int
    transaction_id: str


class CreditTransactionOut(BaseModel):
    id: str
    transaction_type: str
    delta: int
    balance_after: int
    license_id: str | None
    quotation_id: str | None
    description: str
    created_at: datetime


# --- Licenses & Redeem Requests ---
class RedeemCodeRequest(BaseModel):
    code: str = Field(..., min_length=6, max_length=64)


class RedeemCodeResponse(BaseModel):
    success: bool = True
    message: str
    credits_granted: int
    remaining_balance: int
    license_masked: str
    expires: None = None


class CreateRedeemRequestBody(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    requested_quantity: int = Field(..., ge=1, le=100000)


class RedeemRequestOut(BaseModel):
    id: str
    user_id: str | None
    full_name: str
    email: str
    requested_quantity: int
    status: str
    admin_notes: str | None
    generated_license_id: str | None
    generated_license_masked: str | None = None
    created_at: datetime
    updated_at: datetime


class LicenseRedemptionHistoryOut(BaseModel):
    id: str
    license_id: str
    code_masked: str
    credits_granted: int
    redeemed_at: datetime


# --- Notifications ---
class NotificationPreferencesOut(BaseModel):
    daily_enabled: bool
    announcements_enabled: bool
    preferred_time_ist: str
    updated_at: datetime


class UpdateNotificationPreferencesRequest(BaseModel):
    daily_enabled: bool
    announcements_enabled: bool
    preferred_time_ist: str = Field(..., pattern=r"^([01]\d|2[0-3]):[0-5]\d$")


class NotificationHistoryOut(BaseModel):
    id: str
    notification_type: str
    title: str
    body: str
    delivery_status: str
    recipients_count: int
    success_count: int
    failure_count: int
    created_at: datetime


# --- Admin Schemas ---
class AdminBlockUserRequest(BaseModel):
    is_blocked: bool
    reason: str = Field(default="", max_length=300)


class AdminCreditAdjustmentRequest(BaseModel):
    delta: int
    reason: str = Field(..., min_length=3, max_length=300)


class AdminEditQuotationRequest(BaseModel):
    quotation_text: str | None = Field(default=None, min_length=8, max_length=600)
    author: str | None = Field(default=None, min_length=2, max_length=160)
    category: str | None = Field(default=None, min_length=2, max_length=80)
    language: str | None = Field(default=None, min_length=2, max_length=32)
    approval_status: Literal["pending", "approved", "rejected"] | None = None


class AdminCreateManualQuoteRequest(BaseModel):
    batch_date: date | None = None
    quotation_text: str = Field(..., min_length=8, max_length=600)
    author: str = Field(..., min_length=2, max_length=160)
    category: str = Field(default="Inspiration", min_length=2, max_length=80)
    language: str = Field(default="en", min_length=2, max_length=32)
    position_in_batch: int | None = Field(default=None, ge=1, le=5)


class AdminRegenerateBatchRequest(BaseModel):
    batch_date: date | None = None
    confirm: bool = Field(..., description="Must be true to confirm regenerating a daily batch.")


class AdminCreateLicensePlanRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    credits_amount: int = Field(..., ge=1, le=1000000)
    description: str = Field(default="", max_length=255)


class AdminGenerateLicensesRequest(BaseModel):
    plan_id: str | None = None
    credits_amount: int = Field(..., ge=1, le=1000000)
    count: int = Field(default=1, ge=1, le=500)
    prefix: str = Field(default="QD", min_length=2, max_length=4)
    notes: str = Field(default="", max_length=255)


class AdminRedeemRequestActionRequest(BaseModel):
    action: Literal["approve", "reject", "generate_license", "send_email", "fulfill"]
    admin_notes: str = Field(default="", max_length=500)
    credits_amount: int | None = Field(default=None, ge=1, le=1000000)
    send_email: bool = False


class AdminSendLicenseEmailRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(default="", max_length=120)
    admin_notes: str = Field(default="", max_length=500)


class AdminTestEmailRequest(BaseModel):
    recipient_email: EmailStr
    recipient_name: str = Field(default="Test Recipient", max_length=120)


class AdminAnnouncementRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=160)
    body: str = Field(..., min_length=2, max_length=1000)
    notification_type: Literal["announcement", "daily_digest"] = "announcement"
    target_user_id: str | None = None


class AdminUpdateSettingsRequest(BaseModel):
    daily_notification_time_ist: str | None = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    daily_notifications_enabled: bool | None = None
    require_admin_approval_before_publish: bool | None = None
    daily_free_quota: int | None = Field(default=None, ge=1, le=50)
    brevo_api_key: str | None = Field(default=None, max_length=255)
    brevo_sender_email: EmailStr | Literal[""] | None = None
    brevo_sender_name: str | None = Field(default=None, max_length=120)
