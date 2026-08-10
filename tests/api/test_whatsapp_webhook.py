"""API tests for the WhatsApp webhook endpoint."""

from collections.abc import Generator

import pytest
from app.api.routes.whatsapp import get_whatsapp_provider
from app.core.config import get_settings
from app.database.base import Base
from app.database.session import get_db_session
from app.main import app
from app.models.teacher import Teacher
from app.whatsapp.providers import WhatsAppProvider
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

WEBHOOK_TOKEN = "test-webhook-token"
PHONE = "+919876543210"


class RecordingProvider(WhatsAppProvider):
    """Test adapter that records outbound messages instead of sending."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []

    def send_message(self, phone_number: str, body: str) -> None:
        self.sent.append((phone_number, body))


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient, None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    testing_session = sessionmaker(bind=engine, expire_on_commit=False)

    # Route the shared token to a test value and swap the provider for a stub.
    monkeypatch.setenv("WHATSAPP_WEBHOOK_TOKEN", WEBHOOK_TOKEN)
    monkeypatch.setenv("WHATSAPP_BRIDGE_URL", "")
    get_settings.cache_clear()

    def override_database_session() -> Generator[Session, None, None]:
        with testing_session() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_database_session

    with testing_session() as session:
        session.add(Teacher(name="Anita Rao", phone_number=PHONE, department="Science"))
        session.commit()

    provider = RecordingProvider()

    def _override_provider() -> WhatsAppProvider:
        return provider

    app.dependency_overrides[get_whatsapp_provider] = _override_provider
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    get_settings.cache_clear()
    engine.dispose()


def _payload(message: str = "Half leave today") -> dict:
    return {
        "phone_number": PHONE,
        "original_message": message,
        "received_at": "2026-08-07T09:00:00Z",
    }


def _webhook_headers() -> dict[str, str]:
    return {"X-Webhook-Token": WEBHOOK_TOKEN}


def test_webhook_records_leave_and_replies(client: TestClient) -> None:
    response = client.post("/api/v1/whatsapp/webhook", json=_payload(), headers=_webhook_headers())
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "processed"
    assert body["record_id"] is not None
    assert "Half leave recorded for today" in body["reply"]


def test_webhook_requires_token(client: TestClient) -> None:
    response = client.post("/api/v1/whatsapp/webhook", json=_payload())
    assert response.status_code == 401


def test_webhook_rejects_wrong_token(client: TestClient) -> None:
    response = client.post(
        "/api/v1/whatsapp/webhook",
        json=_payload(),
        headers={"X-Webhook-Token": "wrong-token"},
    )
    assert response.status_code == 401
