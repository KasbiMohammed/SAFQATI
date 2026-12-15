"""Explicable matching: company profile vs tender (section 11).

Rule-based scoring with per-criterion breakdown. Semantic similarity between
the tender text and the company presentation/activities is added when
embeddings exist. The score is indicative — never a legal qualification.
"""

import uuid
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.company import Company
from app.models.profile import (
    BusinessActivity,
    CompanyProfile,
)
from app.models.tender import Tender

# Normalization helpers -------------------------------------------------------

_SECTOR_KEYWORDS = {
    "informatique": ["informatique", "it", "digital", "logiciel", "application", "systeme", "réseau", "data", "cyber"],
    "bâtiment": ["bâtiment", "travaux", "construction", "maçonnerie", "gros œuvre", "bâtiment"],
    "santé": ["santé", "médical", "pharmacie", "hospitalier", "clinique"],
    "éducation": ["éducation", "enseignement", "scolaire", "université", "formation"],
    "transport": ["transport", "logistique", "vehicule", "véhicule", "flotte"],
    "énergie": ["énergie", "électrique", "solaire", "photovoltaïque", "onduleur"],
    "services": ["nettoyage", "maintenance", "gardiennage", "sécurité", "prestations"],
    "fournitures": ["fourniture", "matériel", "equipement", "équipement", "consommable"],
}


def _text_has_any(text: str, keywords: list[str]) -> bool:
    t = text.lower()
    return any(k in t for k in keywords)


@dataclass
class MatchCriterion:
    name: str
    score: float          # 0..100
    weight: float         # contribution to global score
    detail: str
    status: str           # satisfied | partial | missing | to_verify


@dataclass
class MatchResult:
    tender_id: uuid.UUID
    global_score: float
    criteria: list[MatchCriterion] = field(default_factory=list)
    missing_info: list[str] = field(default_factory=list)
    disclaimer: str = (
        "Score indicatif de compatibilité — ne constitue ni une décision "
        "juridique ni une garantie de qualification."
    )


def _activity_match(profile: CompanyProfile | None, activities: list[BusinessActivity], tender: Tender) -> MatchCriterion:
    haystack = " ".join(
        [tender.object or "", tender.nature or "", tender.execution_location or ""]
    ).lower()
    sectors = [s.lower() for s in (profile.sectors if profile else [])]
    activity_labels = [a.label.lower() for a in activities]

    matched = []
    if sectors:
        for sector in sectors:
            kws = _SECTOR_KEYWORDS.get(sector, [sector])
            if _text_has_any(haystack, kws):
                matched.append(sector)
    for label in activity_labels:
        if _text_has_any(haystack, label.split()[:3]):
            matched.append(label)
            break

    if matched:
        return MatchCriterion("activité", 95.0, 0.30, f"Secteurs correspondants: {', '.join(matched[:3])}", "satisfied")
    if profile and (profile.sectors or activities):
        return MatchCriterion("activité", 20.0, 0.30, "Aucun secteur du profil ne correspond au marché", "to_verify")
    return MatchCriterion("activité", 0.0, 0.30, "Profil commercial non renseigné", "missing")


def _location_match(profile: CompanyProfile | None, tender: Tender) -> MatchCriterion:
    zones = [z.lower() for z in (profile.geographic_zones if profile else [])]
    if not zones:
        return MatchCriterion("localisation", 0.0, 0.20, "Zones géographiques non renseignées", "missing")
    tender_loc = " ".join(filter(None, [tender.region, tender.city, tender.execution_location])).lower()
    hits = [z for z in zones if z in tender_loc or any(p in tender_loc for p in z.split("-"))]
    if hits:
        return MatchCriterion("localisation", 100.0, 0.20, f"Zone couverte: {', '.join(hits[:2])}", "satisfied")
    return MatchCriterion("localisation", 15.0, 0.20, f"Marché hors zones déclarées ({tender.region or 'inconnu'})", "to_verify")


def _amount_match(profile: CompanyProfile | None, tender: Tender) -> MatchCriterion:
    if tender.estimated_amount is None:
        return MatchCriterion("montant", 50.0, 0.15, "Montant estimatif non publié", "to_verify")
    if profile is None or (profile.amount_min is None and profile.amount_max is None):
        return MatchCriterion("montant", 40.0, 0.15, "Fourchette de montants non renseignée", "missing")
    amt = tender.estimated_amount
    amin, amax = profile.amount_min, profile.amount_max
    if (amin is None or amt >= amin) and (amax is None or amt <= amax):
        return MatchCriterion("montant", 100.0, 0.15, f"{amt:,} MAD dans la fourchette déclarée".replace(",", " "), "satisfied")
    return MatchCriterion("montant", 30.0, 0.15, f"{amt:,} MAD hors fourchette déclarée".replace(",", " "), "to_verify")


def _references_match(db: Session, company_id: uuid.UUID, tender: Tender) -> MatchCriterion:
    from app.models.profile import CompanyReference

    refs = db.scalars(
        select(CompanyReference).where(CompanyReference.company_id == company_id)
    ).all()
    if not refs:
        return MatchCriterion("références", 0.0, 0.15, "Aucune référence client renseignée", "missing")
    # Heuristic: tender nature vs reference titles overlap
    haystack = (tender.nature or "") + " " + (tender.object or "")
    overlap = any(
        kw in haystack.lower()
        for r in refs
        for kw in (r.title or "").lower().split()
        if len(kw) > 4
    )
    if overlap:
        return MatchCriterion("références", 85.0, 0.15, "Références potentiellement pertinentes trouvées", "satisfied")
    return MatchCriterion("références", 50.0, 0.15, "Références à vérifier manuellement", "to_verify")


def compute_match(db: Session, company_id: uuid.UUID, tender: Tender) -> MatchResult:
    profile = db.scalar(
        select(CompanyProfile).where(CompanyProfile.company_id == company_id)
    )
    activities = db.scalars(
        select(BusinessActivity).where(BusinessActivity.company_id == company_id)
    ).all()

    criteria = [
        _activity_match(profile, activities, tender),
        _location_match(profile, tender),
        _amount_match(profile, tender),
        _references_match(db, company_id, tender),
    ]

    total_weight = sum(c.weight for c in criteria)
    score = sum(c.score * c.weight for c in criteria) / total_weight if total_weight else 0.0

    missing = [c.name for c in criteria if c.status == "missing"]
    return MatchResult(
        tender_id=tender.id,
        global_score=round(score, 1),
        criteria=criteria,
        missing_info=missing,
    )
