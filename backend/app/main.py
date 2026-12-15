from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from app.api.v1 import ai as ai_routes
from app.api.v1 import auth as auth_routes
from app.api.v1 import companies as companies_routes
from app.api.v1 import dashboard as dashboard_routes
from app.api.v1 import pipeline as pipeline_routes
from app.api.v1 import tenders as tenders_routes
from app.core.config import get_settings
from app.core.limiter import limiter

settings = get_settings()

app = FastAPI(
    title="Safqati API",
    version="0.1.0",
    docs_url="/docs" if not settings.is_production else None,
    redoc_url=None,
)

app.state.limiter = limiter
app.add_middleware(SlowAPIMiddleware)
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)


SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    # API-only service: no framing, no MIME sniffing, no referrer leakage.
    # CSP is enforced at the frontend (Next.js) layer.
}


@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    for header, value in SECURITY_HEADERS.items():
        response.headers.setdefault(header, value)
    if settings.is_production:
        response.headers.setdefault(
            "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
        )
    return response


@app.get("/health", tags=["health"])
def health() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(auth_routes.router, prefix=settings.api_v1_prefix)
app.include_router(companies_routes.router, prefix=settings.api_v1_prefix)
app.include_router(dashboard_routes.router, prefix=settings.api_v1_prefix)
app.include_router(tenders_routes.router, prefix=settings.api_v1_prefix)
app.include_router(ai_routes.router, prefix=settings.api_v1_prefix)
app.include_router(pipeline_routes.router, prefix=settings.api_v1_prefix)
