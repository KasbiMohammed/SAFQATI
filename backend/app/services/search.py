"""Tender search: structured filters + full-text (section 10).

Exact/keyword matching first; semantic (pgvector) layer arrives in Phase 4
and will complement, never replace, this query.
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy import String, and_, cast, func, or_, select
from sqlalchemy.orm import Session

from app.models.tender import Tender, TenderFavorite

MAX_PAGE_SIZE = 100


def build_tender_query(
    db: Session,
    *,
    q: str | None = None,
    reference: str | None = None,
    buyer: str | None = None,
    region: str | None = None,
    city: str | None = None,
    nature: str | None = None,
    procedure_type: str | None = None,
    status: str | None = None,
    published_from: str | None = None,
    published_to: str | None = None,
    deadline_from: str | None = None,
    deadline_to: str | None = None,
    amount_min: int | None = None,
    amount_max: int | None = None,
    exclude_keywords: str | None = None,
    favorites_only: bool = False,
    user_id: uuid.UUID | None = None,
    company_id: uuid.UUID | None = None,
    include_demo: bool = True,
):
    stmt = select(Tender).where(Tender.deleted_at.is_(None))

    if not include_demo:
        stmt = stmt.where(Tender.is_demo.is_(False))

    if q:
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Tender.object.ilike(pattern),
                Tender.buyer_name.ilike(pattern),
                Tender.reference.ilike(pattern),
                Tender.execution_location.ilike(pattern),
            )
        )
    if reference:
        stmt = stmt.where(Tender.reference.ilike(f"%{reference}%"))
    if buyer:
        stmt = stmt.where(Tender.buyer_name.ilike(f"%{buyer}%"))
    if region:
        stmt = stmt.where(Tender.region.ilike(f"%{region}%"))
    if city:
        stmt = stmt.where(Tender.city.ilike(f"%{city}%"))
    if nature:
        stmt = stmt.where(Tender.nature.ilike(f"%{nature}%"))
    if procedure_type:
        stmt = stmt.where(Tender.procedure_type == procedure_type)
    if status:
        stmt = stmt.where(Tender.status == status)

    def _dt(value: str | None) -> datetime | None:
        if not value:
            return None
        try:
            return datetime.fromisoformat(value).replace(tzinfo=UTC)
        except ValueError:
            return None

    def _d(value: str | None):
        if not value:
            return None
        try:
            return datetime.fromisoformat(value).date()
        except ValueError:
            return None

    if published_from:
        stmt = stmt.where(Tender.publication_date >= _d(published_from))
    if published_to:
        stmt = stmt.where(Tender.publication_date <= _d(published_to))
    if deadline_from:
        stmt = stmt.where(Tender.deadline >= _dt(deadline_from))
    if deadline_to:
        stmt = stmt.where(Tender.deadline <= _dt(deadline_to))
    if amount_min is not None:
        stmt = stmt.where(Tender.estimated_amount >= amount_min)
    if amount_max is not None:
        stmt = stmt.where(Tender.estimated_amount <= amount_max)

    if exclude_keywords:
        for kw in exclude_keywords.split(","):
            kw = kw.strip()
            if kw:
                stmt = stmt.where(
                    ~or_(
                        Tender.object.ilike(f"%{kw}%"),
                        Tender.buyer_name.ilike(f"%{kw}%"),
                    )
                )

    if favorites_only and user_id and company_id:
        stmt = stmt.join(
            TenderFavorite,
            and_(
                TenderFavorite.tender_id == Tender.id,
                TenderFavorite.user_id == user_id,
                TenderFavorite.company_id == company_id,
            ),
        )

    return stmt


def search_tenders(
    db: Session,
    *,
    page: int = 1,
    page_size: int = 20,
    sort: str = "deadline_asc",
    **filters,
) -> tuple[list[Tender], int]:
    page = max(1, page)
    page_size = min(MAX_PAGE_SIZE, max(1, page_size))

    stmt = build_tender_query(db, **filters)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0

    sort_map = {
        "deadline_asc": Tender.deadline.asc().nullslast(),
        "deadline_desc": Tender.deadline.desc().nullslast(),
        "publication_desc": Tender.publication_date.desc().nullslast(),
        "publication_asc": Tender.publication_date.asc().nullslast(),
        "amount_desc": Tender.estimated_amount.desc().nullslast(),
        "amount_asc": Tender.estimated_amount.asc().nullslast(),
        "object_asc": Tender.object.asc(),
        "newest": Tender.first_seen_at.desc(),
    }
    order = sort_map.get(sort, sort_map["deadline_asc"])
    stmt = stmt.order_by(order).offset((page - 1) * page_size).limit(page_size)

    return list(db.scalars(stmt)), total


def record_search_history(
    db: Session, user_id: uuid.UUID, company_id: uuid.UUID, filters: dict, results_count: int
) -> None:
    from app.models.tender import SearchHistory

    db.add(
        SearchHistory(
            user_id=user_id,
            company_id=company_id,
            query=filters,
            results_count=results_count,
        )
    )
    db.commit()
