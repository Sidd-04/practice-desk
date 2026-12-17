from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.auth import make_unique_slug
from app.core.deps import (
    ClientContext,
    FirmContext,
    get_client_context,
    get_current_user,
    get_firm_context,
    require_firm_roles,
)
from app.core.security import hash_password
from app.database import get_db
from app.models import ClientMembership, ClientWorkspace, Firm, FirmMembership, User
from app.schemas.auth import (
    ClientCreate,
    ClientMemberAssign,
    ClientMemberOut,
    ClientOut,
    FirmCreate,
    FirmMemberInvite,
    FirmMemberOut,
    FirmOut,
)

router = APIRouter(prefix="/api/firms", tags=["firms"])


@router.post("", response_model=FirmOut, status_code=status.HTTP_201_CREATED)
def create_firm(
    payload: FirmCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FirmOut:
    firm = Firm(
        name=payload.name.strip(),
        slug=make_unique_slug(db, payload.name),
        created_by=user.id,
    )
    db.add(firm)
    db.flush()
    db.add(FirmMembership(firm_id=firm.id, user_id=user.id, role="owner"))
    db.commit()
    db.refresh(firm)
    out = FirmOut.model_validate(firm)
    out.my_role = "owner"
    return out


@router.get("", response_model=list[FirmOut])
def list_my_firms(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[FirmOut]:
    rows = (
        db.query(Firm, FirmMembership.role)
        .join(FirmMembership, FirmMembership.firm_id == Firm.id)
        .filter(FirmMembership.user_id == user.id)
        .order_by(Firm.created_at.desc())
        .all()
    )
    results: list[FirmOut] = []
    for firm, role in rows:
        item = FirmOut.model_validate(firm)
        item.my_role = role
        results.append(item)
    return results


@router.get("/{firm_id}/members", response_model=list[FirmMemberOut])
def list_firm_members(
    ctx: FirmContext = Depends(require_firm_roles("owner", "admin", "accountant")),
    db: Session = Depends(get_db),
) -> list[FirmMemberOut]:
    rows = (
        db.query(FirmMembership, User)
        .join(User, User.id == FirmMembership.user_id)
        .filter(FirmMembership.firm_id == ctx.firm.id)
        .order_by(FirmMembership.created_at.asc())
        .all()
    )
    return [
        FirmMemberOut(
            id=m.id,
            user_id=u.id,
            email=u.email,
            full_name=u.full_name,
            role=m.role,
            created_at=m.created_at,
        )
        for m, u in rows
    ]


@router.post(
    "/{firm_id}/members",
    response_model=FirmMemberOut,
    status_code=status.HTTP_201_CREATED,
)
def invite_or_add_firm_member(
    payload: FirmMemberInvite,
    ctx: FirmContext = Depends(require_firm_roles("owner", "admin")),
    db: Session = Depends(get_db),
) -> FirmMemberOut:
    if payload.role in ("owner", "admin") and ctx.membership.role != "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only firm owners can assign owner or admin roles",
        )

    email = payload.email.lower()
    user = db.query(User).filter(User.email == email).first()
    if not user:
        if not payload.password or not payload.full_name:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="User does not exist; provide full_name and password to create them",
            )
        user = User(
            email=email,
            full_name=payload.full_name.strip(),
            password_hash=hash_password(payload.password),
        )
        db.add(user)
        db.flush()

    existing = (
        db.query(FirmMembership)
        .filter(FirmMembership.firm_id == ctx.firm.id, FirmMembership.user_id == user.id)
        .first()
    )
    if existing:
        existing.role = payload.role
        db.commit()
        db.refresh(existing)
        return FirmMemberOut(
            id=existing.id,
            user_id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=existing.role,
            created_at=existing.created_at,
        )

    membership = FirmMembership(firm_id=ctx.firm.id, user_id=user.id, role=payload.role)
    db.add(membership)
    db.commit()
    db.refresh(membership)
    return FirmMemberOut(
        id=membership.id,
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=membership.role,
        created_at=membership.created_at,
    )


