import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.user import User
from app.permissions.deps import (
    CompanyContext,
    get_current_company_context,
    get_current_user,
    require_permission,
)
from app.schemas.company import (
    AcceptInvitationRequest,
    ActivityCreate,
    ActivityOut,
    CertificationCreate,
    CertificationOut,
    CompanyFullOut,
    CompanyGeneralUpdate,
    CompanyProfileOut,
    CompanyProfileUpdate,
    InvitationCreated,
    InvitationOut,
    InviteMemberRequest,
    MemberOut,
    ReferenceCreate,
    ReferenceOut,
)
from app.schemas.auth import CompanyOut
from app.services import company as company_service

router = APIRouter(prefix="/companies", tags=["companies"])


def _full_out(db: Session, ctx: CompanyContext) -> CompanyFullOut:
    company = ctx.company
    profile = company_service.get_or_create_profile(db, company.id)
    return CompanyFullOut(
        company={
            "id": str(company.id),
            "name": company.name,
            "legal_form": company.legal_form,
            "company_type": company.company_type.value,
            "ice": company.ice,
            "tax_id": company.tax_id,
            "rc": company.rc,
            "address": company.address,
            "city": company.city,
            "region": company.region,
            "phone": company.phone,
            "website": company.website,
            "logo_url": company.logo_url,
        },
        profile=CompanyProfileOut.model_validate(profile) if profile else None,
        profile_completeness=company_service.compute_profile_completeness(db, company.id),
        activities=[ActivityOut.model_validate(a) for a in company_service.list_activities(db, company.id)],
        references=[ReferenceOut.model_validate(r) for r in company_service.list_references(db, company.id)],
        certifications=[CertificationOut.model_validate(c) for c in company_service.list_certifications(db, company.id)],
    )


@router.get("/me", response_model=CompanyFullOut)
def get_my_company(
    ctx: CompanyContext = Depends(require_permission("company:read")),
    db: Session = Depends(get_db),
):
    return _full_out(db, ctx)


@router.patch("/me/general", response_model=CompanyOut)
def update_general(
    payload: CompanyGeneralUpdate,
    ctx: CompanyContext = Depends(require_permission("company:update")),
    db: Session = Depends(get_db),
):
    company = company_service.update_company_general(db, ctx, payload)
    return CompanyOut.model_validate(company)


@router.get("/me/profile", response_model=CompanyProfileOut | None)
def get_profile(
    ctx: CompanyContext = Depends(require_permission("profile:read")),
    db: Session = Depends(get_db),
):
    profile = company_service.get_or_create_profile(db, ctx.company.id)
    return CompanyProfileOut.model_validate(profile)


@router.patch("/me/profile", response_model=CompanyProfileOut)
def update_profile(
    payload: CompanyProfileUpdate,
    ctx: CompanyContext = Depends(require_permission("profile:update")),
    db: Session = Depends(get_db),
):
    profile = company_service.update_profile(db, ctx, payload)
    return CompanyProfileOut.model_validate(profile)


# --- Activities ---

@router.get("/me/activities", response_model=list[ActivityOut])
def list_activities(
    ctx: CompanyContext = Depends(require_permission("profile:read")),
    db: Session = Depends(get_db),
):
    return company_service.list_activities(db, ctx.company.id)


@router.post("/me/activities", response_model=ActivityOut, status_code=201)
def add_activity(
    payload: ActivityCreate,
    ctx: CompanyContext = Depends(require_permission("profile:update")),
    db: Session = Depends(get_db),
):
    return company_service.add_activity(db, ctx.company.id, payload)


@router.delete("/me/activities/{activity_id}", status_code=204)
def delete_activity(
    activity_id: uuid.UUID,
    ctx: CompanyContext = Depends(require_permission("profile:update")),
    db: Session = Depends(get_db),
):
    company_service.delete_activity(db, ctx.company.id, activity_id)


# --- References ---

@router.get("/me/references", response_model=list[ReferenceOut])
def list_references(
    ctx: CompanyContext = Depends(require_permission("profile:read")),
    db: Session = Depends(get_db),
):
    return company_service.list_references(db, ctx.company.id)


