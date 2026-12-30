"""Deterministic rule-based document extractor (no AI / no API key required).

Uses predefined keyword context and regex patterns to classify common business
documents (invoice, receipt, purchase order, contract, form) and extract
structured fields matching `DocumentExtractionSchema`.

Also evaluates confidence and flags `needs_ai_review` when key fields are
missing or ambiguous so the user can optionally open the AI sidebar for
deeper classification with their preferred AI provider.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Optional

from src.schemas import DocumentExtractionSchema, LineItem

# Predefined document-type keyword rules (ordered by specificity).
DOC_TYPE_KEYWORDS: list[tuple[str, list[str]]] = [
    ("purchase_order", ["purchase order", "p.o. number", "po number", "po #"]),
    ("invoice", ["tax invoice", "invoice number", "invoice #", "inv-", "invoice", "bill to", "amount due"]),
    ("receipt", ["receipt", "cashier", "thank you for your purchase", "change due", "subtotal", "paid"]),
    ("contract", ["agreement", "hereinafter", "terms and conditions", "effective date", "party of the first"]),
    ("form", ["application form", "registration form", "signature:", "date of birth", "please fill"]),
]

# Predefined currency detection rules.
CURRENCY_PATTERNS: list[tuple[str, str]] = [
    ("INR", r"(?:₹|\bINR\b|\bRs\.?\s*)"),
    ("USD", r"(?:\$|\bUSD\b)"),
    ("EUR", r"(?:€|\bEUR\b)"),
    ("GBP", r"(?:£|\bGBP\b)"),
    ("JPY", r"(?:¥|\bJPY\b)"),
    ("CAD", r"\bCAD\b"),
    ("AUD", r"\bAUD\b"),
]

# Regex patterns for common labeled fields.
_AMOUNT_RE = r"(?:[₹$€£¥]|INR|USD|EUR|GBP|CAD|AUD|Rs\.?)?\s*((?:[0-9]{1,3}(?:,[0-9]{2})*,[0-9]{3}|[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]{1,2})?)(?!\w|[.,]\d)"

_DOC_NUM_PATTERNS = [
    r"(?:invoice\s*(?:no\.?|number|#)|inv\s*(?:no\.?|#))\s*[:\-]?\s*([A-Z0-9][A-Z0-9\-/]{1,30})",
    r"(?:p\.?o\.?\s*(?:no\.?|number|#)|purchase\s*order\s*(?:no\.?|#))\s*[:\-]?\s*([A-Z0-9][A-Z0-9\-/]{1,30})",
    r"(?:receipt\s*(?:no\.?|number|#)|order\s*(?:no\.?|#)|ref(?:erence)?\s*(?:no\.?|#))\s*[:\-]?\s*([A-Z0-9][A-Z0-9\-/]{1,30})",
    r"\b(INV[-/][0-9]{2,12})\b",
    r"\b(PO[-/][0-9]{2,12})\b",
]

_VENDOR_PATTERNS = [
    r"(?:vendor|seller|supplier|from|merchant|billed\s+by|company)\s*[:\-]\s*([^\n]{2,80})",
]

_DOC_DATE_PATTERNS = [
    r"(?:invoice\s*date|receipt\s*date|order\s*date|issue\s*date|effective\s*date|date)\s*[:\-]\s*([0-9]{4}[-/][0-9]{1,2}[-/][0-9]{1,2}|[0-9]{1,2}[-/][0-9]{1,2}[-/][0-9]{2,4}|[A-Za-z]{3,9}\s+[0-9]{1,2},?\s+[0-9]{4})",
]

_DUE_DATE_PATTERNS = [
    r"(?:due\s*date|payment\s*due|pay\s*by)\s*[:\-]\s*([0-9]{4}[-/][0-9]{1,2}[-/][0-9]{1,2}|[0-9]{1,2}[-/][0-9]{1,2}[-/][0-9]{2,4}|[A-Za-z]{3,9}\s+[0-9]{1,2},?\s+[0-9]{4})",
]

_SUBTOTAL_PATTERNS = [
    rf"(?:sub[\s\-]*total)\s*[:\-]?\s*{_AMOUNT_RE}",
]

_TAX_PATTERNS = [
    rf"(?:sales\s*tax|vat|gst|tax(?:\s*\([^)]*\))?)\s*[:\-]?\s*{_AMOUNT_RE}",
]

_TOTAL_PATTERNS = [
    rf"(?:grand\s*total|amount\s*due|balance\s*due|total\s*due|total\s*amount)\s*[:\-]?\s*{_AMOUNT_RE}",
    rf"(?<!sub)(?<!sub\s)(?<!sub-)\btotal\b\s*[:\-]?\s*{_AMOUNT_RE}",
]

# Simple line item pattern: "Description   2   50.00   100.00" or "Description   2 x 50.00 = 100.00"
_LINE_ITEM_RE = re.compile(
    r"^[ \t]*(?P<desc>[A-Za-z0-9][A-Za-z0-9\s\-&/(),.]{2,55}?)[ \t]+"
    r"(?P<qty>\d+(?:\.\d+)?)[ \t]*(?:x|×|\*)?[ \t]+"
    r"(?:[₹$€£¥]|USD|EUR|GBP|INR)?[ \t]*(?P<price>\d{1,3}(?:,\d{3})*(?:\.\d{2})|\d+\.\d{2})[ \t]*(?:=)?[ \t]+"
    r"(?:[₹$€£¥]|USD|EUR|GBP|INR)?[ \t]*(?P<total>\d{1,3}(?:,\d{3})*(?:\.\d{2})|\d+\.\d{2})[ \t]*$",
    re.MULTILINE,
)

# Core fields used to compute confidence and decide whether AI review is recommended.
CORE_FIELDS = ("document_type", "vendor_name", "document_number", "document_date", "total_amount")


def _parse_amount(raw: str) -> Optional[float]:
    cleaned = raw.replace(",", "").strip()
    try:
        return float(cleaned)
    except ValueError:
        return None


def _normalize_date(raw: str) -> Optional[str]:
    """Normalize unambiguous date strings to ISO 8601 (YYYY-MM-DD)."""
    value = raw.strip().replace(",", "")
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%B %d %Y", "%b %d %Y"):
        try:
            return datetime.strptime(value, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue

    # Numeric DD/MM/YYYY or MM/DD/YYYY — only normalize when unambiguous.
    match = re.match(r"^(\d{1,2})[-/](\d{1,2})[-/](\d{4})$", value)
    if match:
        first, second, year = int(match.group(1)), int(match.group(2)), int(match.group(3))
        if first > 12 and 1 <= second <= 12:
            return f"{year:04d}-{second:02d}-{first:02d}"
        if second > 12 and 1 <= first <= 12:
            return f"{year:04d}-{first:02d}-{second:02d}"
        if first == second and 1 <= first <= 12:
            return f"{year:04d}-{first:02d}-{second:02d}"
    return None


def _first_match(text: str, patterns: list[str], flags: int = re.IGNORECASE) -> Optional[str]:
    for pattern in patterns:
        match = re.search(pattern, text, flags)
        if match:
            return match.group(1).strip()
    return None


def _detect_document_type(text: str) -> Optional[str]:
    lower = text.lower()
    best_type: Optional[str] = None
    best_score = 0
    for doc_type, keywords in DOC_TYPE_KEYWORDS:
        score = sum(1 for kw in keywords if kw in lower)
        if score > best_score:
            best_score = score
            best_type = doc_type
    return best_type


def _detect_currency(text: str) -> Optional[str]:
    for code, pattern in CURRENCY_PATTERNS:
        if re.search(pattern, text):
            return code
    return None


def _guess_vendor_from_header(text: str) -> Optional[str]:
    """Fallback heuristic: first short non-generic line in the document header."""
    skip_words = ("invoice", "receipt", "purchase order", "tax invoice", "bill to", "ship to", "date", "page ")
    for line in text.splitlines()[:8]:
        candidate = line.strip()
        if not candidate or len(candidate) < 3 or len(candidate) > 70:
            continue
        lower = candidate.lower()
        if any(word in lower for word in skip_words):
            continue
        if re.match(r"^[\d\s\-/:.#]+$", candidate):
            continue
        return candidate
    return None


def _extract_line_items(text: str) -> list[LineItem]:
    items: list[LineItem] = []
    for match in _LINE_ITEM_RE.finditer(text):
        desc = match.group("desc").strip()
        qty = _parse_amount(match.group("qty"))
        price = _parse_amount(match.group("price"))
        total = _parse_amount(match.group("total"))
        if desc and total is not None:
            items.append(LineItem(description=desc, quantity=qty, unit_price=price, total=total))
    return items


class RuleBasedExtractor:
    """Extracts structured document fields using predefined rules only."""

    model_name = "rule-based-v1"

    def extract(self, document_text: str) -> tuple[DocumentExtractionSchema, dict]:
        """Run deterministic extraction and compute AI-review recommendation.

        Returns:
            (validated_schema, metadata)
        """
        text = (document_text or "").strip()
        if not text:
            empty = DocumentExtractionSchema(confidence_notes="Document text is empty.")
            return empty, {
                "model": self.model_name,
                "extraction_mode": "rule_based",
                "input_tokens": 0,
                "output_tokens": 0,
                "confidence_score": 0.0,
                "needs_ai_review": True,
                "missing_fields": list(CORE_FIELDS),
            }

        notes: list[str] = []

        doc_type = _detect_document_type(text)
        currency = _detect_currency(text)
        doc_number = _first_match(text, _DOC_NUM_PATTERNS)

        vendor = _first_match(text, _VENDOR_PATTERNS)
        if not vendor:
            vendor = _guess_vendor_from_header(text)
            if vendor:
                notes.append("Vendor inferred from first header line (no explicit label).")

        raw_doc_date = _first_match(text, _DOC_DATE_PATTERNS)
        doc_date = _normalize_date(raw_doc_date) if raw_doc_date else None
        if raw_doc_date and not doc_date:
            notes.append(f"Document date '{raw_doc_date}' is ambiguous and was not normalized.")

        raw_due_date = _first_match(text, _DUE_DATE_PATTERNS)
        due_date = _normalize_date(raw_due_date) if raw_due_date else None
        if raw_due_date and not due_date:
            notes.append(f"Due date '{raw_due_date}' is ambiguous and was not normalized.")

        raw_subtotal = _first_match(text, _SUBTOTAL_PATTERNS)
        subtotal = _parse_amount(raw_subtotal) if raw_subtotal else None

        raw_tax = _first_match(text, _TAX_PATTERNS)
        tax = _parse_amount(raw_tax) if raw_tax else None

        raw_total = _first_match(text, _TOTAL_PATTERNS)
        total_amount = _parse_amount(raw_total) if raw_total else None

        line_items = _extract_line_items(text)

        schema = DocumentExtractionSchema(
            document_type=doc_type,
            vendor_name=vendor,
            document_number=doc_number,
            document_date=doc_date,
            due_date=due_date,
            currency=currency,
            subtotal=subtotal,
            tax=tax,
            total_amount=total_amount,
            line_items=line_items,
            confidence_notes=" ".join(notes) if notes else None,
        )

        # Evaluate completeness for core fields to decide whether AI enhancement helps.
        missing_fields = [field for field in CORE_FIELDS if getattr(schema, field) is None]
        found_count = len(CORE_FIELDS) - len(missing_fields)
        confidence_score = round(found_count / len(CORE_FIELDS), 2)
        needs_ai_review = len(missing_fields) >= 2 or doc_type is None or total_amount is None

        if needs_ai_review:
            review_msg = (
                f"Rule-based extraction missed {', '.join(missing_fields) or 'confidence thresholds'}. "
                "Consider using the AI Sidebar for deeper classification."
            )
            schema.confidence_notes = (
                f"{schema.confidence_notes} {review_msg}".strip()
                if schema.confidence_notes
                else review_msg
            )

        metadata = {
            "model": self.model_name,
            "extraction_mode": "rule_based",
            "input_tokens": 0,
            "output_tokens": 0,
            "confidence_score": confidence_score,
            "needs_ai_review": needs_ai_review,
            "missing_fields": missing_fields,
        }
        return schema, metadata
