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


def test_login_rejects_invalid_credentials(client: TestClient) -> None:
    response = client.post(
        "/api/v1/auth/login", json={"username": "principal", "password": "wrong"}
    )
    assert response.status_code == 401


def test_teacher_crud_is_authenticated_and_soft_deletes(client: TestClient) -> None:
    unauthenticated = client.get("/api/v1/teachers")
    assert unauthenticated.status_code == 401

    headers = _authorization_header(client)
    create_response = client.post(
        "/api/v1/teachers",
        headers=headers,
        json={
            "name": "Anita Rao",
            "phone_number": "+91 98765 43210",
            "department": "Science",
        },
    )
    assert create_response.status_code == 201
    teacher = create_response.json()
    assert teacher["phone_number"] == "+919876543210"
    assert teacher["active"] is True

    listing = client.get("/api/v1/teachers", headers=headers, params={"search": "Anita"})
    assert listing.status_code == 200
    assert listing.json()["total"] == 1

    update_response = client.put(
        f"/api/v1/teachers/{teacher['id']}",
        headers=headers,
        json={"department": "Mathematics"},
    )
    assert update_response.status_code == 200
    assert update_response.json()["department"] == "Mathematics"

    delete_response = client.delete(f"/api/v1/teachers/{teacher['id']}", headers=headers)
    assert delete_response.status_code == 204
    inactive_listing = client.get("/api/v1/teachers", headers=headers, params={"active": "false"})
    assert inactive_listing.json()["total"] == 1


def test_teacher_phone_number_must_be_unique(client: TestClient) -> None:
    headers = _authorization_header(client)
    payload = {"name": "Anita Rao", "phone_number": "+919876543210"}
    assert client.post("/api/v1/teachers", headers=headers, json=payload).status_code == 201
    duplicate = client.post(
        "/api/v1/teachers",
        headers=headers,
        json={"name": "Another Teacher", "phone_number": "0091 98765 43210"},
    )
    assert duplicate.status_code == 409
