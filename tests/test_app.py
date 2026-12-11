import httpx
import pytest
from fastapi.testclient import TestClient

from main import app


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv(
        "DISCORD_WEBHOOK_URL",
        "https://discord.com/api/webhooks/test/token",
    )
    with TestClient(app) as test_client:
        yield test_client


def test_health_endpoint(client: TestClient) -> None:
    response = client.get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_forwards_firing_and_resolved_alerts(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sent_requests: list[dict] = []

    async def fake_post(
        self: httpx.AsyncClient,
        url: str,
        *,
        json: dict,
    ) -> httpx.Response:
        sent_requests.append({"url": url, "json": json})
        return httpx.Response(204)

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)

    response = client.post(
        "/alerts",
        json={
            "status": "firing",
            "alerts": [
                {
                    "status": "firing",
                    "labels": {
                        "alertname": "HighMemory",
                        "severity": "critical",
                        "name": "app-1",
                    },
                    "annotations": {"description": "Uso de memória elevado."},
                    "startsAt": "2026-12-11T12:00:00Z",
                },
                {
                    "status": "resolved",
                    "labels": {
                        "alertname": "HighMemory",
                        "severity": "critical",
                    },
                    "annotations": {"summary": "O alerta foi resolvido."},
                },
            ],
        },
    )

    assert response.status_code == 200
    assert response.json() == {"status": "sent", "processed": 2}
    assert len(sent_requests) == 1

    embeds = sent_requests[0]["json"]["embeds"]
    assert len(embeds) == 2
    assert embeds[0]["title"] == "[FIRING] HighMemory"
    assert embeds[0]["color"] == 0xE74C3C
    assert embeds[0]["description"] == "Uso de memória elevado."
    assert embeds[1]["title"] == "[RESOLVED] HighMemory"
    assert embeds[1]["color"] == 0x2ECC71


def test_empty_alert_group_does_not_call_discord(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def unexpected_post(
        self: httpx.AsyncClient,
        url: str,
        *,
        json: dict,
    ) -> httpx.Response:
        raise AssertionError("Discord não deveria ser chamado para um grupo vazio.")

    monkeypatch.setattr(httpx.AsyncClient, "post", unexpected_post)

    response = client.post("/alerts", json={"status": "resolved", "alerts": []})

    assert response.status_code == 200
    assert response.json() == {"status": "ignored", "processed": 0}


def test_discord_error_returns_502(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def failed_post(
        self: httpx.AsyncClient,
        url: str,
        *,
        json: dict,
    ) -> httpx.Response:
        return httpx.Response(500)

    monkeypatch.setattr(httpx.AsyncClient, "post", failed_post)

    response = client.post(
        "/alerts",
        json={
            "alerts": [
                {
                    "status": "firing",
                    "labels": {"alertname": "TestAlert"},
                    "annotations": {"description": "Falha simulada."},
                }
            ]
        },
    )

    assert response.status_code == 502
    assert "Discord" in response.json()["detail"]


def test_missing_discord_webhook_returns_503(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("DISCORD_WEBHOOK_URL")

    response = client.post("/alerts", json={"alerts": []})

    assert response.status_code == 503
