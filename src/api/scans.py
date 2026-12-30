"""Opt-in previews. No mutations of stored extraction or approval state."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from src.ai.estimates import estimate_tokens
from src.ai.multi_provider import PROVIDER_DEFAULTS
from src.ai.precision import PROFILES, ScanError, ScanRequest, destination, scan
from src.database import get_db
from src.models import Document

router = APIRouter(tags=["AI preview"])


@router.get("/ai/scan-options")
def scan_options():
    return {
        "profiles": list(PROFILES),
        "providers": {
            key: {"label": cfg["label"], "model": cfg["default_model"],
                  "endpoint": destination(key), "can_count": key != "custom"}
            for key, cfg in PROVIDER_DEFAULTS.items()
        },
    }


@router.get("/documents/{document_id}/ai-estimate")
def local_estimate(document_id: str, profile: str, response: Response, db: Session = Depends(get_db)):
    """Read-only comparison, separate from both provider actions and their keys."""
    response.headers["Cache-Control"] = "no-store"
    document = db.get(Document, document_id)
    if document is None:
        raise HTTPException(404, "Document not found.")
    text = document.raw_text or ""
    db.close()
    try:
        return estimate_tokens(profile, text)
    except ScanError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/documents/{document_id}/ai-scan/{action}")
def ai_scan(document_id: str, action: Literal["count", "extract"], payload: ScanRequest,
            response: Response, db: Session = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    document = db.get(Document, document_id)
    if document is None:
        raise HTTPException(404, "Document not found.")
    text = document.raw_text or ""
    # Release the database connection before a potentially long provider request.
    db.close()
    try:
        return scan(payload, text, count=action == "count")
    except ScanError as exc:
        raise HTTPException(422, str(exc)) from exc
