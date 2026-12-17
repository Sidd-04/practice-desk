import uuid
from types import SimpleNamespace

import pytest

from app.services.extraction import extract_document_pipeline
from app.services.rag import chunk_document_pages, build_cache_key
from app.services.storage import compute_sha256, validate_upload_bytes
from tests.conftest import make_pdf_bytes


def test_selectable_invoice_extraction_and_missing_vs_zero(tmp_path):
    pdf_bytes = make_pdf_bytes(
        [
            "\n".join(
                [
                    "Vendor: Apex Steel Distributors Pvt Ltd",
                    "TAX INVOICE",
                    "Invoice No: INV-2026-0091",
                    "Invoice Date: 12-11-2026",
                    "Currency: INR",
                    "Steel Rebar 12mm  10  500.00  5000.00",
                    "Safety Gloves  0  100.00  0.00",
                    "Grand Total: INR 5000.00",
                ]
            )
        ]
    )
    file_path = tmp_path / "invoice.pdf"
    file_path.write_bytes(pdf_bytes)

    doc = SimpleNamespace(
        id=uuid.uuid4(),
        storage_path=str(file_path),
        content_type="application/pdf",
    )
    res = extract_document_pipeline(doc)
    assert res.page_count == 1
    assert res.invoice is not None
    assert "Apex Steel" in (res.invoice["vendor_name"] or "")
    assert res.invoice["invoice_number"] == "INV-2026-0091"
    assert res.invoice["currency"] == "INR"
    assert res.invoice["displayed_total"] == 5000.0
    assert res.invoice["total_mismatch"] is False
    assert len(res.invoice["line_items"]) == 2
    assert res.invoice["line_items"][1]["quantity"] == 0.0


def test_invoice_total_mismatch_detection(tmp_path):
    pdf_bytes = make_pdf_bytes(
        [
            "\n".join(
                [
                    "Vendor: Timber Craft Co",
                    "TAX INVOICE",
                    "Invoice No: TC-881",
                    "Invoice Date: 2026-11-01",
                    "Pine Planks  4  1000.00  4000.00",
                    "Grand Total: INR 5500.00",
                ]
            )
        ]
    )
    file_path = tmp_path / "mismatch.pdf"
    file_path.write_bytes(pdf_bytes)

    doc = SimpleNamespace(
        id=uuid.uuid4(),
        storage_path=str(file_path),
        content_type="application/pdf",
    )
    res = extract_document_pipeline(doc)
    assert res.invoice is not None
    assert res.invoice["displayed_total"] == 5500.0
    assert res.invoice["computed_line_sum"] == 4000.0
    assert res.invoice["total_mismatch"] is True
    assert any(w["type"] == "total_mismatch" for w in res.invoice["warnings"])


def test_corrupted_pdf_raises_extraction_error(tmp_path):
    bad_file = tmp_path / "corrupted.pdf"
    bad_file.write_bytes(b"%PDF-1.4\n%%%CORRUPTED_BINARY_GARBAGE%%%")

    doc = SimpleNamespace(
        id=uuid.uuid4(),
        storage_path=str(bad_file),
        content_type="application/pdf",
    )
    with pytest.raises(ValueError):
        extract_document_pipeline(doc)


def test_long_24_page_agreement_chunking_preserves_pages_and_sections(tmp_path):
    pages = []
    for i in range(1, 25):
        if i == 14:
            pages.append(
                "Section 14.2 Temperature-Controlled Claims\n"
                "Any claim for a delayed temperature-controlled shipment must be filed within 72 hours of delivery."
            )
        else:
            pages.append(
                f"Section {i}.1 General Terms\nStandard logistics provisions for page {i}."
            )

    pdf_bytes = make_pdf_bytes(pages)
    file_path = tmp_path / "agreement_24p.pdf"
    file_path.write_bytes(pdf_bytes)

    doc = SimpleNamespace(
        id=uuid.uuid4(),
        firm_id=uuid.uuid4(),
        client_id=uuid.uuid4(),
        storage_path=str(file_path),
        content_type="application/pdf",
    )
    res = extract_document_pipeline(doc)
    assert res.page_count == 24

    chunks = chunk_document_pages(doc, res.pages)
    page14_chunks = [c for c in chunks if c["page_number"] == 14]
    assert len(page14_chunks) >= 1
    assert "72 hours" in page14_chunks[0]["content"]
    assert "14.2" in (page14_chunks[0]["section_heading"] or "")


def test_sha256_dedup_and_upload_validation():
    pdf_a = make_pdf_bytes(["Invoice A"])
    pdf_b = make_pdf_bytes(["Invoice B"])
    assert compute_sha256(pdf_a) == compute_sha256(pdf_a)
    assert compute_sha256(pdf_a) != compute_sha256(pdf_b)

    safe_name, ctype = validate_upload_bytes("test invoice.pdf", pdf_a)
    assert ctype == "application/pdf"
    assert safe_name.endswith(".pdf")


def test_cache_key_scoping_and_invalidation():
    f1, f2 = uuid.uuid4(), uuid.uuid4()
    c1, c2 = uuid.uuid4(), uuid.uuid4()
    k1 = build_cache_key(f1, c1, "Who supplied steel?", "all_ready", 1, "gemini")
    k1_repeat = build_cache_key(f1, c1, "  who supplied   steel? ", "all_ready", 1, "gemini")
    k1_bumped = build_cache_key(f1, c1, "Who supplied steel?", "all_ready", 2, "gemini")
    k_other_client = build_cache_key(f1, c2, "Who supplied steel?", "all_ready", 1, "gemini")
    k_other_firm = build_cache_key(f2, c1, "Who supplied steel?", "all_ready", 1, "gemini")

    assert k1 == k1_repeat
    assert k1 != k1_bumped
    assert k1 != k_other_client
    assert k1 != k_other_firm
