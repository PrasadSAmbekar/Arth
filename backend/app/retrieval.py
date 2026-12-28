from typing import Any

from .config import get_settings
from .database import Database
from .embeddings import embed_query
from .reranker import rerank_candidates
from .vector_store import dense_search


def _query_coverage(question: str, text: str) -> float:
    import re
    q = {term.lower() for term in re.findall(r"[\w\u0900-\u097F]{3,}", question, flags=re.UNICODE)}
    body = {term.lower() for term in re.findall(r"[\w\u0900-\u097F]{3,}", text, flags=re.UNICODE)}
    return len(q & body) / max(1, len(q))


def hybrid_search(
    db: Database,
    question: str,
    parser: str = "patram",
    strategy: str = "hierarchical",
    top_k: int | None = None,
    document_ids: list[str] | None = None,
) -> list[dict[str, Any]]:
    settings = get_settings()
    top_k = top_k or settings.retrieval_top_k
    # None means search the whole workspace; an explicit empty list means search nothing.
    if document_ids is not None and not document_ids:
        return []
    candidates = max(settings.retrieval_candidates, top_k * 3)
    vector = embed_query(question)
    dense = dense_search(vector, parser, strategy, candidates, document_ids)
    lexical = db.search_fts(question, parser, strategy, document_ids, candidates)

    # Reciprocal Rank Fusion combines semantic and keyword ranks without comparing
    # their incompatible raw score scales. A small coverage feature breaks close ties.
    fused: dict[str, dict[str, Any]] = {}
    for rank, item in enumerate(dense, start=1):
        chunk_id = str(item.get("chunk_id") or item.get("id"))
        row = fused.setdefault(chunk_id, dict(item))
        row["rrf_score"] = row.get("rrf_score", 0.0) + 1.0 / (60 + rank)
        row["dense_rank"] = rank
        row["dense_score"] = item.get("score")
    for rank, item in enumerate(lexical, start=1):
        chunk_id = str(item["chunk_id"])
        row = fused.setdefault(chunk_id, dict(item))
        row["rrf_score"] = row.get("rrf_score", 0.0) + 1.0 / (60 + rank)
        row["bm25_rank"] = rank

    ranked = sorted(
        fused.values(),
        key=lambda item: item.get("rrf_score", 0) + 0.0008 * _query_coverage(question, str(item.get("text", ""))),
        reverse=True,
    )
    ranked = rerank_candidates(
        question, ranked, model_name=settings.reranker_model,
        candidate_limit=settings.reranker_candidate_limit,
    )
    page_seen: set[tuple[str, int]] = set()
    output: list[dict[str, Any]] = []
    for item in ranked:
        key = (str(item["document_id"]), int(item["page_number"]))
        if key in page_seen:
            continue
        page_seen.add(key)
        page = db.get_page(key[0], key[1])
        document = db.get_document(key[0]) or {}
        item["image_path"] = (page or {}).get("image_path") or item.get("image_path") or ""
        item["page_text"] = (page.get("patram_text") if parser == "patram" else page.get("native_text")) if page else ""
        item["page_label"] = (page or {}).get("page_label") or item.get("page_label") or f"Page {key[1]}"
        item["source_type"] = document.get("source_type") or item.get("source_type", "pdf")
        item["filename"] = document.get("filename") or item.get("filename", "Document")
        output.append(item)
        if len(output) >= top_k:
            break
    return output[:top_k]
