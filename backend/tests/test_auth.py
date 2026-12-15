import uuid

from sqlalchemy import select

from app.models.company import Company, CompanyMember
from app.models.user import User, UserSession

VALID_PASSWORD = "Str0ng#Passw0rd"


def register_payload(**overrides):
    payload = {
        "email": f"user-{uuid.uuid4().hex[:8]}@example.com",
        "password": VALID_PASSWORD,
        "full_name": "Test User",
        "company_name": f"Test Company {uuid.uuid4().hex[:6]}",
        "company_type": "company",
        "locale": "fr",
    }
    payload.update(overrides)
    return payload


class TestRegister:
    def test_register_creates_user_company_and_session(self, client, db):
        payload = register_payload()
        resp = client.post("/api/v1/auth/register", json=payload)
        assert resp.status_code == 201
        body = resp.json()
        assert body["user"]["email"] == payload["email"]
        assert body["company"]["name"] == payload["company_name"]
        assert "safqati_session" in resp.cookies

        user = db.scalar(select(User).where(User.email == payload["email"]))
        company = db.scalar(select(Company).where(Company.name == payload["company_name"]))
        assert user is not None and company is not None
        member = db.scalar(
            select(CompanyMember).where(
                CompanyMember.user_id == user.id, CompanyMember.company_id == company.id
            )
        )
        assert member is not None and member.role.value == "owner"

    def test_register_duplicate_email_conflict(self, client):
        payload = register_payload()
        assert client.post("/api/v1/auth/register", json=payload).status_code == 201
        resp = client.post("/api/v1/auth/register", json=payload)
        assert resp.status_code == 409

    def test_register_weak_password_rejected(self, client):
        resp = client.post(
            "/api/v1/auth/register", json=register_payload(password="short")
        )
        assert resp.status_code == 422


class TestLogin:
    def _register(self, client, **overrides):
        payload = register_payload(**overrides)
        client.post("/api/v1/auth/register", json=payload)
        return payload

    def test_login_success(self, client):
        payload = self._register(client)
        resp = client.post(
            "/api/v1/auth/login",
            json={"email": payload["email"], "password": payload["password"]},
        )
        assert resp.status_code == 200
        assert resp.json()["user"]["email"] == payload["email"]

    def test_login_wrong_password(self, client):
        payload = self._register(client)
        resp = client.post(
            "/api/v1/auth/login",
            json={"email": payload["email"], "password": "WrongPass123!"},
        )
        assert resp.status_code == 401

    def test_login_unknown_email(self, client):
        resp = client.post(
            "/api/v1/auth/login",
            json={"email": "nobody@example.com", "password": VALID_PASSWORD},
        )
        assert resp.status_code == 401


class TestSession:
    def test_me_requires_auth(self, client):
        assert client.get("/api/v1/auth/me").status_code == 401

    def test_me_returns_user(self, client):
        payload = register_payload()
        client.post("/api/v1/auth/register", json=payload)
        resp = client.get("/api/v1/auth/me")
        assert resp.status_code == 200
        assert resp.json()["user"]["email"] == payload["email"]

    def test_logout_revokes_session(self, client, db):
        payload = register_payload()
        client.post("/api/v1/auth/register", json=payload)
        assert client.post("/api/v1/auth/logout").status_code == 200
        assert client.get("/api/v1/auth/me").status_code == 401

        user = db.scalar(select(User).where(User.email == payload["email"]))
        sessions = db.scalars(
            select(UserSession).where(UserSession.user_id == user.id)
        ).all()
        assert all(s.revoked_at is not None for s in sessions)


class TestPasswordReset:
    def test_reset_request_always_succeeds(self, client):
        resp = client.post(
            "/api/v1/auth/password-reset/request",
            json={"email": "unknown@example.com"},
        )
        assert resp.status_code == 200

    def test_reset_flow(self, client, db):
        from app.core.security import hash_token
        from app.models.user import PasswordResetToken

        payload = register_payload()
        client.post("/api/v1/auth/register", json=payload)

        # Simulate token issuance (email adapter is LogEmailAdapter in tests)
        user = db.scalar(select(User).where(User.email == payload["email"]))
        raw_token = "test-reset-token-1234567890"
        from datetime import UTC, datetime, timedelta

        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=hash_token(raw_token),
                expires_at=datetime.now(UTC) + timedelta(minutes=30),
            )
        )
        db.commit()

        resp = client.post(
            "/api/v1/auth/password-reset/confirm",
            json={"token": raw_token, "new_password": "An0ther#Strong99"},
        )
        assert resp.status_code == 200

        # Old password no longer works
        resp = client.post(
            "/api/v1/auth/login",
            json={"email": payload["email"], "password": payload["password"]},
        )
        assert resp.status_code == 401

        # New password works
        resp = client.post(
            "/api/v1/auth/login",
            json={"email": payload["email"], "password": "An0ther#Strong99"},
        )
        assert resp.status_code == 200

    def test_reset_reuse_rejected(self, client, db):
        from app.core.security import hash_token
        from app.models.user import PasswordResetToken
        from datetime import UTC, datetime, timedelta

        payload = register_payload()
        client.post("/api/v1/auth/register", json=payload)
        user = db.scalar(select(User).where(User.email == payload["email"]))
        raw_token = "reuse-token-abcdefghijklmnop"
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=hash_token(raw_token),
                expires_at=datetime.now(UTC) + timedelta(minutes=30),
            )
        )
        db.commit()

        body = {"token": raw_token, "new_password": "An0ther#Strong99"}
        assert client.post("/api/v1/auth/password-reset/confirm", json=body).status_code == 200
        assert client.post("/api/v1/auth/password-reset/confirm", json=body).status_code == 400
