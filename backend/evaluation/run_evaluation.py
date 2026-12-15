"""Evaluation runner: compares pipeline output vs gold annotations.

Computes precision/recall/hallucination per field type and per language,
persists an EvaluationRun. Requires gold_documents rows to be populated
(documents themselves live outside the repo).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from app.ai.provider import get_ai_provider  # noqa: E402
from app.core.database import SessionLocal  # noqa: E402
from app.models.ai import EvaluationRun, GoldDocument  # noqa: E402
from app.models.company import Company, CompanyMember, CompanyType, MemberRole  # noqa: E402
from app.models.user import User  # noqa: E402
from app.services.analysis import (  # noqa: E402
    analyze_document,
    detect_language,
    verify_citation,
)


def _get_eval_context(db):
    """Dedicated system company+user for evaluation runs (FK constraints)."""
    company = db.scalar(select(Company).where(Company.name == "__eval__"))
    if company is None:
        company = Company(name="__eval__", company_type=CompanyType.COMPANY)
        db.add(company)
        db.flush()
    user = db.scalar(select(User).where(User.email == "eval@safqati.local"))
    if user is None:
        user = User(
            email="eval@safqati.local",
            full_name="Evaluation",
            password_hash="!eval-only!",
        )
        db.add(user)
        db.flush()
    member = db.scalar(
        select(CompanyMember).where(
            CompanyMember.company_id == company.id, CompanyMember.user_id == user.id
        )
    )
    if member is None:
        db.add(
            CompanyMember(
                company_id=company.id, user_id=user.id, role=MemberRole.OWNER
            )
        )
    db.commit()
    return company.id, user.id


def _norm_label(s: str) -> str:
    import re
    import unicodedata

    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", s)).strip()


def evaluate_document(db, gold: GoldDocument, provider, company_id, user_id) -> dict:
    """Run analysis on a gold doc and compare to annotations."""
    # Gold docs are stored as files; read bytes from storage_key path
    from pathlib import Path as P

    path = P(gold.storage_key)
    if not path.exists():
        return {"error": f"gold file missing: {gold.storage_key}"}
    content = path.read_bytes()

    class _FakeUpload:
        filename = gold.name
        content_type = "application/pdf"
        file = __import__("io").BytesIO(content)

    analysis = analyze_document(
        db,
        company_id=company_id,
        user_id=user_id,
        tender_id=None,
        file=_FakeUpload(),
        provider=provider,
    )

    ann = gold.annotations or {}
    expected_docs = {_norm_label(d["label"]) for d in ann.get("required_documents", [])}
    extracted_docs = set()
    hallucinations = 0
    total_values = 0

    from app.models.ai import ExtractedRequirement

    reqs = db.scalars(
        select(ExtractedRequirement).where(ExtractedRequirement.analysis_id == analysis.id)
    ).all()
    source_text = analysis.extracted_text or ""

    for r in reqs:
        if r.category in ("administrative", "technique", "financiere"):
            extracted_docs.add(_norm_label(r.label))
        total_values += 1
        if r.excerpt and not verify_citation(r.excerpt, source_text):
            hallucinations += 1

    tp = len(expected_docs & extracted_docs)
    precision = tp / len(extracted_docs) if extracted_docs else (1.0 if not expected_docs else 0.0)
    recall = tp / len(expected_docs) if expected_docs else 1.0

    # Scalar fields: deadline + provisional guarantee
    scalar_ok = 0
    scalar_total = 0
    for field_name in ("deadline", "provisional_guarantee"):
        expected = ann.get(field_name)
        if expected:
            scalar_total += 1
            found = any(
                _norm_label(r.label) == _norm_label(expected.get("label", field_name))
                or (expected.get("value") and expected["value"] in (r.value or ""))
                for r in reqs
            )
            if found:
                scalar_ok += 1

    return {
        "analysis_id": str(analysis.id),
        "status": analysis.status,
        "required_docs": {"precision": precision, "recall": recall, "expected": len(expected_docs), "extracted": len(extracted_docs)},
        "scalar_fields": {"correct": scalar_ok, "total": scalar_total},
        "hallucinations": hallucinations,
        "total_values": total_values,
        "citations_verified": total_values - hallucinations,
        "language": gold.language,
        "doc_kind": gold.doc_kind,
    }


def run_evaluation() -> dict:
    db = SessionLocal()
    provider = get_ai_provider()
    golds = db.scalars(select(GoldDocument)).all()
    company_id, user_id = _get_eval_context(db)

    per_lang: dict[str, list[dict]] = {}
    all_metrics = []
    for gold in golds:
        m = evaluate_document(db, gold, provider, company_id, user_id)
        all_metrics.append(m)
        per_lang.setdefault(gold.language, []).append(m)

    n = len(all_metrics) or 1
    agg = {
        "docs": len(all_metrics),
        "avg_recall": sum(m["required_docs"]["recall"] for m in all_metrics) / n,
        "avg_precision": sum(m["required_docs"]["precision"] for m in all_metrics) / n,
        "scalar_accuracy": sum(m["scalar_fields"]["correct"] for m in all_metrics)
        / max(1, sum(m["scalar_fields"]["total"] for m in all_metrics)),
        "hallucination_rate": sum(m["hallucinations"] for m in all_metrics)
        / max(1, sum(m["total_values"] for m in all_metrics)),
        "citations_verified_rate": sum(m["citations_verified"] for m in all_metrics)
        / max(1, sum(m["total_values"] for m in all_metrics)),
        "per_language": {k: len(v) for k, v in per_lang.items()},
    }

    thresholds = {
        "avg_recall": 0.90,
        "avg_precision": 0.90,
        "scalar_accuracy": 0.95,
        "hallucination_rate": 0.01,
        "citations_verified_rate": 1.0,
    }
    passed = all(agg[k] >= v for k, v in thresholds.items())

    run = EvaluationRun(
        provider=provider.name,
        model=getattr(provider, "_model", provider.name),
        dataset_size=len(golds),
        metrics=agg,
        thresholds_passed=passed,
    )
    db.add(run)
    db.commit()
    return {"run_id": str(run.id), "metrics": agg, "thresholds_passed": passed}


if __name__ == "__main__":
    import json

    print(json.dumps(run_evaluation(), indent=2, default=str))
