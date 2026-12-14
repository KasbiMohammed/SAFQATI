import uuid

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import generate_token, hash_token, token_expiry, utcnow
from app.integrations.email import get_email_adapter
from app.models.company import Company, CompanyMember, MemberRole
from app.models.profile import (
    BusinessActivity,
    CompanyCertification,
    CompanyInvitation,
    CompanyProfile,
    CompanyReference,
    InvitationStatus,
)
from app.models.user import User
from app.permissions.deps import CompanyContext
from app.permissions.roles import member_can_manage_members
from app.schemas.company import (
    AcceptInvitationRequest,
    ActivityCreate,
    CertificationCreate as CertificationCreateSchema,
    CompanyGeneralUpdate,
    CompanyProfileUpdate,
    InviteMemberRequest,
    ReferenceCreate as ReferenceCreateSchema,
)

# ---------------------------------------------------------------------------
# Profile completeness (section 7: show completeness + effect on matching)
# ---------------------------------------------------------------------------

def compute_profile_completeness(db: Session, company_id: uuid.UUID) -> float:
    company = db.get(Company, company_id)
    profile = db.scalar(
        select(CompanyProfile).where(CompanyProfile.company_id == company_id)
    )
    activities_count = db.scalar(
        select(func.count()).select_from(BusinessActivity).where(
            BusinessActivity.company_id == company_id
        )
    ) or 0
    refs_count = db.scalar(
        select(func.count()).select_from(CompanyReference).where(
            CompanyReference.company_id == company_id
        )
    ) or 0
    certs_count = db.scalar(
        select(func.count()).select_from(CompanyCertification).where(
            CompanyCertification.company_id == company_id
        )
    ) or 0

    checks = [
        # General (weight 30%)
        bool(company and company.legal_form),
        bool(company and company.ice),
        bool(company and company.rc),
        bool(company and company.city and company.region),
        bool(company and company.phone),
        # Commercial (weight 40%)
        bool(profile and profile.sectors),
        activities_count > 0,
        bool(profile and profile.geographic_zones),
        bool(profile and profile.tender_types),
        bool(profile and profile.amount_min and profile.amount_max),
        # Technical / financial (weight 30%)
        bool(profile and profile.presentation),
        refs_count > 0,
        certs_count > 0,
        bool(profile and profile.staff_count),
        bool(profile and profile.declared_revenue),
        bool(profile and profile.means_description),
    ]
    if not checks:
        return 0.0
    return round(100.0 * sum(checks) / len(checks), 1)


def get_or_create_profile(db: Session, company_id: uuid.UUID) -> CompanyProfile:
    profile = db.scalar(
        select(CompanyProfile).where(CompanyProfile.company_id == company_id)
    )
    if profile is None:
        profile = CompanyProfile(company_id=company_id)
        db.add(profile)
        db.commit()
        db.refresh(profile)
    return profile


def update_profile(
    db: Session, ctx: CompanyContext, payload: CompanyProfileUpdate
) -> CompanyProfile:
    profile = get_or_create_profile(db, ctx.company.id)
    data = payload.model_dump(exclude_unset=True)
    for field, value in data.items():
        setattr(profile, field, value)
    db.commit()
    db.refresh(profile)
    return profile


def update_company_general(
    db: Session, ctx: CompanyContext, payload: CompanyGeneralUpdate
) -> Company:
    data = payload.model_dump(exclude_unset=True)
    for field, value in data.items():
        setattr(ctx.company, field, value)
    db.commit()
    db.refresh(ctx.company)
    return ctx.company


# ---------------------------------------------------------------------------
# Sub-resources: activities / references / certifications
# ---------------------------------------------------------------------------

def _add(db: Session, obj) -> object:
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


def add_activity(db: Session, company_id: uuid.UUID, payload: ActivityCreate) -> BusinessActivity:
    return _add(  # type: ignore[return-value]
        db, BusinessActivity(company_id=company_id, **payload.model_dump())
    )


def list_activities(db: Session, company_id: uuid.UUID) -> list[BusinessActivity]:
    return list(
        db.scalars(
            select(BusinessActivity)
            .where(BusinessActivity.company_id == company_id)
            .order_by(BusinessActivity.created_at.desc())
        )
    )


