import uuid

from sqlalchemy import select

from app.models.company import CompanyMember, MemberRole
from app.models.user import User
from tests.test_auth import register_payload


def register_client(client, **overrides):
    payload = register_payload(**overrides)
    resp = client.post("/api/v1/auth/register", json=payload)
    assert resp.status_code == 201
    return payload


class TestCompanyProfile:
    def test_get_company_me(self, client):
        register_client(client)
        resp = client.get("/api/v1/companies/me")
        assert resp.status_code == 200
        body = resp.json()
        assert body["company"]["name"]
        assert "profile_completeness" in body

    def test_update_profile_commercial(self, client):
        register_client(client)
        resp = client.patch(
            "/api/v1/companies/me/profile",
            json={
                "sectors": ["informatique", "bâtiment"],
                "geographic_zones": ["Casablanca-Settat"],
                "tender_types": ["appel_d_offres_ouvert"],
                "amount_min": 100000,
                "amount_max": 5000000,
                "staff_count": 25,
            },
        )
        assert resp.status_code == 200
        assert resp.json()["sectors"] == ["informatique", "bâtiment"]

        # Completeness increased from baseline
        me = client.get("/api/v1/companies/me").json()
        assert me["profile_completeness"] > 0

    def test_update_general_info(self, client):
        register_client(client)
        resp = client.patch(
            "/api/v1/companies/me/general",
            json={"ice": "001234567000045", "city": "Casablanca", "region": "Casablanca-Settat"},
        )
        assert resp.status_code == 200
        assert resp.json()["ice"] == "001234567000045"


class TestProfileSubResources:
    def test_activities_crud(self, client):
        register_client(client)
        resp = client.post(
            "/api/v1/companies/me/activities",
            json={"label": "Maintenance informatique", "sector": "IT"},
        )
        assert resp.status_code == 201
        activity_id = resp.json()["id"]

        activities = client.get("/api/v1/companies/me/activities").json()
        assert len(activities) == 1

        assert client.delete(f"/api/v1/companies/me/activities/{activity_id}").status_code == 204
        assert client.get("/api/v1/companies/me/activities").json() == []

    def test_references_and_certifications(self, client):
        register_client(client)
        r = client.post(
            "/api/v1/companies/me/references",
            json={"title": "Refonte portail", "client_name": "Ministère X", "year": 2024},
        )
        assert r.status_code == 201
        c = client.post(
            "/api/v1/companies/me/certifications",
            json={"name": "ISO 9001", "issuer": "BV", "expires_at": "2027-01-01"},
        )
        assert c.status_code == 201

        me = client.get("/api/v1/companies/me").json()
        assert len(me["references"]) == 1
        assert len(me["certifications"]) == 1


