"""Tender import (manual source) + deduplication + change detection (section 9)."""

import hashlib
import re
import unicodedata
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from difflib import SequenceMatcher

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tender import Tender, TenderHistory, TenderSource

DEDUPE_FIELDS = [
    "reference",
    "object",
    "buyer_name",
    "procedure_type",
    "region",
    "city",
    "publication_date",
    "deadline",
    "estimated_amount",
]


def normalize_text(value: str | None) -> str:
    if not value:
        return ""
    value = unicodedata.normalize("NFKD", value)
    value = "".join(c for c in value if not unicodedata.combining(c))
    value = value.lower()
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def _parse_date(value) -> date | None:
    if value in (None, ""):
        return None
    if isinstance(value, date):
        return value
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(str(value).strip(), fmt).date()
        except ValueError:
            continue
    return None


def _parse_datetime(value) -> datetime | None:
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    try:
        parsed = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
    except ValueError:
        pass
    d = _parse_date(value)
    if d:
        return datetime(d.year, d.month, d.day, tzinfo=UTC)
    return None


def _parse_int(value) -> int | None:
    if value in (None, ""):
        return None
    try:
        cleaned = re.sub(r"[^\d]", "", str(value))
        return int(cleaned) if cleaned else None
    except (ValueError, InvalidOperation):
        return None


def _parse_float(value) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(str(value).replace(",", "."))
    except ValueError:
        return None


def _parse_str_list(value) -> list:
    if value in (None, ""):
        return []
    if isinstance(value, list):
        return [str(v) for v in value]
    return [p.strip() for p in re.split(r"[,;|]", str(value)) if p.strip()]


def clean_row(row: dict) -> dict:
    """Normalize one import row (CSV headers or JSON keys, FR or EN aliases)."""
    aliases = {
        "reference": ["reference", "ref", "numéro", "numero", "n°", "avis"],
        "object": ["objet", "object", "désignation", "designation", "libellé", "libelle"],
        "buyer_name": ["organisme", "acheteur", "buyer", "organisme acheteur", "maître d'ouvrage"],
        "procedure_type": ["procedure", "procédure", "type de procédure", "type"],
        "nature": ["nature", "type de marché", "prestations"],
        "execution_location": ["lieu", "lieu d'exécution", "lieu execution", "localisation"],
        "region": ["région", "region", "wilaya"],
        "city": ["ville", "city", "commune"],
        "publication_date": ["date publication", "publication", "date de publication"],
        "deadline": ["date limite", "deadline", "date limite de remise", "clôture"],
        "estimated_amount": ["montant", "montant estimatif", "estimated amount", "montant ht"],
        "provisional_guarantee": ["caution provisoire", "garantie provisoire"],
        "final_guarantee_pct": ["retenue de garantie %", "garantie définitive %"],
        "retention_pct": ["retenue %"],
        "execution_duration_days": ["durée", "duree", "durée exécution (jours)"],
        "status": ["statut", "status"],
        "source_url": ["url", "lien", "source url"],
        "documents": ["documents", "pièces", "pieces"],
    }
    # Build normalized lookup: lowercase stripped key -> value
    norm_input = {normalize_text(k): v for k, v in row.items()}
    out: dict = {}
    for field, keys in aliases.items():
        value = None
        for key in keys:
            nk = normalize_text(key)
            if nk in norm_input:
                value = norm_input[nk]
                break
        out[field] = value
    return out


def dedupe_key_for(row: dict) -> str:
    parts = [
        normalize_text(row.get("reference")),
        normalize_text(row.get("buyer_name")),
        (row.get("deadline") or "").isoformat() if row.get("deadline") else "",
    ]
    return hashlib.sha256("|".join(parts).encode()).hexdigest()


def _similar(a: str, b: str) -> bool:
    return SequenceMatcher(None, normalize_text(a), normalize_text(b)).ratio() >= 0.9


