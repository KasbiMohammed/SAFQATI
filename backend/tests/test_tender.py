import uuid

import pytest

from tests.test_auth import register_payload


def register_client(client, **overrides):
    payload = register_payload(**overrides)
    resp = client.post("/api/v1/auth/register", json=payload)
    assert resp.status_code == 201
    return payload


def sample_rows(n=3, prefix="AO-TEST"):
    return [
        {
            "reference": f"{prefix}-{i}",
            "objet": f"Fourniture de matériel informatique lot {i}",
            "organisme": "Ministère de la Santé",
            "procedure": "appel_d_offres_ouvert",
            "nature": "fournitures",
            "région": "Casablanca-Settat",
            "ville": "Casablanca",
            "date publication": "2026-01-10",
            "date limite": "2026-03-15",
            "montant": "1500000",
        }
        for i in range(n)
    ]


class TestImport:
    def test_import_json_rows(self, client):
        register_client(client)
        resp = client.post("/api/v1/tenders/import", json={"rows": sample_rows(5)})
        assert resp.status_code == 200
        body = resp.json()
        assert body["created"] == 5
        assert body["errors"] == 0

        tenders = client.get("/api/v1/tenders").json()
        assert tenders["total"] == 5

    def test_dedupe_exact_reimport(self, client):
        register_client(client)
        client.post("/api/v1/tenders/import", json={"rows": sample_rows(3)})
        resp = client.post("/api/v1/tenders/import", json={"rows": sample_rows(3)})
        body = resp.json()
        assert body["created"] == 0
        assert body["duplicates"] == 3
        assert client.get("/api/v1/tenders").json()["total"] == 3

    def test_dedupe_fuzzy_same_buyer_similar_object(self, client):
        register_client(client)
        rows1 = [{
            "reference": "AO-X-1",
            "objet": "Fourniture et installation de matériel informatique",
            "organisme": "Ministère X",
            "date limite": "2026-04-01",
        }]
        rows2 = [{
            # no reference -> fuzzy dedupe candidate (same buyer, near-identical object, near deadline)
            "objet": "Fourniture et installation de matériel informatique ",
            "organisme": "Ministère X",
            "date limite": "2026-04-02",
        }]
        client.post("/api/v1/tenders/import", json={"rows": rows1})
        resp = client.post("/api/v1/tenders/import", json={"rows": rows2})
        assert resp.json()["created"] == 0
        assert client.get("/api/v1/tenders").json()["total"] == 1

    def test_import_csv_file(self, client):
        register_client(client)
        csv_content = (
            "reference;objet;organisme;région;date limite;montant\n"
            "AO-CSV-1;Travaux de voirie;Commune Y;Fès-Meknès;2026-05-01;800000\n"
            "AO-CSV-2;Prestation de sécurité;Préfecture Z;Dakhla-Oued Ed-Dahab;2026-05-10;300000\n"
        )
        resp = client.post(
            "/api/v1/tenders/import-file",
            files={"file": ("tenders.csv", csv_content.encode("utf-8"), "text/csv")},
        )
        assert resp.status_code == 200
        assert resp.json()["created"] == 2

    def test_modified_tender_creates_history(self, client):
        register_client(client)
        rows = sample_rows(1)
        client.post("/api/v1/tenders/import", json={"rows": rows})
        # Re-import with changed amount (dedupe key unchanged -> update + history)
        rows2 = sample_rows(1)
        rows2[0]["montant"] = "2500000"
        resp = client.post("/api/v1/tenders/import", json={"rows": rows2})
        assert resp.json()["updated"] == 1

        tender = client.get("/api/v1/tenders").json()["items"][0]
        detail = client.get(f"/api/v1/tenders/{tender['id']}").json()
        assert len(detail["history"]) >= 1
        assert detail["history"][0]["changes"]["new"].get("estimated_amount")


class TestSearch:
    def _seed(self, client):
        register_client(client)
        client.post("/api/v1/tenders/import", json={"rows": sample_rows(5)})

    def test_full_text_search(self, client):
        self._seed(client)
        resp = client.get("/api/v1/tenders", params={"q": "matériel informatique"})
        assert resp.json()["total"] == 5
        resp = client.get("/api/v1/tenders", params={"q": "voirie"})
        assert resp.json()["total"] == 0

    def test_filters(self, client):
        self._seed(client)
        resp = client.get("/api/v1/tenders", params={"region": "Casablanca"})
        assert resp.json()["total"] == 5
        resp = client.get("/api/v1/tenders", params={"region": "Fès"})
        assert resp.json()["total"] == 0
        resp = client.get("/api/v1/tenders", params={"amount_min": 1000000})
        assert resp.json()["total"] == 5
        resp = client.get("/api/v1/tenders", params={"deadline_from": "2026-03-01", "deadline_to": "2026-03-31"})
        assert resp.json()["total"] == 5

    def test_pagination(self, client):
        self._seed(client)
        resp = client.get("/api/v1/tenders", params={"page": 1, "page_size": 2})
        body = resp.json()
        assert len(body["items"]) == 2
        assert body["total"] == 5
        assert body["pages"] == 3

    def test_exclude_keywords(self, client):
        self._seed(client)
        resp = client.get("/api/v1/tenders", params={"exclude_keywords": "informatique"})
        assert resp.json()["total"] == 0


