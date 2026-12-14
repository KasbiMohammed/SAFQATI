import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class CompanyProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    presentation: str | None
    sectors: list
    products_services: list
    geographic_zones: list
    tender_types: list
    amount_min: int | None
    amount_max: int | None
    staff_count: int | None
    declared_revenue: int | None
    means_description: str | None


class CompanyProfileUpdate(BaseModel):
    presentation: str | None = Field(default=None, max_length=5000)
    sectors: list[str] | None = None
    products_services: list[str] | None = None
    geographic_zones: list[str] | None = None
    tender_types: list[str] | None = None
    amount_min: int | None = Field(default=None, ge=0)
    amount_max: int | None = Field(default=None, ge=0)
    staff_count: int | None = Field(default=None, ge=0)
    declared_revenue: int | None = Field(default=None, ge=0)
    means_description: str | None = Field(default=None, max_length=5000)


class CompanyGeneralUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=300)
    legal_form: str | None = Field(default=None, max_length=100)
    ice: str | None = Field(default=None, max_length=50)
    tax_id: str | None = Field(default=None, max_length=50)
    rc: str | None = Field(default=None, max_length=50)
    address: str | None = None
    city: str | None = Field(default=None, max_length=120)
    region: str | None = Field(default=None, max_length=120)
    phone: str | None = Field(default=None, max_length=30)
    website: str | None = Field(default=None, max_length=300)


class ActivityCreate(BaseModel):
    label: str = Field(min_length=2, max_length=300)
    sector: str | None = Field(default=None, max_length=120)


class ActivityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    label: str
    sector: str | None


class ReferenceCreate(BaseModel):
    title: str = Field(min_length=2, max_length=300)
    client_name: str | None = Field(default=None, max_length=300)
    year: int | None = None
    description: str | None = None
    amount: int | None = Field(default=None, ge=0)


class ReferenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    client_name: str | None
    year: int | None
    description: str | None
    amount: int | None


class CertificationCreate(BaseModel):
    name: str = Field(min_length=2, max_length=300)
    issuer: str | None = Field(default=None, max_length=200)
    reference_number: str | None = Field(default=None, max_length=100)
    issued_at: date | None = None
    expires_at: date | None = None


class CertificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    issuer: str | None
    reference_number: str | None
    issued_at: date | None
    expires_at: date | None


class MemberOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    role: str
    is_active: bool
    joined_at: datetime
    user_email: str | None = None
    user_name: str | None = None


class InviteMemberRequest(BaseModel):
    email: str
    role: Literal[
        "admin", "sales_manager", "tech_manager", "admin_manager", "consultant"
    ] = "consultant"


class InvitationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    role: str
    status: str
    expires_at: datetime


class InvitationCreated(BaseModel):
    invitation: InvitationOut
    # Only exposed in dev (LogEmailAdapter); real flow sends link by email
    accept_url: str | None = None


class AcceptInvitationRequest(BaseModel):
    token: str = Field(min_length=10, max_length=200)


class CompanyFullOut(BaseModel):
    """Aggregated company view: general info + profile + completeness."""

    company: dict
    profile: CompanyProfileOut | None
    profile_completeness: float
    activities: list[ActivityOut]
    references: list[ReferenceOut]
    certifications: list[CertificationOut]
