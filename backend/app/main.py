import os
import time
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from app.core.config import settings
from app.core.database import verify_database_connection
from app.core.redis import init_redis, close_redis, check_redis_health
from app.api.routes import api_router
from app.ai.model_manager import model_manager
from app.ai.fashion_model import fashion_model_service

logger = logging.getLogger("tailorbird.startup")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup tasks
    start_time = time.time()
    port = os.getenv("PORT", "8000")
    logger.info(f"[Startup:Begin] TailorBird API initializing on port {port} (env={settings.APP_ENV})...")

    # 1. Non-blocking database check (fast mode with strict timeout)
    try:
        db_connected = verify_database_connection(fast=True)
        if db_connected:
            logger.info("[Startup:Database] Neon PostgreSQL connected successfully.")
        else:
            logger.warning("[Startup:Database] Warning: Database connection verification failed during startup. Running in degraded mode.")
    except Exception as e:
        logger.warning(f"[Startup:Database] Database verification error: {e}")

    # 2. Initialize Upstash / Redis if enabled (bounded timeout)
    try:
        init_redis()
    except Exception as re:
        logger.warning(f"[Startup:Redis] Redis initialization notice: {re}")

    # 3. Model initialization (instantaneous background loading)
    try:
        model_manager.load_recommendation_model()
    except Exception as me:
        logger.warning(f"[Startup:Models] Recommendation model notice: {me}")

    # Dispatch fashion model loading in background thread so Uvicorn binds port immediately
    fashion_model_service.load_model_in_background()

    # Pre-warm garment segmentation model in background thread
    def _warmup_segmentation():
        try:
            from app.services.garment_segmentation_service import garment_segmentation_service
            garment_segmentation_service.warmup()
        except Exception as se:
            logger.warning(f"[Startup:Segmentation] Background segmentation warmup notice: {se}")

    import threading
    threading.Thread(target=_warmup_segmentation, name="segmentation-warmup", daemon=True).start()

    # Recover any orphaned or stuck analyses in background thread
    def _run_recovery():
        try:
            from app.services.clothing_recovery_service import recover_stuck_clothing_analyses
            recover_stuck_clothing_analyses(max_items=30)
        except Exception as re:
            logger.warning(f"[Startup:Recovery] Background recovery notice: {re}")

    threading.Thread(target=_run_recovery, name="clothing-recovery", daemon=True).start()

    elapsed = time.time() - start_time
    logger.info(f"[Startup:Complete] Startup sequence completed in {elapsed:.3f}s. Binding socket and accepting traffic.")
    yield
    # Shutdown tasks
    logger.info("[Shutdown] TailorBird API shutting down...")
    close_redis()


_is_prod = settings.APP_ENV.lower() == "production"

app = FastAPI(
    title="TailorBird API",
    description="Production-grade AI Wardrobe & Social Fashion Platform API",
    version="1.0.0",
    lifespan=lifespan,
    docs_url=None if _is_prod else "/docs",
    redoc_url=None if _is_prod else "/redoc",
    openapi_url=None if _is_prod else "/openapi.json",
)

app.add_middleware(GZipMiddleware, minimum_size=500)

# CORS configuration - robust multi-origin support with trailing slash stripping
raw_origins = [
    settings.FRONTEND_URL,
    os.getenv("ADDITIONAL_CORS_ORIGINS", ""),
    "https://vesh.onrender.com",
    "https://vesh-backend-5sx2.onrender.com",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "https://tailorbird.tech",
    "https://www.tailorbird.tech",
]

allowed_origins: list[str] = []
for entry in raw_origins:
    if not entry:
        continue
    for item in entry.split(","):
        cleaned = item.strip().rstrip("/")
        if cleaned and cleaned not in allowed_origins:
            allowed_origins.append(cleaned)

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    max_age=3600,
)

perf_logger = logging.getLogger("tailorbird.perf")


@app.middleware("http")
async def timing_observability_middleware(request: Request, call_next):
    """Add security headers, X-Process-Time-Ms header, and log slow endpoints (>= 500ms)."""
    start = time.perf_counter()
    response = await call_next(request)
    duration_ms = (time.perf_counter() - start) * 1000.0
    response.headers["X-Process-Time-Ms"] = f"{duration_ms:.1f}"
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if duration_ms >= 500.0 and not request.url.path.startswith("/static"):
        perf_logger.warning(
            f"[SlowRequest] method={request.method} path={request.url.path} "
            f"status={response.status_code} duration_ms={duration_ms:.1f}"
        )
    return response

