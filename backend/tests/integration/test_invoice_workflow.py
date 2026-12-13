"""End-to-end integration tests: PDF & scanned image upload, OCR, validation, HITL, batch."""

from io import BytesIO

import pymupdf
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont


def _create_digital_invoice_pdf(
    *,
    invoice_no: str = "INV-2026-900",
    total: str = "$550.00",
) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    lines = [
        "Vendor: Orion Tech Solutions",
        "450 Innovation Way, Austin, TX",
        "Tax ID: US-77-554433",
        "",
        "INVOICE",
        f"Invoice Number: {invoice_no}",
        "Invoice Date: 2026-08-01",
        "Due Date: 2026-08-31",
        "",
        "Bill To: Horizon Retail Group",
        "",
        "Description   Qty   Unit Price   Total",
        "API Platform License   2   $250.00   $500.00",
        "",
        "Subtotal: $500.00",
        "Tax (10%): $50.00",
        f"Total Amount: {total}",
    ]
    y = 60
    for ln in lines:
        page.insert_text((50, y), ln, fontsize=11)
        y += 18
    return doc.tobytes()


def _create_scanned_invoice_png() -> bytes:
    img = Image.new("RGB", (1200, 900), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=24) if hasattr(ImageFont, "load_default") else None

    lines = [
        "Vendor: Atlas Logistics Corp",
        "Invoice Number: INV-SCAN-101",
        "Invoice Date: 2026-09-10",
        "Due Date: 2026-10-10",
        "Bill To: Meridian Imports",
        "Description Qty Unit Price Total",
        "Freight Handling 5 100.00 500.00",
        "Subtotal: 500.00",
        "Tax: 25.00",
        "Total Amount: 525.00",
    ]
    y = 50
    for ln in lines:
        draw.text((60, y), ln, fill=(10, 10, 10), font=font)
        y += 55

    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_full_digital_pdf_upload_validation_and_approval(client: TestClient) -> None:
    pdf_bytes = _create_digital_invoice_pdf()
    res = client.post(
        "/api/v1/invoices/upload?sync=true",
        files={"file": ("orion_invoice.pdf", pdf_bytes, "application/pdf")},
    )
    assert res.status_code == 201, res.text
    inv = res.json()
    invoice_id = inv["id"]

    assert inv["status"] == "validated"
    assert inv["invoice_number"] == "INV-2026-900"
    assert inv["vendor_name"] == "Orion Tech Solutions"
    assert float(inv["total_amount"]) == 550.0
    assert len(inv["line_items"]) == 1

    # Check status, document download, validation, and list endpoints
    status_res = client.get(f"/api/v1/invoices/{invoice_id}/status")
    assert status_res.status_code == 200
    assert status_res.json()["status"] == "validated"

    doc_res = client.get(f"/api/v1/invoices/{invoice_id}/document")
    assert doc_res.status_code == 200
    assert doc_res.headers["content-type"] == "application/pdf"

    preview_res = client.get(f"/api/v1/invoices/{invoice_id}/preview?page=1")
    assert preview_res.status_code == 200
    assert preview_res.headers["content-type"] == "image/png"

    # Approve invoice
    approve_res = client.post(
        f"/api/v1/invoices/{invoice_id}/approve",
        json={"actor": "finance_lead", "notes": "Verified against PO-44"},
    )
    assert approve_res.status_code == 200
    assert approve_res.json()["status"] == "approved"

    # Stats check
    stats_res = client.get("/api/v1/stats")
    assert stats_res.status_code == 200
    assert stats_res.json()["approved_count"] == 1
    assert float(stats_res.json()["total_approved_amount"]) == 550.0


def test_hitl_blocks_approval_on_math_error_then_allows_after_correction(
    client: TestClient,
) -> None:
    # Total intentionally wrong ($999.00 instead of $550.00)
    bad_pdf = _create_digital_invoice_pdf(invoice_no="INV-ERR-1", total="$999.00")
    res = client.post(
        "/api/v1/invoices/upload?sync=true",
        files={"file": ("broken_math.pdf", bad_pdf, "application/pdf")},
    )
    assert res.status_code == 201
    inv = res.json()
    invoice_id = inv["id"]
    assert inv["status"] == "needs_review"

    val_res = client.get(f"/api/v1/invoices/{invoice_id}/validation")
    assert val_res.status_code == 200
    assert any(i["code"] == "TOTAL_AMOUNT_MISMATCH" for i in val_res.json())

    # Attempting to approve must fail with 409 Conflict
    blocked = client.post(
        f"/api/v1/invoices/{invoice_id}/approve",
        json={"actor": "reviewer"},
    )
    assert blocked.status_code == 409

    # Reviewer corrects total_amount via PATCH
    patch_res = client.patch(
        f"/api/v1/invoices/{invoice_id}",
        json={
            "actor": "reviewer_ali",
            "reason": "Corrected typo in grand total",
            "total_amount": "550.00",
        },
    )
    assert patch_res.status_code == 200
    patched = patch_res.json()
    assert patched["status"] == "validated"

    # Now approval succeeds
    approve_res = client.post(
        f"/api/v1/invoices/{invoice_id}/approve",
        json={"actor": "reviewer_ali", "notes": "Fixed & approved"},
    )
    assert approve_res.status_code == 200
    assert approve_res.json()["status"] == "approved"

    # Audit log must capture ingestion, processing, field correction, and approval
    audit_res = client.get(f"/api/v1/invoices/{invoice_id}/audit")
    assert audit_res.status_code == 200
    actions = {entry["action"] for entry in audit_res.json()}
    assert {"ingested", "processed", "field_corrected", "approved"}.issubset(actions)


