from functools import lru_cache
from typing import Iterable

from fastembed import TextEmbedding

from .config import get_settings


@lru_cache(maxsize=1)
def get_embedding_model() -> TextEmbedding:
    settings = get_settings()
    return TextEmbedding(model_name=settings.embedding_model)


def embed_documents(texts: Iterable[str]) -> list[list[float]]:
    # E5 models are trained with explicit passage/query prefixes.
    prepared = [f"passage: {text}" for text in texts]
    return [vector.tolist() for vector in get_embedding_model().embed(prepared)]


def embed_query(text: str) -> list[float]:
    return next(get_embedding_model().query_embed(f"query: {text}")).tolist()
