import uuid
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.deps import ClientContext, get_client_context
from app.database import get_db
from app.models import Document, Job, utcnow
from app.schemas.documents import BatchUploadResponse, DocumentOut, JobOut
from app.services.storage import compute_sha256, save_document_file, validate_upload_bytes

router = APIRouter(
    prefix="/api/firms/{firm_id}/clients/{client_id}",
    tags=["documents"],
)
settings = get_settings()


@router.post(
    "/documents/batch",
    response_model=BatchUploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def upload_documents_batch(
    files: list[UploadFile] = File(...),
    simulate_transient_failures: int = Query(default=0, ge=0, le=5),
    ctx: ClientContext = Depends(get_client_context),
    db: Session = Depends(get_db),
) -> BatchUploadResponse:
    if not files:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No files provided",
        )

    existing_pdf_count = (
        db.query(Document)
        .filter(
            Document.firm_id == ctx.firm.id,
            Document.client_id == ctx.client.id,
            Document.content_type == "application/pdf",
        )
        .count()
    )

    results: list[DocumentOut] = []

    for upload in files:
        raw_bytes = await upload.read()
        filename = upload.filename or "document"
        safe_name, content_type = validate_upload_bytes(filename, raw_bytes)
        sha256 = compute_sha256(raw_bytes)

        # Workspace-scoped SHA-256 deduplication
        existing_doc = (
            db.query(Document)
            .filter(
                Document.firm_id == ctx.firm.id,
                Document.client_id == ctx.client.id,
                Document.sha256_hash == sha256,
            )
            .first()
        )
        if existing_doc:
            out = DocumentOut.model_validate(existing_doc)
            out.deduplicated = True
            latest_job = (
                db.query(Job)
                .filter(Job.document_id == existing_doc.id)
                .order_by(Job.created_at.desc())
                .first()
            )
            out.job_id = latest_job.id if latest_job else None
            results.append(out)
            continue

        if content_type == "application/pdf":
            if existing_pdf_count >= settings.MAX_PDFS_PER_CLIENT:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Client workspace PDF limit ({settings.MAX_PDFS_PER_CLIENT}) reached",
                )
            existing_pdf_count += 1

        doc_id = uuid.uuid4()
        storage_path = save_document_file(
            ctx.firm.id, ctx.client.id, doc_id, safe_name, raw_bytes
        )

        doc = Document(
            id=doc_id,
            firm_id=ctx.firm.id,
            client_id=ctx.client.id,
            uploaded_by=ctx.user.id,
            filename=filename,
            content_type=content_type,
            file_size=len(raw_bytes),
            sha256_hash=sha256,
            storage_path=storage_path,
            status="Queued",
        )
        db.add(doc)
        db.flush()

        job = Job(
            firm_id=ctx.firm.id,
            client_id=ctx.client.id,
            document_id=doc.id,
            job_type="process_document",
            status="queued",
            max_attempts=settings.WORKER_MAX_ATTEMPTS,
            simulate_transient_failures=simulate_transient_failures,
        )
        db.add(job)
        db.commit()
        db.refresh(doc)
        db.refresh(job)

        out = DocumentOut.model_validate(doc)
        out.deduplicated = False
        out.job_id = job.id
        results.append(out)

    return BatchUploadResponse(documents=results)


@router.get("/documents", response_model=list[DocumentOut])
def list_documents(
    ctx: ClientContext = Depends(get_client_context),
    db: Session = Depends(get_db),
) -> list[DocumentOut]:
    docs = (
        db.query(Document)
        .filter(Document.firm_id == ctx.firm.id, Document.client_id == ctx.client.id)
        .order_by(Document.created_at.desc())
        .all()
    )
    out_list: list[DocumentOut] = []
    for doc in docs:
        item = DocumentOut.model_validate(doc)
        latest_job = (
            db.query(Job)
            .filter(Job.document_id == doc.id)
            .order_by(Job.created_at.desc())
            .first()
        )
        item.job_id = latest_job.id if latest_job else None
        out_list.append(item)
    return out_list


@router.get("/documents/{document_id}", response_model=DocumentOut)
def get_document(
    document_id: UUID,
    ctx: ClientContext = Depends(get_client_context),
    db: Session = Depends(get_db),
) -> DocumentOut:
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
    item = DocumentOut.model_validate(doc)
    latest_job = (
        db.query(Job)
        .filter(Job.document_id == doc.id)
        .order_by(Job.created_at.desc())
        .first()
    )
    item.job_id = latest_job.id if latest_job else None
    return item


@router.get("/documents/{document_id}/file")
def download_document_file(
    document_id: UUID,
    ctx: ClientContext = Depends(get_client_context),
    db: Session = Depends(get_db),
):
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
    file_path = Path(doc.storage_path)
    if not file_path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Stored file not found on disk"
        )
    return FileResponse(
        path=str(file_path),
        media_type=doc.content_type,
        filename=doc.filename,
    )


@router.post("/documents/{document_id}/retry", response_model=DocumentOut)
def retry_document_processing(
    document_id: UUID,
    ctx: ClientContext = Depends(get_client_context),
    db: Session = Depends(get_db),
) -> DocumentOut:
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

    if doc.status not in ("Failed", "Queued"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot retry document in '{doc.status}' state",
        )

    doc.status = "Queued"
    doc.failure_stage = None
    doc.error_message = None

    job = (
        db.query(Job)
        .filter(Job.document_id == doc.id)
        .order_by(Job.created_at.desc())
        .first()
    )
    if job:
        job.status = "queued"
        job.attempt_count = 0
        job.next_run_at = utcnow()
        job.locked_at = None
        job.locked_by = None
        job.last_error = None
        job.failure_stage = None
        job.simulate_transient_failures = 0
    else:
        job = Job(
            firm_id=ctx.firm.id,
            client_id=ctx.client.id,
            document_id=doc.id,
            job_type="process_document",
            status="queued",
            max_attempts=settings.WORKER_MAX_ATTEMPTS,
        )
        db.add(job)

    db.commit()
    db.refresh(doc)
    db.refresh(job)
    item = DocumentOut.model_validate(doc)
    item.job_id = job.id
    return item


@router.get("/jobs", response_model=list[JobOut])
def list_client_jobs(
    ctx: ClientContext = Depends(get_client_context),
    db: Session = Depends(get_db),
) -> list[JobOut]:
    jobs = (
        db.query(Job)
        .filter(Job.firm_id == ctx.firm.id, Job.client_id == ctx.client.id)
        .order_by(Job.created_at.desc())
        .all()
    )
    return [JobOut.model_validate(j) for j in jobs]
