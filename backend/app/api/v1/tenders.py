import csv
import io
import uuid
from datetime import UTC, datetime

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.limiter import limiter
from app.models.tender import (
    SavedSearch,
    SearchHistory,
    Tender,
    TenderFavorite,
    TenderHistory,
    TenderSource,
)
from app.permissions.deps import (
    CompanyContext,
    get_current_company_context,
    get_current_user,
    require_permission,
)
from app.models.user import User
from app.schemas.tender import (
    ImportResult,
    SavedSearchCreate,
    SavedSearchOut,
    SavedSearchUpdate,
    TenderDetail,
    TenderListResponse,
    TenderOut,
    TenderSearchParams,
    TenderSourceOut,
)
from app.services import alerts as alerts_service
from app.services import search as search_service
from app.services import tender as tender_service

router = APIRouter(tags=["tenders"])


def _favorite_ids(db: Session, user_id: uuid.UUID, company_id: uuid.UUID, tender_ids: list[uuid.UUID]) -> set:
    if not tender_ids:
        return set()
    rows = db.scalars(
        select(TenderFavorite.tender_id).where(
            TenderFavorite.user_id == user_id,
            TenderFavorite.company_id == company_id,
            TenderFavorite.tender_id.in_(tender_ids),
        )
    ).all()
    return set(rows)


def _to_out(t: Tender, fav_ids: set) -> TenderOut:
    data = TenderOut.model_validate(t)
    data.is_favorite = t.id in fav_ids
    return data