@router.post("/me/references", response_model=ReferenceOut, status_code=201)
def add_reference(
    payload: ReferenceCreate,
    ctx: CompanyContext = Depends(require_permission("profile:update")),
    db: Session = Depends(get_db),
):
    return company_service.add_reference(db, ctx.company.id, payload)


@router.delete("/me/references/{ref_id}", status_code=204)
def delete_reference(
    ref_id: uuid.UUID,
    ctx: CompanyContext = Depends(require_permission("profile:update")),
    db: Session = Depends(get_db),
):
    company_service.delete_reference(db, ctx.company.id, ref_id)


# --- Certifications ---

@router.get("/me/certifications", response_model=list[CertificationOut])
def list_certifications(
    ctx: CompanyContext = Depends(require_permission("profile:read")),
    db: Session = Depends(get_db),
):
    return company_service.list_certifications(db, ctx.company.id)


@router.post("/me/certifications", response_model=CertificationOut, status_code=201)
def add_certification(
    payload: CertificationCreate,
    ctx: CompanyContext = Depends(require_permission("profile:update")),
    db: Session = Depends(get_db),
):
    return company_service.add_certification(db, ctx.company.id, payload)


@router.delete("/me/certifications/{cert_id}", status_code=204)
def delete_certification(
    cert_id: uuid.UUID,
    ctx: CompanyContext = Depends(require_permission("profile:update")),
    db: Session = Depends(get_db),
):
    company_service.delete_certification(db, ctx.company.id, cert_id)


# --- Members ---

@router.get("/me/members", response_model=list[MemberOut])
def list_members(
    ctx: CompanyContext = Depends(require_permission("members:read")),
    db: Session = Depends(get_db),
):
    return company_service.list_members(db, ctx.company.id)


@router.patch("/me/members/{member_id}/role", response_model=MemberOut)
def update_member_role(
    member_id: uuid.UUID,
    role: str = Query(..., pattern="^(admin|sales_manager|tech_manager|admin_manager|consultant)$"),
    ctx: CompanyContext = Depends(require_permission("members:manage")),
    db: Session = Depends(get_db),
):
    member = company_service.update_member_role(db, ctx, member_id, role)
    members = {m["id"]: m for m in company_service.list_members(db, ctx.company.id)}
    return MemberOut(**members[member.id])


@router.delete("/me/members/{member_id}", status_code=204)
def remove_member(
    member_id: uuid.UUID,
    ctx: CompanyContext = Depends(require_permission("members:manage")),
    db: Session = Depends(get_db),
):
    company_service.remove_member(db, ctx, member_id)


# --- Invitations ---

@router.get("/me/invitations", response_model=list[InvitationOut])
def list_invitations(
    ctx: CompanyContext = Depends(require_permission("members:read")),
    db: Session = Depends(get_db),
):
    return company_service.list_invitations(db, ctx.company.id)


@router.post("/me/invitations", response_model=InvitationCreated, status_code=201)
def invite_member(
    payload: InviteMemberRequest,
    ctx: CompanyContext = Depends(require_permission("members:manage")),
    db: Session = Depends(get_db),
):
    invitation, accept_url = company_service.invite_member(db, ctx, payload)
    # accept_url is only meaningful in dev (LogEmailAdapter); kept for tests/dev
    return InvitationCreated(
        invitation=InvitationOut.model_validate(invitation), accept_url=accept_url
    )


@router.delete("/me/invitations/{invitation_id}", status_code=204)
def revoke_invitation(
    invitation_id: uuid.UUID,
    ctx: CompanyContext = Depends(require_permission("members:manage")),
    db: Session = Depends(get_db),
):
    company_service.revoke_invitation(db, ctx, invitation_id)


@router.post("/invitations/accept", response_model=CompanyOut)
def accept_invitation(
    payload: AcceptInvitationRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    company = company_service.accept_invitation(db, user, payload)
    return CompanyOut.model_validate(company)


@router.get("/invitations/preview/{token}")
def invitation_preview(token: str, db: Session = Depends(get_db)):
    return company_service.get_invitation_preview(db, token)
