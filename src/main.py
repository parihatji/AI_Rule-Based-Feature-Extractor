"""FastAPI application entrypoint for AI Document Intelligence."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from src.api.routes import router as documents_router
from src.api.scans import router as scans_router
from src.ai.multi_provider import PROVIDER_DEFAULTS
from src.database import Base, engine
from src.config import get_settings
from src.utils.logger import get_logger

settings = get_settings()
logger = get_logger(__name__, settings.log_level)
_STATIC_DIR = Path(__file__).resolve().parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Auto-create tables in development; use Alembic migrations in production.
    if settings.app_env == "development":
        Base.metadata.create_all(bind=engine)
        logger.info("dev_tables_created")
    yield


app = FastAPI(
    title="KYC Document Intelligence",
    description="Rule-based OCR extraction pipeline with optional multi-provider AI sidebar.",
    version="1.1.0",
    lifespan=lifespan,
)

app.include_router(documents_router)
app.include_router(scans_router)

if _STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(_STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
def serve_ui():
    index_path = _STATIC_DIR / "index.html"
    if index_path.exists():
        return FileResponse(str(index_path))
    return JSONResponse({"status": "ok", "docs": "/docs"})


@app.get("/ai/providers")
def list_ai_providers():
    """Return supported AI providers and default settings for the sidebar UI."""
    return PROVIDER_DEFAULTS


@app.get("/health")
def health_check():
    return JSONResponse({"status": "ok"})


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("src.main:app", host="0.0.0.0", port=8000, reload=True)
