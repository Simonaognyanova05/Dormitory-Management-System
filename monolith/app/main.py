from fastapi import FastAPI

from app.common.body_limit import BodySizeLimit
from app.common.errors import register_error_handlers
from app.config import get_settings
from app.modules.applications.router import router as applications_router
from app.modules.documents.router import router as documents_router
from app.modules.dormitories.router import router as dormitories_router
from app.modules.identity.router import router as identity_router
from app.modules.notifications.router import router as notifications_router
from app.modules.reports.router import router as reports_router


def create_app() -> FastAPI:
    app = FastAPI(title="Dormitory Management System — Monolith API", version="0.1.0")
    register_error_handlers(app)
    # The largest upload plus room for the multipart framing and form fields.
    app.add_middleware(BodySizeLimit, max_bytes=(get_settings().max_upload_mb + 1) * 1024 * 1024)

    for router in (
        identity_router,
        applications_router,
        documents_router,
        dormitories_router,
        notifications_router,
        reports_router,
    ):
        app.include_router(router, prefix="/api")

    @app.get("/health", tags=["health"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
