"""Comprehensive integration tests covering all 15 QuoteDaily requirements."""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = "sqlite:///./test_quotedaily.db"
os.environ["JWT_SECRET_KEY"] = "test-secret-key-at-least-32-bytes-long"
os.environ["ADMIN_EMAIL"] = "admin@quotedaily.app"

import json

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.api.deps import get_brevo_email_client, get_daily_quote_generator, get_redeemed_quote_generator
from app.core.config import Settings, today_ist
from app.core.security import hash_password
from app.db.bootstrap import seed_initial_data
from app.db.models import Admin, DailyQuoteBatch, GenerationLog, NotificationHistory, Quotation
from app.db.session import Base, get_db
from app.main import app
from app.services.email_service import BrevoEmailClient
from app.services.gemini_service import (
    DailyBatchPayload,
    DailyQuoteGenerator,
    GeneratedQuoteItem,
    RedeemedQuoteGenerator,
    SingleQuotePayload,
)


class FakeGeminiClient:
    """Deterministic test double for Google Gemini API tracking exact call counts."""

    def __init__(self) -> None:
        self.daily_calls = 0
        self.single_calls = 0
        self.fail_daily = False
        self.fail_single = False

    def generate_daily_batch(self, target_date: date, model_name: str) -> DailyBatchPayload:
        self.daily_calls += 1
        if self.fail_daily:
            raise RuntimeError("Simulated Gemini daily failure")
        return DailyBatchPayload(
            quotations=[
                GeneratedQuoteItem(
                    quotation_text=f"Daily wisdom #{i} for {target_date.isoformat()} builds steady momentum.",
                    author=f"Author {i}",
                    category=["Inspiration", "Discipline", "Leadership", "Mindfulness", "Resilience"][i - 1],
                    language="en",
                )
                for i in range(1, 6)
            ]
        )

    def generate_single_quote(
        self, model_name: str, theme: str | None = None, avoid_texts: list[str] | None = None
    ) -> SingleQuotePayload:
        self.single_calls += 1
        if self.fail_single:
            raise RuntimeError("Simulated Gemini single failure")
        return SingleQuotePayload(
            quotation_text=f"Bespoke redeemed quote #{self.single_calls} ({theme or 'General'}) keeps you moving forward.",
            author="QuoteDaily Studio",
            category=theme or "Inspiration",
            language="en",
        )


@pytest.fixture()
def test_env(tmp_path):
    db_file = tmp_path / "quotedaily_test.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    TestingSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    Base.metadata.create_all(bind=engine)

    with TestingSession() as db:
        seed_initial_data(db)
        if not db.execute(select(Admin).where(Admin.email == "admin@quotedaily.app")).scalar_one_or_none():
            db.add(
                Admin(
                    email="admin@quotedaily.app",
                    full_name="Test Admin",
                    password_hash=hash_password("TestAdmin123!"),
                    is_active=True,
                )
            )
            db.commit()
        else:
            adm = db.execute(select(Admin).where(Admin.email == "admin@quotedaily.app")).scalar_one()
            adm.password_hash = hash_password("TestAdmin123!")
            db.commit()

    fake_gemini = FakeGeminiClient()
    settings = Settings(app_env="test", gemini_model="gemini-2.5-flash", gemini_max_retries=3)

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_daily_quote_generator] = lambda: DailyQuoteGenerator(
        gemini_client=fake_gemini, settings=settings
    )
    app.dependency_overrides[get_redeemed_quote_generator] = lambda: RedeemedQuoteGenerator(
        gemini_client=fake_gemini, settings=settings
    )

    with TestClient(app) as client:
        yield client, fake_gemini, TestingSession, settings

    app.dependency_overrides.clear()
    engine.dispose()


def _login_user(client: TestClient, email: str, name: str = "Test User") -> dict:
    resp = client.post("/api/auth/login", json={"email": email, "full_name": name})
    assert resp.status_code == 200
    return resp.json()


def _login_admin(client: TestClient) -> str:
    resp = client.post(
        "/api/auth/admin/login",
        json={"email": "admin@quotedaily.app", "password": "TestAdmin123!"},
    )
    assert resp.status_code == 200
    return resp.json()["access_token"]


