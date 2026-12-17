import uuid
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.database import SessionLocal, engine, init_db
from app.main import app
from app.models import Job, utcnow
from tests.conftest import make_pdf_bytes
from worker.main import recover_stale_jobs, run_once


def _pg_available() -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


requires_postgres = pytest.mark.skipif(
    not _pg_available(),
    reason="PostgreSQL + pgvector is not running on DATABASE_URL",
)


@pytest.fixture(scope="module")
def client():
    if not _pg_available():
        pytest.skip("PostgreSQL not available")
    init_db()
    with TestClient(app) as c:
        yield c


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@requires_postgres
def test_multi_tenant_isolation_and_rbac(client: TestClient):
    suffix = uuid.uuid4().hex[:6]

    # Firm A owner + 2 clients (Juniper, Meridian)
    r_a = client.post(
        "/api/auth/register",
        json={
            "email": f"owner_a_{suffix}@example.com",
            "full_name": "Owner A",
            "password": "password123",
            "firm_name": f"Firm A {suffix}",
        },
    )
    assert r_a.status_code == 201
    token_a = r_a.json()["access_token"]

    firms_a = client.get("/api/firms", headers=_auth_header(token_a)).json()
    firm_a_id = firms_a[0]["id"]

    juniper = client.post(
        f"/api/firms/{firm_a_id}/clients",
        headers=_auth_header(token_a),
        json={"name": "Juniper Transit"},
    ).json()
    meridian = client.post(
        f"/api/firms/{firm_a_id}/clients",
        headers=_auth_header(token_a),
        json={"name": "Meridian Venue Works"},
    ).json()

    # Invite an accountant in Firm A and assign ONLY to Juniper (NOT Meridian)
    acc_email = f"acc_a_{suffix}@example.com"
    inv = client.post(
        f"/api/firms/{firm_a_id}/members",
        headers=_auth_header(token_a),
        json={
            "email": acc_email,
            "full_name": "Accountant A",
            "password": "password123",
            "role": "accountant",
        },
    )
    assert inv.status_code == 201
    acc_user_id = inv.json()["user_id"]

    assign = client.post(
        f"/api/firms/{firm_a_id}/clients/{juniper['id']}/members",
        headers=_auth_header(token_a),
        json={"user_id": acc_user_id, "role": "accountant"},
    )
    assert assign.status_code == 201

    acc_token = client.post(
        "/api/auth/login",
        json={"email": acc_email, "password": "password123"},
    ).json()["access_token"]

    # Accountant A can access Juniper, but is DENIED Meridian (403)
    assert (
        client.get(
            f"/api/firms/{firm_a_id}/clients/{juniper['id']}",
            headers=_auth_header(acc_token),
        ).status_code
        == 200
    )
    assert (
        client.get(
            f"/api/firms/{firm_a_id}/clients/{meridian['id']}/documents",
            headers=_auth_header(acc_token),
        ).status_code
        == 403
    )

    # Firm B owner (completely separate tenant)
    r_b = client.post(
        "/api/auth/register",
        json={
            "email": f"owner_b_{suffix}@example.com",
            "full_name": "Owner B",
            "password": "password123",
            "firm_name": f"Firm B {suffix}",
        },
    )
    assert r_b.status_code == 201
    token_b = r_b.json()["access_token"]

    # Cross-firm access denial (403) on clients, documents, chat
    assert (
        client.get(
            f"/api/firms/{firm_a_id}/clients/{juniper['id']}/documents",
            headers=_auth_header(token_b),
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/firms/{firm_a_id}/clients/{juniper['id']}/chat/ask",
            headers=_auth_header(token_b),
            json={"query": "Who supplied steel?"},
        ).status_code
        == 403
    )


