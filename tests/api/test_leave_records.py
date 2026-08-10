"""API tests for leave-record ingestion and business-rule validation."""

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

PHONE = "+919876543210"
# Friday, 2026-08-07 in UTC.
RECEIVED_AT = "2026-08-07T09:00:00Z"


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


def _register_teacher(client: TestClient, phone: str = PHONE) -> dict:
    response = client.post(
        "/api/v1/teachers",
        headers=_authorization_header(client),
        json={"name": "Anita Rao", "phone_number": phone, "department": "Science"},
    )
    assert response.status_code == 201
    return response.json()


def _ingest(
    client: TestClient,
    message: str,
    *,
    phone: str = PHONE,
    received_at: str = RECEIVED_AT,
    headers: dict | None = None,
):
    return client.post(
        "/api/v1/leave-records/ingest",
        headers=headers or _authorization_header(client),
        json={"phone_number": phone, "original_message": message, "received_at": received_at},
    )


def test_ingest_requires_authentication(client: TestClient) -> None:
    assert client.post("/api/v1/leave-records/ingest", json={}).status_code == 401


def test_ingest_half_leave_persists_record(client: TestClient) -> None:
    teacher = _register_teacher(client)
    response = _ingest(client, "Half leave today")
    assert response.status_code == 201
    record = response.json()
    assert record["teacher_id"] == teacher["id"]
    assert record["leave_date"] == "2026-08-07"
    assert record["event_type"] == "half_leave"
    assert record["original_message"] == "Half leave today"


def test_ingest_late_coming_records_arrival_time(client: TestClient) -> None:
    _register_teacher(client)
    response = _ingest(client, "Coming late today at 2 PM")
    assert response.status_code == 201
    record = response.json()
    assert record["event_type"] == "late_coming"
    assert record["arrival_time"] == "14:00:00"


def test_ingest_unknown_teacher_is_404(client: TestClient) -> None:
    response = _ingest(client, "Half leave today", phone="+919111111111")
    assert response.status_code == 404


def test_ingest_from_inactive_teacher_is_403(client: TestClient) -> None:
    teacher = _register_teacher(client)
    headers = _authorization_header(client)
    assert (
        client.delete(f"/api/v1/teachers/{teacher['id']}", headers=headers).status_code == 204
    )
    response = _ingest(client, "Half leave today", headers=headers)
    assert response.status_code == 403


def test_ingest_on_sunday_is_rejected(client: TestClient) -> None:
    _register_teacher(client)
    # Sunday, 2026-08-09.
    response = _ingest(client, "Half leave today", received_at="2026-08-09T09:00:00Z")
    assert response.status_code == 422


def test_ingest_on_configured_holiday_is_rejected(client: TestClient) -> None:
    _register_teacher(client)
    headers = _authorization_header(client)
    holiday = client.post(
        "/api/v1/holidays",
        headers=headers,
        json={"holiday_date": "2026-08-10", "reason": "Local festival"},
    )
    assert holiday.status_code == 201
    # "Monday" from Friday 2026-08-07 resolves to 2026-08-10.
    response = _ingest(client, "Full leave on Monday", headers=headers)
    assert response.status_code == 422


def test_duplicate_event_is_rejected(client: TestClient) -> None:
    _register_teacher(client)
    first = _ingest(client, "Half leave today")
    assert first.status_code == 201
    duplicate = _ingest(client, "Half leave today")
    assert duplicate.status_code == 409


def test_phone_number_is_normalized_before_lookup(client: TestClient) -> None:
    _register_teacher(client, phone="+919876543210")
    # National-format numbers are rejected as ambiguous.
    response = _ingest(client, "Half leave today", phone="9876543210")
    assert response.status_code == 422


def test_list_records_filters_and_pagination(client: TestClient) -> None:
    teacher = _register_teacher(client)
    headers = _authorization_header(client)
    assert _ingest(client, "Half leave today", headers=headers).status_code == 201
    assert _ingest(client, "Full leave tomorrow", headers=headers).status_code == 201

    listing = client.get(
        "/api/v1/leave-records",
        headers=headers,
        params={
            "teacher_id": teacher["id"],
            "start_date": "2026-08-07",
            "end_date": "2026-08-08",
        },
    )
    assert listing.status_code == 200
    body = listing.json()
    assert body["total"] == 2
    # Newest first.
    assert [item["event_type"] for item in body["items"]] == ["full_leave", "half_leave"]

    by_type = client.get(
        "/api/v1/leave-records",
        headers=headers,
        params={"event_type": "half_leave"},
    )
    assert by_type.status_code == 200
    filtered = by_type.json()
    assert filtered["total"] == 1
    assert filtered["items"][0]["event_type"] == "half_leave"


def test_get_record_returns_one(client: TestClient) -> None:
    teacher = _register_teacher(client)
    headers = _authorization_header(client)
    created = _ingest(client, "Half leave today", headers=headers).json()

    fetched = client.get(f"/api/v1/leave-records/{created['id']}", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["teacher_id"] == teacher["id"]

    assert client.get("/api/v1/leave-records/999999", headers=headers).status_code == 404