def test_daily_generation_shared_and_concurrency_safe(test_env):
    """Tests 1, 2, 3, 4: First user generates exactly 5 quotes; multiple users & concurrent calls share 1 batch."""
    client, fake_gemini, SessionLocal, _ = test_env
    u1 = _login_user(client, "alice@example.com")
    u2 = _login_user(client, "bob@example.com")

    def fetch(token: str):
        return client.get("/api/daily-quotes/today", headers={"Authorization": f"Bearer {token}"})

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(fetch, [u1["access_token"], u2["access_token"], u1["access_token"], u2["access_token"]]))

    for r in results:
        assert r.status_code == 200
        assert len(r.json()["quotations"]) == 5

    # Exactly ONE Gemini batch call total across all concurrent users
    assert fake_gemini.daily_calls == 1
    assert fake_gemini.single_calls == 0

    # All users received the exact same 5 quotation IDs
    ids_u1 = [q["id"] for q in results[0].json()["quotations"]]
    ids_u2 = [q["id"] for q in results[1].json()["quotations"]]
    assert ids_u1 == ids_u2

    with SessionLocal() as db:
        batches = db.execute(select(DailyQuoteBatch)).scalars().all()
        assert len(batches) == 1


def test_daily_quota_five_accesses_and_midnight_ist_reset(test_env):
    """Tests 5, 6: Each user gets 5 free daily accesses; quota resets on a new IST calendar day."""
    client, fake_gemini, SessionLocal, settings = test_env
    u1 = _login_user(client, "quota@example.com")
    headers = {"Authorization": f"Bearer {u1['access_token']}"}

    today_data = client.get("/api/daily-quotes/today", headers=headers).json()
    quotes = today_data["quotations"]
    assert today_data["daily_remaining"] == 5

    # Access all 5 daily quotes -> remaining goes 5 -> 0
    for idx, q in enumerate(quotes, start=1):
        res = client.post(f"/api/daily-quotes/{q['id']}/access", headers=headers)
        assert res.status_code == 200
        assert res.json()["daily_used"] == idx
        assert res.json()["daily_remaining"] == 5 - idx

    # Re-accessing an already viewed quote today is idempotent
    repeat = client.post(f"/api/daily-quotes/{quotes[0]['id']}/access", headers=headers)
    assert repeat.status_code == 200
    assert repeat.json()["newly_counted"] is False
    assert repeat.json()["daily_remaining"] == 0

    # Simulate a new IST calendar day (midnight reset) via DailyQuoteGenerator + manual quote on tomorrow
    tomorrow = today_ist(settings) + timedelta(days=1)
    gen = DailyQuoteGenerator(gemini_client=fake_gemini, settings=settings)
    with SessionLocal() as db:
        tomorrow_batch = gen.get_or_generate_for_date(db=db, target_date=tomorrow)
        assert len(tomorrow_batch.quotations) == 5

    # On a fresh IST day, user has full 5 accesses again
    from app.db.models import User
    from app.services.quota_service import get_or_create_daily_usage

    with SessionLocal() as db:
        usr = db.execute(select(User).where(User.email == "quota@example.com")).scalar_one()
        tomorrow_usage = get_or_create_daily_usage(db, usr.id, tomorrow, settings)
        assert tomorrow_usage.free_used_count == 0
        assert tomorrow_usage.free_limit == 5


