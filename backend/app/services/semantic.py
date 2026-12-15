"""Semantic search over tender embeddings (complements keyword search).

pgvector is not available on the current dev PostgreSQL, so vectors live in
JSONB and cosine similarity is computed in Python. At MVP scale (hundreds to a
few thousand tenders per deployment) this is acceptable; the pgvector column +
ANN index migration is planned for the production infra (documented in ADR).
"""

import math
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.provider import AiProvider, get_ai_provider
from app.models.ai import AiUsageCost, TenderEmbedding
from app.models.tender import Tender


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(x * x for x in b))
    return dot / (na * nb) if na and nb else 0.0


def tender_embed_text(t: Tender) -> str:
    parts = [t.object or ""]
    if t.buyer_name:
        parts.append(t.buyer_name)
    if t.nature:
        parts.append(t.nature)
    if t.region:
        parts.append(t.region)
    return " | ".join(p for p in parts if p)


def ensure_tender_embeddings(
    db: Session, tenders: list[Tender], provider: AiProvider | None = None
) -> int:
    """Embed tenders missing an embedding. Returns count embedded."""
    provider = provider or get_ai_provider()
    missing = []
    for t in tenders:
        existing = db.scalar(
            select(TenderEmbedding).where(TenderEmbedding.tender_id == t.id)
        )
        if existing is None:
            missing.append(t)
    if not missing:
        return 0

    texts = [tender_embed_text(t) for t in missing]
    vectors = provider.embed(texts)
    for t, vec in zip(missing, vectors):
        db.add(
            TenderEmbedding(
                tender_id=t.id, model=provider.name, dims=len(vec), embedding=vec
            )
        )
        db.add(
            AiUsageCost(
                provider=provider.name,
                operation="embed",
                model=provider.name,
                prompt_tokens=sum(len(x.split()) for x in texts),
            )
        )
    db.commit()
    return len(missing)


@dataclass
class SemanticHit:
    tender: Tender
    score: float


def semantic_search(
    db: Session,
    query: str,
    *,
    limit: int = 20,
    min_score: float = 0.0,
    provider: AiProvider | None = None,
) -> list[SemanticHit]:
    """Rank tenders by cosine similarity between query embedding and tender embeddings."""
    provider = provider or get_ai_provider()
    if not query.strip():
        return []

    qvec = provider.embed([query])[0]
    db.add(
        AiUsageCost(
            provider=provider.name,
            operation="embed",
            model=provider.name,
            prompt_tokens=len(query.split()),
        )
    )
    db.commit()

    rows = db.execute(
        select(Tender, TenderEmbedding.embedding)
        .join(TenderEmbedding, TenderEmbedding.tender_id == Tender.id)
        .where(Tender.deleted_at.is_(None))
    ).all()

    hits = [
        SemanticHit(tender=t, score=_cosine(qvec, emb))
        for t, emb in rows
        if emb and len(emb) == len(qvec)
    ]
    hits = [h for h in hits if h.score >= min_score]
    hits.sort(key=lambda h: h.score, reverse=True)
    return hits[:limit]
