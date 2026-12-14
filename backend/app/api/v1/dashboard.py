from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.permissions.deps import CompanyContext, require_permission
from app.services.dashboard import dashboard_summary

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary")
def summary(
    ctx: CompanyContext = Depends(require_permission("company:read")),
    db: Session = Depends(get_db),
):
    return dashboard_summary(db, ctx.company.id)
