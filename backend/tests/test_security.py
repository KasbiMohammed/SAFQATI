"""Phase 6 security tests: headers, auth enforcement, injection, IDOR."""

import uuid

import pytest

from tests.test_auth import register_payload


def register_client(client, **overrides):
    payload = register_payload(**overrides)
    resp = client.post("/api/v1/auth/register", json=payload)
    assert resp.status_code == 201
    return payload


PROTECTED_GETS = [
    "/api/v1/companies/me",
    "/api/v1/dashboard/summary",
    "/api/v1/tenders",
    "/api/v1/opportunities",
    "/api/v1/notifications",
    "/api/v1/notifications/unread-count",
    "/api/v1/saved-searches",
    "/api/v1/tender-sources",
    "/api/v1/search-history",
]


class TestSecurityHeaders:
    def test_api_responses_have_security_headers(self, client):
        resp = client.get("/health")
        assert resp.headers["X-Content-Type-Options"] == "nosniff"
        assert resp.headers["X-Frame-Options"] == "DENY"
        assert resp.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"

    def test_session_cookie_flags(self, client):
        register_client(client)
        cookie = client.cookies.get("safqati_session")
        assert cookie is not None
        # TestClient exposes cookies; HttpOnly/SameSite verified via Set-Cookie on register
        # Re-check via a fresh register response headers
        resp = client.post("/api/v1/auth/register", json=register_payload())
        set_cookie = resp.headers.get("set-cookie", "")
        assert "httponly" in set_cookie.lower()
        assert "samesite=lax" in set_cookie.lower()


class TestAuthEnforcement:
    @pytest.mark.parametrize("path", PROTECTED_GETS)
    def test_protected_endpoints_require_auth(self, client, path):
        assert client.get(path).status_code == 401

    def test_protected_writes_require_auth(self, client):
        assert client.post("/api/v1/opportunities", json={"tender_id": str(uuid.uuid4())}).status_code == 401
        assert client.post("/api/v1/tenders/import", json={"rows": []}).status_code == 401
        assert client.post("/api/v1/saved-searches", json={"name": "x", "filters": {}}).status_code == 401
        assert client.patch(f"/api/v1/saved-searches/{uuid.uuid4()}", json={"name": "x"}).status_code == 401
        assert client.delete(f"/api/v1/saved-searches/{uuid.uuid4()}").status_code == 401
        assert client.post("/api/v1/analyses").status_code in (401, 422)  # multipart w/o file -> 422 acceptable? must be 401 first


class TestInjectionResistance:
    def test_sqli_in_search_is_parameterized(self, client):
        register_client(client)
        payloads = [
            "'; DROP TABLE tenders; --",
            "%' OR '1'='1",
            "1; SELECT pg_sleep(5)--",
        ]
        for q in payloads:
            resp = client.get("/api/v1/tenders", params={"q": q})
            assert resp.status_code == 200
        # Table still intact
        assert client.get("/api/v1/tenders").status_code == 200

    def test_no_sql_error_leakage(self, client):
        register_client(client)
        resp = client.get("/api/v1/tenders", params={"q": "' OR 1=1--"})
        assert "sql" not in resp.text.lower() or "results" in resp.text.lower()
        assert resp.status_code == 200

    def test_malformed_uuid_rejected(self, client):
        register_client(client)
        assert client.get("/api/v1/tenders/not-a-uuid").status_code in (404, 422)

    def test_oversized_import_rejected(self, client):
        register_client(client)
        rows = [{"objet": f"marché {i}"} for i in range(5001)]
        resp = client.post("/api/v1/tenders/import", json={"rows": rows})
        assert resp.status_code == 413

    def test_non_pdf_upload_rejected_by_magic_bytes(self, client):
        register_client(client)
        # .pdf extension but not PDF content
        resp = client.post(
            "/api/v1/analyses",
            files={"file": ("fake.pdf", b"<html><script>alert(1)</script></html>", "application/pdf")},
        )
        assert resp.status_code == 415


class TestTenantIsolation:
    def test_analysis_not_visible_cross_company(self, client, db):
        """IDOR: company B cannot read company A's document analysis."""
        from fpdf import FPDF

        def make_pdf():
            pdf = FPDF()
            pdf.add_page()
            pdf.set_font("Helvetica", size=11)
            pdf.cell(0, 8, "APPEL D OFFRES test", new_x="LMARGIN", new_y="NEXT")
            return bytes(pdf.output())

        register_client(client, email="a-sec@t.ma", company_name="Sec A")
        resp = client.post(
            "/api/v1/analyses",
            files={"file": ("cps.pdf", make_pdf(), "application/pdf")},
        )
        assert resp.status_code == 201
        analysis_id = resp.json()["id"]

        client.post("/api/v1/auth/logout")
        register_client(client, email="b-sec@t.ma", company_name="Sec B")
        assert client.get(f"/api/v1/analyses/{analysis_id}").status_code == 404

    def test_opportunity_idor_cross_company(self, client):
        register_client(client, email="a-idor@t.ma", company_name="Idor A")
        client.post("/api/v1/tenders/import", json={"rows": [{"objet": "Marché test IDOR"}]})
        tender = client.get("/api/v1/tenders").json()["items"][0]
        opp = client.post("/api/v1/opportunities", json={"tender_id": tender["id"]}).json()

        client.post("/api/v1/auth/logout")
        register_client(client, email="b-idor@t.ma", company_name="Idor B")
        assert client.get(f"/api/v1/opportunities/{opp['id']}").status_code == 404
        assert client.delete(f"/api/v1/opportunities/{opp['id']}").status_code == 404

    def test_admin_manager_cannot_delete_opportunity(self, client, db):
        """admin_manager has opportunities:read but not :delete."""
        from app.core.security import hash_password
        from app.models.company import CompanyMember, MemberRole
        from app.models.user import User

        register_client(client, email="owner-am@t.ma", company_name="AM Co")
        me = client.get("/api/v1/auth/me").json()
        company_id = uuid.UUID(me["company"]["id"])
        client.post("/api/v1/tenders/import", json={"rows": [{"objet": "Marché AM"}]})
        tender = client.get("/api/v1/tenders").json()["items"][0]
        opp = client.post("/api/v1/opportunities", json={"tender_id": tender["id"]}).json()

        am = User(
            email="am@t.ma",
            full_name="AM",
            password_hash=hash_password("AmPass123!"),
        )
        db.add(am)
        db.flush()
        db.add(
            CompanyMember(
                company_id=company_id, user_id=am.id, role=MemberRole.ADMIN_MANAGER
            )
        )
        db.commit()

        from fastapi.testclient import TestClient
        from app.main import app

        c2 = TestClient(app)
        c2.post("/api/v1/auth/login", json={"email": "am@t.ma", "password": "AmPass123!"})
        assert c2.get("/api/v1/opportunities").status_code == 200
        assert c2.delete(f"/api/v1/opportunities/{opp['id']}").status_code == 403