def test_licenses_permanent_credits_and_redeemed_generation(test_env):
    """Tests 7, 8, 9, 10, 11, 12, 13, 14: Permanent credits, stacking, single Gemini calls, failure safety, requests."""
    client, fake_gemini, SessionLocal, _ = test_env
    user_login = _login_user(client, "collector@example.com", "Collector")
    u_headers = {"Authorization": f"Bearer {user_login['access_token']}"}
    admin_token = _login_admin(client)
    a_headers = {"Authorization": f"Bearer {admin_token}"}

    # 13. Submit redeem request -> appears in admin dashboard & grants 0 credits automatically
    req_res = client.post(
        "/api/redeem-requests",
        headers=u_headers,
        json={"full_name": "Collector", "email": "collector@example.com", "requested_quantity": 250},
    )
    assert req_res.status_code == 200
    req_id = req_res.json()["id"]
    assert req_res.json()["status"] == "pending"

    me_before = client.get("/api/users/me", headers=u_headers).json()
    assert me_before["redeemed_balance"] == 0

    admin_reqs = client.get("/api/admin/redeem-requests", headers=a_headers).json()
    assert any(r["id"] == req_id for r in admin_reqs["items"])

    # 14. Admin approves and generates license linked to request
    act_res = client.post(
        f"/api/admin/redeem-requests/{req_id}/action",
        headers=a_headers,
        json={"action": "generate_license"},
    )
    assert act_res.status_code == 200
    code_250 = act_res.json()["generated_license_code"]
    assert code_250

    # Also admin generates another 100-credit license directly
    gen_res = client.post(
        "/api/admin/licenses/generate",
        headers=a_headers,
        json={"credits_amount": 100, "count": 1, "prefix": "QD"},
    )
    assert gen_res.status_code == 200
    code_100 = gen_res.json()["licenses"][0]["code"]

    # Redeem first license (250)
    r1 = client.post("/api/redeem", headers=u_headers, json={"code": code_250})
    assert r1.status_code == 200
    assert r1.json()["remaining_balance"] == 250

    # 12. Duplicate license redemption is rejected
    dup = client.post("/api/redeem", headers=u_headers, json={"code": code_250})
    assert dup.status_code == 409

    # 9. Second license stacks (250 + 100 = 350)
    r2 = client.post("/api/redeem", headers=u_headers, json={"code": code_100})
    assert r2.status_code == 200
    assert r2.json()["remaining_balance"] == 350

    # 10. Generate 3 redeemed quotations -> 3 separate Gemini calls, balance becomes 347
    for i in range(3):
        g = client.post(
            "/api/redeemed-quotes/generate",
            headers={**u_headers, "Idempotency-Key": f"idem-{i}"},
            json={"theme": "Discipline"},
        )
        assert g.status_code == 200
        assert g.json()["remaining_balance"] == 350 - (i + 1)

    assert fake_gemini.single_calls == 3

    # 11. Failed Gemini request does NOT deduct credits
    fake_gemini.fail_single = True
    failed = client.post(
        "/api/redeemed-quotes/generate",
        headers={**u_headers, "Idempotency-Key": "idem-fail"},
        json={},
    )
    assert failed.status_code == 503
    me_after_fail = client.get("/api/users/me", headers=u_headers).json()
    assert me_after_fail["redeemed_balance"] == 347
    fake_gemini.fail_single = False

    # 8. Reinstall / re-login retains balance and permanent quotation history
    reinstall = _login_user(client, "collector@example.com")
    assert reinstall["user"]["redeemed_balance"] == 347
    hist = client.get("/api/redeemed-quotes/history", headers=u_headers).json()
    assert len(hist) == 3

    # Mark request fulfilled
    fulfill = client.post(
        f"/api/admin/redeem-requests/{req_id}/action",
        headers=a_headers,
        json={"action": "fulfill"},
    )
    assert fulfill.status_code == 200
    assert fulfill.json()["status"] == "fulfilled"


def test_notifications_do_not_call_gemini(test_env):
    """Test 15: Admin notifications dispatch and log without triggering any Gemini API calls."""
    client, fake_gemini, SessionLocal, _ = test_env
    _login_user(client, "notify@example.com")
    admin_token = _login_admin(client)

    res = client.post(
        "/api/admin/notifications/send",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "notification_type": "daily_digest",
            "title": "Good Morning!",
            "body": "Your 5 shared quotations are ready.",
        },
    )
    assert res.status_code == 200
    assert fake_gemini.daily_calls == 0
    assert fake_gemini.single_calls == 0

    with SessionLocal() as db:
        logs = db.execute(select(NotificationHistory)).scalars().all()
        assert len(logs) == 1


