"""QuoteDaily FastAPI entry point."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.api.routes import admin, auth, daily_quotes, favorites, licenses, notifications, redeemed_quotes, users
from app.core.config import get_settings, now_ist
from app.db.bootstrap import seed_initial_data
from app.db.session import Base, SessionLocal, engine
from app.services.email_service import resolve_brevo_config


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    if settings.app_env != "test":
        Base.metadata.create_all(bind=engine)
        with SessionLocal() as db:
            seed_initial_data(db)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="QuoteDaily API",
        version="1.0.0",
        description="Centralized REST API for the QuoteDaily Android App and Web Admin Dashboard.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(auth.router)
    app.include_router(users.router)
    app.include_router(daily_quotes.router)
    app.include_router(redeemed_quotes.router)
    app.include_router(licenses.router)
    app.include_router(favorites.router)
    app.include_router(notifications.router)
    app.include_router(admin.router)

    @app.get("/health", tags=["Health"])
    def health_check():
        db_ok = True
        brevo_ok = False
        try:
            with SessionLocal() as db:
                db.execute(text("SELECT 1"))
                brevo_ok = resolve_brevo_config(db, settings).is_configured
        except Exception:
            db_ok = False
        return {
            "status": "ok" if db_ok else "degraded",
            "service": "QuoteDaily API",
            "database": "connected" if db_ok else "error",
            "timezone": settings.app_timezone,
            "server_time_ist": now_ist(settings).isoformat(),
            "gemini_configured": bool(settings.gemini_api_key and not settings.gemini_api_key.startswith("your-")),
            "brevo_configured": brevo_ok,
        }

    # Mount the Web Admin Dashboard static files cleanly when present
    admin_dir = Path(__file__).resolve().parents[2] / "admin"
    if admin_dir.is_dir():
        app.mount("/admin", StaticFiles(directory=str(admin_dir), html=True), name="admin-dashboard")

        @app.get("/", include_in_schema=False)
        def root_redirect():
            return RedirectResponse(url="/admin/")

    return app


app = create_app()
