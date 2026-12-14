from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.limiter import limiter
from app.models.user import User
from app.permissions.deps import get_current_user
from app.schemas.auth import (
    AuthResponse,
    CompanyOut,
    LoginRequest,
    MessageResponse,
    PasswordResetConfirm,
    PasswordResetRequest,
    RegisterRequest,
    UserOut,
)
from app.services import auth as auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=AuthResponse, status_code=201)
@limiter.limit("10/minute")
def register(
    payload: RegisterRequest, request: Request, response: Response, db: Session = Depends(get_db)
):
    user, company, token = auth_service.register(db, payload, request)
    auth_service.set_session_cookie(response, token)
    return AuthResponse(
        user=UserOut.model_validate(user), company=CompanyOut.model_validate(company)
    )


@router.post("/login", response_model=AuthResponse)
@limiter.limit("10/minute")
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    user, token = auth_service.authenticate(db, payload.email, payload.password, request)
    auth_service.set_session_cookie(response, token)
    company = auth_service.get_user_company(db, user)
    return AuthResponse(
        user=UserOut.model_validate(user),
        company=CompanyOut.model_validate(company) if company else None,
    )


@router.post("/logout", response_model=MessageResponse)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    auth_service.revoke_session(db, request)
    response.delete_cookie(get_settings().session_cookie_name)
    return MessageResponse(detail="Logged out")


@router.get("/me", response_model=AuthResponse)
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    company = auth_service.get_user_company(db, user)
    return AuthResponse(
        user=UserOut.model_validate(user),
        company=CompanyOut.model_validate(company) if company else None,
    )


@router.post("/password-reset/request", response_model=MessageResponse)
@limiter.limit("5/minute")
def password_reset_request(
    request: Request, payload: PasswordResetRequest, db: Session = Depends(get_db)
):
    auth_service.request_password_reset(db, payload.email)
    return MessageResponse(detail="If the email exists, a reset link has been sent")


@router.post("/password-reset/confirm", response_model=MessageResponse)
@limiter.limit("10/minute")
def password_reset_confirm(
    request: Request, payload: PasswordResetConfirm, db: Session = Depends(get_db)
):
    auth_service.confirm_password_reset(db, payload.token, payload.new_password)
    return MessageResponse(detail="Password updated")