# Ensure static upload directory exists and mount static file serving with CORS support
class CORSStaticFiles(StaticFiles):
    async def get_response(self, path: str, scope):
        response = await super().get_response(path, scope)
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Methods"] = "GET, HEAD, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "*"
        response.headers["Cache-Control"] = "public, max-age=86400"
        return response


static_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "static"))
os.makedirs(os.path.join(static_dir, "uploads"), exist_ok=True)
app.mount("/static", CORSStaticFiles(directory=static_dir), name="static")


@app.get("/", tags=["root"], operation_id="root_endpoint")
def root_endpoint():
    """
    Root service endpoint directing developers to OpenAPI documentation and health checks.
    """
    return {
        "service": "TailorBird API",
        "status": "running",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/health",
        "ready": "/ready",
    }


@app.head("/", include_in_schema=False)
def root_head():
    """Support HEAD / probes from Render and reverse proxies."""
    return Response(status_code=status.HTTP_200_OK)


@app.get("/favicon.ico", include_in_schema=False)
def favicon_endpoint():
    """Silence browser favicon requests without generating 404 warnings."""
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get("/health", tags=["health"])
def health_check():
    """
    Lightweight liveness probe for basic process uptime.
    Does not query database to keep heartbeat overhead zero.
    """
    return {
        "status": "ok",
        "app": "TailorBird",
        "version": "1.0.0",
        "env": settings.APP_ENV,
    }


@app.get("/ready", tags=["health"])
@app.get("/health/ready", tags=["health"])
@app.get("/api/v1/ready", tags=["health"])
def readiness_check(response: Response):
    """
    Dependency readiness probe. Reports actual operational status of dependencies:
    - Database (critical: HTTP 503 if disconnected)
    - Redis (optional: connected | degraded | disabled)
    - AI model (ready | loading | unavailable) with device, artifact presence & details
    - Background queue (active | thread_fallback_active | worker_offline)
    """
    db_ok = verify_database_connection(fast=True)
    redis_health = check_redis_health()
    model_readiness = fashion_model_service.get_model_readiness()
    ai_status = model_readiness.get("load_status") or model_readiness.get("status", "unavailable")

    if redis_health.get("status") == "ok":
        bg_status = "active"
    elif getattr(settings, "ALLOW_BACKGROUND_THREAD_FALLBACK", False):
        bg_status = "thread_fallback_active"
    else:
        bg_status = "redis_disabled"

    payload = {
        "status": "ready" if db_ok else "not_ready",
        "app": "TailorBird",
        "database": "Neon PostgreSQL" if db_ok else "disconnected",
        "redis": redis_health.get("status", "unknown"),
        "image_classifier": ai_status,
        "ai_model": ai_status,
        "ai_model_details": model_readiness,
        "recommendation_models": model_manager.get_public_status(),
        "background_worker": bg_status,
        "background_jobs": bg_status,
    }

    if not db_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        payload["detail"] = "Database connection check failed"
        return payload

    return payload


@app.get("/health/db", tags=["health"])
def health_db_check():
    db_ok = verify_database_connection()
    return {
        "status": "ok" if db_ok else "error",
        "database": "Neon PostgreSQL" if db_ok else "disconnected",
    }


@app.get("/health/redis", tags=["health"])
@app.get("/api/v1/health/redis", tags=["health"])
def health_redis_check():
    return check_redis_health()


@app.get("/api/v1/health", tags=["health"])
def api_health_check():
    db_ok = verify_database_connection()
    redis_health = check_redis_health()
    is_ok = db_ok and (redis_health["status"] in ("ok", "disabled"))
    return {
        "status": "ok" if is_ok else "degraded",
        "database": "Neon PostgreSQL" if db_ok else "disconnected",
        "redis": redis_health["status"],
    }


# Include all v1 API routes
app.include_router(api_router, prefix="/api/v1")


if __name__ == "__main__":
    import uvicorn
    # In local development, restrict file watching to 'app' source directory
    # to prevent uploads, cache files, and model artifacts from triggering reloads.
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("app.main:app", host="127.0.0.1", port=port, reload=True, reload_dirs=["app"])