@requires_postgres
def test_upload_dedup_worker_recovery_rag_and_cache(client: TestClient):
    suffix = uuid.uuid4().hex[:6]
    reg = client.post(
        "/api/auth/register",
        json={
            "email": f"rag_{suffix}@example.com",
            "full_name": "RAG Tester",
            "password": "password123",
            "firm_name": f"RAG Firm {suffix}",
        },
    )
    token = reg.json()["access_token"]
    firm_id = client.get("/api/firms", headers=_auth_header(token)).json()[0]["id"]
    cw = client.post(
        f"/api/firms/{firm_id}/clients",
        headers=_auth_header(token),
        json={"name": "Cedar Fulfilment"},
    ).json()
    cid = cw["id"]

    # 1. Upload 24-page agreement with buried clause on page 14
    pages = [
        f"Section {i}.1 General Terms\nStandard clause for page {i}." for i in range(1, 25)
    ]
    pages[13] = (
        "Section 14.2 Cold-Chain Delay Claims\n"
        "For any delayed temperature-controlled shipment, the claim deadline is 72 hours from delivery."
    )
    agreement_pdf = make_pdf_bytes(pages)

    up1 = client.post(
        f"/api/firms/{firm_id}/clients/{cid}/documents/batch",
        headers=_auth_header(token),
        files=[("files", ("vendor_agreement_24p.pdf", agreement_pdf, "application/pdf"))],
    )
    assert up1.status_code == 202
    doc1 = up1.json()["documents"][0]
    assert doc1["status"] == "Queued"
    assert doc1["deduplicated"] is False

    # 2. Duplicate upload (same bytes) -> deduplicated=True
    up_dup = client.post(
        f"/api/firms/{firm_id}/clients/{cid}/documents/batch",
        headers=_auth_header(token),
        files=[("files", ("vendor_agreement_copy.pdf", agreement_pdf, "application/pdf"))],
    )
    assert up_dup.status_code == 202
    assert up_dup.json()["documents"][0]["deduplicated"] is True
    assert up_dup.json()["documents"][0]["id"] == doc1["id"]

    # 3. Same filename, different bytes -> new document
    other_pdf = make_pdf_bytes(
        ["Supplier: Metro Steel Distributors\nManufacturer: Bharat Ispat Works (GSTIN: 27AAACB1234F1Z5)"]
    )
    up_diff = client.post(
        f"/api/firms/{firm_id}/clients/{cid}/documents/batch",
        headers=_auth_header(token),
        files=[("files", ("vendor_agreement_24p.pdf", other_pdf, "application/pdf"))],
    )
    assert up_diff.status_code == 202
    doc2 = up_diff.json()["documents"][0]
    assert doc2["deduplicated"] is False
    assert doc2["id"] != doc1["id"]

    # 4. Run worker for doc1 only -> doc1 becomes Ready, doc2 is still Queued
    db = SessionLocal()
    try:
        assert run_once(db) is True
    finally:
        db.close()

    d1_status = client.get(
        f"/api/firms/{firm_id}/clients/{cid}/documents/{doc1['id']}",
        headers=_auth_header(token),
    ).json()["status"]
    d2_status = client.get(
        f"/api/firms/{firm_id}/clients/{cid}/documents/{doc2['id']}",
        headers=_auth_header(token),
    ).json()["status"]
    assert d1_status == "Ready"
    assert d2_status == "Queued"

    # 5. Ask buried clause question while doc2 is still Queued (doc2 must NOT appear)
    q1 = client.post(
        f"/api/firms/{firm_id}/clients/{cid}/chat/ask",
        headers=_auth_header(token),
        json={"query": "What is the claim deadline for a delayed temperature-controlled shipment?"},
    ).json()
    assert q1["cache_hit"] is False
    assert "72 hours" in q1["answer"]
    assert any(c["page_number"] == 14 for c in q1["citations"])

    # 6. Repeat query -> cache hit!
    q1_repeat = client.post(
        f"/api/firms/{firm_id}/clients/{cid}/chat/ask",
        headers=_auth_header(token),
        json={"query": "What is the claim deadline for a delayed temperature-controlled shipment?"},
    ).json()
    assert q1_repeat["cache_hit"] is True

    # 7. Unanswerable question -> honest no-answer
    q_missing = client.post(
        f"/api/firms/{firm_id}/clients/{cid}/chat/ask",
        headers=_auth_header(token),
        json={"query": "What is the CEO's personal home address and passport number?"},
    ).json()
    assert "not found in the indexed documents" in q_missing["answer"].lower()

    # 8. Process doc2 -> index_version bumps -> previous cached query must bypass stale cache!
    db = SessionLocal()
    try:
        assert run_once(db) is True
    finally:
        db.close()

    q1_after_index = client.post(
        f"/api/firms/{firm_id}/clients/{cid}/chat/ask",
        headers=_auth_header(token),
        json={"query": "What is the claim deadline for a delayed temperature-controlled shipment?"},
    ).json()
    assert q1_after_index["cache_hit"] is False

    # 9. Corrupted PDF -> fails cleanly at extraction without blocking
    bad_up = client.post(
        f"/api/firms/{firm_id}/clients/{cid}/documents/batch",
        headers=_auth_header(token),
        files=[("files", ("broken.pdf", b"%PDF-1.4\nBROKEN", "application/pdf"))],
    )
    assert bad_up.status_code == 202
    bad_id = bad_up.json()["documents"][0]["id"]

    db = SessionLocal()
    try:
        assert run_once(db) is True
    finally:
        db.close()

    bad_doc = client.get(
        f"/api/firms/{firm_id}/clients/{cid}/documents/{bad_id}",
        headers=_auth_header(token),
    ).json()
    assert bad_doc["status"] == "Failed"
    assert bad_doc["failure_stage"] == "extraction"

    # 10. Simulate worker crash (stale locked_at) -> recover_stale_jobs reclaims it
    db = SessionLocal()
    try:
        stale_job = Job(
            firm_id=uuid.UUID(firm_id),
            client_id=uuid.UUID(cid),
            document_id=uuid.UUID(doc2["id"]),
            status="running",
            locked_at=utcnow() - timedelta(minutes=10),
            locked_by="crashed-worker",
        )
        db.add(stale_job)
        db.commit()
        recovered = recover_stale_jobs(db)
        assert recovered >= 1
        db.refresh(stale_job)
        assert stale_job.status == "queued"
        assert stale_job.locked_by is None
    finally:
        db.close()
