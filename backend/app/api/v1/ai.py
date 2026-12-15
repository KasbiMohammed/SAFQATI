import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.limiter import limiter
from app.models.tender import Tender
from app.permissions.deps import CompanyContext, get_current_user, require_permission
from app.models.user import User
from app.schemas.ai import (
    AnalysisDetail,
    AnalysisOut,
    MatchResultOut,
    MatchedTenderOut,
    SemanticHitOut,
    SemanticSearchRequest,
)
from app.schemas.tender import TenderOut
from app.services import analysis as analysis_service
from app.services import matching as matching_service
from app.services import semantic as semantic_service

router = APIRouter(tags=["ai"])


@router.post("/ai/semantic-search", response_model=list[SemanticHitOut])
@limiter.limit("20/minute")
def semantic_search(
    request: Request,
    payload: SemanticSearchRequest,
    ctx: CompanyContext = Depends(require_permission("tenders:read")),
    db: Session = Depends(get_db),
):
    """Semantic search: embeds missing tenders lazily (costs logged), then ranks."""
    tenders = db.scalars(
        select(Tender).where(Tender.deleted_at.is_(None))
    ).all()
    semantic_service.ensure_tender_embeddings(db, tenders)
    hits = semantic_service.semantic_search(
        db, payload.q, limit=payload.limit, min_score=payload.min_score
    )
    return [
        SemanticHitOut(
            tender_id=h.tender.id,
            score=round(h.score, 4),
            reference=h.tender.reference,
            object=h.tender.object,
            buyer_name=h.tender.buyer_name,
            region=h.tender.region,
            deadline=h.tender.deadline,
        )
        for h in hits
    ]


@router.get("/tenders/{tender_id}/match", response_model=MatchResultOut)
def tender_match(
    tender_id: uuid.UUID,
    ctx: CompanyContext = Depends(require_permission("matching:read")),
    db: Session = Depends(get_db),
):
    tender = db.get(Tender, tender_id)
    if tender is None or tender.deleted_at is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tender not found")
    result = matching_service.compute_match(db, ctx.company.id, tender)
    return MatchResultOut(
        tender_id=result.tender_id,
        global_score=result.global_score,
        criteria=[
            {"name": c.name, "score": c.score, "weight": c.weight, "detail": c.detail, "status": c.status}
            for c in result.criteria
        ],
        missing_info=result.missing_info,
        disclaimer=result.disclaimer,
    )


@router.get("/matching/top", response_model=list[MatchedTenderOut])
@limiter.limit("30/minute")
def top_matches(
    request: Request,
    limit: int = Query(10, ge=1, le=50),
    min_score: float = Query(0.0, ge=0.0, le=100.0),
    ctx: CompanyContext = Depends(require_permission("matching:read")),
    db: Session = Depends(get_db),
):
    """Rank open tenders by match score for the caller's company."""
    tenders = db.scalars(
        select(Tender)
        .where(Tender.deleted_at.is_(None), Tender.status == "open")
        .order_by(Tender.deadline.asc().nullslast())
        .limit(500)
    ).all()

    scored = []
    for t in tenders:
        m = matching_service.compute_match(db, ctx.company.id, t)
        if m.global_score >= min_score:
            scored.append((t, m))
    scored.sort(key=lambda x: x[1].global_score, reverse=True)

    return [
        MatchedTenderOut(
            tender=TenderOut.model_validate(t).model_dump(),
            match=MatchResultOut(
                tender_id=m.tender_id,
                global_score=m.global_score,
                criteria=[
                    {"name": c.name, "score": c.score, "weight": c.weight, "detail": c.detail, "status": c.status}
                    for c in m.criteria
                ],
                missing_info=m.missing_info,
                disclaimer=m.disclaimer,
            ),
        )
        for t, m in scored[:limit]
    ]


# --- Document analysis ---

@router.post("/analyses", response_model=AnalysisOut, status_code=201)
@limiter.limit("10/minute")
async def create_analysis(
    request: Request,
    file: UploadFile = File(...),
    tender_id: uuid.UUID | None = Form(default=None),
    ctx: CompanyContext = Depends(require_permission("analyses:run")),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Upload a CPS PDF and run the analysis pipeline (synchronous for MVP)."""
    if tender_id is not None:
        tender = db.get(Tender, tender_id)
        if tender is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Tender not found")
    analysis = analysis_service.analyze_document(
        db,
        company_id=ctx.company.id,
        user_id=user.id,
        tender_id=tender_id,
        file=file,
    )
    return AnalysisOut.model_validate(analysis)


@router.get("/analyses", response_model=list[AnalysisOut])
def list_analyses(
    ctx: CompanyContext = Depends(require_permission("analyses:read")),
    db: Session = Depends(get_db),
):
    from app.models.ai import DocumentAnalysis

    rows = db.scalars(
        select(DocumentAnalysis)
        .where(DocumentAnalysis.company_id == ctx.company.id)
        .order_by(DocumentAnalysis.created_at.desc())
        .limit(100)
    ).all()
    return [AnalysisOut.model_validate(r) for r in rows]


@router.get("/analyses/{analysis_id}", response_model=AnalysisDetail)
def get_analysis(
    analysis_id: uuid.UUID,
    ctx: CompanyContext = Depends(require_permission("analyses:read")),
    db: Session = Depends(get_db),
):
    from app.models.ai import ExtractedRequirement

    analysis = analysis_service.get_analysis(db, analysis_id, ctx.company.id)
    reqs = db.scalars(
        select(ExtractedRequirement)
        .where(ExtractedRequirement.analysis_id == analysis.id)
        .order_by(ExtractedRequirement.category)
    ).all()
    detail = AnalysisDetail.model_validate(analysis)
    detail.requirements = [
        {
            "id": str(r.id),
            "category": r.category,
            "label": r.label,
            "value": r.value,
            "page": r.page,
            "excerpt": r.excerpt,
            "confidence": r.confidence,
            "is_interpretation": r.is_interpretation,
        }
        for r in reqs
    ]
    return detail
