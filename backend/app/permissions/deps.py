import uuid
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import hash_token, utcnow
from app.models.company import Company, CompanyMember, MemberRole
from app.models.user import User, UserSession
from app.permissions.roles import has_permission


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    settings = get_settings()
    token = request.cookies.get(settings.session_cookie_name)
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")

    session = db.scalar(
        select(UserSession).where(UserSession.token_hash == hash_token(token))
    )
    if (
        session is None
        or session.revoked_at is not None
        or session.expires_at <= utcnow()
    ):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session invalid or expired")

    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User inactive")
    return user


@dataclass
class CompanyContext:
    company: Company
    member: CompanyMember

    @property
    def role(self) -> MemberRole:
        return self.member.role


def get_current_company_context(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> CompanyContext:
    """Resolve the caller's active company membership.

    A user belongs to exactly one company in the MVP (multi-company support is
    a V2 concern; OWNER created at registration).
    """
    member = db.scalar(
        select(CompanyMember).where(
            CompanyMember.user_id == user.id,
            CompanyMember.is_active.is_(True),
        )
    )
    if member is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "No company membership")
    company = db.get(Company, member.company_id)
    if company is None or not company.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Company inactive")
    return CompanyContext(company=company, member=member)


def get_membership_for_company(
    db: Session, user: User, company_id: uuid.UUID
) -> CompanyMember | None:
    """Check membership on an arbitrary company (used by admin endpoints later)."""
    return db.scalar(
        select(CompanyMember).where(
            CompanyMember.company_id == company_id,
            CompanyMember.user_id == user.id,
            CompanyMember.is_active.is_(True),
        )
    )


def require_permission(permission: str):
    """Dependency factory enforcing a permission on the caller's company role."""

    def checker(ctx: CompanyContext = Depends(get_current_company_context)) -> CompanyContext:
        if not has_permission(ctx.role, permission):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient permissions")
        return ctx

    return checker
