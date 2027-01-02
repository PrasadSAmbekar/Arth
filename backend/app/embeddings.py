import logging
import os
import tempfile
from functools import lru_cache
from typing import Iterable

from fastembed import TextEmbedding

from .config import get_settings

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def get_embedding_model() -> TextEmbedding:
    settings = get_settings()

    cache_dir = os.path.join(tempfile.gettempdir(), "arth-fastembed")
    os.makedirs(cache_dir, exist_ok=True)

    try:
        logger.info(
            "Loading embedding model: %s, cache: %s",
            settings.embedding_model,
            cache_dir,
        )

        model = TextEmbedding(
            model_name=settings.embedding_model,
            cache_dir=cache_dir,
            threads=2,
        )

        logger.info("Embedding model loaded successfully")
        return model

    except Exception:
        logger.exception(
            "Failed to initialize embedding model: %s",
            settings.embedding_model,
        )
        raise


def embed_documents(texts: Iterable[str]) -> list[list[float]]:
    prepared = [f"passage: {text}" for text in texts]

    if not prepared:
        return []

    model = get_embedding_model()

    return [
        vector.tolist()
        for vector in model.embed(prepared)
    ]


def embed_query(text: str) -> list[float]:
    model = get_embedding_model()

    return next(
        model.query_embed(f"query: {text}")
    ).tolist()
