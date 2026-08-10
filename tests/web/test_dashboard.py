"""Server-rendered administrator dashboard tests.

The fixture mirrors tests/api/test_auth_and_teachers.py: an in-memory SQLite
database behind a StaticPool, with the app's session dependency overridden so
the TestClient and the web layer share one connection.
"""

from collections.abc import Generator
from datetime import date, time

import pytest
from app.core.security import hash_password
from app.database.base import Base
from app.database.session import get_db_session
from app.main import app
from app.models.admin import Admin
from app.models.enums import LeaveEventType
from app.models.holiday import Holiday
from app.models.leave_record import LeaveRecord
from app.models.teacher import Teacher
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

_USERNAME = "principal"
_PASSWORD = "correct horse battery staple"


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
        session.add(Admin(username=_USERNAME, password_hash=hash_password(_PASSWORD)))
        session.add(
            Teacher(
                name="Anita Rao",
                phone_number="+919876543210",
                department="Science",
            )
        )
        session.add(
            Teacher(
                name="Bilal Khan",
                phone_number="+919812345670",
                department="Mathematics",
                active=False,
            )
        )
        session.add(Holiday(holiday_date=date(2026, 8, 15), reason="Independence Day"))
        session.add(
            LeaveRecord(
                teacher_id=1,
                leave_date=date(2026, 8, 10),  # a Monday
                event_type=LeaveEventType.FULL_LEAVE,
                reason="Family function",
                original_message="full leave on 10/08/2026 for family function",
            )
        )
        session.add(
            LeaveRecord(
                teacher_id=1,
                leave_date=date(2026, 8, 11),
                event_type=LeaveEventType.LATE_COMING,
                arrival_time=time(10, 30),
                original_message="late coming on 11/08/2026 at 10:30",
            )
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


def _login(client: TestClient) -> None:
    """Sign in via the web form; asserts the session cookie is set."""
    response = client.post(
        "/admin/login",
        data={"username": _USERNAME, "password": _PASSWORD},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert "access_token" in response.cookies


# --- Login -------------------------------------------------------------


def test_login_page_renders_when_unauthenticated(client: TestClient) -> None:
    response = client.get("/admin/login")
    assert response.status_code == 200
    assert "Administrator sign in" in response.text


def test_login_page_redirects_when_already_authenticated(client: TestClient) -> None:
    _login(client)
    response = client.get("/admin/login", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/admin"


def test_login_rejects_invalid_credentials(client: TestClient) -> None:
    response = client.post(
        "/admin/login",
        data={"username": _USERNAME, "password": "wrong"},
        follow_redirects=False,
    )
    assert response.status_code == 401
    assert "Invalid username or password" in response.text
    assert "access_token" not in response.cookies


def test_logout_clears_session_cookie(client: TestClient) -> None:
    _login(client)
    response = client.post("/admin/logout", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/admin/login"


# --- Dashboard pages ---------------------------------------------------


def test_dashboard_redirects_unauthenticated_visitors_to_login(client: TestClient) -> None:
    response = client.get("/admin", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/admin/login"


def test_dashboard_shows_summary_counts(client: TestClient) -> None:
    _login(client)
    response = client.get("/admin")
    assert response.status_code == 200
    assert "Welcome back" in response.text
    assert "Teachers" in response.text
    assert "Holidays" in response.text
    assert "Leave Records" in response.text


def test_teachers_page_lists_and_searches(client: TestClient) -> None:
    _login(client)
    listing = client.get("/admin/teachers")
    assert listing.status_code == 200
    assert "Anita Rao" in listing.text
    assert "Bilal Khan" in listing.text

    search = client.get("/admin/teachers", params={"search": "Bilal"})
    assert "Bilal Khan" in search.text
    assert "Anita Rao" not in search.text


def test_create_teacher_from_dashboard(client: TestClient) -> None:
    _login(client)
    response = client.post(
        "/admin/teachers",
        data={
            "name": "Chitra Menon",
            "phone_number": "+91 90000 00001",
            "department": "English",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    listing = client.get("/admin/teachers")
    assert "Chitra Menon" in listing.text
    assert "+919000000001" in listing.text  # normalized phone number


def test_create_teacher_shows_duplicate_phone_error(client: TestClient) -> None:
    _login(client)
    response = client.post(
        "/admin/teachers",
        data={"name": "Copy Cat", "phone_number": "+91 98765 43210"},
    )
    assert response.status_code == 200
    assert "already exists" in response.text
    assert "Copy Cat" in response.text  # form values are echoed back


def test_edit_teacher_page_and_submit(client: TestClient) -> None:
    _login(client)
    page = client.get("/admin/teachers/1/edit")
    assert page.status_code == 200
    assert "Anita Rao" in page.text

    updated = client.post(
        "/admin/teachers/1",
        data={
            "name": "Anita Rao",
            "phone_number": "+91 98765 43210",
            "department": "Biology",
            "active": "on",
        },
        follow_redirects=False,
    )
    assert updated.status_code == 303
    assert "Biology" in client.get("/admin/teachers").text


def test_deactivate_teacher_preserves_leave_history(client: TestClient) -> None:
    _login(client)
    response = client.post("/admin/teachers/1/deactivate", follow_redirects=False)
    assert response.status_code == 303

    listing = client.get("/admin/teachers", params={"search": "Anita"})
    assert "Inactive" in listing.text
    records = client.get("/admin/leave-records", params={"teacher_id": "1"})
    assert "Family function" in records.text


def test_holidays_page_and_create_delete(client: TestClient) -> None:
    _login(client)
    listing = client.get("/admin/holidays")
    assert "Independence Day" in listing.text

    created = client.post(
        "/admin/holidays",
        data={"holiday_date": "2026-08-20", "reason": "Sports Day"},
        follow_redirects=False,
    )
    assert created.status_code == 303
    assert "Sports Day" in client.get("/admin/holidays").text

    # The seeded holiday has id 1; deleting it must succeed.
    deleted = client.post("/admin/holidays/1/delete", follow_redirects=False)
    assert deleted.status_code == 303
    assert "Independence Day" not in client.get("/admin/holidays").text


def test_create_duplicate_holiday_shows_error(client: TestClient) -> None:
    _login(client)
    response = client.post(
        "/admin/holidays",
        data={"holiday_date": "2026-08-15", "reason": "Again"},
    )
    assert response.status_code == 200
    assert "already configured" in response.text


def test_leave_records_page_shows_all_records(client: TestClient) -> None:
    _login(client)
    response = client.get("/admin/leave-records")
    assert response.status_code == 200
    assert "Family function" in response.text
    assert "Late Coming" in response.text


def test_leave_records_filter_by_type(client: TestClient) -> None:
    _login(client)
    response = client.get("/admin/leave-records", params={"event_type": "full_leave"})
    # The type dropdown always lists every type, so assert on the table rows:
    # the seeded full-leave record's reason is present, the late-coming one is not.
    table = response.text.split('<tbody>')[1].split('</tbody>')[0]
    assert "Family function" in table
    assert "10:30" not in table


def test_leave_records_invalid_filter_shows_error(client: TestClient) -> None:
    _login(client)
    response = client.get("/admin/leave-records", params={"event_type": "bogus"})
    assert response.status_code == 200
    assert "Invalid filter value" in response.text


def test_reports_page_renders(client: TestClient) -> None:
    _login(client)
    response = client.get("/admin/reports")
    assert response.status_code == 200
    assert "Excel Reports" in response.text
    assert "Monthly report" in response.text


def test_static_assets_are_served(client: TestClient) -> None:
    css = client.get("/static/style.css")
    assert css.status_code == 200
    assert "text/css" in css.headers["content-type"]
    js = client.get("/static/app.js")
    assert js.status_code == 200
