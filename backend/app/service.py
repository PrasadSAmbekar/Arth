import re
import time
from typing import Any

from .config import get_settings
from .context_engine import ContextEngine
from .database import Database
from .patram import PatramClient
from .retrieval import hybrid_search


_FOLLOW_UP_MARKERS = {
    "it", "its", "they", "them", "those", "that", "these", "there", "this", "their",
    "what about", "how about", "why", "which one", "the previous", "the above",
}


def _is_follow_up(question: str) -> bool:
    value = question.strip().lower()
    words = re.findall(r"\w+", value)
    return len(words) <= 9 or any(marker in value for marker in _FOLLOW_UP_MARKERS)


class QuestionAnswerService:
    def __init__(self, db: Database, patram: PatramClient | None = None) -> None:
        self.db = db
        self.patram = patram or PatramClient()
        self.context_engine = ContextEngine(db)

    def ask(
        self,
        question: str,
        pipeline: str,
        chunk_strategy: str,
        top_k: int,
        document_ids: list[str] | None = None,
        conversation_id: str | None = None,
    ) -> dict[str, Any]:
        started = time.perf_counter()
        history: list[dict[str, str]] = []
        retrieval_query = question
        if conversation_id:
            history = self.db.get_recent_context(
                conversation_id, get_settings().conversation_context_messages
            )
            if _is_follow_up(question):
                previous_user = next((item["content"] for item in reversed(history) if item["role"] == "user"), "")
                if previous_user:
                    retrieval_query = f"Previous topic: {previous_user}\nFollow-up question: {question}"

        hits = hybrid_search(
            self.db, retrieval_query, parser=pipeline, strategy=chunk_strategy,
            top_k=top_k, document_ids=document_ids,
        )
        expanded = self.context_engine.expand(hits, question, pipeline)
        evidence = self.context_engine.select_evidence(expanded, get_settings().answer_max_pages)
        if not evidence:
            result = {
                "answer": "Not found in the provided documents.", "not_found": True,
                "citations": [], "reason": "No relevant indexed pages were retrieved.",
                "pipeline": pipeline, "chunk_strategy": chunk_strategy,
                "retrieved_count": 0,
            }
        else:
            model_result = self.patram.answer(
                question, evidence, include_page_images=(pipeline == "patram"),
                conversation_context=history,
            )
            source_map = {f"S{index}": hit for index, hit in enumerate(evidence, start=1)}
            citations = []
            if not model_result["not_found"]:
                for source_id in model_result["citations"]:
                    hit = source_map[source_id]
                    page = self.db.get_page(hit["document_id"], int(hit["page_number"]))
                    image_path = (page or {}).get("image_path") or ""
                    excerpt = str(hit.get("text", ""))[:700]
                    citations.append({
                        "document_id": hit["document_id"], "filename": hit["filename"],
                        "page_number": int(hit["page_number"]),
                        "page_label": hit.get("page_label") or f"Page {hit['page_number']}",
                        "source_type": hit.get("source_type", "pdf"),
                        "section": hit.get("section") or None,
                        "content_type": hit.get("content_type") or "text",
                        "excerpt": excerpt,
                        "page_image_url": (
                            f"/api/documents/{hit['document_id']}/pages/{hit['page_number']}/image" if image_path else None
                        ),
                        "page_content_url": f"/api/documents/{hit['document_id']}/pages/{hit['page_number']}/content",
                    })
            if not citations:
                model_result["answer"] = "Not found in the provided documents."
                model_result["not_found"] = True
                model_result["citations"] = []
            result = {
                "answer": model_result["answer"], "not_found": model_result["not_found"],
                "citations": citations, "reason": model_result.get("reason", ""),
                "pipeline": pipeline, "chunk_strategy": chunk_strategy,
                "retrieved_count": len(hits),
            }

        result["latency_ms"] = int((time.perf_counter() - started) * 1000)
        result["conversation_id"] = conversation_id
        if conversation_id:
            self.db.add_message(conversation_id, "user", question, {"document_ids": document_ids or []})
            self.db.add_message(conversation_id, "assistant", result["answer"], {
                "citations": result["citations"], "not_found": result["not_found"],
            })
        return result
