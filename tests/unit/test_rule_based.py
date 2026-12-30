"""Unit tests for the deterministic rule-based extractor (no AI required)."""

from src.extraction.rule_based import RuleBasedExtractor


def test_rule_based_extracts_invoice_fields():
    text = """
    Acme Supplies Inc.
    TAX INVOICE
    Invoice #: INV-1042
    Invoice Date: 2026-03-14
    Due Date: 2026-04-14
    Widget Pro   2   50.00   100.00
    Subtotal: $100.00
    Tax: $8.50
    Total: $108.50
    """
    extractor = RuleBasedExtractor()
    schema, meta = extractor.extract(text)

    assert schema.document_type == "invoice"
    assert schema.vendor_name == "Acme Supplies Inc."
    assert schema.document_number == "INV-1042"
    assert schema.document_date == "2026-03-14"
    assert schema.due_date == "2026-04-14"
    assert schema.currency == "USD"
    assert schema.subtotal == 100.0
    assert schema.tax == 8.5
    assert schema.total_amount == 108.5
    assert len(schema.line_items) == 1
    assert schema.line_items[0].description == "Widget Pro"
    assert meta["extraction_mode"] == "rule_based"
    assert meta["needs_ai_review"] is False
    assert meta["confidence_score"] == 1.0


def test_rule_based_flags_ambiguous_document_for_ai_review():
    text = "Meeting notes from Tuesday: please review the attached draft and follow up next week."
    extractor = RuleBasedExtractor()
    schema, meta = extractor.extract(text)

    assert schema.document_type is None
    assert meta["needs_ai_review"] is True
    assert "document_type" in meta["missing_fields"]
    assert "total_amount" in meta["missing_fields"]


def test_rule_based_detects_purchase_order():
    text = """
    Vendor: Global Parts Ltd
    Purchase Order
    PO Number: PO-7781
    Date: 25/02/2026
    Total Amount: EUR 450.00
    """
    extractor = RuleBasedExtractor()
    schema, meta = extractor.extract(text)

    assert schema.document_type == "purchase_order"
    assert schema.vendor_name == "Global Parts Ltd"
    assert schema.document_number == "PO-7781"
    assert schema.document_date == "2026-02-25"
    assert schema.currency == "EUR"
    assert schema.total_amount == 450.0
    assert meta["needs_ai_review"] is False


def test_rule_based_handles_empty_text():
    extractor = RuleBasedExtractor()
    schema, meta = extractor.extract("   ")

    assert schema.document_type is None
    assert meta["needs_ai_review"] is True
    assert meta["confidence_score"] == 0.0


def test_no_prefix_truncation_of_amounts():
    for amount in ("12500.00", "12,500.00", "1,12,500.00", "1,112,500.00"):
        result, _ = RuleBasedExtractor().extract("Grand Total: INR " + amount)
        assert result.total_amount == float(amount.replace(",", ""))
