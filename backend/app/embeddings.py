import json
import logging
import os
import threading
from functools import lru_cache
from typing import Iterable

from gradio_client import Client

logger = logging.getLogger(__name__)

# Small batches keep Gradio request/response payloads manageable.
EMBEDDING_BATCH_SIZE = 16
EMBEDDING_API_NAME = "/embed_texts"
_embedding_call_lock = threading.Lock()


@lru_cache(maxsize=1)
def get_embedding_client() -> Client:
    """Create one Gradio client per warm Vercel function instance."""
    space_url = os.getenv("ARTH_EMBEDDING_SPACE_URL", "").strip()
    if not space_url:
        raise RuntimeError("ARTH_EMBEDDING_SPACE_URL is not configured.")

    hf_token = os.getenv("HF_TOKEN") or None
    logger.info("Connecting to Arth embedding Space: %s", space_url)
    return Client(space_url, token=hf_token, verbose=False)


def _embed_batch(texts: list[str]) -> list[list[float]]:
    api_key = os.getenv("ARTH_EMBEDDING_API_KEY", "")
    if not api_key:
        raise RuntimeError("ARTH_EMBEDDING_API_KEY is not configured in Vercel.")

    payload = {"texts": texts, "api_key": api_key}

    try:
        # The Space queue is configured for one concurrent job; serialize calls
        # from this warm backend instance rather than flooding its queue.
        with _embedding_call_lock:
            result = get_embedding_client().predict(
                payload,
                api_name=EMBEDDING_API_NAME,
            )

        if isinstance(result, str):
            result = json.loads(result)
        if not isinstance(result, dict):
            raise RuntimeError(
                f"Unexpected embedding response: {type(result).__name__}"
            )

        vectors = result.get("embeddings")
        if not isinstance(vectors, list) or len(vectors) != len(texts):
            raise RuntimeError("Embedding Space returned an invalid number of vectors.")

        for vector in vectors:
            if not isinstance(vector, list) or len(vector) != 1024:
                raise RuntimeError(
                    "Embedding Space returned a vector with an unexpected dimension; expected 1024."
                )

        return vectors
    except Exception:
        logger.exception("Remote embedding request to Hugging Face Space failed.")
        raise


def _embed_texts(texts: list[str]) -> list[list[float]]:
    vectors: list[list[float]] = []
    for start in range(0, len(texts), EMBEDDING_BATCH_SIZE):
        vectors.extend(_embed_batch(texts[start : start + EMBEDDING_BATCH_SIZE]))
    return vectors


def embed_documents(texts: Iterable[str]) -> list[list[float]]:
    # E5 passage prefix for stored document chunks.
    prepared = [f"passage: {text}" for text in texts]
    if not prepared:
        return []
    return _embed_texts(prepared)


def embed_query(text: str) -> list[float]:
    # E5 query prefix. Use the same embed method so the prefix is not duplicated.
    return _embed_texts([f"query: {text}"])[0]
