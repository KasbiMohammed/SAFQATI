import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.notification import Notification
from app.models.opportunity import Opportunity
from app.models.tender import Tender
from app.permissions.deps import CompanyContext, get_current_user, require_permission
from app.models.user import User
from app.schemas.notification import NotificationOut, UnreadCountOut
from app.schemas.opportunity import (
    OpportunityCreate,
    OpportunityDetail,
    OpportunityListResponse,
    OpportunityOut,
    OpportunityUpdate,
)
from app.schemas.tender import TenderOut
from app.services import alerts as alerts_service
from app.services import opportunity as opportunity_service

router = APIRouter(tags=["pipeline"])


def _detail(db: Session, opp: Opportunity, user_id: uuid.UUID, company_id: uuid.UUID) -> OpportunityDetail:
    tender = db.get(Tender, opp.tender_id)
    out = OpportunityOut.model_validate(opp)
    t_out = TenderOut.model_validate(tender)
    # is_favorite flag like the tender endpoints
    from app.models.tender import TenderFavorite

    fav = db.scalar(
        select(TenderFavorite.id).where(
            TenderFavorite.user_id == user_id,
            TenderFavorite.company_id == company_id,
            TenderFavorite.tender_id == tender.id,
        )
    )
    t_out.is_favorite = fav is not None
    return OpportunityDetail(**out.model_dump(), tender=t_out)


# --- Opportunities ---

@router.get("/opportunities", response_model=OpportunityListResponse)
def list_opportunities(
    status_filter: str | None = Query(default=None, alias="status"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    ctx: CompanyContext = Depends(require_permission("opportunities:read")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows, total = opportunity_service.list_opportunities(
        db, ctx.company.id, status_filter=status_filter, page=page, page_size=page_size
    )
    pages = (total + page_size - 1) // page_size if total else 0
    return OpportunityListResponse(
        items=[_detail(db, opp, user.id, ctx.company.id) for opp, _ in rows],
        total=total,
        page=page,
        page_size=page_size,
        pages=pages,
    )


@router.post("/opportunities", response_model=OpportunityDetail, status_code=201)
def create_opportunity(
    payload: OpportunityCreate,
    ctx: CompanyContext = Depends(require_permission("opportunities:write")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    opp = opportunity_service.create_opportunity(
        db,
        company_id=ctx.company.id,
        user_id=user.id,
        tender_id=payload.tender_id,
        notes=payload.notes,
        amount=payload.amount,
    )
    return _detail(db, opp, user.id, ctx.company.id)


@router.get("/opportunities/{opportunity_id}", response_model=OpportunityDetail)
def get_opportunity(
    opportunity_id: uuid.UUID,
    ctx: CompanyContext = Depends(require_permission("opportunities:read")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    opp = db.scalar(
        select(Opportunity).where(
            Opportunity.id == opportunity_id, Opportunity.company_id == ctx.company.id
        )
    )
    if opp is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Opportunity not found")
    return _detail(db, opp, user.id, ctx.company.id)


@router.patch("/opportunities/{opportunity_id}", response_model=OpportunityDetail)
def update_opportunity(
    opportunity_id: uuid.UUID,
    payload: OpportunityUpdate,
    ctx: CompanyContext = Depends(require_permission("opportunities:write")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    opp = opportunity_service.update_opportunity(
        db,
        opportunity_id,
        ctx.company.id,
        status_value=payload.status,
        notes=payload.notes,
        amount=payload.amount,
    )
    return _detail(db, opp, user.id, ctx.company.id)


@router.delete("/opportunities/{opportunity_id}", status_code=204)
def delete_opportunity(
    opportunity_id: uuid.UUID,
    ctx: CompanyContext = Depends(require_permission("opportunities:delete")),
    db: Session = Depends(get_db),
):
    opportunity_service.delete_opportunity(db, opportunity_id, ctx.company.id)


# --- Notifications ---

@router.get("/notifications", response_model=list[NotificationOut])
def list_notifications(
    unread_only: bool = Query(default=False),
    limit: int = Query(50, ge=1, le=200),
    ctx: CompanyContext = Depends(require_permission("notifications:read")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Opportunistic deadline reminders for this company's favorites
    alerts_service.evaluate_deadline_reminders(db, ctx.company.id)

    stmt = select(Notification).where(
        Notification.user_id == user.id, Notification.company_id == ctx.company.id
    )
    if unread_only:
        stmt = stmt.where(Notification.read_at.is_(None))
    stmt = stmt.order_by(Notification.created_at.desc()).limit(limit)
    return list(db.scalars(stmt).all())


@router.get("/notifications/unread-count", response_model=UnreadCountOut)
def unread_count(
    ctx: CompanyContext = Depends(require_permission("notifications:read")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    count = db.scalar(
        select(func.count())
        .select_from(Notification)
        .where(
            Notification.user_id == user.id,
            Notification.company_id == ctx.company.id,
            Notification.read_at.is_(None),
        )
    ) or 0
    return UnreadCountOut(unread=count)


@router.post("/notifications/{notification_id}/read", status_code=204)
def mark_read(
    notification_id: uuid.UUID,
    ctx: CompanyContext = Depends(require_permission("notifications:read")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    n = db.scalar(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.user_id == user.id,
            Notification.company_id == ctx.company.id,
        )
    )
    if n is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Notification not found")
    if n.read_at is None:
        from datetime import UTC, datetime

        n.read_at = datetime.now(UTC)
        db.commit()


@router.post("/notifications/read-all", status_code=204)
def mark_all_read(
    ctx: CompanyContext = Depends(require_permission("notifications:read")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from datetime import UTC, datetime

    db.execute(
        update(Notification)
        .where(
            Notification.user_id == user.id,
            Notification.company_id == ctx.company.id,
            Notification.read_at.is_(None),
        )
        .values(read_at=datetime.now(UTC))
    )
    db.commit()
