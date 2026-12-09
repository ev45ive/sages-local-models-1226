"""Zależności FastAPI: obiekty utworzone w lifespan (app.state)."""

from typing import Annotated

from fastapi import Depends, Request
from psycopg_pool import AsyncConnectionPool

from rag.config import Settings
from rag.contracts import ChatServiceProtocol


def get_pool(request: Request) -> AsyncConnectionPool:
    return request.app.state.pool


def get_chat(request: Request) -> ChatServiceProtocol:
    return request.app.state.chat


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


Pool = Annotated[AsyncConnectionPool, Depends(get_pool)]
Chat = Annotated[ChatServiceProtocol, Depends(get_chat)]
AppSettings = Annotated[Settings, Depends(get_app_settings)]