def test_brevo_license_email_integration_and_html_design(test_env):
    """Test 16: Brevo API v3 email integration, HTML template, masking, preview, and fallback handling."""
    client, _fake_gemini, _SessionLocal, settings = test_env
    u_login = _login_user(client, "creditbuyer@example.com", "Alex <Buyer>")
    u_headers = {"Authorization": f"Bearer {u_login['access_token']}"}
    admin_token = _login_admin(client)
    a_headers = {"Authorization": f"Bearer {admin_token}"}

    captured_requests: list[dict] = []
    should_fail_brevo = False

    def mock_brevo_handler(request: httpx.Request) -> httpx.Response:
        captured_requests.append(
            {
                "url": str(request.url),
                "api_key": request.headers.get("api-key"),
                "body": json.loads(request.content.decode("utf-8")),
            }
        )
        if should_fail_brevo:
            return httpx.Response(401, json={"message": "Invalid API key"})
        return httpx.Response(201, json={"messageId": "<brevo-msg-001@smtp-relay.mailin.fr>"})

    app.dependency_overrides[get_brevo_email_client] = lambda: BrevoEmailClient(
        settings=settings,
        transport=httpx.MockTransport(mock_brevo_handler),
    )

    # 1. User requests 250 more credits
    req_res = client.post(
        "/api/redeem-requests",
        headers=u_headers,
        json={"full_name": "Alex <Buyer>", "email": "creditbuyer@example.com", "requested_quantity": 250},
    )
    assert req_res.status_code == 200
    req_id = req_res.json()["id"]

    # 2. If Brevo isn't configured yet, generate_license + send_email still preserves the license safely
    gen_no_cfg = client.post(
        f"/api/admin/redeem-requests/{req_id}/action",
        headers=a_headers,
        json={"action": "generate_license", "send_email": True},
    )
    assert gen_no_cfg.status_code == 200
    gen_data = gen_no_cfg.json()
    assert gen_data["generated_license_code"]
    assert gen_data["status"] == "approved"
    assert gen_data["email_status"] == "failed"
    assert "Brevo" in gen_data["email_error"]
    code = gen_data["generated_license_code"]

    # 3. Configure Brevo credentials via Admin Settings API (key must be masked on read)
    put_cfg = client.put(
        "/api/settings",
        headers=a_headers,
        json={
            "brevo_api_key": "xkeysib-test-secret-1234567890",
            "brevo_sender_email": "credits@quotedaily.app",
            "brevo_sender_name": "QuoteDaily Team",
        },
    )
    assert put_cfg.status_code == 200
    assert put_cfg.json()["updated"]["brevo_api_key"] == "***updated***"

    all_settings = client.get("/api/settings", headers=a_headers).json()
    assert "1234567890" not in all_settings["brevo_api_key"]["value"]
    assert "••••" in all_settings["brevo_api_key"]["value"]

    status_res = client.get("/api/admin/email/status", headers=a_headers).json()
    assert status_res["configured"] is True
    assert status_res["source"] == "settings"
    assert status_res["sender_email"] == "credits@quotedaily.app"

    # 4. Preview beautiful HTML email before/after sending
    preview = client.get(f"/api/admin/redeem-requests/{req_id}/email-preview", headers=a_headers).json()
    assert code in preview["html_content"]
    assert "250" in preview["html_content"]
    assert "Alex &lt;Buyer&gt;" in preview["html_content"]
    assert "<html" in preview["html_content"].lower()

    # 5. Send email via Brevo for the generated license
    send_res = client.post(
        f"/api/admin/redeem-requests/{req_id}/action",
        headers=a_headers,
        json={"action": "send_email", "admin_notes": "Enjoy your permanent credits!"},
    )
    assert send_res.status_code == 200
    send_json = send_res.json()
    assert send_json["status"] == "fulfilled"
    assert send_json["email_status"] == "sent"
    assert send_json["email_message_id"] == "<brevo-msg-001@smtp-relay.mailin.fr>"

    assert len(captured_requests) == 1
    sent_req = captured_requests[0]
    assert sent_req["url"] == "https://api.brevo.com/v3/smtp/email"
    assert sent_req["api_key"] == "xkeysib-test-secret-1234567890"
    assert sent_req["body"]["sender"] == {"name": "QuoteDaily Team", "email": "credits@quotedaily.app"}
    assert sent_req["body"]["to"] == [{"email": "creditbuyer@example.com", "name": "Alex <Buyer>"}]
    assert code in sent_req["body"]["htmlContent"]
    assert "Enjoy your permanent credits!" in sent_req["body"]["htmlContent"]

    # 6. One-click Generate & Email on a second request automatically sends and fulfills
    req2_res = client.post(
        "/api/redeem-requests",
        headers=u_headers,
        json={"full_name": "Alex Buyer", "email": "creditbuyer@example.com", "requested_quantity": 500},
    )
    req2_id = req2_res.json()["id"]
    auto_res = client.post(
        f"/api/admin/redeem-requests/{req2_id}/action",
        headers=a_headers,
        json={"action": "generate_license", "send_email": True},
    )
    assert auto_res.status_code == 200
    assert auto_res.json()["status"] == "fulfilled"
    assert auto_res.json()["email_status"] == "sent"
    assert len(captured_requests) == 2

    # 7. Test email endpoint & direct license email endpoint
    test_email_res = client.post(
        "/api/admin/email/test",
        headers=a_headers,
        json={"recipient_email": "admin@quotedaily.app", "recipient_name": "Admin"},
    )
    assert test_email_res.status_code == 200
    assert test_email_res.json()["status"] == "sent"
    assert "QD-TEST-0250-DEMO" in test_email_res.json()["html_preview"]

    direct_lic = client.post(
        "/api/admin/licenses/generate",
        headers=a_headers,
        json={"credits_amount": 100, "count": 1, "prefix": "QD"},
    ).json()["licenses"][0]
    direct_email_res = client.post(
        f"/api/admin/licenses/{direct_lic['id']}/send-email",
        headers=a_headers,
        json={"email": "vip@example.com", "full_name": "VIP User"},
    )
    assert direct_email_res.status_code == 200
    assert direct_email_res.json()["status"] == "sent"

    # 8. Brevo API error returns 502 on explicit send_email
    should_fail_brevo = True
    fail_res = client.post(
        f"/api/admin/redeem-requests/{req2_id}/action",
        headers=a_headers,
        json={"action": "send_email"},
    )
    assert fail_res.status_code == 502
