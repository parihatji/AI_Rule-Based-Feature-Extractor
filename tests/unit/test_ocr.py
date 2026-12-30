"""Unit tests for src.ocr.extractor.

These tests avoid requiring a real Tesseract binary or real PDF/image files
by testing the pure-logic branches and error handling directly.
"""

import pytest

from src.ocr.extractor import extract_text, OCRExtractionError


def test_extract_text_rejects_unsupported_content_type():
    with pytest.raises(OCRExtractionError, match="Unsupported content type"):
        extract_text(b"some bytes", "application/zip")


def test_extract_text_rejects_corrupted_pdf():
    with pytest.raises(OCRExtractionError, match="Failed to open PDF"):
        extract_text(b"not a real pdf", "application/pdf")


def test_extract_text_rejects_corrupted_image():
    with pytest.raises(OCRExtractionError, match="Failed to open image"):
        extract_text(b"not a real image", "image/png")


def test_native_cover_does_not_hide_scanned_id(monkeypatch):
    import fitz
    from src.ocr import extractor

    with fitz.open() as doc:
        doc.new_page().insert_text((50, 50), "Typed cover sheet containing more than forty characters.")
        doc.new_page(width=120, height=90)
        pdf = doc.tobytes()
    monkeypatch.setattr(extractor, "_read_scan", lambda img: "Scanned identity details")
    text, method = extract_text(pdf, "application/pdf")
    assert method == "mixed"
    assert text.startswith("Typed cover") and text.endswith("Scanned identity details")
    monkeypatch.setattr(extractor, "_read_scan", lambda img: "")
    with pytest.raises(OCRExtractionError, match="Page 2"):
        extract_text(pdf, "application/pdf")
