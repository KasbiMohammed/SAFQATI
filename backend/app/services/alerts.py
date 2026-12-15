"""Alerts: saved-search matching on import + deadline reminders (Phase 5).

In-app notifications are per-user; emails go through the configured
EmailAdapter (LogEmailAdapter in dev — a real SMTP adapter is provided but
requires SMTP_* settings to be filled).
"""

import hashlib
import logging
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.integrations.email import get_email_adapter
from app.models.company import CompanyMember
from app.models.notification import Notification
from app.models.tender import SavedSearch, Tender, TenderFavorite

logger = logging.getLogger("safqati.alerts")

DEADLINE_REMINDER_HOURS = 72
MAX_ALERTS_PER_IMPORT = 200  # safety cap per import batch


def _norm(value) -> str:
    return (value or "").strip().lower()


def _contains(value, needle: str) -> bool:
    return _norm(needle) in _norm(value)


def tender_matches_filters(tender: Tender, filters: dict) -> bool:
    """Python mirror of search.build_tender_query semantics for alert eval."""
    f = filters or {}

    if f.get("include_demo") is False and tender.is_demo:
        return False

    q = (f.get("q") or "").strip()
    if q and not any(
        _contains(getattr(tender, attr), q)
        for attr in ("object", "buyer_name", "reference", "execution_location")
    ):
        return False
    for field in ("reference", "buyer", "region", "city", "nature"):
        val = f.get(field)
        attr = "buyer_name" if field == "buyer" else field
        if val and not _contains(getattr(tender, attr, None), str(val)):
            return False
    if f.get("procedure_type") and tender.procedure_type != f["procedure_type"]:
        return False
    if f.get("status") and tender.status != f["status"]:
        return False

    def _dt(v):
        if not v:
            return None
        try:
            return datetime.fromisoformat(str(v)).replace(tzinfo=UTC)
        except ValueError:
            return None

    def _d(v):
        if not v:
            return None
        try:
            return datetime.fromisoformat(str(v)).date()
        except ValueError:
            return None

    pub = tender.publication_date
    if f.get("published_from") and (pub is None or pub < _d(f["published_from"])):
        return False
    if f.get("published_to") and (pub is None or pub > _d(f["published_to"])):
        return False
    dl = tender.deadline
    if f.get("deadline_from") and (dl is None or dl < _dt(f["deadline_from"])):
        return False
    if f.get("deadline_to") and (dl is None or dl > _dt(f["deadline_to"])):
        return False
    amount = tender.estimated_amount
    if f.get("amount_min") is not None and (amount is None or amount < f["amount_min"]):
        return False
    if f.get("amount_max") is not None and (amount is None or amount > f["amount_max"]):
        return False

    exclude = f.get("exclude_keywords")
    if exclude:
        for kw in str(exclude).split(","):
            kw = kw.strip()
            if kw and (_contains(tender.object, kw) or _contains(tender.buyer_name, kw)):
                return False
    return True


def _active_members(db: Session, company_id: uuid.UUID) -> list[CompanyMember]:
    # Joined load of user is avoided; caller queries User emails separately.
    return list(
        db.scalars(
            select(CompanyMember).where(
                CompanyMember.company_id == company_id, CompanyMember.is_active.is_(True)
            )
        )
    )


def _notify(
    db: Session,
    *,
    company_id: uuid.UUID,
    user_id: uuid.UUID,
    ntype: str,
    title: str,
    body: str,
    link: str | None,
    tender: Tender | None = None,
    saved_search_id: uuid.UUID | None = None,
    dedupe_key: str | None = None,
) -> Notification | None:
    if dedupe_key:
        exists = db.scalar(
            select(Notification.id).where(Notification.dedupe_key == dedupe_key)
        )
        if exists:
            return None
    n = Notification(
        company_id=company_id,
        user_id=user_id,
        type=ntype,
        title=title[:300],
        body=body,
        link=link,
        tender_id=tender.id if tender else None,
        saved_search_id=saved_search_id,
        dedupe_key=dedupe_key,
    )
    db.add(n)
    return n


