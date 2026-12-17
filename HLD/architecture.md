# High-Level Design (HLD) — Practice Desk

## 1. System Overview & Architecture

**Practice Desk** is a multi-tenant SaaS document intelligence platform built for accounting practices. Every firm is an isolated tenant; within a firm, client workspaces isolate documents, extractions, vector chunks, chat history, and query caches.

```mermaid
flowchart TB
    subgraph Clients["Client Layer (React + Vite + Tailwind)"]
        UI["Accounting SaaS Dashboard\n(Firm & Client Switcher, Upload, Viewer, AI Chat)"]
    end

    subgraph API["API Tier (Stateless FastAPI Instances)"]
        Auth["JWT Auth & RBAC\n(Owner, Admin, Accountant, Client)"]
        UploadAPI["Batch Upload & SHA-256 Dedup\n(202 Accepted)"]
        QueryAPI["RAG Search, Citations & Cache"]
        ExportAPI["Extraction & JSON Export"]
    end

    subgraph Storage["Shared Persistence & Storage"]
        PG[("PostgreSQL 17 + pgvector\n- Tenants & RBAC\n- Documents & Jobs Queue\n- Pages, Invoices, Chunks (384d)\n- Query Cache & Chat History")]
        FS["Object / Volume Storage\nstorage/{firm_id}/{client_id}/{doc_id}"]
    end

    subgraph Workers["Independent Worker Pool (Python)"]
        Claim["SELECT FOR UPDATE SKIP LOCKED\n+ Lease Recovery"]
        Ext["Extraction & OCR\n(PyMuPDF + OpenCV + Tesseract)"]
        Idx["Page/Section Chunking\n+ SentenceTransformers (all-MiniLM-L6-v2)"]
    end

    LLM["External LLM Provider\n(Gemini API, configurable)"]

    UI -->|HTTPS + JWT| API
    Auth --> PG
    UploadAPI -->|Atomic Doc + Job| PG
    UploadAPI -->|Write Raw Bytes| FS
    ExportAPI --> PG
    QueryAPI -->|pgvector + Lexical + Cache| PG
    QueryAPI -->|Grounded Prompt| LLM

    Claim -->|Claim Queued Job| PG
    Ext -->|Read File| FS
    Ext -->|Pages + Invoice + Warnings| PG
    Idx -->|Chunks + Embeddings + Ready| PG
```

---

## 2. Multi-Tenant & Workspace Boundaries

- **Tenant Boundary (`firm_id`)**: Every database table containing business data (`client_workspaces`, `documents`, `jobs`, `document_pages`, `extracted_invoices`, `document_chunks`, `chat_sessions`, `chat_messages`, `query_cache`) carries `firm_id` and `client_id`.
- **Workspace Boundary (`client_id`)**: Every API route under `/api/firms/{firm_id}/clients/{client_id}/...` passes through `get_client_context`, which verifies:
  1. Valid JWT user.
  2. `FirmMembership(firm_id, user_id)` exists.
  3. `ClientWorkspace(id=client_id, firm_id=firm_id)` exists (prevents cross-firm `client_id` spoofing).
  4. Role check: `owner`/`admin` can access firm clients; `accountant`/`client` must have an explicit `ClientMembership(client_id, user_id)`.
- **Chat & Cache Isolation**: Switching client workspaces in the UI resets local chat state; server-side `ChatSession` and `QueryCache` are strictly keyed by `(firm_id, client_id)`.

---

## 3. Production-Scale Assumptions (Thousands of Accountants)

| Metric | Prototype Baseline | Production Scale Target |
|---|---|---|
| Independent Firms | 2–50 | 1,000+ firms |
| Active Accountants | 5–100 | 5,000+ concurrent users (1,500–2,000 DAU) |
| Client Workspaces | 10–200 | 25,000+ workspaces (~25 clients/firm) |
| Document Inflow | 50–500 docs/day | 50,000 docs/day (peak filing week: ~150 docs/min) |
| Average Pages / Doc | 1–24 pages | 4 pages avg (mix of 1-page bills & 25-page agreements) |
| Query Traffic | 1–5 QPS | 40–100 QPS peak (with ~30–40% repeat-query cache hit rate) |

