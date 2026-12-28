
import os
from functools import lru_cache
from pathlib import Path

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def get_default_data_dir() -> Path:
    if os.getenv("VERCEL") == "1":
        return Path("/tmp/arth-data")
    return Path("./data")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Arth"

    data_dir: Path = Field(default_factory=get_default_data_dir)
    upload_dir: Path | None = None
    page_dir: Path | None = None
    sqlite_path: Path | None = None
    qdrant_path: Path | None = None

    qdrant_url: str | None = None
    qdrant_api_key: str | None = None
    qdrant_collection: str = "document_chunks"

    patram_base_url: str = "http://localhost:8001/v1"
    patram_api_key: str = "EMPTY"
    patram_model: str = "patram"
    patram_timeout_seconds: int = 240
    patram_max_new_tokens: int = 1800

    embedding_model: str = "intfloat/multilingual-e5-large"
    embedding_dimension: int = 1024
    chunk_max_chars: int = 1800
    chunk_overlap_chars: int = 180

    retrieval_top_k: int = 8
    retrieval_candidates: int = 24
    reranker_model: str = ""
    reranker_candidate_limit: int = 24

    answer_max_pages: int = 4
    answer_max_evidence_chars: int = 4200
    parent_context_max_chars: int = 7200
    context_neighbor_pages: int = 1
    conversation_context_messages: int = 8

    render_dpi: int = 150
    max_pdf_pages: int = 250
    max_upload_mb: int = 60

    cors_origins: str = (
        "http://localhost:5173,http://127.0.0.1:5173"
    )

    @model_validator(mode="after")
    def configure_storage_paths(self):
        is_vercel = os.getenv("VERCEL") == "1"

        if is_vercel and not self.data_dir.is_absolute():
            self.data_dir = Path("/tmp/arth-data")

        if self.upload_dir is None:
            self.upload_dir = self.data_dir / "uploads"
        elif is_vercel and not self.upload_dir.is_absolute():
            self.upload_dir = self.data_dir / "uploads"

        if self.page_dir is None:
            self.page_dir = self.data_dir / "pages"
        elif is_vercel and not self.page_dir.is_absolute():
            self.page_dir = self.data_dir / "pages"

        if self.sqlite_path is None:
            self.sqlite_path = self.data_dir / "arth.db"
        elif is_vercel and not self.sqlite_path.is_absolute():
            self.sqlite_path = self.data_dir / "arth.db"

        if self.qdrant_path is None:
            self.qdrant_path = self.data_dir / "qdrant"
        elif is_vercel and not self.qdrant_path.is_absolute():
            self.qdrant_path = self.data_dir / "qdrant"

        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [
            origin.strip().rstrip("/")
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]

    def prepare_dirs(self) -> None:
        paths = (
            self.data_dir,
            self.upload_dir,
            self.page_dir,
            self.qdrant_path,
            self.sqlite_path.parent,
        )

        for path in paths:
            if path is not None:
                path.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    settings.prepare_dirs()
    return settings
