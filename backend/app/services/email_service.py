"""Brevo (formerly Sendinblue) transactional email service and HTML templates."""

from __future__ import annotations

import html
from dataclasses import dataclass

import httpx
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings, now_ist
from app.db.models import ApplicationSetting


class BrevoEmailError(RuntimeError):
    """Raised when Brevo email configuration is missing or API delivery fails."""


@dataclass(frozen=True)
class BrevoRuntimeConfig:
    api_key: str
    sender_email: str
    sender_name: str
    source: str  # "settings" | "env" | "none"

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key and self.sender_email)


@dataclass(frozen=True)
class BrevoSendResult:
    message_id: str
    subject: str
    html_content: str
    recipient_email: str


def mask_api_key(api_key: str) -> str:
    clean = (api_key or "").strip()
    if not clean:
        return ""
    if len(clean) <= 10:
        return "*" * len(clean)
    return f"{clean[:6]}••••{clean[-4:]}"


def _clean_secret(val: str | None) -> str:
    cleaned = (val or "").strip()
    if not cleaned or cleaned.startswith("your-"):
        return ""
    return cleaned


def resolve_brevo_config(db: Session, settings: Settings | None = None) -> BrevoRuntimeConfig:
    """Resolve Brevo credentials from ApplicationSetting (DB) with env fallback."""
    cfg = settings or get_settings()

    db_key_row = db.get(ApplicationSetting, "brevo_api_key")
    db_email_row = db.get(ApplicationSetting, "brevo_sender_email")
    db_name_row = db.get(ApplicationSetting, "brevo_sender_name")

    db_key = _clean_secret(db_key_row.value if db_key_row else "")
    env_key = _clean_secret(cfg.brevo_api_key)
    api_key = db_key or env_key

    db_email = _clean_secret(db_email_row.value if db_email_row else "")
    env_email = _clean_secret(cfg.brevo_sender_email)
    sender_email = db_email or env_email

    db_name = (db_name_row.value if db_name_row else "").strip()
    env_name = (cfg.brevo_sender_name or "QuoteDaily").strip()
    sender_name = db_name or env_name or "QuoteDaily"

    if db_key or db_email:
        source = "settings"
    elif env_key or env_email:
        source = "env"
    else:
        source = "none"

    return BrevoRuntimeConfig(
        api_key=api_key,
        sender_email=sender_email,
        sender_name=sender_name,
        source=source,
    )


def render_license_email_subject(credits_amount: int) -> str:
    return f"Your QuoteDaily License Code — {credits_amount:,} Permanent Credits Unlocked"


def render_license_email_text(
    *,
    recipient_name: str,
    recipient_email: str,
    license_code: str,
    credits_amount: int,
    request_id: str | None = None,
    admin_notes: str | None = None,
    sender_name: str = "QuoteDaily",
) -> str:
    name = recipient_name.strip() or "there"
    lines = [
        f"Hi {name},",
        "",
        f"Your request for {credits_amount:,} permanent QuoteDaily quotation credits has been approved!",
        "",
        f"YOUR LICENSE CODE: {license_code}",
        f"CREDITS INCLUDED:  {credits_amount:,} Permanent Credits (Never Expire)",
    ]
    if request_id:
        lines.append(f"REQUEST REFERENCE: #{request_id[:8].upper()}")
    if admin_notes and admin_notes.strip():
        lines.extend(["", f"Note from Admin: {admin_notes.strip()}"])
    lines.extend(
        [
            "",
            "How to redeem in the QuoteDaily app:",
            f"1. Open QuoteDaily and sign in with {recipient_email}.",
            "2. Go to Credits / Redeem License.",
            "3. Enter the license code above and tap Redeem.",
            "",
            "Your redeemed credits stack with any existing balance and never expire.",
            "",
            f"— {sender_name}",
        ]
    )
    return "\n".join(lines)


