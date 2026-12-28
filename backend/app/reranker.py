"""Optional cross-encoder reranking with a safe RRF-only fallback.

The application does not download a second model unless RERANKER_MODEL is explicitly
configured. This keeps the default install lightweight and preserves existing ranking.
"""
from __future__ import annotations

import logging
from functools import lru_cache
from typing import Any

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _load_cross_encoder(model_name: str):
    from sentence_transformers import CrossEncoder

    return CrossEncoder(model_name)


def rerank_candidates(
    question: str,
    candidates: list[dict[str, Any]],
    model_name: str = "",
    candidate_limit: int = 24,
) -> list[dict[str, Any]]:
    if not model_name or not candidates:
        return candidates

    bounded = candidates[: max(1, candidate_limit)]
    try:
        model = _load_cross_encoder(model_name)
        pairs = [
            (
                question,
                "\n".join(
                    value for value in (
                        str(item.get("section") or ""),
                        str(item.get("content_type") or ""),
                        str(item.get("text") or "")[:5000],
                    ) if value
                ),
            )
            for item in bounded
        ]
        scores = model.predict(pairs, show_progress_bar=False)
        rescored = []
        for item, score in zip(bounded, scores):
            row = dict(item)
            row["reranker_score"] = float(score)
            rescored.append(row)
        rescored.sort(key=lambda item: item.get("reranker_score", float("-inf")), reverse=True)
        return rescored + candidates[len(bounded):]
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        logger.warning("Cross-encoder reranking unavailable; keeping hybrid RRF order: %s", exc)
        return candidates
