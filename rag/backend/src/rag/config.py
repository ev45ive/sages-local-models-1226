"""Konfiguracja z .env / zmiennych środowiskowych (docs/rag-architecture.md, sekcja 11)."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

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

    # Retrieval (docs/rag-architecture.md, sekcja 7)
    retrieve_k_vector: int = Field(30, ge=1)
    retrieve_k_trigram: int = Field(30, ge=1)
    hnsw_ef_search: int = Field(100, ge=10)  # >= retrieve_k_vector; większy = dokładniej, wolniej
    trigram_threshold: float = Field(0.5, gt=0, le=1)  # pg_trgm.word_similarity_threshold per słowo
    rrf_k: int = Field(60, ge=1)
    rerank_candidates: int = Field(20, ge=1)
    final_k: int = Field(5, ge=1)

    rerank_model: str = "BAAI/bge-reranker-v2-m3"
    rerank_device: str = "cpu"
    rerank_max_length: int = Field(512, ge=64)  # tokeny pary (pytanie + fragment)
    rerank_min_score: float | None = None  # wynik po sigmoidzie 0..1; None = bez progu

    # Czat / graf LangGraph (etap 3)
    # "hybrid" domyślnie: reranker na CPU to ~21 s / pytanie. "rerank" po przeniesieniu na GPU.
    chat_retrieval_mode: Literal["vector", "trigram", "hybrid", "rerank"] = "hybrid"
    chat_num_ctx: int = Field(8192, ge=2048)  # domyślny kontekst Ollamy nie zmieści 5 fragmentów + historii
    chat_temperature: float = Field(0.1, ge=0, le=2)
    chat_history_messages: int = Field(10, ge=0)  # ile ostatnich wiadomości trafia do condense/generate
    self_query_enabled: bool = True

    # API (etap 4)
    api_host: str = "127.0.0.1"
    api_port: int = 8000
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