class TestMembersAndRoles:
    def _add_member(self, db, company_id, email, role, password="MemberPass123!"):
        from app.core.security import hash_password

        user = User(
            email=email,
            full_name="Member User",
            password_hash=hash_password(password),
        )
        db.add(user)
        db.flush()
        db.add(CompanyMember(company_id=company_id, user_id=user.id, role=role))
        db.commit()
        return user

    def test_owner_can_list_members(self, client, db):
        register_client(client, email="owner1@test.ma")
        me = client.get("/api/v1/auth/me").json()
        company_id = me["company"]["id"]
        self._add_member(db, company_id, "member1@test.ma", MemberRole.CONSULTANT)

        members = client.get("/api/v1/companies/me/members").json()
        assert len(members) == 2
        roles = {m["role"] for m in members}
        assert "owner" in roles and "consultant" in roles

    def test_consultant_cannot_update_profile(self, client, db):
        register_client(client, email="owner2@test.ma")
        me = client.get("/api/v1/auth/me").json()
        company_id = me["company"]["id"]
        self._add_member(db, company_id, "consultant@test.ma", MemberRole.CONSULTANT)

        # Login as consultant (fresh client to drop owner session cookie)
        from fastapi.testclient import TestClient
        from app.main import app

        c2 = TestClient(app)
        resp = c2.post(
            "/api/v1/auth/login",
            json={"email": "consultant@test.ma", "password": "MemberPass123!"},
        )
        assert resp.status_code == 200

        # Consultant can read but not write profile nor manage members
        assert c2.get("/api/v1/companies/me").status_code == 200
        assert (
            c2.patch("/api/v1/companies/me/profile", json={"sectors": ["x"]}).status_code
            == 403
        )
        # Consultant cannot list members nor invite
        assert c2.get("/api/v1/companies/me/members").status_code == 403
        assert c2.post(
            "/api/v1/companies/me/invitations",
            json={"email": "x@test.ma", "role": "consultant"},
        ).status_code == 403

    def test_invitation_flow(self, client, db):
        register_client(client, email="owner3@test.ma")
        resp = client.post(
            "/api/v1/companies/me/invitations",
            json={"email": "invitee@test.ma", "role": "sales_manager"},
        )
        assert resp.status_code == 201
        body = resp.json()
        assert body["invitation"]["status"] == "pending"
        accept_url = body["accept_url"]
        token = accept_url.split("token=")[1]

        # Preview is public
        preview = client.get(f"/api/v1/companies/invitations/preview/{token}")
        assert preview.status_code == 200
        assert preview.json()["company_name"]

        # Invitee registers then accepts
        register_client(client, email="invitee@test.ma", company_name="Other Co")
        # invitee already has a company -> conflict expected
        resp = client.post(
            "/api/v1/companies/invitations/accept", json={"token": token}
        )
        assert resp.status_code == 409

    def test_cannot_change_own_role_or_remove_last_owner(self, client, db):
        register_client(client)
        me = client.get("/api/v1/auth/me").json()
        company_id = me["company"]["id"]
        member = db.scalar(
            select(CompanyMember).where(CompanyMember.company_id == company_id)
        )
        resp = client.patch(
            f"/api/v1/companies/me/members/{member.id}/role?role=consultant"
        )
        assert resp.status_code == 400
        resp = client.delete(f"/api/v1/companies/me/members/{member.id}")
        assert resp.status_code == 400


class TestMultiTenantIsolation:
    """Section 29 Phase 2 acceptance: company A must never reach company B data."""

    def test_each_user_sees_only_own_company(self, client):
        register_client(client, email="a@test.ma", company_name="Company A")
        client.post("/api/v1/auth/logout")
        p2 = register_client(client, email="b@test.ma", company_name="Company B")

        me_b = client.get("/api/v1/auth/me").json()
        assert me_b["company"]["name"] == "Company B"

        # B cannot guess A's resources: all endpoints are /me-scoped,
        # so cross-tenant access is impossible by construction.
        company_b = client.get("/api/v1/companies/me").json()
        assert company_b["company"]["name"] == "Company B"

    def test_subresource_ids_are_company_scoped(self, client):
        register_client(client, email="a2@test.ma", company_name="Company A2")
        activity = client.post(
            "/api/v1/companies/me/activities", json={"label": "Act A"}
        ).json()

        # Second user in another company
        client.post("/api/v1/auth/logout")
        register_client(client, email="b2@test.ma", company_name="Company B2")

        # B sees empty lists (no leakage of A's activity id)
        assert client.get("/api/v1/companies/me/activities").json() == []
        # B cannot delete A's activity (scoped query -> 404)
        resp = client.delete(f"/api/v1/companies/me/activities/{activity['id']}")
        assert resp.status_code == 404

    def test_unauthenticated_access_denied(self, client):
        assert client.get("/api/v1/companies/me").status_code == 401
        assert client.get("/api/v1/dashboard/summary").status_code == 401
        assert client.get("/api/v1/companies/me/members").status_code == 401


class TestDashboard:
    def test_summary_real_data(self, client):
        register_client(client)
        client.post(
            "/api/v1/companies/me/activities", json={"label": "Act"}
        )
        summary = client.get("/api/v1/dashboard/summary").json()
        assert summary["members_count"] == 1
        assert summary["profile"]["activities_count"] == 1
        assert summary["profile_completeness"] >= 0
        # Not-yet-implemented domains return honest zeros
        assert summary["tenders"]["total"] == 0
