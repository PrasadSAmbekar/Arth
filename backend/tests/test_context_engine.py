from pathlib import Path

from app.config import get_settings
from app.context_engine import ContextEngine
from app.database import Database, utc_now


def test_context_expansion_adds_parent_and_relevant_neighbor(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "documind.db"))
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("CONTEXT_NEIGHBOR_PAGES", "1")
    get_settings.cache_clear()
    try:
        db = Database()
        db.create_document("doc-1", "report.pdf", str(tmp_path / "report.pdf"), "hash", "pdf", 100)
        db.add_page({
            "id": "page-1", "document_id": "doc-1", "page_number": 1,
            "native_text": "System architecture overview.", "patram_text": "System architecture overview.",
            "page_label": "Page 1", "metadata": {"source_type": "pdf"},
        })
        db.add_page({
            "id": "page-2", "document_id": "doc-1", "page_number": 2,
            "native_text": "The architecture uses encrypted communication and key rotation.",
            "patram_text": "The architecture uses encrypted communication and key rotation.",
            "page_label": "Page 2", "metadata": {"source_type": "pdf"},
        })
        db.add_chunk({
            "id": "parent-1", "document_id": "doc-1", "page_number": 1, "parser": "native",
            "strategy": "parent", "text": "Architecture section: service layout, encrypted communication.",
        }, searchable=False)
        db.add_chunk({
            "id": "child-1", "document_id": "doc-1", "page_number": 1, "parser": "native",
            "strategy": "hierarchical", "text": "System architecture overview.", "parent_chunk_id": "parent-1",
        })
        db.finish_document("doc-1", 2)

        hits = [{
            "chunk_id": "child-1", "document_id": "doc-1", "filename": "report.pdf",
            "page_number": 1, "page_label": "Page 1", "source_type": "pdf",
            "text": "System architecture overview.", "parent_chunk_id": "parent-1", "rrf_score": 0.02,
        }]
        expanded = ContextEngine(db).expand(hits, "How does encrypted communication work?", "native")

        assert expanded[0]["parent_context"].startswith("Architecture section")
        assert len(expanded) == 2
        assert expanded[1]["page_number"] == 2
        assert expanded[1]["context_expanded"] is True
    finally:
        get_settings.cache_clear()



def test_evidence_budget_reserves_a_slot_for_adjacent_context():
    expanded = [
        {"chunk_id": f"primary-{index}", "rrf_score": 1.0 - index * 0.1}
        for index in range(4)
    ] + [
        {"chunk_id": "neighbor-1", "context_expanded": True, "rrf_score": 0.5},
        {"chunk_id": "neighbor-2", "context_expanded": True, "rrf_score": 0.4},
    ]

    selected = ContextEngine.select_evidence(expanded, 4)

    assert [item["chunk_id"] for item in selected] == [
        "primary-0", "primary-1", "primary-2", "neighbor-1",
    ]
