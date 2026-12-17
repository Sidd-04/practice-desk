from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class DocumentOut(BaseModel):
    id: UUID
    firm_id: UUID
    client_id: UUID
    uploaded_by: UUID
    filename: str
    content_type: str
    file_size: int
    sha256_hash: str
    page_count: int | None
    status: str
    failure_stage: str | None
    error_message: str | None
    created_at: datetime
    updated_at: datetime
    deduplicated: bool = False
    job_id: UUID | None = None

    model_config = {"from_attributes": True}


class BatchUploadResponse(BaseModel):
    documents: list[DocumentOut]


class JobOut(BaseModel):
    id: UUID
    firm_id: UUID
    client_id: UUID
    document_id: UUID
    job_type: str
    status: str
    attempt_count: int
    max_attempts: int
    next_run_at: datetime
    locked_at: datetime | None
    locked_by: str | None
    last_error: str | None
    failure_stage: str | None
    simulate_transient_failures: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
