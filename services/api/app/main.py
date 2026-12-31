from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings

app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="API پایه استودیوی هوشمند چندرسانه‌ای",
    docs_url="/docs" if settings.app_env != "production" else None,
    redoc_url=None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "Authorization", "X-Request-ID"],
)


@app.get("/", tags=["system"])
def root() -> dict[str, str]:
    return {"service": settings.app_name, "version": "0.1.0"}


@app.get(f"{settings.api_prefix}/health", tags=["system"])
def health() -> dict[str, str]:
    """Liveness endpoint; it does not yet assert database or queue readiness."""
    return {"status": "ok", "service": "api", "version": "0.1.0"}