---

## 4. Independent Scaling & Fairness Strategy

### Scaling API vs Workers Separately
- **API Tier**: Stateless FastAPI containers behind a load balancer. Scales horizontally on CPU / request latency (no heavy OCR or embedding computation on request threads except single-query embedding).
- **Worker Tier**: Separated into:
  - **Fast Text Workers** (selectable-text PDFs): high throughput, low CPU.
  - **OCR-Heavy Workers** (scanned PDFs, PNG, JPEG): CPU-bound; autoscale independently based on `jobs` queue depth (`status = 'queued'`).

### Bounding OCR Work & Preventing Firm Starvation
If Firm A uploads 500 scanned pages during filing week, Firm B's 1-page invoice must not starve:
1. **Fair-Share Claiming**: Production claiming orders queued jobs using per-firm active-job counts or round-robin `(SELECT ... ORDER BY firm_active_jobs ASC, created_at ASC FOR UPDATE SKIP LOCKED)` so busy firms are throttled to at most `N` concurrent OCR slots (e.g., `MAX_CONCURRENT_JOBS_PER_FIRM = 3`).
2. **Per-Document Page & Time Budgets**: Enforce `MAX_FILE_SIZE_MB` (25 MB), `MAX_PDFS_PER_CLIENT` (50), and per-page OCR timeouts so a pathological image cannot hang a worker indefinitely.

---

## 5. Backlog, Latency & Dependency Resilience

### Monitoring Signals
- **Queue Backlog**:
  - `queued_jobs_count` and `oldest_queued_job_age_seconds` (`now() - min(created_at) WHERE status='queued'`). Alert if age > 60s.
  - `failed_jobs_rate` split by `failure_stage` (`extraction` vs `indexing`).
- **Query Latency**:
  - P50 / P95 / P99 latency on `/chat/ask` broken down into: cache lookup, pgvector retrieval, and LLM generation.
  - Cache hit ratio (`hit_count / total_queries`).

### Slow or Unavailable Dependencies
- **Tesseract / OCR Slowness**: Bounded by worker concurrency and page-level timeout; failed/timed-out jobs transition to `queued` with exponential backoff (`5s, 10s, 20s`) up to `max_attempts = 3`, then `Failed` (`failure_stage='extraction'`). Other jobs continue uninterrupted.
- **LLM Provider (Gemini) Slow or Unavailable**: Configurable `LLM_PROVIDER` with timeout + retry. If unavailable, the system falls back to deterministic extractive evidence assembly (or surfaces a clean transient error) without corrupting document indexes or leaking cross-tenant cache.

---

## 6. Storage, Indexing & Cost Trade-Offs

- **Single PostgreSQL + pgvector vs Redis + Celery + Qdrant**:
  - *Trade-off*: Using PostgreSQL for relational data, `SELECT FOR UPDATE SKIP LOCKED` job queue, `pgvector` (384-dim `all-MiniLM-L6-v2` embeddings), and `query_cache` eliminates 3 extra stateful services, cutting ops overhead and free-tier hosting cost to zero.
  - *When to split*: Above ~10M chunks or >500 jobs/sec, move the job queue to Redis/SQS and shard or offload vector search to dedicated read replicas / HNSW-tuned pgvector nodes.
- **384-dim Local Embeddings (`all-MiniLM-L6-v2`) vs Paid Embedding APIs**:
  - *Trade-off*: Zero per-token embedding cost and no external network latency during bulk indexing, paired with hybrid lexical+vector scoring in SQL to preserve exact-match accuracy for GSTINs and buried clause numbers.