def import_rows(
    db: Session,
    rows: list[dict],
    *,
    source_id: uuid.UUID | None = None,
    is_demo: bool = False,
) -> dict:
    """Import tender rows with deduplication (section 9.2).

    Two-level dedup:
    1. Exact: sha256(reference|buyer|deadline) stored in dedupe_key (unique).
    2. Fuzzy: same buyer + object similarity >= 0.9 + deadline within 7 days
       -> treated as duplicate of the existing tender.
    Existing duplicates refresh last_verified_at and log field changes.

    Returns (stats, created_tenders) — created objects are pending in session.
    """
    stats = {"created": 0, "duplicates": 0, "updated": 0, "errors": 0}
    created_tenders: list[Tender] = []
    now = datetime.now(UTC)

    for raw in rows:
        try:
            cleaned = clean_row(raw)
            if not cleaned.get("object"):
                stats["errors"] += 1
                continue

            deadline = _parse_datetime(cleaned.get("deadline"))
            pub_date = _parse_date(cleaned.get("publication_date"))
            status = (cleaned.get("status") or "").strip().lower()
            if not status:
                status = "open" if deadline and deadline > now else "closed" if deadline else "unknown"

            tender_data = {
                "reference": (cleaned.get("reference") or "").strip() or None,
                "object": str(cleaned.get("object")).strip(),
                "buyer_name": (cleaned.get("buyer_name") or "").strip() or None,
                "procedure_type": (cleaned.get("procedure_type") or "").strip() or None,
                "nature": (cleaned.get("nature") or "").strip() or None,
                "execution_location": (cleaned.get("execution_location") or "").strip() or None,
                "region": (cleaned.get("region") or "").strip() or None,
                "city": (cleaned.get("city") or "").strip() or None,
                "publication_date": pub_date,
                "deadline": deadline,
                "estimated_amount": _parse_int(cleaned.get("estimated_amount")),
                "provisional_guarantee": _parse_int(cleaned.get("provisional_guarantee")),
                "final_guarantee_pct": _parse_float(cleaned.get("final_guarantee_pct")),
                "retention_pct": _parse_float(cleaned.get("retention_pct")),
                "execution_duration_days": _parse_int(cleaned.get("execution_duration_days")),
                "status": status,
                "source_url": (cleaned.get("source_url") or "").strip() or None,
                "documents_meta": _parse_str_list(cleaned.get("documents")),
                "source_id": source_id,
                "is_demo": is_demo,
                "last_verified_at": now,
            }
            tender_data["dedupe_key"] = dedupe_key_for(tender_data)

            # Level 1: exact dedupe_key
            existing = db.scalar(
                select(Tender).where(Tender.dedupe_key == tender_data["dedupe_key"])
            )

            # Level 2: fuzzy match. Only when the new row has no reference or the
            # references match — identical objects with different references are
            # legitimately distinct tenders (e.g. lots of the same family).
            new_ref = normalize_text(tender_data.get("reference"))
            if existing is None and tender_data["buyer_name"] and deadline:
                candidates = db.scalars(
                    select(Tender).where(
                        Tender.buyer_name == tender_data["buyer_name"],
                        Tender.deleted_at.is_(None),
                    )
                ).all()
                for cand in candidates:
                    cand_ref = normalize_text(cand.reference)
                    refs_compatible = not new_ref or not cand_ref or cand_ref == new_ref
                    if (
                        refs_compatible
                        and cand.deadline
                        and abs((cand.deadline - deadline).days) <= 3
                        and _similar(cand.object, tender_data["object"])
                    ):
                        existing = cand
                        break

            if existing is not None:
                changes = _detect_changes(existing, tender_data)
                if changes:
                    db.add(
                        TenderHistory(
                            tender_id=existing.id,
                            changes=changes,
                            source="import",
                        )
                    )
                    for field in DEDUPE_FIELDS:
                        if field in changes.get("new", {}):
                            setattr(existing, field, tender_data[field])
                    stats["updated"] += 1
                else:
                    stats["duplicates"] += 1
                existing.last_verified_at = now
                continue

            tender = Tender(**tender_data)
            db.add(tender)
            created_tenders.append(tender)
            stats["created"] += 1
        except Exception:
            stats["errors"] += 1

    db.commit()
    return stats, created_tenders


def _detect_changes(existing: Tender, new: dict) -> dict | None:
    old_vals = {}
    new_vals = {}
    for field in DEDUPE_FIELDS:
        old = getattr(existing, field, None)
        new_v = new.get(field)
        # Normalize dates for comparison
        if isinstance(old, (date, datetime)):
            old_cmp = old.date().isoformat() if isinstance(old, datetime) else old.isoformat()
        else:
            old_cmp = old
        if isinstance(new_v, (date, datetime)):
            new_cmp = new_v.date().isoformat() if isinstance(new_v, datetime) else new_v.isoformat()
        else:
            new_cmp = new_v
        if old_cmp != new_cmp and new_cmp is not None:
            old_vals[field] = str(old_cmp)
            new_vals[field] = str(new_cmp)
    if not new_vals:
        return None
    return {"old": old_vals, "new": new_vals}


def get_or_create_manual_source(db: Session) -> TenderSource:
    source = db.scalar(
        select(TenderSource).where(TenderSource.name == "Import manuel")
    )
    if source is None:
        source = TenderSource(name="Import manuel", source_type="manual_import")
        db.add(source)
        db.commit()
        db.refresh(source)
    return source
