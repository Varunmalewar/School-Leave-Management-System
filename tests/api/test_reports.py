"""API tests for monthly and yearly Excel report generation."""

from collections.abc import Generator
from io import BytesIO

import pytest
from app.core.security import hash_password
from app.database.base import Base
from app.database.session import get_db_session
from app.main import app
from app.models.admin import Admin
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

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


def _seed_leave_data(client: TestClient) -> None:
    headers = _authorization_header(client)
    teacher = client.post(
        "/api/v1/teachers",
        headers=headers,
        json={"name": "Anita Rao", "phone_number": "+919876543210", "department": "Science"},
    )
    assert teacher.status_code == 201
    for message in ("Half leave today", "Full leave tomorrow"):
        response = client.post(
            "/api/v1/leave-records/ingest",
            headers=headers,
            json={
                "phone_number": "+919876543210",
                "original_message": message,
                "received_at": RECEIVED_AT,
            },
        )
        assert response.status_code == 201


def test_monthly_report_returns_excel_workbook(client: TestClient) -> None:
    _seed_leave_data(client)
    response = client.post(
        "/api/v1/reports/monthly",
        headers=_authorization_header(client),
        json={"year": 2026, "month": 8},
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/vnd.openxmlformats")
    assert "leave-report-2026-08.xlsx" in response.headers["content-disposition"]

    workbook = load_workbook(BytesIO(response.content))
    sheet = workbook["Monthly Leave Report"]
    rows = list(sheet.iter_rows(values_only=True))
    assert len(rows) == 3  # header + two leave records
    assert rows[0][0] == "Teacher Name"
    assert rows[1][0] == "Anita Rao"
    assert rows[1][4] == "half_leave"


def test_monthly_report_is_empty_for_month_without_records(client: TestClient) -> None:
    _seed_leave_data(client)
    response = client.post(
        "/api/v1/reports/monthly",
        headers=_authorization_header(client),
        json={"year": 2026, "month": 1},
    )
    assert response.status_code == 404


def test_yearly_report_returns_excel_workbook(client: TestClient) -> None:
    _seed_leave_data(client)
    response = client.post(
        "/api/v1/reports/yearly",
        headers=_authorization_header(client),
        json={"year": 2026},
    )
    assert response.status_code == 200
    assert "leave-report-2026.xlsx" in response.headers["content-disposition"]

    workbook = load_workbook(BytesIO(response.content))
    sheet = workbook["Yearly Leave Report"]
    rows = list(sheet.iter_rows(values_only=True))
    assert len(rows) == 3
    assert rows[1][0] == "Anita Rao"


def test_report_month_and_year_are_validated(client: TestClient) -> None:
    response = client.post(
        "/api/v1/reports/monthly",
        headers=_authorization_header(client),
        json={"year": 2026, "month": 13},
    )
    assert response.status_code == 422


def test_reports_require_authentication(client: TestClient) -> None:
    response = client.post(
        "/api/v1/reports/monthly", json={"year": 2026, "month": 1}
    )
    assert response.status_code == 401
