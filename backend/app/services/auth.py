from fastapi import HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (
    generate_token,
    hash_password,
    hash_token,
    token_expiry,
    utcnow,
    validate_password_strength,
    verify_password,
)
from app.integrations.email import get_email_adapter
from app.models.company import Company, CompanyMember, CompanyType, MemberRole
from app.models.user import PasswordResetToken, User, UserSession
from app.schemas.auth import RegisterRequest


def _check_password_policy(password: str) -> None:
    errors = validate_password_strength(password)
    if errors:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"Password too weak: {', '.join(errors)}",
        )


def register(
    db: Session, payload: RegisterRequest, request: Request
) -> tuple[User, Company, str]:
    _check_password_policy(payload.password)

    existing = db.scalar(select(User).where(User.email == payload.email.lower()))
    if existing:
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")

    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        locale=payload.locale,
    )
    company = Company(
        name=payload.company_name.strip(),
        company_type=CompanyType(payload.company_type),
    )
    db.add_all([user, company])
    db.flush()

    db.add(
        CompanyMember(
            company_id=company.id,
            user_id=user.id,
            role=MemberRole.OWNER,
        )
    )
    db.commit()

    token = _create_session(db, user, request)
    return user, company, token


def authenticate(
    db: Session, email: str, password: str, request: Request
) -> tuple[User, str]:
    user = db.scalar(select(User).where(User.email == email.lower()))
    # Constant-ish behavior: verify against a dummy hash when user missing
    if user is None:
        verify_password(password, "$argon2id$v=19$m=65536,t=3,p=4$AAAAAAAAAAAAAAAAAAAAAA$AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA")
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid credentials")
    if not verify_password(password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid credentials")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Account disabled")

    user.last_login_at = utcnow()
    db.commit()
    token = _create_session(db, user, request)
    return user, token


def _create_session(db: Session, user: User, request: Request) -> str:
    settings = get_settings()
    token = generate_token()
    db.add(
        UserSession(
            user_id=user.id,
            token_hash=hash_token(token),
            user_agent=request.headers.get("user-agent", "")[:500] or None,
            ip_address=request.client.host if request.client else None,
            expires_at=token_expiry(settings.access_token_ttl_minutes),
        )
    )
    db.commit()
    return token


def set_session_cookie(response, token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        httponly=True,
        secure=settings.session_cookie_secure or settings.is_production,
        samesite="lax",
        max_age=settings.access_token_ttl_minutes * 60,
        path="/",
    )


def revoke_session(db: Session, request: Request) -> None:
    settings = get_settings()
    token = request.cookies.get(settings.session_cookie_name)
    if token:
        session = db.scalar(
            select(UserSession).where(UserSession.token_hash == hash_token(token))
        )
        if session and session.revoked_at is None:
            session.revoked_at = utcnow()
            db.commit()


def request_password_reset(db: Session, email: str) -> None:
    user = db.scalar(select(User).where(User.email == email.lower()))
    # Always return success to avoid user enumeration
    if user is None:
        return

    token = generate_token()
    db.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=hash_token(token),
            expires_at=token_expiry(get_settings().password_reset_ttl_minutes),
        )
    )
    db.commit()

    reset_url = f"{get_settings().app_base_url}/reset-password?token={token}"
    get_email_adapter().send(
        to=user.email,
        subject="Safqati - Réinitialisation de votre mot de passe",
        body=f"Bonjour {user.full_name},\n\nPour réinitialiser votre mot de passe : {reset_url}\n\nCe lien expire dans {get_settings().password_reset_ttl_minutes} minutes.",
    )


def confirm_password_reset(db: Session, token: str, new_password: str) -> None:
    _check_password_policy(new_password)
    reset = db.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == hash_token(token))
    )
    if (
        reset is None
        or reset.used_at is not None
        or reset.expires_at <= utcnow()
    ):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid or expired reset token")

    user = db.get(User, reset.user_id)
    if user is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid reset token")

    user.password_hash = hash_password(new_password)
    reset.used_at = utcnow()
    # Revoke all sessions for safety
    sessions = db.scalars(
        select(UserSession).where(
            UserSession.user_id == user.id, UserSession.revoked_at.is_(None)
        )
    ).all()
    for s in sessions:
        s.revoked_at = utcnow()
    db.commit()


def get_user_company(db: Session, user: User) -> Company | None:
    member = db.scalar(
        select(CompanyMember).where(
            CompanyMember.user_id == user.id, CompanyMember.is_active.is_(True)
        )
    )
    if member is None:
        return None
    return db.get(Company, member.company_id)