@router.get("/tenders", response_model=TenderListResponse)
def search_tenders(
    params: TenderSearchParams = Depends(),
    ctx: CompanyContext = Depends(require_permission("tenders:read")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    filters = params.model_dump(exclude={"page", "page_size", "sort"})
    items, total = search_service.search_tenders(
        db, page=params.page, page_size=params.page_size, sort=params.sort, **filters
    )
    fav_ids = _favorite_ids(db, user.id, ctx.company.id, [t.id for t in items])

    search_service.record_search_history(
        db, user.id, ctx.company.id, filters, total
    )

    pages = (total + params.page_size - 1) // params.page_size if total else 0
    return TenderListResponse(
        items=[_to_out(t, fav_ids) for t in items],
        total=total,
        page=params.page,
        page_size=params.page_size,
        pages=pages,
    )


@router.get("/tenders/favorites", response_model=TenderListResponse)
def favorites(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    sort: str = Query("deadline_asc"),
    ctx: CompanyContext = Depends(require_permission("tenders:read")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items, total = search_service.search_tenders(
        db,
        page=page,
        page_size=page_size,
        sort=sort,
        favorites_only=True,
        user_id=user.id,
        company_id=ctx.company.id,
    )
    fav_ids = {t.id for t in items}
    pages = (total + page_size - 1) // page_size if total else 0
    return TenderListResponse(
        items=[_to_out(t, fav_ids) for t in items],
        total=total,
        page=page,
        page_size=page_size,
        pages=pages,
    )


@router.get("/tenders/{tender_id}", response_model=TenderDetail)
def get_tender(
    tender_id: uuid.UUID,
    ctx: CompanyContext = Depends(require_permission("tenders:read")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tender = db.get(Tender, tender_id)
    if tender is None or tender.deleted_at is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tender not found")
    fav_ids = _favorite_ids(db, user.id, ctx.company.id, [tender.id])
    out = _to_out(tender, fav_ids)
    history = db.scalars(
        select(TenderHistory)
        .where(TenderHistory.tender_id == tender.id)
        .order_by(TenderHistory.detected_at.desc())
        .limit(20)
    ).all()
    detail = TenderDetail.model_validate(out)
    detail.history = [
        {"changes": h.changes, "detected_at": h.detected_at.isoformat(), "source": h.source}
        for h in history
    ]
    return detail


@router.post("/tenders/{tender_id}/favorite", status_code=201)
def add_favorite(
    tender_id: uuid.UUID,
    ctx: CompanyContext = Depends(require_permission("tenders:read")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tender = db.get(Tender, tender_id)
    if tender is None or tender.deleted_at is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tender not found")
    existing = db.scalar(
        select(TenderFavorite).where(
            TenderFavorite.user_id == user.id,
            TenderFavorite.tender_id == tender_id,
        )
    )
    if existing is None:
        db.add(
            TenderFavorite(
                user_id=user.id, company_id=ctx.company.id, tender_id=tender_id
            )
        )
        db.commit()
    return {"detail": "added"}


@router.delete("/tenders/{tender_id}/favorite", status_code=204)
def remove_favorite(
    tender_id: uuid.UUID,
    ctx: CompanyContext = Depends(require_permission("tenders:read")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    fav = db.scalar(
        select(TenderFavorite).where(
            TenderFavorite.user_id == user.id,
            TenderFavorite.tender_id == tender_id,
        )
    )
    if fav:
        db.delete(fav)
        db.commit()


# --- Import (manual source, section 9.1 fallback) ---

class ImportJsonBody(BaseModel):
    rows: list[dict]


def _run_import(db: Session, parsed_rows: list[dict]) -> ImportResult:
    if len(parsed_rows) > 5000:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Too many rows (max 5000)")
    if not parsed_rows:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "No rows provided")

    source = tender_service.get_or_create_manual_source(db)
    stats, created_tenders = tender_service.import_rows(db, parsed_rows, source_id=source.id)
    source.tenders_imported = (source.tenders_imported or 0) + stats["created"]
    source.last_sync_at = datetime.now(UTC)
    source.last_sync_status = "ok" if stats["errors"] == 0 else "partial"
    db.commit()
    # Refresh created tenders so alerts see committed ids/dates
    for t in created_tenders:
        db.refresh(t)
    alerts_service.dispatch_import_alerts(db, created_tenders)
    return ImportResult(**stats)


@router.post("/tenders/import", response_model=ImportResult)
@limiter.limit("30/minute")
def import_tenders_json(
    request: Request,
    body: ImportJsonBody,
    ctx: CompanyContext = Depends(require_permission("tenders:import")),
    db: Session = Depends(get_db),
):
    """JSON import: {"rows": [{...}, ...]} (max 5000 rows)."""
    return _run_import(db, body.rows)


@router.post("/tenders/import-file", response_model=ImportResult)
@limiter.limit("10/minute")
async def import_tenders_csv(
    request: Request,
    file: UploadFile = File(...),
    ctx: CompanyContext = Depends(require_permission("tenders:import")),
    db: Session = Depends(get_db),
):
    """CSV import (multipart, ';' or ',' delimiter, UTF-8)."""
    content = await file.read()
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "File too large")
    text = content.decode("utf-8-sig", errors="replace")

    sample = text[:4096]
    delimiter = ";" if sample.count(";") > sample.count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    parsed_rows = [dict(r) for r in reader if any((v or "").strip() for v in r.values())]
    return _run_import(db, parsed_rows)


# --- Sources ---

@router.get("/tender-sources", response_model=list[TenderSourceOut])
def list_sources(
    ctx: CompanyContext = Depends(require_permission("tenders:read")),
    db: Session = Depends(get_db),
):
    return db.scalars(select(TenderSource).order_by(TenderSource.name)).all()


# --- Saved searches ---

@router.get("/saved-searches", response_model=list[SavedSearchOut])
def list_saved_searches(
    ctx: CompanyContext = Depends(require_permission("tenders:read")),
    db: Session = Depends(get_db),
):
    return db.scalars(
        select(SavedSearch)
        .where(SavedSearch.company_id == ctx.company.id)
        .order_by(SavedSearch.created_at.desc())
    ).all()


@router.post("/saved-searches", response_model=SavedSearchOut, status_code=201)
def create_saved_search(
    payload: SavedSearchCreate,
    ctx: CompanyContext = Depends(require_permission("tenders:read")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ss = SavedSearch(
        company_id=ctx.company.id,
        created_by_id=user.id,
        name=payload.name,
        filters=payload.filters,
        is_alert_enabled=payload.is_alert_enabled,
    )
    db.add(ss)
    db.commit()
    db.refresh(ss)
    return ss


@router.patch("/saved-searches/{search_id}", response_model=SavedSearchOut)
def update_saved_search(
    search_id: uuid.UUID,
    payload: SavedSearchUpdate,
    ctx: CompanyContext = Depends(require_permission("tenders:read")),
    db: Session = Depends(get_db),
):
    ss = db.scalar(
        select(SavedSearch).where(
            SavedSearch.id == search_id, SavedSearch.company_id == ctx.company.id
        )
    )
    if ss is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Saved search not found")
    if payload.name is not None:
        ss.name = payload.name
    if payload.filters is not None:
        ss.filters = payload.filters
    if payload.is_alert_enabled is not None:
        ss.is_alert_enabled = payload.is_alert_enabled
    db.commit()
    db.refresh(ss)
    return ss


@router.delete("/saved-searches/{search_id}", status_code=204)
def delete_saved_search(
    search_id: uuid.UUID,
    ctx: CompanyContext = Depends(require_permission("tenders:read")),
    db: Session = Depends(get_db),
):
    ss = db.scalar(
        select(SavedSearch).where(
            SavedSearch.id == search_id, SavedSearch.company_id == ctx.company.id
        )
    )
    if ss is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Saved search not found")
    db.delete(ss)
    db.commit()


@router.get("/search-history")
def search_history(
    limit: int = Query(20, ge=1, le=100),
    ctx: CompanyContext = Depends(require_permission("tenders:read")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(SearchHistory)
        .where(SearchHistory.user_id == user.id)
        .order_by(SearchHistory.created_at.desc())
        .limit(limit)
    ).all()
    return [
        {"id": str(r.id), "query": r.query, "results_count": r.results_count, "created_at": r.created_at.isoformat()}
        for r in rows
    ]
