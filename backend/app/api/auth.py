import re
import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.core.security import create_access_token, hash_password, verify_password
from app.database import get_db
from app.models import ClientMembership, ClientWorkspace, Firm, FirmMembership, User
from app.schemas.auth import (
    ClientMembershipSummary,
    FirmMembershipSummary,
    LoginRequest,
    MeResponse,
    RegisterRequest,
    TokenResponse,
    UserOut,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


def make_unique_slug(db: Session, name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "practice"
    slug = base[:90]
    if not db.query(Firm).filter(Firm.slug == slug).first():
        return slug
    return f"{slug[:80]}-{uuid.uuid4().hex[:6]}"


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> TokenResponse:
    existing = db.query(User).filter(User.email == payload.email.lower()).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered",
        )

    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.flush()

    if payload.firm_name:
        firm = Firm(
            name=payload.firm_name.strip(),
            slug=make_unique_slug(db, payload.firm_name),
            created_by=user.id,
        )
        db.add(firm)
        db.flush()
        db.add(FirmMembership(firm_id=firm.id, user_id=user.id, role="owner"))

    db.commit()
    db.refresh(user)

    token = create_access_token(user.id)
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is inactive",
        )

    token = create_access_token(user.id)
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.get("/me", response_model=MeResponse)
def me(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MeResponse:
    firm_rows = (
        db.query(FirmMembership, Firm)
        .join(Firm, Firm.id == FirmMembership.firm_id)
        .filter(FirmMembership.user_id == user.id)
        .all()
    )
    firms_out = [
        FirmMembershipSummary(
            firm_id=firm.id,
            firm_name=firm.name,
            firm_slug=firm.slug,
            role=membership.role,
        )
        for membership, firm in firm_rows
    ]

    clients_out: list[ClientMembershipSummary] = []
    seen_clients: set[uuid.UUID] = set()

    for membership, firm in firm_rows:
        if membership.role in ("owner", "admin"):
            firm_clients = (
                db.query(ClientWorkspace)
                .filter(ClientWorkspace.firm_id == firm.id)
                .all()
            )
            for cw in firm_clients:
                if cw.id not in seen_clients:
                    seen_clients.add(cw.id)
                    clients_out.append(
                        ClientMembershipSummary(
                            client_id=cw.id,
                            firm_id=firm.id,
                            client_name=cw.name,
                            role=membership.role,
                        )
                    )

    explicit_clients = (
        db.query(ClientMembership, ClientWorkspace)
        .join(ClientWorkspace, ClientWorkspace.id == ClientMembership.client_id)
        .filter(ClientMembership.user_id == user.id)
        .all()
    )
    for cm, cw in explicit_clients:
        if cw.id not in seen_clients:
            seen_clients.add(cw.id)
            clients_out.append(
                ClientMembershipSummary(
                    client_id=cw.id,
                    firm_id=cw.firm_id,
                    client_name=cw.name,
                    role=cm.role,
                )
            )

    return MeResponse(
        user=UserOut.model_validate(user),
        firms=firms_out,
        clients=clients_out,
    )
