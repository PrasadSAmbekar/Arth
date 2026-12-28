import uuid
from functools import lru_cache
from typing import Any

from qdrant_client import QdrantClient, models

from .config import get_settings


@lru_cache(maxsize=1)
def get_qdrant() -> QdrantClient:
    settings = get_settings()
    if settings.qdrant_url:
        client = QdrantClient(url=settings.qdrant_url, api_key=settings.qdrant_api_key)
    else:
        client = QdrantClient(path=str(settings.qdrant_path))
    if not client.collection_exists(settings.qdrant_collection):
        client.create_collection(
            collection_name=settings.qdrant_collection,
            vectors_config=models.VectorParams(size=settings.embedding_dimension, distance=models.Distance.COSINE),
        )
    else:
        info = client.get_collection(settings.qdrant_collection)
        configured_vectors = info.config.params.vectors
        existing_size = configured_vectors.size if hasattr(configured_vectors, "size") else None
        if existing_size is not None and existing_size != settings.embedding_dimension:
            raise RuntimeError(
                f"Qdrant collection '{settings.qdrant_collection}' uses {existing_size}-dimensional vectors, "
                f"but EMBEDDING_DIMENSION is {settings.embedding_dimension}. Use a new QDRANT_COLLECTION or "
                "clear the old vector collection and re-index all documents."
            )
    return client


def upsert_chunk(chunk_id: str, vector: list[float], payload: dict[str, Any]) -> None:
    settings = get_settings()
    get_qdrant().upsert(
        collection_name=settings.qdrant_collection,
        points=[models.PointStruct(id=str(uuid.UUID(chunk_id)), vector=vector, payload=payload)],
        wait=True,
    )


def dense_search(
    vector: list[float], parser: str, strategy: str, limit: int, document_ids: list[str] | None = None
) -> list[dict[str, Any]]:
    settings = get_settings()
    conditions = [
        models.FieldCondition(key="parser", match=models.MatchValue(value=parser)),
        models.FieldCondition(key="strategy", match=models.MatchValue(value=strategy)),
    ]
    if document_ids:
        conditions.append(models.FieldCondition(key="document_id", match=models.MatchAny(any=document_ids)))
    result = get_qdrant().query_points(
        collection_name=settings.qdrant_collection,
        query=vector,
        query_filter=models.Filter(must=conditions),
        limit=limit,
        with_payload=True,
    )
    return [
        {"chunk_id": str(point.id), "score": float(point.score), **(point.payload or {})}
        for point in result.points
    ]


def delete_document_vectors(document_id: str) -> None:
    settings = get_settings()
    get_qdrant().delete(
        collection_name=settings.qdrant_collection,
        points_selector=models.FilterSelector(
            filter=models.Filter(must=[models.FieldCondition(key="document_id", match=models.MatchValue(value=document_id))])
        ),
        wait=True,
    )
