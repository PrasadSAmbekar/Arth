from pydantic import BaseModel, Field


class AskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=2000)
    pipeline: str = Field(default="patram", pattern="^(patram|native)$")
    chunk_strategy: str = Field(default="hierarchical", pattern="^(hierarchical|fixed)$")
    top_k: int = Field(default=5, ge=1, le=10)
    document_ids: list[str] | None = None
    collection_id: str | None = None
    conversation_id: str | None = None


class Citation(BaseModel):
    document_id: str
    filename: str
    page_number: int
    page_label: str = ""
    source_type: str = "pdf"
    section: str | None = None
    content_type: str | None = None
    excerpt: str
    page_image_url: str | None = None
    page_content_url: str | None = None


class AskResponse(BaseModel):
    answer: str
    not_found: bool
    citations: list[Citation]
    reason: str = ""
    pipeline: str
    chunk_strategy: str = "hierarchical"
    retrieved_count: int
    latency_ms: int
    conversation_id: str | None = None
