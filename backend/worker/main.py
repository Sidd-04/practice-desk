import logging
import os
import signal
import socket
import sys
import time
from datetime import timedelta
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session

# Ensure backend/ is on sys.path when invoked directly as `python worker/main.py`
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings
from app.database import SessionLocal, init_db
from app.models import (
    ClientWorkspace,
    Document,
    DocumentChunk,
    DocumentPage,
    ExtractedInvoice,
    Job,
    utcnow,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("practicedesk.worker")

settings = get_settings()
WORKER_ID = f"{socket.gethostname()}-{os.getpid()}"
_shutdown = False


class TransientJobError(Exception):
    """Raised for transient failures that should be retried with backoff."""


class ExtractionError(Exception):
    """Raised when document extraction/OCR fails."""


class IndexingError(Exception):
    """Raised when chunking/embedding/indexing fails."""


def _handle_signal(signum, frame):
    global _shutdown
    logger.info("Received signal %s; shutting down after current job...", signum)
    _shutdown = True


def recover_stale_jobs(db: Session) -> int:
    """Reclaim jobs whose worker lease expired (e.g., after a worker crash/restart)."""
    cutoff = utcnow() - timedelta(seconds=settings.WORKER_LEASE_SECONDS)
    stale_jobs = (
        db.query(Job)
        .filter(Job.status == "running", Job.locked_at < cutoff)
        .all()
    )
    count = 0
    for job in stale_jobs:
        logger.warning("Recovering stale job %s (was locked by %s)", job.id, job.locked_by)
        job.status = "queued"
        job.locked_at = None
        job.locked_by = None
        job.next_run_at = utcnow()
        doc = db.query(Document).filter(Document.id == job.document_id).first()
        if doc and doc.status == "Processing":
            doc.status = "Queued"
        count += 1
    if count:
        db.commit()
    return count


def claim_next_job(db: Session) -> Job | None:
    """Atomically claim one ready job using SELECT FOR UPDATE SKIP LOCKED."""
    now = utcnow()
    row = db.execute(
        text(
            """
            SELECT id FROM jobs
            WHERE status = 'queued' AND next_run_at <= :now
            ORDER BY next_run_at ASC, created_at ASC
            FOR UPDATE SKIP LOCKED
            LIMIT 1
            """
        ),
        {"now": now},
    ).first()

    if not row:
        db.rollback()
        return None

    job = db.query(Job).filter(Job.id == row[0]).first()
    if not job:
        db.rollback()
        return None

    job.status = "running"
    job.locked_at = now
    job.locked_by = WORKER_ID
    job.attempt_count += 1

    doc = db.query(Document).filter(Document.id == job.document_id).first()
    if doc:
        doc.status = "Processing"
        doc.failure_stage = None
        doc.error_message = None

    db.commit()
    db.refresh(job)
    return job


def process_claimed_job(db: Session, job: Job) -> None:
    from app.services.extraction import extract_document_pipeline
    from app.services.rag import index_document_pipeline

    doc = db.query(Document).filter(Document.id == job.document_id).first()
    if not doc:
        job.status = "failed"
        job.last_error = "Document record not found"
        job.failure_stage = "extraction"
        db.commit()
        return

    try:
        # Simulated transient failure hook for repeatable recovery testing
        if job.simulate_transient_failures > 0:
            job.simulate_transient_failures -= 1
            db.commit()
            raise TransientJobError("Simulated transient processing failure")

        # 1. Extraction stage
        try:
            extraction_result = extract_document_pipeline(doc)
        except TransientJobError:
            raise
        except Exception as exc:
            raise ExtractionError(str(exc)) from exc

        # Idempotent replacement of any prior extraction output
        db.query(DocumentPage).filter(DocumentPage.document_id == doc.id).delete()
        db.query(ExtractedInvoice).filter(ExtractedInvoice.document_id == doc.id).delete()
        db.flush()

        doc.page_count = extraction_result.page_count

        for page_data in extraction_result.pages:
            db.add(
                DocumentPage(
                    firm_id=doc.firm_id,
                    client_id=doc.client_id,
                    document_id=doc.id,
                    page_number=page_data.page_number,
                    width=page_data.width,
                    height=page_data.height,
                    is_scanned=page_data.is_scanned,
                    ocr_used=page_data.ocr_used,
                    transcription=page_data.transcription,
                    layout_json=page_data.layout_json,
                    warnings_json=page_data.warnings_json,
                )
            )

        if extraction_result.invoice is not None:
            inv = extraction_result.invoice
            db.add(
                ExtractedInvoice(
                    firm_id=doc.firm_id,
                    client_id=doc.client_id,
                    document_id=doc.id,
                    vendor_name=inv.get("vendor_name"),
                    invoice_number=inv.get("invoice_number"),
                    invoice_date=inv.get("invoice_date"),
                    currency=inv.get("currency"),
                    displayed_total=inv.get("displayed_total"),
                    computed_line_sum=inv.get("computed_line_sum"),
                    total_mismatch=bool(inv.get("total_mismatch", False)),
                    structured_json=inv,
                    warnings_json=inv.get("warnings", []),
                )
            )
        db.flush()

        # 2. Indexing stage (chunking + embeddings)
        try:
            chunks = index_document_pipeline(doc, extraction_result.pages)
        except TransientJobError:
            raise
        except Exception as exc:
            raise IndexingError(str(exc)) from exc

        db.query(DocumentChunk).filter(DocumentChunk.document_id == doc.id).delete()
        db.flush()

        for chunk in chunks:
            db.add(chunk)

        # 3. Atomic Ready transition + cache invalidation via index_version bump
        doc.status = "Ready"
        doc.failure_stage = None
        doc.error_message = None

        job.status = "completed"
        job.locked_at = None
        job.locked_by = None
        job.last_error = None
        job.failure_stage = None

        client = (
            db.query(ClientWorkspace)
            .filter(ClientWorkspace.id == doc.client_id)
            .first()
        )
        if client:
            client.index_version += 1

        db.commit()
        logger.info("Completed job %s for document %s (%s)", job.id, doc.id, doc.filename)

    except TransientJobError as exc:
        db.rollback()
        _handle_job_failure(db, job.id, doc.id, str(exc), stage="extraction", retryable=True)
    except ExtractionError as exc:
        db.rollback()
        _handle_job_failure(db, job.id, doc.id, str(exc), stage="extraction", retryable=False)
    except IndexingError as exc:
        db.rollback()
        _handle_job_failure(db, job.id, doc.id, str(exc), stage="indexing", retryable=False)
    except Exception as exc:
        db.rollback()
        _handle_job_failure(db, job.id, doc.id, str(exc), stage="indexing", retryable=True)


def _handle_job_failure(
    db: Session,
    job_id,
    doc_id,
    error_msg: str,
    stage: str,
    retryable: bool,
) -> None:
    job = db.query(Job).filter(Job.id == job_id).first()
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not job:
        return

    job.last_error = error_msg[:2000]
    job.failure_stage = stage
    job.locked_at = None
    job.locked_by = None

    if retryable and job.attempt_count < job.max_attempts:
        delay = settings.WORKER_BACKOFF_BASE_SECONDS * (2 ** (job.attempt_count - 1))
        job.status = "queued"
        job.next_run_at = utcnow() + timedelta(seconds=delay)
        if doc:
            doc.status = "Queued"
            doc.failure_stage = stage
            doc.error_message = f"Retrying after error (attempt {job.attempt_count}/{job.max_attempts}): {error_msg[:500]}"
        logger.warning(
            "Job %s failed transiently at %s; retry %s/%s in %ss",
            job.id,
            stage,
            job.attempt_count,
            job.max_attempts,
            delay,
        )
    else:
        job.status = "failed"
        if doc:
            doc.status = "Failed"
            doc.failure_stage = stage
            doc.error_message = error_msg[:2000]
        logger.error("Job %s permanently failed at %s: %s", job.id, stage, error_msg)

    db.commit()


def run_once(db: Session) -> bool:
    """Recover stale jobs and process a single claimed job if available. Returns True if a job ran."""
    recover_stale_jobs(db)
    job = claim_next_job(db)
    if not job:
        return False
    process_claimed_job(db, job)
    return True


def main() -> None:
    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)
    init_db()
    logger.info("Worker %s started. Polling every %ss...", WORKER_ID, settings.WORKER_POLL_INTERVAL_SECONDS)

    while not _shutdown:
        db = SessionLocal()
        try:
            did_work = run_once(db)
        except Exception as exc:
            logger.exception("Unexpected worker loop error: %s", exc)
            did_work = False
        finally:
            db.close()

        if not did_work and not _shutdown:
            time.sleep(settings.WORKER_POLL_INTERVAL_SECONDS)

    logger.info("Worker %s stopped cleanly.", WORKER_ID)


if __name__ == "__main__":
    main()
