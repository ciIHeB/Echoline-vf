import logging
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)

from api.ansible_routes import router as ansible_router
from api.ai_test_routes import router as ai_test_router
from api.routes import router as ingestion_router
from api.raw_db_routes import router as db_router
from config import settings
from storage.database import init_db
from services.scheduler_service import start_scheduler, stop_scheduler

app = FastAPI(title="EchoLine Data Foundation")

cors_origins_env = os.getenv("CORS_ALLOW_ORIGINS", "").strip()
if cors_origins_env:
    cors_origins = [origin.strip() for origin in cors_origins_env.split(",") if origin.strip()]
else:
    cors_origins = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials="*" not in cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/config")
def api_config():
    explicit_base_url = str(os.getenv("FRONTEND_API_BASE_URL", "")).strip()
    if explicit_base_url:
        api_base_url = explicit_base_url.rstrip("/")
    else:
        host = settings.api_host if settings.api_host not in {"0.0.0.0", "::"} else "127.0.0.1"
        api_base_url = f"http://{host}:{settings.api_port}"

    return {"API_BASE_URL": api_base_url}


@app.on_event("startup")
def on_startup():
    init_db()
    start_scheduler(collect_interval_seconds=settings.ingestion_interval_seconds)


@app.on_event("shutdown")
def on_shutdown():
    stop_scheduler()


app.include_router(ingestion_router)
app.include_router(db_router)
app.include_router(ai_test_router)
app.include_router(ansible_router)