@router.get("/{firm_id}/clients", response_model=list[ClientOut])
def list_firm_clients(
    ctx: FirmContext = Depends(get_firm_context),
    db: Session = Depends(get_db),
) -> list[ClientOut]:
    if ctx.membership.role in ("owner", "admin"):
        clients = (
            db.query(ClientWorkspace)
            .filter(ClientWorkspace.firm_id == ctx.firm.id)
            .order_by(ClientWorkspace.created_at.desc())
            .all()
        )
    else:
        clients = (
            db.query(ClientWorkspace)
            .join(ClientMembership, ClientMembership.client_id == ClientWorkspace.id)
            .filter(
                ClientWorkspace.firm_id == ctx.firm.id,
                ClientMembership.user_id == ctx.user.id,
            )
            .order_by(ClientWorkspace.created_at.desc())
            .all()
        )
    return [ClientOut.model_validate(c) for c in clients]


@router.post(
    "/{firm_id}/clients",
    response_model=ClientOut,
    status_code=status.HTTP_201_CREATED,
)
def create_client_workspace(
    payload: ClientCreate,
    ctx: FirmContext = Depends(require_firm_roles("owner", "admin")),
    db: Session = Depends(get_db),
) -> ClientOut:
    client = ClientWorkspace(
        firm_id=ctx.firm.id,
        name=payload.name.strip(),
        industry=payload.industry.strip() if payload.industry else None,
        gstin=payload.gstin.strip() if payload.gstin else None,
    )
    db.add(client)
    db.commit()
    db.refresh(client)
    return ClientOut.model_validate(client)


@router.get("/{firm_id}/clients/{client_id}", response_model=ClientOut)
def get_client_workspace(
    ctx: ClientContext = Depends(get_client_context),
) -> ClientOut:
    return ClientOut.model_validate(ctx.client)


@router.get("/{firm_id}/clients/{client_id}/members", response_model=list[ClientMemberOut])
def list_client_members(
    ctx: ClientContext = Depends(get_client_context),
    db: Session = Depends(get_db),
) -> list[ClientMemberOut]:
    rows = (
        db.query(ClientMembership, User)
        .join(User, User.id == ClientMembership.user_id)
        .filter(
            ClientMembership.firm_id == ctx.firm.id,
            ClientMembership.client_id == ctx.client.id,
        )
        .all()
    )
    return [
        ClientMemberOut(
            id=cm.id,
            user_id=u.id,
            email=u.email,
            full_name=u.full_name,
            role=cm.role,
            created_at=cm.created_at,
        )
        for cm, u in rows
    ]


@router.post(
    "/{firm_id}/clients/{client_id}/members",
    response_model=ClientMemberOut,
    status_code=status.HTTP_201_CREATED,
)
def assign_client_member(
    firm_id: UUID,
    client_id: UUID,
    payload: ClientMemberAssign,
    ctx: FirmContext = Depends(require_firm_roles("owner", "admin")),
    db: Session = Depends(get_db),
) -> ClientMemberOut:
    client = (
        db.query(ClientWorkspace)
        .filter(ClientWorkspace.id == client_id, ClientWorkspace.firm_id == firm_id)
        .first()
    )
    if not client:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Client workspace not found in this firm",
        )

    firm_member = (
        db.query(FirmMembership)
        .filter(FirmMembership.firm_id == firm_id, FirmMembership.user_id == payload.user_id)
        .first()
    )
    if not firm_member:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User must be a member of this firm before being assigned to a client",
        )

    user = db.query(User).filter(User.id == payload.user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    existing = (
        db.query(ClientMembership)
        .filter(
            ClientMembership.client_id == client_id,
            ClientMembership.user_id == payload.user_id,
        )
        .first()
    )
    if existing:
        existing.role = payload.role
        db.commit()
        db.refresh(existing)
        return ClientMemberOut(
            id=existing.id,
            user_id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=existing.role,
            created_at=existing.created_at,
        )

    cm = ClientMembership(
        firm_id=firm_id,
        client_id=client_id,
        user_id=payload.user_id,
        role=payload.role,
    )
    db.add(cm)
    db.commit()
    db.refresh(cm)
    return ClientMemberOut(
        id=cm.id,
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=cm.role,
        created_at=cm.created_at,
    )