def render_license_email_html(
    *,
    recipient_name: str,
    recipient_email: str,
    license_code: str,
    credits_amount: int,
    request_id: str | None = None,
    admin_notes: str | None = None,
    sender_name: str = "QuoteDaily",
    issued_at_ist: str | None = None,
) -> str:
    """Render a responsive, email-client-safe HTML email for license delivery."""
    safe_name = html.escape(recipient_name.strip() or "QuoteDaily Member")
    safe_email = html.escape(recipient_email.strip())
    safe_code = html.escape(license_code.strip())
    safe_sender = html.escape(sender_name.strip() or "QuoteDaily")
    safe_credits = f"{credits_amount:,}"
    safe_ref = html.escape(request_id[:8].upper()) if request_id else "DIRECT"
    safe_issued = html.escape(issued_at_ist or now_ist().strftime("%d %b %Y, %I:%M %p IST"))
    preheader = html.escape(
        f"Your {safe_credits} permanent QuoteDaily credits are ready to redeem — Code: {license_code.strip()}"
    )

    notes_block = ""
    if admin_notes and admin_notes.strip():
        safe_notes = html.escape(admin_notes.strip()).replace("\n", "<br>")
        notes_block = f"""
        <tr>
          <td style="padding: 0 32px 22px 32px;">
            <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background-color:#f8fafc;border-left:4px solid #2563eb;border-radius:8px;">
              <tr>
                <td style="padding:14px 16px;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;font-size:13px;line-height:1.55;color:#334155;">
                  <strong style="display:block;color:#1e3a8a;margin-bottom:4px;font-size:12px;text-transform:uppercase;letter-spacing:0.05em;">Message from Admin</strong>
                  {safe_notes}
                </td>
              </tr>
            </table>
          </td>
        </tr>
        """

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>QuoteDaily License Code</title>
</head>
<body style="margin:0;padding:0;background-color:#f1f5f9;-webkit-font-smoothing:antialiased;">
  <div style="display:none;max-height:0;overflow:hidden;opacity:0;color:transparent;">
    {preheader}
  </div>

  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background-color:#f1f5f9;padding:32px 14px;">
    <tr>
      <td align="center">
        <table role="presentation" width="600" cellspacing="0" cellpadding="0" border="0" style="max-width:600px;width:100%;background-color:#ffffff;border-radius:18px;overflow:hidden;border:1px solid #e2e8f0;box-shadow:0 12px 32px rgba(15,23,42,0.08);">
          <!-- Gradient Header -->
          <tr>
            <td style="background:linear-gradient(135deg,#1e3a8a 0%,#2563eb 55%,#3b82f6 100%);background-color:#1d4ed8;padding:32px 32px 28px 32px;text-align:left;">
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0">
                <tr>
                  <td>
                    <table role="presentation" cellspacing="0" cellpadding="0" border="0">
                      <tr>
                        <td style="width:42px;height:42px;background-color:rgba(255,255,255,0.18);border:1px solid rgba(255,255,255,0.32);border-radius:11px;text-align:center;vertical-align:middle;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;font-weight:800;font-size:16px;color:#ffffff;letter-spacing:0.5px;">
                          QD
                        </td>
                        <td style="padding-left:12px;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;">
                          <div style="font-size:17px;font-weight:700;color:#ffffff;line-height:1.2;">{safe_sender}</div>
                          <div style="font-size:12px;color:#dbeafe;margin-top:2px;">Permanent Quotation Credits</div>
                        </td>
                      </tr>
                    </table>
                  </td>
                  <td align="right" style="vertical-align:top;">
                    <span style="display:inline-block;padding:5px 11px;border-radius:999px;background-color:rgba(255,255,255,0.18);border:1px solid rgba(255,255,255,0.28);font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;font-size:11px;font-weight:700;color:#ffffff;letter-spacing:0.06em;text-transform:uppercase;">
                      Approved
                    </span>
                  </td>
                </tr>
              </table>

              <h1 style="margin:22px 0 6px 0;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;font-size:24px;line-height:1.28;font-weight:800;color:#ffffff;">
                Your License Code Is Ready
              </h1>
              <p style="margin:0;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;font-size:14px;line-height:1.55;color:#dbeafe;">
                Permanent AI quotation credits unlocked for <strong style="color:#ffffff;">{safe_email}</strong>
              </p>
            </td>
          </tr>

          <!-- Greeting -->
          <tr>
            <td style="padding:28px 32px 18px 32px;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;font-size:15px;line-height:1.6;color:#1e293b;">
              Hi <strong>{safe_name}</strong>,<br />
              Great news! Your request for additional <strong>QuoteDaily</strong> credits has been processed. Use the permanent license code below to top up your account immediately.
            </td>
          </tr>

          <!-- Credit Summary Banner -->
          <tr>
            <td style="padding:0 32px 20px 32px;">
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background-color:#f8fafc;border:1px solid #e2e8f0;border-radius:14px;">
                <tr>
                  <td style="padding:18px 20px;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;">
                    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0">
                      <tr>
                        <td style="vertical-align:middle;">
                          <div style="font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:0.08em;color:#2563eb;">
                            Permanent Credits &middot; Never Expire
                          </div>
                          <div style="font-size:30px;font-weight:800;color:#0f172a;line-height:1.15;margin-top:4px;">
                            +{safe_credits} <span style="font-size:15px;font-weight:600;color:#475569;">Quotation Credits</span>
                          </div>
                        </td>
                        <td align="right" style="vertical-align:middle;">
                          <div style="font-size:11px;color:#64748b;">Ref #{safe_ref}</div>
                          <div style="font-size:11px;color:#64748b;margin-top:3px;">{safe_issued}</div>
                        </td>
                      </tr>
                    </table>
                  </td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- License Code Box -->
          <tr>
            <td style="padding:0 32px 22px 32px;">
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background-color:#eff6ff;border:2px dashed #2563eb;border-radius:14px;">
                <tr>
                  <td align="center" style="padding:22px 18px;">
                    <div style="font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;font-size:11px;font-weight:700;letter-spacing:0.12em;text-transform:uppercase;color:#1d4ed8;margin-bottom:10px;">
                      Your Private License Code
                    </div>
                    <div style="font-family:'SFMono-Regular',Consolas,'Liberation Mono',Menlo,Courier,monospace;font-size:22px;font-weight:800;letter-spacing:1.4px;color:#1e3a8a;background-color:#ffffff;border:1px solid #bfdbfe;border-radius:10px;padding:12px 18px;display:inline-block;word-break:break-all;">
                      {safe_code}
                    </div>
                    <div style="font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;font-size:12px;color:#475569;margin-top:10px;">
                      Single-use code &bull; Credits stack with your existing balance forever
                    </div>
                  </td>
                </tr>
              </table>
            </td>
          </tr>

          {notes_block}

          <!-- How to Redeem Steps -->
          <tr>
            <td style="padding:0 32px 26px 32px;">
              <div style="font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;font-size:13px;font-weight:700;text-transform:uppercase;letter-spacing:0.06em;color:#0f172a;margin-bottom:12px;">
                How to Redeem Your Credits
              </div>
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0">
                <tr>
                  <td style="padding:8px 0;vertical-align:top;width:30px;">
                    <span style="display:inline-block;width:22px;height:22px;line-height:22px;text-align:center;border-radius:999px;background-color:#2563eb;color:#ffffff;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;font-size:12px;font-weight:700;">1</span>
                  </td>
                  <td style="padding:8px 0 8px 8px;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;font-size:14px;line-height:1.5;color:#334155;">
                    Open the <strong>QuoteDaily</strong> Android app and ensure you are signed in as <strong>{safe_email}</strong>.
                  </td>
                </tr>
                <tr>
                  <td style="padding:8px 0;vertical-align:top;width:30px;">
                    <span style="display:inline-block;width:22px;height:22px;line-height:22px;text-align:center;border-radius:999px;background-color:#2563eb;color:#ffffff;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;font-size:12px;font-weight:700;">2</span>
                  </td>
                  <td style="padding:8px 0 8px 8px;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;font-size:14px;line-height:1.5;color:#334155;">
                    Tap <strong>Credits / Redeem License</strong> from the dashboard or profile menu.
                  </td>
                </tr>
                <tr>
                  <td style="padding:8px 0;vertical-align:top;width:30px;">
                    <span style="display:inline-block;width:22px;height:22px;line-height:22px;text-align:center;border-radius:999px;background-color:#2563eb;color:#ffffff;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;font-size:12px;font-weight:700;">3</span>
                  </td>
                  <td style="padding:8px 0 8px 8px;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;font-size:14px;line-height:1.5;color:#334155;">
                    Paste the license code above and tap <strong>Redeem</strong>. Your <strong>{safe_credits}</strong> credits will be added instantly.
                  </td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- Footer -->
          <tr>
            <td style="background-color:#f8fafc;border-top:1px solid #e2e8f0;padding:20px 32px;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;font-size:12px;line-height:1.6;color:#64748b;">
              <strong style="color:#334155;">{safe_sender}</strong> &middot; AI-Powered Daily Quotation Platform<br />
              Credits redeemed with this license are permanent and never deducted if a generation fails.<br />
              Sent via Brevo Transactional Email to {safe_email}.
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


