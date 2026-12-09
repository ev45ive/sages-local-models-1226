import logging
from typing import Literal

import httpx
from fastapi import APIRouter
from pydantic import BaseModel

from rag.api import db
from rag.api.deps import AppSettings, Pool

router = APIRouter(tags=["health"])
log = logging.getLogger(__name__)


class Health(BaseModel):
    status: Literal["ok", "degraded"]
    db: bool
    ollama: bool


@router.get("/health", response_model=Health)
async def health(pool: Pool, settings: AppSettings) -> Health:
    try:
        db_ok = await db.ping(pool)
    except Exception as exc:  # noqa: BLE001 - health ma raportować, a nie padać
        log.warning("health: baza niedostępna: %s", exc)
        db_ok = False

    try:
        async with httpx.AsyncClient(timeout=3) as client:
            resp = await client.get(f"{settings.ollama_base_url.rstrip('/')}/api/tags")
        ollama_ok = resp.status_code == 200
    except httpx.HTTPError as exc:
        log.warning("health: Ollama niedostępna: %s", exc)
        ollama_ok = False

    return Health(status="ok" if db_ok and ollama_ok else "degraded", db=db_ok, ollama=ollama_ok)