def delete_activity(db: Session, company_id: uuid.UUID, activity_id: uuid.UUID) -> None:
    obj = db.scalar(
        select(BusinessActivity).where(
            BusinessActivity.id == activity_id,
            BusinessActivity.company_id == company_id,
        )
    )
    if obj is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Activity not found")
    db.delete(obj)
    db.commit()


def add_reference(db: Session, company_id: uuid.UUID, payload: ReferenceCreateSchema) -> CompanyReference:
    return _add(  # type: ignore[return-value]
        db, CompanyReference(company_id=company_id, **payload.model_dump())
    )


def list_references(db: Session, company_id: uuid.UUID) -> list[CompanyReference]:
    return list(
        db.scalars(
            select(CompanyReference)
            .where(CompanyReference.company_id == company_id)
            .order_by(CompanyReference.created_at.desc())
        )
    )


def delete_reference(db: Session, company_id: uuid.UUID, ref_id: uuid.UUID) -> None:
    obj = db.scalar(
        select(CompanyReference).where(
            CompanyReference.id == ref_id,
            CompanyReference.company_id == company_id,
        )
    )
    if obj is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Reference not found")
    db.delete(obj)
    db.commit()


def add_certification(
    db: Session, company_id: uuid.UUID, payload: CertificationCreateSchema
) -> CompanyCertification:
    return _add(  # type: ignore[return-value]
        db, CompanyCertification(company_id=company_id, **payload.model_dump())
    )


def list_certifications(db: Session, company_id: uuid.UUID) -> list[CompanyCertification]:
    return list(
        db.scalars(
            select(CompanyCertification)
            .where(CompanyCertification.company_id == company_id)
            .order_by(CompanyCertification.created_at.desc())
        )
    )


def delete_certification(db: Session, company_id: uuid.UUID, cert_id: uuid.UUID) -> None:
    obj = db.scalar(
        select(CompanyCertification).where(
            CompanyCertification.id == cert_id,
            CompanyCertification.company_id == company_id,
        )
    )
    if obj is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Certification not found")
    db.delete(obj)
    db.commit()


# ---------------------------------------------------------------------------
# Members & invitations
# ---------------------------------------------------------------------------

def list_members(db: Session, company_id: uuid.UUID) -> list[dict]:
    rows = db.execute(
        select(CompanyMember, User.email, User.full_name)
        .join(User, User.id == CompanyMember.user_id)
        .where(CompanyMember.company_id == company_id)
        .order_by(CompanyMember.joined_at)
    ).all()
    return [
        {
            "id": m.id,
            "user_id": m.user_id,
            "role": m.role.value,
            "is_active": m.is_active,
            "joined_at": m.joined_at,
            "user_email": email,
            "user_name": name,
        }
        for m, email, name in rows
    ]


def update_member_role(
    db: Session, ctx: CompanyContext, member_id: uuid.UUID, role: str
) -> CompanyMember:
    target = db.scalar(
        select(CompanyMember).where(
            CompanyMember.id == member_id,
            CompanyMember.company_id == ctx.company.id,
        )
    )
    if target is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Member not found")
    if target.id == ctx.member.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Cannot change your own role")
    try:
        target.role = MemberRole(role)
    except ValueError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Invalid role")
    db.commit()
    db.refresh(target)
    return target


def remove_member(db: Session, ctx: CompanyContext, member_id: uuid.UUID) -> None:
    target = db.scalar(
        select(CompanyMember).where(
            CompanyMember.id == member_id,
            CompanyMember.company_id == ctx.company.id,
        )
    )
    if target is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Member not found")
    if target.id == ctx.member.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Cannot remove yourself")
    # Prevent removing the last owner
    if target.role == MemberRole.OWNER:
        owners = db.scalar(
            select(func.count())
            .select_from(CompanyMember)
            .where(
                CompanyMember.company_id == ctx.company.id,
                CompanyMember.role == MemberRole.OWNER,
                CompanyMember.is_active.is_(True),
            )
        )
        if owners == 1:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, "Cannot remove the last owner"
            )
    target.is_active = False
    db.commit()


