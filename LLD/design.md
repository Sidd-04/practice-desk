# Low-Level Design (LLD) — Practice Desk

## 1. Entity Relationship Diagram

```mermaid
erDiagram
    users ||--o{ firm_memberships : "has"
    firms ||--o{ firm_memberships : "has"
    firms ||--o{ client_workspaces : "owns"
    client_workspaces ||--o{ client_memberships : "has"
    users ||--o{ client_memberships : "assigned"
    client_workspaces ||--o{ documents : "stores"
    documents ||--o{ jobs : "processed_by"
    documents ||--o{ document_pages : "contains"
    documents ||--o| extracted_invoices : "produces"
    documents ||--o{ document_chunks : "indexed_into"
    client_workspaces ||--o{ chat_sessions : "scopes"
    chat_sessions ||--o{ chat_messages : "contains"
    client_workspaces ||--o{ query_cache : "caches"
```

---

## 2. Upload-to-Search Sequence Diagram

```mermaid
sequenceDiagram
    actor User
    participant API as FastAPI
    participant DB as PostgreSQL + pgvector
    participant FS as File Storage
    participant Worker as Python Worker
    participant LLM as Gemini / Extractor

    User->>API: POST /documents/batch (files)
    API->>API: Validate MIME, magic bytes, size, SHA-256
    API->>DB: Check (firm_id, client_id, sha256_hash)
    alt Duplicate bytes in workspace
        DB-->>API: Existing Document
        API-->>User: 202 Accepted (deduplicated=true)
    else New document
        API->>FS: Write raw file
        API->>DB: INSERT documents(Queued) + jobs(queued)
        API-->>User: 202 Accepted (document_id, job_id, status=Queued)
    end

    loop Worker Poll
        Worker->>DB: SELECT ... FROM jobs WHERE status='queued' FOR UPDATE SKIP LOCKED
        Worker->>DB: UPDATE jobs(running), documents(Processing)
        Worker->>FS: Read raw file
        Worker->>Worker: PyMuPDF / OpenCV + Tesseract OCR + Invoice Parser
        Worker->>Worker: Page/Section Chunking + SentenceTransformer Embeddings
        Worker->>DB: Tx: DELETE partial pages/chunks -> INSERT pages, invoice, chunks -> documents(Ready), client.index_version++
    end

    User->>API: POST /chat/ask (query)
    API->>DB: Lookup query_cache by (firm_id, client_id, cache_key with index_version)
    alt Cache Hit
        DB-->>API: Cached response
        API-->>User: Answer + Citations (cache_hit=true)
    else Cache Miss
        API->>DB: Hybrid pgvector + lexical search (WHERE status='Ready')
        API->>LLM: Grounded prompt with ranked evidence
        LLM-->>API: Answer
        API->>DB: INSERT query_cache + chat_messages
        API-->>User: Answer + Citations (cache_hit=false)
    end
```

---

## 3. Job State Machine & Recovery

```mermaid
stateDiagram-v2
    [*] --> queued : Upload creates Document(Queued) + Job(queued)
    queued --> running : Worker claims via FOR UPDATE SKIP LOCKED
    running --> completed : Extraction + Indexing succeed -> Document(Ready), index_version++
    running --> queued : Transient error & attempt < max_attempts (exponential backoff)
    running --> queued : Worker crash -> locked_at < now - lease_seconds (recovered)
    running --> failed : Non-retryable error OR attempt >= max_attempts -> Document(Failed, failure_stage)
    failed --> queued : Manual POST /documents/{id}/retry (resets attempt_count=0)
```

### Retry & Idempotency Rules
- **Backoff Formula**: `delay = WORKER_BACKOFF_BASE_SECONDS * (2 ** (attempt_count - 1))` (e.g., `5s`, `10s`, `20s`), `max_attempts = 3`.
- **Failure Stage Visibility**: `ExtractionError` sets `failure_stage = 'extraction'`; `IndexingError` sets `failure_stage = 'indexing'`.
- **Idempotency**: Before inserting `DocumentPage`, `ExtractedInvoice`, or `DocumentChunk` rows, the worker deletes any existing rows for `document_id` inside the same database transaction. Retries never produce duplicate chunks or pages.
- **Atomic Visibility**: Search queries strictly filter `documents.status = 'Ready'`. Incomplete extractions or partial indexes are never visible.

---

## 4. Deduplication Rules
- **Unique Key**: `UNIQUE (firm_id, client_id, sha256_hash)` on `documents`.
- Identical bytes uploaded twice to the same client workspace return the existing `document_id` (`deduplicated: true`) without creating a new job or duplicate chunks.
- Different bytes with the same filename produce a different `sha256_hash` and are stored and indexed as a new document.

---

## 5. Chunking, Hybrid Retrieval & Citation Mapping
- **Chunking**: Page-by-page (`1-based page_number`) with heading detection (`Section`, `Clause`, `Article`, numbered headings, uppercase headings). Target size ~850 chars (~200 tokens) with ~150-char overlap so buried clauses in 24-page agreements stay isolated.
- **Hybrid Scoring**: `0.65 * cosine_similarity(pgvector) + 0.35 * lexical_token_overlap`.
- **Citation Object**: `{ document_id, document_name, page_number, section_heading, supporting_passage, surrounding_context, score }`.

---

## 6. Query Cache Design & Invalidation
- **Cache Key**: `SHA256(firm_id | client_id | normalized_query | document_scope | index_version | retrieval_config | model_version)`.
- **Invalidation**: Whenever any document in a client workspace transitions to `Ready`, `client_workspaces.index_version` is atomically incremented by `1`. All subsequent queries compute a new `cache_key` and bypass stale entries automatically.
- **Bounds**: `CACHE_TTL_SECONDS = 3600`, `CACHE_MAX_ENTRIES_PER_CLIENT = 200` (oldest evicted on overflow).

---

## 7. API Contracts Summary
- `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me`
- `POST /api/firms`, `GET /api/firms`, `GET/POST /api/firms/{firm_id}/members`
- `GET/POST /api/firms/{firm_id}/clients`, `GET /api/firms/{firm_id}/clients/{client_id}`, `GET/POST /api/firms/{firm_id}/clients/{client_id}/members`
- `POST /api/firms/{firm_id}/clients/{client_id}/documents/batch`
- `GET /api/firms/{firm_id}/clients/{client_id}/documents`, `GET .../documents/{doc_id}`, `GET .../documents/{doc_id}/file`, `POST .../documents/{doc_id}/retry`, `GET .../jobs`
- `GET /api/firms/{firm_id}/clients/{client_id}/documents/{doc_id}/extraction`, `GET .../export`
- `POST /api/firms/{firm_id}/clients/{client_id}/chat/ask`, `GET/POST .../chat/sessions`, `GET .../chat/sessions/{id}/messages`, `GET .../cache/stats`
