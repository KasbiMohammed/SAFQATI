import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.core.security import PASSWORD_MIN_LENGTH


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=PASSWORD_MIN_LENGTH, max_length=128)
    full_name: str = Field(min_length=2, max_length=200)
    company_name: str = Field(min_length=2, max_length=300)
    company_type: str = Field(default="company", pattern="^(company|individual)$")
    locale: str = Field(default="fr", pattern="^(fr|ar|en)$")


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetConfirm(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    new_password: str = Field(min_length=PASSWORD_MIN_LENGTH, max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    full_name: str
    is_email_verified: bool
    locale: str
    created_at: datetime


class CompanyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    company_type: str
    ice: str | None
    city: str | None
    region: str | None


class AuthResponse(BaseModel):
    user: UserOut
    company: CompanyOut | None = None


class MessageResponse(BaseModel):
    detail: str
