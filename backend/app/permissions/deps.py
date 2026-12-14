import uuid
from datetime import datetime

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import hash_token, utcnow
from app.models.user import User, UserSession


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


def get_current_membership(db: Session, user: User, company_id: uuid.UUID):
    from app.models.company import CompanyMember

    member = db.scalar(
        select(CompanyMember).where(
            CompanyMember.company_id == company_id,
            CompanyMember.user_id == user.id,
            CompanyMember.is_active.is_(True),
        )
    )
    if member is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Company not found")
    return member