def dispatch_import_alerts(db: Session, created_tenders: list[Tender]) -> int:
    """For each newly imported tender, notify members whose saved searches match.

    Returns the number of notifications created. Emails are sent post-commit
    via the configured adapter; failures are logged, never fatal.
    """
    if not created_tenders:
        return 0

    searches = db.scalars(
        select(SavedSearch).where(SavedSearch.is_alert_enabled.is_(True))
    ).all()
    if not searches:
        return 0

    created = 0
    emails: list[tuple[str, str, str]] = []

    for ss in searches:
        matched = [t for t in created_tenders if tender_matches_filters(t, ss.filters or {})]
        if not matched:
            continue
        members = _active_members(db, ss.company_id)
        if not members:
            continue
        # Resolve member emails once per company
        from app.models.user import User

        users = {
            u.id: u
            for u in db.scalars(
                select(User).where(User.id.in_([m.user_id for m in members]))
            ).all()
        }
        for tender in matched[:MAX_ALERTS_PER_IMPORT]:
            deadline_txt = (
                tender.deadline.strftime("%d/%m/%Y") if tender.deadline else "non fixée"
            )
            title = f"Nouveau marché correspondant à « {ss.name} »"
            body = (
                f"{tender.object}\n"
                f"Organisme : {tender.buyer_name or '—'} · Échéance : {deadline_txt}"
            )
            for member in members:
                user = users.get(member.user_id)
                if user is None:
                    continue
                key = hashlib.sha256(
                    f"alert|{ss.company_id}|{ss.id}|{tender.id}|{member.user_id}".encode()
                ).hexdigest()
                n = _notify(
                    db,
                    company_id=ss.company_id,
                    user_id=member.user_id,
                    ntype="tender_alert",
                    title=title,
                    body=body,
                    link=f"/tenders/{tender.id}",
                    tender=tender,
                    saved_search_id=ss.id,
                    dedupe_key=key,
                )
                if n is not None:
                    created += 1
                    if user.email:
                        emails.append((user.email, f"[Safqati] {title}", body))

    db.commit()

    adapter = get_email_adapter()
    for to, subject, body in emails:
        try:
            adapter.send(to, subject, body)
        except Exception:
            logger.exception("Failed to send alert email to %s", to)

    return created


def evaluate_deadline_reminders(db: Session, company_id: uuid.UUID) -> int:
    """Notify members about favorited tenders whose deadline is < 72h away.

    Called opportunistically (e.g. when listing notifications). Idempotent
    via dedupe_key.
    """
    now = datetime.now(UTC)
    horizon = now + timedelta(hours=DEADLINE_REMINDER_HOURS)

    favs = db.scalars(
        select(TenderFavorite).where(TenderFavorite.company_id == company_id)
    ).all()
    if not favs:
        return 0
    tender_ids = {f.tender_id for f in favs}
    tenders = {
        t.id: t
        for t in db.scalars(
            select(Tender).where(
                Tender.id.in_(tender_ids),
                Tender.deleted_at.is_(None),
                Tender.deadline.is_not(None),
                Tender.deadline > now,
                Tender.deadline <= horizon,
            )
        ).all()
    }
    if not tenders:
        return 0

    members = _active_members(db, company_id)
    if not members:
        return 0

    created = 0
    for fav in favs:
        tender = tenders.get(fav.tender_id)
        if tender is None:
            continue
        hours = int((tender.deadline - now).total_seconds() // 3600)
        title = f"Échéance dans {hours}h : {tender.reference or tender.object[:60]}"
        body = f"{tender.object}\nDate limite : {tender.deadline.strftime('%d/%m/%Y %H:%M')} UTC"
        for member in members:
            key = hashlib.sha256(
                f"deadline|{company_id}|{tender.id}|{member.user_id}|{tender.deadline.date()}".encode()
            ).hexdigest()
            n = _notify(
                db,
                company_id=company_id,
                user_id=member.user_id,
                ntype="deadline_reminder",
                title=title,
                body=body,
                link=f"/tenders/{tender.id}",
                tender=tender,
                dedupe_key=key,
            )
            if n is not None:
                created += 1
    db.commit()
    return created
