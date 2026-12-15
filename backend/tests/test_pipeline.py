import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.models.notification import Notification
from app.models.opportunity import Opportunity
from app.models.tender import SavedSearch, Tender, TenderFavorite
from tests.test_auth import register_payload


def register_client(client, **overrides):
    payload = register_payload(**overrides)
    resp = client.post("/api/v1/auth/register", json=payload)
    assert resp.status_code == 201
    return payload


def import_tender(client, **overrides):
    row = {
        "reference": f"OPP-{uuid.uuid4().hex[:6]}",
        "objet": "Fourniture de matériel informatique",
        "organisme": "Ministère des Finances",
        "région": "Casablanca-Settat",
        "statut": "open",
        **overrides,
    }
    resp = client.post("/api/v1/tenders/import", json={"rows": [row]})
    assert resp.status_code == 200
    return client.get("/api/v1/tenders", params={"q": row["objet"]}).json()["items"][0]


class TestOpportunities:
    def test_create_list_update_delete(self, client):
        register_client(client)
        tender = import_tender(client)

        resp = client.post("/api/v1/opportunities", json={"tender_id": tender["id"], "notes": "Priorité Q3"})
        assert resp.status_code == 201
        opp = resp.json()
        assert opp["status"] == "new"
        assert opp["tender"]["id"] == tender["id"]

        # duplicate -> 409
        resp = client.post("/api/v1/opportunities", json={"tender_id": tender["id"]})
        assert resp.status_code == 409

        # status transition
        resp = client.patch(f"/api/v1/opportunities/{opp['id']}", json={"status": "won", "amount": 1500000})
        assert resp.status_code == 200
        assert resp.json()["status"] == "won"
        assert resp.json()["closed_at"] is not None

        # list filtered
        resp = client.get("/api/v1/opportunities", params={"status": "won"})
        assert resp.json()["total"] == 1
        resp = client.get("/api/v1/opportunities", params={"status": "new"})
        assert resp.json()["total"] == 0

        # invalid status
        resp = client.patch(f"/api/v1/opportunities/{opp['id']}", json={"status": "bogus"})
        assert resp.status_code == 422

        assert client.delete(f"/api/v1/opportunities/{opp['id']}").status_code == 204
        assert client.get("/api/v1/opportunities").json()["total"] == 0

    def test_company_isolation(self, client):
        register_client(client, email="iso-a@t.ma", company_name="Iso A")
        tender = import_tender(client)
        opp = client.post("/api/v1/opportunities", json={"tender_id": tender["id"]}).json()

        # second company cannot see/touch it
        client.post("/api/v1/auth/logout")
        register_client(client, email="iso-b@t.ma", company_name="Iso B")
        assert client.get("/api/v1/opportunities").json()["total"] == 0
        assert client.get(f"/api/v1/opportunities/{opp['id']}").status_code == 404
        assert client.patch(f"/api/v1/opportunities/{opp['id']}", json={"status": "won"}).status_code == 404
        assert client.delete(f"/api/v1/opportunities/{opp['id']}").status_code == 404

    def test_dashboard_counts_opportunities(self, client):
        register_client(client)
        tender = import_tender(client)
        client.post("/api/v1/opportunities", json={"tender_id": tender["id"]})
        summary = client.get("/api/v1/dashboard/summary").json()
        assert summary["opportunities"]["total"] == 1
        assert summary["opportunities"]["by_status"].get("new") == 1


