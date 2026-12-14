import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.company import CompanyMember
from app.models.profile import (
    BusinessActivity,
    CompanyCertification,
    CompanyReference,
)
from app.services.company import compute_profile_completeness


def dashboard_summary(db: Session, company_id: uuid.UUID) -> dict:
    """Dashboard KPIs computed from real DB data only (section 8).

    Domains not yet implemented (tenders, opportunities — Phase 3/5) return
    explicit zeros so the UI can render honest empty states.
    """
    members = db.scalar(
        select(func.count())
        .select_from(CompanyMember)
        .where(CompanyMember.company_id == company_id, CompanyMember.is_active.is_(True))
    ) or 0
    activities = db.scalar(
        select(func.count())
        .select_from(BusinessActivity)
        .where(BusinessActivity.company_id == company_id)
    ) or 0
    references = db.scalar(
        select(func.count())
        .select_from(CompanyReference)
        .where(CompanyReference.company_id == company_id)
    ) or 0
    certifications = db.scalar(
        select(func.count())
        .select_from(CompanyCertification)
        .where(CompanyCertification.company_id == company_id)
    ) or 0

    return {
        "profile_completeness": compute_profile_completeness(db, company_id),
        "members_count": members,
        "profile": {
            "activities_count": activities,
            "references_count": references,
            "certifications_count": certifications,
        },
        # Phase 3/5 domains — real zeros until tables exist
        "tenders": {
            "total": 0,
            "new": 0,
            "matched": 0,
            "deadlines_soon": 0,
        },
        "opportunities": {
            "total": 0,
            "by_status": {},
        },
    }
