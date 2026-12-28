import re
from typing import Any

from .config import get_settings
from .database import Database


def _terms(value: str) -> set[str]:
    return {item.lower() for item in re.findall(r"[\w\u0900-\u097F]{3,}", value, flags=re.UNICODE)}


def _coverage(question_terms: set[str], content: str) -> float:
    if not question_terms:
        return 0.0
    return len(question_terms & _terms(content)) / len(question_terms)


class ContextEngine:
    """Expands retrieved child chunks into bounded, traceable document context."""

    def __init__(self, db: Database) -> None:
        self.db = db
        self.settings = get_settings()

    def expand(self, hits: list[dict[str, Any]], question: str, parser: str) -> list[dict[str, Any]]:
        if not hits:
            return []
        terms = _terms(question)
        primary: list[dict[str, Any]] = []
        adjacent: list[dict[str, Any]] = []
        seen_pages: set[tuple[str, int]] = set()

        for hit in hits:
            key = (str(hit["document_id"]), int(hit["page_number"]))
            if key in seen_pages:
                continue
            seen_pages.add(key)
            enriched = dict(hit)
            parent_id = str(hit.get("parent_chunk_id") or "")
            parent = self.db.get_chunk(parent_id) if parent_id else None
            parent_text = str(parent.get("text", "")) if parent else ""
            if parent_text and parent_text.strip() != str(hit.get("text", "")).strip():
                enriched["parent_context"] = parent_text[: self.settings.parent_context_max_chars]
            else:
                enriched["parent_context"] = ""
            page = self.db.get_page(key[0], key[1])
            if page:
                enriched["image_path"] = page.get("image_path") or ""
                enriched["image_paths"] = page.get("metadata", {}).get("image_paths", [])
                enriched["page_label"] = page.get("page_label") or hit.get("page_label") or f"Page {key[1]}"
                enriched["source_type"] = page.get("metadata", {}).get("source_type") or hit.get("source_type", "pdf")
                enriched["page_text"] = page.get("patram_text" if parser == "patram" else "native_text", "")
            primary.append(enriched)

        # Neighbour pages are retained as separate evidence entries. That way, when
        # Patram relies on them, it can cite their actual original page/slide/sheet.
        for hit in primary:
            document_id = str(hit["document_id"])
            page_number = int(hit["page_number"])
            for delta in range(1, self.settings.context_neighbor_pages + 1):
                for candidate_page in (page_number - delta, page_number + delta):
                    key = (document_id, candidate_page)
                    if candidate_page < 1 or key in seen_pages:
                        continue
                    neighbor = self.db.get_page(document_id, candidate_page)
                    if not neighbor:
                        continue
                    neighbor_text = str(neighbor.get("patram_text" if parser == "patram" else "native_text", ""))
                    if not neighbor_text.strip() or _coverage(terms, neighbor_text) < 0.16:
                        continue
                    seen_pages.add(key)
                    document = self.db.get_document(document_id) or {}
                    adjacent.append({
                        "chunk_id": f"context-{document_id}-{candidate_page}",
                        "document_id": document_id,
                        "filename": document.get("filename", hit.get("filename", "Document")),
                        "source_type": document.get("source_type", hit.get("source_type", "pdf")),
                        "page_number": candidate_page,
                        "page_label": neighbor.get("page_label") or f"Page {candidate_page}",
                        "section": "Adjacent context", "content_type": "context",
                        "text": neighbor_text[: self.settings.answer_max_evidence_chars],
                        "page_text": neighbor_text,
                        "image_path": neighbor.get("image_path") or "",
                        "image_paths": neighbor.get("metadata", {}).get("image_paths", []),
                        "parent_context": "", "rrf_score": float(hit.get("rrf_score", 0)) * 0.75,
                        "context_expanded": True,
                    })
        return primary + adjacent

    @staticmethod
    def select_evidence(expanded: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
        """Keep the strongest matches while reserving a small slot for adjacent context."""
        if limit <= 0 or not expanded:
            return []
        primary = [item for item in expanded if not item.get("context_expanded")]
        adjacent = [item for item in expanded if item.get("context_expanded")]
        if not primary:
            return adjacent[:limit]
        if not adjacent or limit == 1:
            return primary[:limit]
        neighbor_slots = min(len(adjacent), max(1, limit // 4))
        primary_slots = max(1, limit - neighbor_slots)
        selected = primary[:primary_slots]
        selected.extend(adjacent[: limit - len(selected)])
        return selected[:limit]
