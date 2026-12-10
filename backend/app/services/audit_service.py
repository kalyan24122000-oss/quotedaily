"""Audit logging helper for administrative actions."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy.orm import Session

from app.db.models import Admin, AdminAuditLog


def record_admin_audit(
    db: Session,
    admin: Admin,
    action: str,
    target_type: str,
    target_id: str | None = None,
    details: dict[str, Any] | None = None,
) -> AdminAuditLog:
    entry = AdminAuditLog(
        admin_id=admin.id,
        admin_email=admin.email,
        action=action,
        target_type=target_type,
        target_id=target_id,
        details_json=json.dumps(details or {}, default=str),
    )
    db.add(entry)
    return entry
