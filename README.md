# Practice Desk — AI-Powered Document Intelligence Platform

Practice Desk is a multi-tenant SaaS application for accounting practices to upload, extract, OCR, index, and query client financial and legal documents with verifiable page-level citations.

## Tech Stack
- **Frontend**: React 18, Vite, Tailwind CSS, Axios, React Router
- **Backend**: Python 3.12, FastAPI, SQLAlchemy 2.0, Pydantic v2, JWT + RBAC
- **Database**: PostgreSQL 17 + `pgvector` (relational data, vector embeddings, persistent job queue, query cache)
- **Extraction & OCR**: PyMuPDF (`fitz`), OpenCV, Tesseract OCR
- **AI / RAG**: `sentence-transformers` (`all-MiniLM-L6-v2`), hybrid pgvector + lexical retrieval, configurable LLM provider (`gemini` via `google-genai`)
- **Background Worker**: Independent Python worker using `SELECT FOR UPDATE SKIP LOCKED`

## Architecture & Design Docs
- **High-Level Design**: [HLD/architecture.md](HLD/architecture.md)
- **Low-Level Design**: [LLD/design.md](LLD/design.md)

## Quick Start (Docker Compose)

1. Copy environment config:
   ```bash
   cp .env.example .env
   # Optionally set GEMINI_API_KEY in .env
   ```
2. Start all services (PostgreSQL+pgvector, FastAPI API, Python Worker, React Frontend):
   ```bash
   docker compose up --build
   ```
3. Access:
   - Frontend: `http://localhost:5173`
   - API Docs (Swagger): `http://localhost:8000/docs`
   - Health Check: `http://localhost:8000/health`

## Local Development (Without Docker)

### 1. Database
Ensure PostgreSQL 17 with `pgvector` is running and create database `practicedesk`:
```sql
CREATE DATABASE practicedesk;
\c practicedesk
CREATE EXTENSION IF NOT EXISTS vector;
```

### 2. Backend & Worker
```bash
cd backend
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
In a separate terminal:
```bash
cd backend
python worker/main.py
```

### 3. Frontend
```bash
cd frontend
npm install
npm run dev
```

## Running Tests
```bash
cd backend
pytest -v
```

## Disclosed Tools & APIs
- PyMuPDF (`fitz`) for PDF text/layout/table extraction
- OpenCV & Tesseract OCR for scanned/rotated document preprocessing and OCR
- `sentence-transformers/all-MiniLM-L6-v2` for 384-dim local embeddings
- Google Gemini API (`google-genai`) for grounded RAG synthesis (with honest extractive fallback when API key is unset)
