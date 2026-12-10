# QuoteDaily — AI-Powered Daily Quotation Platform

A complete, centralized quotation ecosystem consisting of:
1. **Centralized FastAPI Backend** (`backend/`) — REST API, PostgreSQL + Alembic migrations, Google Gemini API (`DailyQuoteGenerator` & `RedeemedQuoteGenerator`), JWT auth, rate limiting, and audit logs.
2. **Responsive Web Admin Dashboard** (`admin/`) — Blue-and-white SaaS dashboard served from `/admin` (or standalone) connected to the same backend and PostgreSQL database.
3. **Native Kotlin Android App** (`android/`) — MVVM, Jetpack Compose, Material 3, Navigation Compose, Retrofit, Kotlin Coroutines & Flow, DataStore, Coil, and WorkManager notifications (local IST daily reminders + periodic backend announcement sync, requiring zero Firebase credentials).

---

## Key Architecture & Invariants

- **Daily Free Quotation Generation (`DailyQuoteGenerator`)**:
  - Triggered on-demand by the first eligible user request for a new calendar day in **`Asia/Kolkata` (IST)**.
  - Makes **one** Gemini batch request returning **exactly 5 distinct quotations**, stored in PostgreSQL and shared identically across all users.
  - Protected by `daily_quote_batches.batch_date` unique constraint, PostgreSQL `pg_advisory_xact_lock`, and controlled retry limits.
- **Redeemed Quotation Generation (`RedeemedQuoteGenerator`)**:
  - Completely independent from daily free quotes.
  - Each redeemed quote consumes **1 permanent credit** and invokes **1 separate Gemini request** for **1 new quotation** stored in the user's permanent history.
  - Uses `Idempotency-Key` and transactional row locking; **never deducts credits if Gemini fails**.
- **Permanent Credits**:
  - Redeemed license credits **never expire** (`expires = None`) and accumulate across licenses.
- **Notifications (WorkManager + Backend Sync)**:
  - Daily quotation reminders are scheduled locally on Android via `DailyReminderWorker` at the user's configured IST time.
  - Admin announcements are published to PostgreSQL (`notification_history`) and synced periodically via `AnnouncementSyncWorker` (`GET /api/notifications/history`).
  - Neither triggers Gemini API calls, and no Firebase account/credentials are needed.
- **Email-Only User Login Disclosure**:
  - Regular users sign in with email only (no OTP, no password, no external email verification). Possession of an email address is not treated as proof of ownership.
  - Admin authentication is completely separate via `/api/auth/admin/login` using bcrypt password hashes and admin-scoped JWTs.

---

## 1. Backend Setup & Tests

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Generate a bcrypt hash for `ADMIN_PASSWORD_HASH`:

```bash
python -c "import bcrypt; print(bcrypt.hashpw(b'YourStrongAdminPassword!', bcrypt.gensalt()).decode())"
```

Run migrations (PostgreSQL):

```bash
alembic upgrade head
```

Start the FastAPI server (also serves the Admin Dashboard at `http://localhost:8000/admin/`):

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Run automated integration tests:

```bash
pytest -v
```

---

## 2. Render Deployment

The repository includes `render.yaml` configured for:
- **Render Web Service** (`quotedaily-api`) running `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT` with `/health` health check.
- **Render PostgreSQL** (`quotedaily-db`).

Set these secret environment variables in the Render dashboard:
- `GEMINI_API_KEY` (backend-only; never expose in Android or JS)
- `GEMINI_MODEL` (e.g., `gemini-2.5-flash`)
- `ADMIN_EMAIL`
- `ADMIN_PASSWORD_HASH`
- `APP_TIMEZONE=Asia/Kolkata`

---

## 3. Android Application (APK)

1. Update `DEFAULT_API_BASE_URL` in `android/app/build.gradle.kts` to your Render URL (or configure it directly on the app's Login screen via **Configure Backend Server URL**).
2. Build the debug APK:

```bash
cd android
./gradlew assembleDebug
```

The generated APK is output to `android/app/build/outputs/apk/debug/app-debug.apk`.