def test_scanned_png_ocr_and_batch_partial_failure(client: TestClient) -> None:
    png_bytes = _create_scanned_invoice_png()
    res = client.post(
        "/api/v1/invoices/upload?sync=true",
        files={"file": ("scanned_inv.png", png_bytes, "image/png")},
    )
    assert res.status_code == 201
    scanned = res.json()
    assert scanned["document_type"] == "image_png"
    assert scanned["status"] in {"validated", "needs_review"}
    assert scanned["raw_text"] is not None

    # Batch upload with 1 valid PDF + 1 corrupt PDF
    valid_pdf = _create_digital_invoice_pdf(invoice_no="INV-BATCH-1")
    batch_res = client.post(
        "/api/v1/invoices/batch?sync=true",
        files=[
            ("files", ("batch_ok.pdf", valid_pdf, "application/pdf")),
            ("files", ("corrupt.pdf", b"not-a-pdf", "application/pdf")),
        ],
    )
    assert batch_res.status_code == 202
    payload = batch_res.json()
    assert payload["status"] == "partial_failure"
    assert payload["accepted_count"] == 1
    assert payload["rejected_count"] == 1


def test_multipage_pdf_duplicate_detection_reject_and_reprocess(client: TestClient) -> None:
    # Build a 2-page PDF invoice where header is on page 1 and totals are on page 2
    doc = pymupdf.open()
    p1 = doc.new_page()
    for idx, ln in enumerate(
        [
            "Vendor: Zenith Cloud Ltd",
            "Invoice Number: INV-MULTI-500",
            "Invoice Date: 2026-10-01",
            "Due Date: 2026-10-15",
            "Bill To: Alpha Corp",
            "Description   Qty   Unit Price   Total",
            "Cluster Node   2   $300.00   $600.00",
        ]
    ):
        p1.insert_text((50, 60 + idx * 18), ln, fontsize=11)

    p2 = doc.new_page()
    for idx, ln in enumerate(
        [
            "Continued from Page 1",
            "Subtotal: $600.00",
            "Tax: $60.00",
            "Total Amount: $660.00",
        ]
    ):
        p2.insert_text((50, 60 + idx * 18), ln, fontsize=11)

    multi_bytes = doc.tobytes()

    first = client.post(
        "/api/v1/invoices/upload?sync=true",
        files={"file": ("multi_1.pdf", multi_bytes, "application/pdf")},
    )
    assert first.status_code == 201
    first_data = first.json()
    assert first_data["page_count"] == 2
    assert first_data["status"] == "validated"
    assert float(first_data["total_amount"]) == 660.0

    # Upload a different PDF file with the same vendor & invoice number -> duplicate detection
    doc2 = pymupdf.open()
    p_dup = doc2.new_page()
    for idx, ln in enumerate(
        [
            "Vendor: Zenith Cloud Ltd",
            "Invoice Number: INV-MULTI-500",
            "Invoice Date: 2026-10-01",
            "Description   Qty   Unit Price   Total",
            "Cluster Node   2   $300.00   $600.00",
            "Subtotal: $600.00",
            "Tax: $60.00",
            "Total Amount: $660.00",
        ]
    ):
        p_dup.insert_text((50, 60 + idx * 18), ln, fontsize=11)

    dup_res = client.post(
        "/api/v1/invoices/upload?sync=true",
        files={"file": ("multi_dup.pdf", doc2.tobytes(), "application/pdf")},
    )
    assert dup_res.status_code == 201
    dup_data = dup_res.json()
    assert dup_data["status"] == "needs_review"
    assert any(i["code"] == "DUPLICATE_INVOICE_NUMBER" for i in dup_data["validation_issues"])

    # Reject the duplicate invoice and verify status + audit log
    rej_res = client.post(
        f"/api/v1/invoices/{dup_data['id']}/reject",
        json={"actor": "auditor", "notes": "Duplicate invoice submission"},
    )
    assert rej_res.status_code == 200
    assert rej_res.json()["status"] == "rejected"

    # Reprocess the first invoice cleanly
    reproc = client.post(f"/api/v1/invoices/{first_data['id']}/reprocess")
    assert reproc.status_code == 200
    assert reproc.json()["status"] == "validated"