def invite_member(
    db: Session, ctx: CompanyContext, payload: InviteMemberRequest
) -> tuple[CompanyInvitation, str]:
    if not member_can_manage_members(ctx.role):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient permissions")

    email = payload.email.lower()
    existing_user = db.scalar(select(User).where(User.email == email))
    if existing_user:
        already = db.scalar(
            select(CompanyMember).where(
                CompanyMember.company_id == ctx.company.id,
                CompanyMember.user_id == existing_user.id,
                CompanyMember.is_active.is_(True),
            )
        )
        if already:
            raise HTTPException(status.HTTP_409_CONFLICT, "User already a member")

    pending = db.scalar(
        select(CompanyInvitation).where(
            CompanyInvitation.company_id == ctx.company.id,
            CompanyInvitation.email == email,
            CompanyInvitation.status == InvitationStatus.PENDING,
        )
    )
    if pending:
        raise HTTPException(status.HTTP_409_CONFLICT, "Invitation already pending")

    token = generate_token()
    invitation = CompanyInvitation(
        company_id=ctx.company.id,
        email=email,
        role=payload.role,
        token_hash=hash_token(token),
        invited_by_id=ctx.member.user_id,
        expires_at=token_expiry(60 * 24 * 7),  # 7 days
    )
    db.add(invitation)
    db.commit()
    db.refresh(invitation)

    accept_url = (
        f"{get_settings().app_base_url}/invite?token={token}"
    )
    company_name = ctx.company.name
    get_email_adapter().send(
        to=email,
        subject=f"Safqati - Invitation à rejoindre {company_name}",
        body=(
            f"Vous êtes invité à rejoindre {company_name} sur Safqati "
            f"avec le rôle « {payload.role} ».\n\n"
            f"Acceptez l'invitation : {accept_url}\n\n"
            "Ce lien expire dans 7 jours."
        ),
    )
    return invitation, accept_url


def list_invitations(db: Session, company_id: uuid.UUID) -> list[CompanyInvitation]:
    return list(
        db.scalars(
            select(CompanyInvitation)
            .where(
                CompanyInvitation.company_id == company_id,
                CompanyInvitation.status == InvitationStatus.PENDING,
            )
            .order_by(CompanyInvitation.created_at.desc())
        )
    )


def revoke_invitation(db: Session, ctx: CompanyContext, invitation_id: uuid.UUID) -> None:
    inv = db.scalar(
        select(CompanyInvitation).where(
            CompanyInvitation.id == invitation_id,
            CompanyInvitation.company_id == ctx.company.id,
        )
    )
    if inv is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Invitation not found")
    inv.status = InvitationStatus.REVOKED
    db.commit()


def accept_invitation(
    db: Session, user: User, payload: AcceptInvitationRequest
) -> Company:
    """Accept an invitation: user must be logged in with the invited email."""
    inv = db.scalar(
        select(CompanyInvitation).where(
            CompanyInvitation.token_hash == hash_token(payload.token)
        )
    )
    if inv is None or inv.status != InvitationStatus.PENDING or inv.expires_at <= utcnow():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid or expired invitation")
    if inv.email != user.email.lower():
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "This invitation was sent to a different email address",
        )

    # If user already has a membership, keep the first one (MVP: single company)
    existing = db.scalar(
        select(CompanyMember).where(
            CompanyMember.user_id == user.id, CompanyMember.is_active.is_(True)
        )
    )
    if existing is not None:
        inv.status = InvitationStatus.ACCEPTED
        inv.accepted_at = utcnow()
        db.commit()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "You already belong to a company",
        )

    member = CompanyMember(
        company_id=inv.company_id,
        user_id=user.id,
        role=MemberRole(inv.role),
    )
    inv.status = InvitationStatus.ACCEPTED
    inv.accepted_at = utcnow()
    db.add(member)
    db.commit()

    company = db.get(Company, inv.company_id)
    return company  # type: ignore[return-value]


def get_invitation_preview(db: Session, token: str) -> dict:
    """Public preview of an invitation (company name, role, email masked)."""
    inv = db.scalar(
        select(CompanyInvitation).where(
            CompanyInvitation.token_hash == hash_token(token)
        )
    )
    if inv is None or inv.status != InvitationStatus.PENDING or inv.expires_at <= utcnow():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid or expired invitation")
    company = db.get(Company, inv.company_id)
    local, _, domain = inv.email.partition("@")
    masked = f"{local[:2]}***@{domain}"
    return {
        "company_name": company.name if company else None,
        "role": inv.role,
        "email_masked": masked,
    }