class BrevoEmailClient:
    """HTTP client for Brevo v3 Transactional Email API."""

    def __init__(
        self,
        settings: Settings | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.transport = transport

    def send_transactional_email(
        self,
        *,
        api_key: str,
        sender_email: str,
        sender_name: str,
        recipient_email: str,
        recipient_name: str,
        subject: str,
        html_content: str,
        text_content: str,
    ) -> str:
        payload = {
            "sender": {"name": sender_name or "QuoteDaily", "email": sender_email},
            "to": [{"email": recipient_email, "name": recipient_name or recipient_email}],
            "subject": subject,
            "htmlContent": html_content,
            "textContent": text_content,
        }
        headers = {
            "accept": "application/json",
            "content-type": "application/json",
            "api-key": api_key,
        }

        try:
            with httpx.Client(
                timeout=self.settings.brevo_timeout_seconds,
                transport=self.transport,
            ) as client:
                resp = client.post(self.settings.brevo_api_url, json=payload, headers=headers)
        except httpx.HTTPError as exc:
            raise BrevoEmailError(f"Brevo network request failed: {exc}") from exc

        if resp.status_code not in (200, 201, 202):
            detail = ""
            try:
                err_json = resp.json()
                detail = err_json.get("message") or err_json.get("code") or resp.text
            except Exception:
                detail = resp.text
            raise BrevoEmailError(f"Brevo API error ({resp.status_code}): {detail[:300]}")

        try:
            data = resp.json()
            return str(data.get("messageId") or "queued")
        except Exception:
            return "queued"

    def send_license_email(
        self,
        *,
        db: Session,
        recipient_email: str,
        recipient_name: str,
        license_code: str,
        credits_amount: int,
        request_id: str | None = None,
        admin_notes: str | None = None,
    ) -> BrevoSendResult:
        cfg = resolve_brevo_config(db, self.settings)
        if not cfg.api_key:
            raise BrevoEmailError(
                "Brevo API key is not configured. Configure it in Notifications & Settings -> Brevo Email Settings or set BREVO_API_KEY."
            )
        if not cfg.sender_email:
            raise BrevoEmailError(
                "Brevo sender email is not configured. Configure a verified sender in Notifications & Settings -> Brevo Email Settings or set BREVO_SENDER_EMAIL."
            )

        subject = render_license_email_subject(credits_amount)
        html_content = render_license_email_html(
            recipient_name=recipient_name,
            recipient_email=recipient_email,
            license_code=license_code,
            credits_amount=credits_amount,
            request_id=request_id,
            admin_notes=admin_notes,
            sender_name=cfg.sender_name,
        )
        text_content = render_license_email_text(
            recipient_name=recipient_name,
            recipient_email=recipient_email,
            license_code=license_code,
            credits_amount=credits_amount,
            request_id=request_id,
            admin_notes=admin_notes,
            sender_name=cfg.sender_name,
        )

        message_id = self.send_transactional_email(
            api_key=cfg.api_key,
            sender_email=cfg.sender_email,
            sender_name=cfg.sender_name,
            recipient_email=recipient_email,
            recipient_name=recipient_name,
            subject=subject,
            html_content=html_content,
            text_content=text_content,
        )
        return BrevoSendResult(
            message_id=message_id,
            subject=subject,
            html_content=html_content,
            recipient_email=recipient_email,
        )
