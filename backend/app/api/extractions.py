from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.deps import ClientContext, get_client_context
from app.database import get_db
from app.models import Document, DocumentPage, ExtractedInvoice

router = APIRouter(
    prefix="/api/firms/{firm_id}/clients/{client_id}/documents/{document_id}",
    tags=["extractions"],
)


def _build_extraction_payload(
    db: Session, ctx: ClientContext, document_id: UUID
) -> dict[str, Any]:
    doc = (
        db.query(Document)
        .filter(
            Document.id == document_id,
            Document.firm_id == ctx.firm.id,
            Document.client_id == ctx.client.id,
        )
        .first()
    )
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    pages = (
        db.query(DocumentPage)
        .filter(DocumentPage.document_id == doc.id)
        .order_by(DocumentPage.page_number.asc())
        .all()
    )
    invoice = (
        db.query(ExtractedInvoice)
        .filter(ExtractedInvoice.document_id == doc.id)
        .first()
    )

    all_warnings: list[dict[str, Any]] = []
    pages_out = []
    for p in pages:
        all_warnings.extend(p.warnings_json or [])
        pages_out.append(
            {
                "page_number": p.page_number,
                "width": p.width,
                "height": p.height,
                "is_scanned": p.is_scanned,
                "ocr_used": p.ocr_used,
                "transcription": p.transcription,
                "layout": p.layout_json,
                "warnings": p.warnings_json,
            }
        )

    invoice_out = None
    if invoice:
        all_warnings.extend(invoice.warnings_json or [])
        invoice_out = {
            "id": str(invoice.id),
            "vendor_name": invoice.vendor_name,
            "invoice_number": invoice.invoice_number,
            "invoice_date": invoice.invoice_date,
            "currency": invoice.currency,
            "displayed_total": invoice.displayed_total,
            "computed_line_sum": invoice.computed_line_sum,
            "total_mismatch": invoice.total_mismatch,
            "structured_data": invoice.structured_json,
            "warnings": invoice.warnings_json,
        }

    return {
        "document": {
            "id": str(doc.id),
            "firm_id": str(doc.firm_id),
            "client_id": str(doc.client_id),
            "filename": doc.filename,
            "content_type": doc.content_type,
            "page_count": doc.page_count,
            "status": doc.status,
            "failure_stage": doc.failure_stage,
            "error_message": doc.error_message,
        },
        "pages": pages_out,
        "invoice": invoice_out,
        "warnings": all_warnings,
    }


@router.get("/extraction")
def get_document_extraction(
    document_id: UUID,
    ctx: ClientContext = Depends(get_client_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return _build_extraction_payload(db, ctx, document_id)


@router.get("/export")
def export_document_json(
    document_id: UUID,
    ctx: ClientContext = Depends(get_client_context),
    db: Session = Depends(get_db),
) -> JSONResponse:
    payload = _build_extraction_payload(db, ctx, document_id)
    filename = payload["document"]["filename"]
    return JSONResponse(
        content=payload,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}_extraction.json"'
        },
    )
