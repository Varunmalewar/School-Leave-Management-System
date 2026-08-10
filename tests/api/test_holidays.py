from collections.abc import Generator

import pytest
from app.core.security import hash_password
from app.database.base import Base
from app.database.session import get_db_session
from app.main import app
from app.models.admin import Admin
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool


@pytest.fixture
def client() -> Generator[TestClient, None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    testing_session = sessionmaker(bind=engine, expire_on_commit=False)
    with testing_session() as session:
        session.add(
            Admin(username="principal", password_hash=hash_password("correct horse battery staple"))
        )
        session.commit()

    def override_database_session() -> Generator[Session, None, None]:
        with testing_session() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_database_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    engine.dispose()


def _authorization_header(client: TestClient) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login",
        json={"username": "principal", "password": "correct horse battery staple"},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_holiday_crud_and_date_filtering(client: TestClient) -> None:
    assert client.get("/api/v1/holidays").status_code == 401
    headers = _authorization_header(client)

    created = client.post(
        "/api/v1/holidays",
        headers=headers,
        json={"holiday_date": "2026-08-15", "reason": "Independence Day"},
    )
    assert created.status_code == 201
    holiday = created.json()

    duplicate = client.post(
        "/api/v1/holidays",
        headers=headers,
        json={"holiday_date": "2026-08-15", "reason": "Duplicate"},
    )
    assert duplicate.status_code == 409

    filtered = client.get(
        "/api/v1/holidays",
        headers=headers,
        params={"start_date": "2026-08-01", "end_date": "2026-08-31"},
    )
    assert filtered.status_code == 200
    assert filtered.json()["total"] == 1

    updated = client.put(
        f"/api/v1/holidays/{holiday['id']}",
        headers=headers,
        json={"reason": "National Independence Day"},
    )
    assert updated.status_code == 200
    assert updated.json()["reason"] == "National Independence Day"

    deleted = client.delete(f"/api/v1/holidays/{holiday['id']}", headers=headers)
    assert deleted.status_code == 204
    assert client.get(f"/api/v1/holidays/{holiday['id']}", headers=headers).status_code == 404


def test_holiday_date_range_is_validated(client: TestClient) -> None:
    response = client.get(
        "/api/v1/holidays",
        headers=_authorization_header(client),
        params={"start_date": "2026-08-31", "end_date": "2026-08-01"},
    )
    assert response.status_code == 422
