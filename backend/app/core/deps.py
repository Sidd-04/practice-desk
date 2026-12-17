from dataclasses import dataclass
from uuid import UUID

from fastapi import Depends, HTTPException, Path, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.database import get_db
from app.models import ClientMembership, ClientWorkspace, Firm, FirmMembership, User

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class FirmContext:
    user: User
    firm: Firm
    membership: FirmMembership


@dataclass
class ClientContext:
    user: User
    firm: Firm
    firm_membership: FirmMembership
    client: ClientWorkspace
    client_membership: ClientMembership | None


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    payload = decode_access_token(credentials.credentials)
    if not payload or "sub" not in payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        )
    try:
        user_id = UUID(payload["sub"])
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token subject",
        ) from exc

    user = db.query(User).filter(User.id == user_id, User.is_active.is_(True)).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
        )
    return user


def get_firm_context(
    firm_id: UUID = Path(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FirmContext:
    firm = db.query(Firm).filter(Firm.id == firm_id).first()
    if not firm:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Firm not found")

    membership = (
        db.query(FirmMembership)
        .filter(FirmMembership.firm_id == firm_id, FirmMembership.user_id == user.id)
        .first()
    )
    if not membership:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: not a member of this firm",
        )
    return FirmContext(user=user, firm=firm, membership=membership)


def require_firm_roles(*allowed_roles: str):
    def _dep(ctx: FirmContext = Depends(get_firm_context)) -> FirmContext:
        if ctx.membership.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Requires one of roles: {', '.join(allowed_roles)}",
            )
        return ctx

    return _dep


def get_client_context(
    firm_id: UUID = Path(...),
    client_id: UUID = Path(...),
    firm_ctx: FirmContext = Depends(get_firm_context),
    db: Session = Depends(get_db),
) -> ClientContext:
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

    client_membership = (
        db.query(ClientMembership)
        .filter(
            ClientMembership.client_id == client_id,
            ClientMembership.firm_id == firm_id,
            ClientMembership.user_id == firm_ctx.user.id,
        )
        .first()
    )

    # Owners and Admins can access all client workspaces within their own firm.
    # Accountants and Client users must be explicitly assigned to the client workspace.
    if firm_ctx.membership.role not in ("owner", "admin") and not client_membership:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: not assigned to this client workspace",
        )

    return ClientContext(
        user=firm_ctx.user,
        firm=firm_ctx.firm,
        firm_membership=firm_ctx.membership,
        client=client,
        client_membership=client_membership,
    )
