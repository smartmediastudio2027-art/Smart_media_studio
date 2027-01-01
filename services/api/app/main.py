from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.routers import auth, capabilities, generation, media, projects, quality, speech_quality, usage
from app.request_body_limit import UploadBodyLimitMiddleware

app = FastAPI(
    title=settings.app_name,
    version="0.3.0",
    description="API حساب کاربری، مدیریت پروژه و کتابخانه رسانه‌ای خصوصی استودیوی هوشمند",
    docs_url="/docs" if settings.app_env != "production" else None,
    redoc_url=None,
)
app.add_middleware(
    UploadBodyLimitMiddleware,
    max_bytes=settings.media_max_bytes + 1024 * 1024,
    upload_path=f"{settings.api_prefix}/media",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "Authorization", "X-Request-ID", "Idempotency-Key"],
)


@app.middleware("http")
async def private_response_no_store(request: Request, call_next):
    response = await call_next(request)
    private_prefixes = (
        f"{settings.api_prefix}/media",
        f"{settings.api_prefix}/auth",
    )
    if any(
        request.url.path == prefix or request.url.path.startswith(prefix + "/")
        for prefix in private_prefixes
    ):
        response.headers["Cache-Control"] = "private, no-store"
        response.headers["Pragma"] = "no-cache"
    return response


@app.middleware("http")
async def reject_oversized_declared_requests(request: Request, call_next):
    # Allow 1 MiB for multipart boundaries and headers around a 50 MiB media file.
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            declared_size = int(content_length)
        except ValueError:
            return JSONResponse(status_code=400, content={"detail": "طول درخواست نامعتبر است."})
        if declared_size < 0 or declared_size > settings.media_max_bytes + 1024 * 1024:
            return JSONResponse(status_code=413, content={"detail": "حجم درخواست از سقف مجاز بیشتر است."})
    return await call_next(request)


app.include_router(auth.router, prefix=settings.api_prefix)
app.include_router(projects.router, prefix=settings.api_prefix)
app.include_router(media.router, prefix=settings.api_prefix)
app.include_router(capabilities.router, prefix=settings.api_prefix)
app.include_router(generation.router, prefix=settings.api_prefix)
app.include_router(usage.router, prefix=settings.api_prefix)
app.include_router(quality.router, prefix=settings.api_prefix)
app.include_router(speech_quality.router, prefix=settings.api_prefix)


@app.get("/", tags=["system"])
def root() -> dict[str, str]:
    return {"service": settings.app_name, "version": "0.3.0"}


@app.get(f"{settings.api_prefix}/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok", "service": "api", "version": "0.3.0"}
