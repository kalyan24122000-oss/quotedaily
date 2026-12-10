"""Firebase Cloud Messaging (FCM) notification dispatch without triggering Gemini calls."""

from __future__ import annotations

import json
import os
import threading
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Admin, NotificationHistory, NotificationPreference, User

_FCM_LOCK = threading.Lock()
_FCM_INITIALIZED = False


def _ensure_firebase_app() -> Any | None:
    """Initialize Firebase Admin SDK lazily if credentials are configured."""
    global _FCM_INITIALIZED
    settings = get_settings()
    creds_raw = (settings.firebase_credentials or "").strip()
    if not creds_raw:
        return None

    try:
        import firebase_admin
        from firebase_admin import credentials, messaging
    except ImportError:
        return None

    with _FCM_LOCK:
        if not _FCM_INITIALIZED:
            if not firebase_admin._apps:
                if os.path.exists(creds_raw):
                    cred = credentials.Certificate(creds_raw)
                else:
                    cred = credentials.Certificate(json.loads(creds_raw))
                firebase_admin.initialize_app(cred)
            _FCM_INITIALIZED = True
    return messaging


def send_push_notification(
    db: Session,
    notification_type: str,
    title: str,
    body: str,
    target_user_id: str | None = None,
    sent_by_admin: Admin | None = None,
    data_payload: dict[str, str] | None = None,
) -> NotificationHistory:
    """Dispatch notification to opted-in FCM tokens and record NotificationHistory.

    Never invokes Gemini API.
    """
    query = select(User).where(User.is_blocked.is_(False), User.fcm_token.is_not(None), User.fcm_token != "")
    if target_user_id:
        query = query.where(User.id == target_user_id)

    users = db.execute(query).scalars().all()
    eligible_tokens: list[str] = []

    for u in users:
        pref = db.execute(
            select(NotificationPreference).where(NotificationPreference.user_id == u.id)
        ).scalar_one_or_none()
        if pref:
            if notification_type == "daily_digest" and not pref.daily_enabled:
                continue
            if notification_type == "announcement" and not pref.announcements_enabled:
                continue
        if u.fcm_token:
            eligible_tokens.append(u.fcm_token)

    recipients_count = len(eligible_tokens)
    success_count = 0
    failure_count = 0
    delivery_status = "dry_run"
    error_detail: str | None = None

    messaging = _ensure_firebase_app()
    if messaging and eligible_tokens:
        try:
            # Send in batches of 500 (FCM multicast limit)
            for i in range(0, len(eligible_tokens), 500):
                chunk = eligible_tokens[i : i + 500]
                msg = messaging.MulticastMessage(
                    notification=messaging.Notification(title=title, body=body),
                    data=data_payload or {"type": notification_type},
                    tokens=chunk,
                )
                resp = messaging.send_each_for_multicast(msg)
                success_count += resp.success_count
                failure_count += resp.failure_count
            if failure_count == 0:
                delivery_status = "sent"
            elif success_count > 0:
                delivery_status = "partial"
            else:
                delivery_status = "failed"
        except Exception as exc:
            delivery_status = "failed"
            failure_count = recipients_count
            error_detail = str(exc)[:1000]
    elif not messaging:
        delivery_status = "dry_run"
        error_detail = "Firebase credentials not configured; notification logged in history."
    else:
        delivery_status = "sent"

    history = NotificationHistory(
        notification_type=notification_type,
        title=title,
        body=body,
        target_user_id=target_user_id,
        sent_by_admin_id=sent_by_admin.id if sent_by_admin else None,
        delivery_status=delivery_status,
        recipients_count=recipients_count,
        success_count=success_count,
        failure_count=failure_count,
        error_detail=error_detail,
    )
    db.add(history)
    db.commit()
    db.refresh(history)
    return history
