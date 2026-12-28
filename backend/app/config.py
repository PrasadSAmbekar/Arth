from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Arth"
    data_dir: Path = Path("./data")
    upload_dir: Path = Path("./data/uploads")
    page_dir: Path = Path("./data/pages")
    sqlite_path: Path = Path("./data/documind.db")
    qdrant_path: Path = Path("./data/qdrant")
    qdrant_url: str | None = None
    qdrant_api_key: str | None = None
    qdrant_collection: str = "document_chunks"

    # The model is served separately (recommended) so the API does not need GPU memory.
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
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def cors_origin_list(self) -> list[str]:
        return [x.strip().rstrip("/") for x in self.cors_origins.split(",") if x.strip()]

    def prepare_dirs(self) -> None:
        for path in (self.data_dir, self.upload_dir, self.page_dir, self.qdrant_path):
            path.mkdir(parents=True, exist_ok=True)
        self.sqlite_path.parent.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    settings.prepare_dirs()
    return settings
