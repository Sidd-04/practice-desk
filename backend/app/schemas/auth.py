from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=255)
    password: str = Field(min_length=6, max_length=128)
    firm_name: str | None = Field(default=None, min_length=2, max_length=255)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    id: UUID
    email: EmailStr
    full_name: str
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class FirmMembershipSummary(BaseModel):
    firm_id: UUID
    firm_name: str
    firm_slug: str
    role: str


class ClientMembershipSummary(BaseModel):
    client_id: UUID
    firm_id: UUID
    client_name: str
    role: str


class MeResponse(BaseModel):
    user: UserOut
    firms: list[FirmMembershipSummary]
    clients: list[ClientMembershipSummary]


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class FirmCreate(BaseModel):
    name: str = Field(min_length=2, max_length=255)


class FirmOut(BaseModel):
    id: UUID
    name: str
    slug: str
    created_by: UUID
    created_at: datetime
    my_role: str | None = None

    model_config = {"from_attributes": True}


class FirmMemberInvite(BaseModel):
    email: EmailStr
    full_name: str | None = Field(default=None, min_length=2, max_length=255)
    password: str | None = Field(default=None, min_length=6, max_length=128)
    role: Literal["owner", "admin", "accountant", "client"] = "accountant"


class FirmMemberOut(BaseModel):
    id: UUID
    user_id: UUID
    email: EmailStr
    full_name: str
    role: str
    created_at: datetime


class ClientCreate(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    industry: str | None = Field(default=None, max_length=128)
    gstin: str | None = Field(default=None, max_length=32)


class ClientOut(BaseModel):
    id: UUID
    firm_id: UUID
    name: str
    industry: str | None
    gstin: str | None
    index_version: int
    created_at: datetime

    model_config = {"from_attributes": True}


class ClientMemberAssign(BaseModel):
    user_id: UUID
    role: Literal["accountant", "client"] = "accountant"


class ClientMemberOut(BaseModel):
    id: UUID
    user_id: UUID
    email: EmailStr
    full_name: str
    role: str
    created_at: datetime
