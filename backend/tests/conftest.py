import os
import sys
from pathlib import Path

os.environ.setdefault("APP_ENV", "test")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def engine():
    # Tests run on SQLite; UUID columns use CHAR storage fallback via TypeDecorator
    # is avoided by using PostgreSQL UUID type -> for SQLite tests we compile with
    # native_uuid=False. Simplest: run tests against a real Postgres when
    # TEST_DATABASE_URL is set, else skip DB tests.
    test_url = os.environ.get("TEST_DATABASE_URL")
    if not test_url:
        pytest.skip("TEST_DATABASE_URL not set - requires PostgreSQL")
    eng = create_engine(test_url, pool_pre_ping=True)
    Base.metadata.create_all(eng)
    yield eng
    Base.metadata.drop_all(eng)
    eng.dispose()


@pytest.fixture()
def db(engine):
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.rollback()
    session.close()


@pytest.fixture(autouse=True)
def clean_tenders(db):
    """Tenders are global data shared across tests — reset before each test.
    Notifications/opportunities reference tenders or accumulate per company."""
    from app.models.notification import Notification
    from app.models.opportunity import Opportunity
    from app.models.tender import SavedSearch, SearchHistory, Tender

    db.query(Notification).delete()
    db.query(SearchHistory).delete()
    db.query(SavedSearch).delete()
    db.query(Opportunity).delete()
    db.query(Tender).delete()
    db.commit()
    yield


@pytest.fixture()
def client(engine):
    Session = sessionmaker(bind=engine)

    def override_get_db():
        session = Session()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
