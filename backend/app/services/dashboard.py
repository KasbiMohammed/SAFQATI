import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.company import CompanyMember
from app.models.profile import (
    BusinessActivity,
    CompanyCertification,
    CompanyReference,
)
from app.models.tender import Tender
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

    now = datetime.now(UTC)
    week_ago = now - timedelta(days=7)
    from app.models.opportunity import Opportunity

    opp_by_status_rows = db.execute(
        select(Opportunity.status, func.count())
        .where(Opportunity.company_id == company_id)
        .group_by(Opportunity.status)
    ).all()
    opp_by_status = {s: c for s, c in opp_by_status_rows}
    tenders_total = db.scalar(
        select(func.count()).select_from(Tender).where(Tender.deleted_at.is_(None))
    ) or 0
    tenders_new = db.scalar(
        select(func.count())
        .select_from(Tender)
        .where(Tender.deleted_at.is_(None), Tender.first_seen_at >= week_ago)
    ) or 0
    deadlines_soon = db.scalar(
        select(func.count())
        .select_from(Tender)
        .where(
            Tender.deleted_at.is_(None),
            Tender.deadline.is_not(None),
            Tender.deadline >= now,
            Tender.deadline <= now + timedelta(days=14),
            Tender.status == "open",
        )
    ) or 0

    return {
        "profile_completeness": compute_profile_completeness(db, company_id),
        "members_count": members,
        "profile": {
            "activities_count": activities,
            "references_count": references,
            "certifications_count": certifications,
        },
        "tenders": {
            "total": tenders_total,
            "new": tenders_new,
            "matched": 0,  # matching engine arrives in Phase 4
            "deadlines_soon": deadlines_soon,
        },
        "opportunities": {
            "total": sum(opp_by_status.values()),
            "by_status": opp_by_status,
        },
    }
