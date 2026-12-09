"""Konfiguracja z .env / zmiennych środowiskowych (docs/rag-architecture.md, sekcja 11)."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "postgresql://rag:rag@localhost:5432/rag"
    ollama_base_url: str = "http://localhost:11434"

    chat_model: str = "qwen2.5:1.5b"
    embed_model: str = "bge-m3"
    embed_dim: int = 1024
    embed_batch_size: int = Field(32, ge=1)

    pdf_dir: Path = Path("../../data/pdfs")
    chunk_size: int = Field(1000, ge=100)
    chunk_overlap: int = Field(150, ge=0)


@lru_cache
def get_settings() -> Settings:
    return Settings()
