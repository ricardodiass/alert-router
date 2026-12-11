import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field


class Alert(BaseModel):
    model_config = ConfigDict(extra="allow")

    status: str = "firing"
    labels: dict[str, str] = Field(default_factory=dict)
    annotations: dict[str, str] = Field(default_factory=dict)
    starts_at: datetime | None = Field(default=None, alias="startsAt")


class AlertmanagerPayload(BaseModel):
    model_config = ConfigDict(extra="allow")

    alerts: list[Alert] = Field(default_factory=list)


@asynccontextmanager
async def lifespan(app: FastAPI):
    timeout = httpx.Timeout(10.0, connect=5.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        app.state.discord_client = client
        yield


app = FastAPI(
    title="Alert Router",
    description="Recebe alertas do Prometheus Alertmanager e encaminha notificações para o Discord.",
    version="1.0.0",
    lifespan=lifespan,
)


def truncate(value: str, limit: int) -> str:
    if len(value) <= limit:
        return value
    return value[: limit - 1] + "…"


def build_discord_embed(alert: Alert) -> dict[str, Any]:
    alert_status = alert.status.lower()
    severity = alert.labels.get("severity", "unknown")
    alert_name = alert.labels.get("alertname", "Alerta sem nome")
    description = (
        alert.annotations.get("description")
        or alert.annotations.get("summary")
        or "Nenhuma descrição foi informada."
    )

    colors = {
        "firing": 0xE74C3C,
        "resolved": 0x2ECC71,
    }

    embed: dict[str, Any] = {
        "title": truncate(f"[{alert_status.upper()}] {alert_name}", 256),
        "description": truncate(description, 4096),
        "color": colors.get(alert_status, 0xF1C40F),
        "fields": [
            {"name": "Severidade", "value": truncate(severity, 1024), "inline": True},
            {"name": "Status", "value": truncate(alert_status, 1024), "inline": True},
        ],
    }

    resource = alert.labels.get("name") or alert.labels.get("instance")
    if resource:
        embed["fields"].append(
            {"name": "Recurso", "value": truncate(resource, 1024), "inline": False}
        )

    if alert.starts_at:
        timestamp = alert.starts_at
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)
        embed["timestamp"] = timestamp.isoformat()

    return embed


@app.get("/")
async def read_root() -> dict[str, str]:
    return {"service": "Alert Router", "status": "ok"}


@app.get("/healthz")
async def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/alerts")
async def receive_alerts(
    payload: AlertmanagerPayload,
    request: Request,
) -> dict[str, int | str]:
    webhook_url = os.getenv("DISCORD_WEBHOOK_URL")
    if not webhook_url:
        raise HTTPException(
            status_code=503,
            detail="O webhook do Discord não está configurado.",
        )

    if not payload.alerts:
        return {"status": "ignored", "processed": 0}

    client: httpx.AsyncClient = request.app.state.discord_client
    embeds = [build_discord_embed(alert) for alert in payload.alerts]

    try:
        # A API do Discord aceita no máximo 10 embeds por mensagem.
        for offset in range(0, len(embeds), 10):
            batch = embeds[offset : offset + 10]
            response = await client.post(webhook_url, json={"embeds": batch})
            if response.is_error:
                raise HTTPException(
                    status_code=502,
                    detail="O Discord rejeitou a notificação. O Alertmanager poderá tentar novamente.",
                )
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502,
            detail="Não foi possível conectar ao Discord. O Alertmanager poderá tentar novamente.",
        ) from exc

    return {"status": "sent", "processed": len(embeds)}
