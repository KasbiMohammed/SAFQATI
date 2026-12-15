"""Opportunity pipeline: track tenders the company is pursuing (Phase 5)."""

import uuid
from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.opportunity import Opportunity, OpportunityStatus
from app.models.tender import Tender

CLOSED_STATUSES = {OpportunityStatus.WON, OpportunityStatus.LOST, OpportunityStatus.ABANDONED}


def list_opportunities(
    db: Session,
    company_id: uuid.UUID,
    *,
    status_filter: str | None = None,
    page: int = 1,
    page_size: int = 20,
):
    stmt = (
        select(Opportunity, Tender)
        .join(Tender, Tender.id == Opportunity.tender_id)
        .where(Opportunity.company_id == company_id, Tender.deleted_at.is_(None))
    )
    if status_filter:
        stmt = stmt.where(Opportunity.status == status_filter)
    total = db.scalar(
        select(func.count()).select_from(stmt.with_only_columns(Opportunity.id).subquery())
    ) or 0
    stmt = stmt.order_by(Opportunity.updated_at.desc()).offset((page - 1) * page_size).limit(page_size)
    return list(db.execute(stmt).all()), total


def create_opportunity(
    db: Session,
    *,
    company_id: uuid.UUID,
    user_id: uuid.UUID,
    tender_id: uuid.UUID,
    notes: str | None = None,
    amount: int | None = None,
) -> Opportunity:
    tender = db.get(Tender, tender_id)
    if tender is None or tender.deleted_at is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tender not found")
    existing = db.scalar(
        select(Opportunity).where(
            Opportunity.company_id == company_id, Opportunity.tender_id == tender_id
        )
    )
    if existing is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "This tender is already tracked")
    opp = Opportunity(
        company_id=company_id,
        tender_id=tender_id,
        created_by_id=user_id,
        notes=notes,
        amount=amount,
    )
    db.add(opp)
    db.commit()
    db.refresh(opp)
    return opp


def update_opportunity(
    db: Session,
    opportunity_id: uuid.UUID,
    company_id: uuid.UUID,
    *,
    status_value: str | None = None,
    notes: str | None = None,
    amount: int | None = None,
) -> Opportunity:
    opp = db.scalar(
        select(Opportunity).where(
            Opportunity.id == opportunity_id, Opportunity.company_id == company_id
        )
    )
    if opp is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Opportunity not found")

    if status_value is not None:
        try:
            new_status = OpportunityStatus(status_value).value
        except ValueError:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Invalid status")
        if new_status != opp.status:
            opp.status = new_status
            opp.closed_at = (
                datetime.now(UTC) if new_status in {s.value for s in CLOSED_STATUSES} else None
            )
    if notes is not None:
        opp.notes = notes
    if amount is not None:
        opp.amount = amount
    db.commit()
    db.refresh(opp)
    return opp


def delete_opportunity(db: Session, opportunity_id: uuid.UUID, company_id: uuid.UUID) -> None:
    opp = db.scalar(
        select(Opportunity).where(
            Opportunity.id == opportunity_id, Opportunity.company_id == company_id
        )
    )
    if opp is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Opportunity not found")
    db.delete(opp)
    db.commit()
