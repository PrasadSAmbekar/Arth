import os
from functools import lru_cache
from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def get_default_data_dir() -> Path:
    """
    Vercel has a read-only application filesystem.
    Use /tmp for temporary writable storage there.
    Use ./data for local development.
    """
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

    # Storage paths
    data_dir: Path = get_default_data_dir()
    upload_dir: Path | None = None
    page_dir: Path | None = None
    sqlite_path: Path | None = None
    qdrant_path: Path | None = None

    qdrant_url: str | None = None
    qdrant_api_key: str | None = None
    qdrant_collection: str = "document_chunks"

    # Patram configuration
    patram_base_url: str = "http://localhost:8001/v1"
    patram_api_key: str = "EMPTY"
    patram_model: str = "patram"
    patram_timeout_seconds: int = 240
    patram_max_new_tokens: int = 1800

    # Embeddings
    embedding_model: str = "intfloat/multilingual-e5-large"
    embedding_dimension: int = 1024

    # Chunking
    chunk_max_chars: int = 1800
    chunk_overlap_chars: int = 180

    # Retrieval
    retrieval_top_k: int = 8
    retrieval_candidates: int = 24

    # Reranker
    reranker_model: str = ""
    reranker_candidate_limit: int = 24

    # Answer generation
    answer_max_pages: int = 4
    answer_max_evidence_chars: int = 4200

    # Context
    parent_context_max_chars: int = 7200
    context_neighbor_pages: int = 1
    conversation_context_messages: int = 8

    # Document processing
    render_dpi: int = 150
    max_pdf_pages: int = 250
    max_upload_mb: int = 60

    # CORS
    cors_origins: str = (
        "http://localhost:5173,"
        "http://127.0.0.1:5173"
    )

    @model_validator(mode="after")
    def configure_storage_paths(self):
        """
        Derive storage paths from DATA_DIR unless
        individual paths were explicitly configured.
        """

        if self.upload_dir is None:
            self.upload_dir = self.data_dir / "uploads"

        if self.page_dir is None:
            self.page_dir = self.data_dir / "pages"

        if self.sqlite_path is None:
            self.sqlite_path = self.data_dir / "documind.db"

        if self.qdrant_path is None:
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
        """
        Create writable storage directories.

        On Vercel these paths must be under /tmp.
        """

        paths = [
            self.data_dir,
            self.upload_dir,
            self.page_dir,
            self.qdrant_path,
            self.sqlite_path.parent,
        ]

        for path in paths:
            if path is not None:
                path.mkdir(
                    parents=True,
                    exist_ok=True,
                )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    settings.prepare_dirs()
    return settings