class TestFavoritesAndSavedSearches:
    def test_favorite_flow(self, client):
        register_client(client)
        client.post("/api/v1/tenders/import", json={"rows": sample_rows(2)})
        tender_id = client.get("/api/v1/tenders").json()["items"][0]["id"]

        assert client.post(f"/api/v1/tenders/{tender_id}/favorite").status_code == 201
        favs = client.get("/api/v1/tenders/favorites").json()
        assert favs["total"] == 1
        assert favs["items"][0]["is_favorite"] is True

        # Idempotent
        client.post(f"/api/v1/tenders/{tender_id}/favorite")
        assert client.get("/api/v1/tenders/favorites").json()["total"] == 1

        assert client.delete(f"/api/v1/tenders/{tender_id}/favorite").status_code == 204
        assert client.get("/api/v1/tenders/favorites").json()["total"] == 0

    def test_saved_searches(self, client):
        register_client(client)
        resp = client.post(
            "/api/v1/saved-searches",
            json={"name": "Marchés IT Casa", "filters": {"q": "informatique", "region": "Casablanca-Settat"}},
        )
        assert resp.status_code == 201
        ss_id = resp.json()["id"]

        searches = client.get("/api/v1/saved-searches").json()
        assert len(searches) == 1
        assert searches[0]["name"] == "Marchés IT Casa"

        # PATCH: toggle alert + rename
        resp = client.patch(
            f"/api/v1/saved-searches/{ss_id}",
            json={"name": "IT Casa + alerte", "is_alert_enabled": True},
        )
        assert resp.status_code == 200
        assert resp.json()["is_alert_enabled"] is True
        assert resp.json()["name"] == "IT Casa + alerte"
        assert resp.json()["filters"]["q"] == "informatique"

        assert client.delete(f"/api/v1/saved-searches/{ss_id}").status_code == 204
        assert client.get("/api/v1/saved-searches").json() == []

    def test_search_history_recorded(self, client):
        register_client(client)
        client.post("/api/v1/tenders/import", json={"rows": sample_rows(1)})
        client.get("/api/v1/tenders", params={"q": "informatique"})
        history = client.get("/api/v1/search-history").json()
        assert len(history) >= 1
        assert history[0]["results_count"] == 1


class TestPermissions:
    def test_consultant_cannot_import(self, client, db):
        from app.core.security import hash_password
        from app.models.company import CompanyMember, MemberRole
        from app.models.user import User
        from sqlalchemy import select

        register_client(client, email="owner-t@test.ma")
        me = client.get("/api/v1/auth/me").json()
        company_id = me["company"]["id"]

        user = User(
            email="cons-t@test.ma",
            full_name="Consultant",
            password_hash=hash_password("ConsultPass1!"),
        )
        db.add(user)
        db.flush()
        db.add(
            CompanyMember(
                company_id=company_id, user_id=user.id, role=MemberRole.CONSULTANT
            )
        )
        db.commit()

        from fastapi.testclient import TestClient
        from app.main import app

        c2 = TestClient(app)
        c2.post(
            "/api/v1/auth/login",
            json={"email": "cons-t@test.ma", "password": "ConsultPass1!"},
        )
        resp = c2.post("/api/v1/tenders/import", json={"rows": sample_rows(1)})
        assert resp.status_code == 403
        # But can search
        assert c2.get("/api/v1/tenders").status_code == 200


class TestIsolation:
    def test_tenders_are_global_not_tenant_scoped(self, client):
        """Tenders are shared market data: both companies see the same tenders,
        but favorites/saved searches stay isolated per company."""
        register_client(client, email="iso-a@test.ma", company_name="Iso A")
        client.post("/api/v1/tenders/import", json={"rows": sample_rows(2, "ISO-1")})

        # Company B sees same tenders
        client.post("/api/v1/auth/logout")
        register_client(client, email="iso-b@test.ma", company_name="Iso B")
        resp = client.get("/api/v1/tenders")
        assert resp.json()["total"] == 2

        # But B has no favorites and no saved searches of A
        assert client.get("/api/v1/tenders/favorites").json()["total"] == 0
        assert client.get("/api/v1/saved-searches").json() == []