class TestAlerts:
    def _enable_alert(self, client, filters, name="Alerte test"):
        resp = client.post(
            "/api/v1/saved-searches",
            json={"name": name, "filters": filters, "is_alert_enabled": True},
        )
        assert resp.status_code == 201
        return resp.json()

    def test_import_triggers_notification(self, client, db):
        register_client(client)
        self._enable_alert(client, {"region": "Casablanca-Settat"})

        tender = import_tender(client, région="Casablanca-Settat")

        notes = db.scalars(select(Notification).where(Notification.type == "tender_alert")).all()
        assert len(notes) == 1
        assert notes[0].tender_id == uuid.UUID(tender["id"])
        assert "/tenders/" in notes[0].link

        # non-matching import -> no new notification
        import_tender(client, région="Dakhla-Oued Ed-Dahab", objet="Peinture bâtiment")
        notes = db.scalars(select(Notification).where(Notification.type == "tender_alert")).all()
        assert len(notes) == 1

    def test_reimport_does_not_duplicate_alerts(self, client, db):
        register_client(client)
        self._enable_alert(client, {})
        row = {"objet": "Audit comptable annuel", "organisme": "Cour des comptes", "statut": "open"}
        client.post("/api/v1/tenders/import", json={"rows": [row]})
        # second import of an identical row -> duplicate, not created -> no new alert anyway;
        # a *new* tender matching again would dedupe via dedupe_key per tender
        client.post("/api/v1/tenders/import", json={"rows": [row]})
        notes = db.scalars(select(Notification).where(Notification.type == "tender_alert")).all()
        assert len(notes) == 1

    def test_alert_respects_exclude_keywords(self, client, db):
        register_client(client)
        self._enable_alert(client, {"exclude_keywords": "peinture"})
        import_tender(client, objet="Travaux de peinture façade")
        notes = db.scalars(select(Notification)).all()
        assert len(notes) == 0

    def test_notifications_endpoints(self, client, db):
        register_client(client)
        self._enable_alert(client, {})
        import_tender(client)

        resp = client.get("/api/v1/notifications")
        assert resp.status_code == 200
        assert len(resp.json()) == 1

        resp = client.get("/api/v1/notifications/unread-count")
        assert resp.json()["unread"] == 1

        nid = resp.json() and client.get("/api/v1/notifications").json()[0]["id"]
        assert client.post(f"/api/v1/notifications/{nid}/read").status_code == 204
        assert client.get("/api/v1/notifications/unread-count").json()["unread"] == 0

        # second notification then read-all
        import_tender(client, objet="Autre marché informatique")
        assert client.get("/api/v1/notifications/unread-count").json()["unread"] == 1
        assert client.post("/api/v1/notifications/read-all").status_code == 204
        assert client.get("/api/v1/notifications/unread-count").json()["unread"] == 0

    def test_notification_isolation(self, client, db):
        register_client(client, email="n-a@t.ma", company_name="Notif A")
        self._enable_alert(client, {})
        import_tender(client)

        client.post("/api/v1/auth/logout")
        register_client(client, email="n-b@t.ma", company_name="Notif B")
        assert client.get("/api/v1/notifications").json() == []
        assert client.get("/api/v1/notifications/unread-count").json()["unread"] == 0

    def test_deadline_reminder_for_favorite(self, client, db):
        register_client(client)
        soon = (datetime.now(UTC) + timedelta(hours=48)).isoformat()
        tender = import_tender(client, deadline=soon)
        assert client.post(f"/api/v1/tenders/{tender['id']}/favorite").status_code == 201

        resp = client.get("/api/v1/notifications")
        types = [n["type"] for n in resp.json()]
        assert "deadline_reminder" in types

        # second call -> idempotent, no duplicate
        client.get("/api/v1/notifications")
        reminders = db.scalars(
            select(Notification).where(Notification.type == "deadline_reminder")
        ).all()
        assert len(reminders) == 1

    def test_consultant_cannot_write_opportunity(self, client, db):
        from fastapi.testclient import TestClient

        from app.core.security import hash_password
        from app.main import app
        from app.models.company import CompanyMember, MemberRole
        from app.models.user import User

        register_client(client, email="own@t.ma", company_name="Perm Co")
        me = client.get("/api/v1/auth/me").json()
        company_id = uuid.UUID(me["company"]["id"])

        consultant = User(
            email="cons2@t.ma",
            full_name="Consultant",
            password_hash=hash_password("ConsultPass123!"),
        )
        db.add(consultant)
        db.flush()
        db.add(
            CompanyMember(
                company_id=company_id, user_id=consultant.id, role=MemberRole.CONSULTANT
            )
        )
        db.commit()

        c2 = TestClient(app)
        resp = c2.post(
            "/api/v1/auth/login",
            json={"email": "cons2@t.ma", "password": "ConsultPass123!"},
        )
        assert resp.status_code == 200

        # Consultant can read the pipeline but cannot create/modify/delete
        assert c2.get("/api/v1/opportunities").status_code == 200
        tender = import_tender(client)
        assert (
            c2.post("/api/v1/opportunities", json={"tender_id": tender["id"]}).status_code
            == 403
        )
