from pathlib import Path

from app.config import get_settings
from app.database import Database, utc_now


def test_fts_filters_by_parser_and_chunk_strategy(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "documind-test.db"))
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    get_settings.cache_clear()
    try:
        db = Database()
        db.create_document("doc-1", "report.pdf", str(tmp_path / "report.pdf"), "hash")
        base = {
            "document_id": "doc-1",
            "page_number": 2,
            "section": "Revenue",
            "content_type": "text",
            "created_at": utc_now(),
        }
        db.add_chunk({
            **base, "id": "patram-hier", "parser": "patram", "strategy": "hierarchical",
            "text": "Total revenue was 125 crore.",
        })
        db.add_chunk({
            **base, "id": "patram-fixed", "parser": "patram", "strategy": "fixed",
            "text": "Total revenue was 125 crore in the fixed window.",
        })
        db.add_chunk({
            **base, "id": "native-hier", "parser": "native", "strategy": "hierarchical",
            "text": "Total revenue was 125 crore in the native text layer.",
        })

        hierarchical = db.search_fts("revenue 125", "patram", "hierarchical", None, 10)
        fixed = db.search_fts("revenue 125", "patram", "fixed", None, 10)
        native = db.search_fts("revenue 125", "native", "hierarchical", None, 10)
        assert [row["chunk_id"] for row in hierarchical] == ["patram-hier"]
        assert [row["chunk_id"] for row in fixed] == ["patram-fixed"]
        assert [row["chunk_id"] for row in native] == ["native-hier"]
    finally:
        get_settings.cache_clear()


def test_legacy_fts_index_is_migrated_without_losing_chunks(tmp_path: Path, monkeypatch):
    import sqlite3

    path = tmp_path / "legacy.db"
    connection = sqlite3.connect(path)
    connection.executescript(
        """
        CREATE TABLE documents (
            id TEXT PRIMARY KEY, filename TEXT NOT NULL, stored_path TEXT NOT NULL,
            sha256 TEXT NOT NULL, page_count INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'ready', created_at TEXT NOT NULL, error TEXT
        );
        CREATE TABLE pages (
            id TEXT PRIMARY KEY, document_id TEXT NOT NULL, page_number INTEGER NOT NULL,
            image_path TEXT NOT NULL DEFAULT '', native_text TEXT NOT NULL DEFAULT '',
            patram_text TEXT NOT NULL DEFAULT '', parse_format TEXT NOT NULL DEFAULT 'markdown',
            created_at TEXT NOT NULL, UNIQUE(document_id, page_number)
        );
        CREATE TABLE chunks (
            id TEXT PRIMARY KEY, document_id TEXT NOT NULL, page_number INTEGER NOT NULL,
            parser TEXT NOT NULL, strategy TEXT NOT NULL DEFAULT 'hierarchical',
            section TEXT NOT NULL DEFAULT '', content_type TEXT NOT NULL DEFAULT 'text',
            text TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE VIRTUAL TABLE chunks_fts USING fts5(
            chunk_id UNINDEXED, document_id UNINDEXED, page_number UNINDEXED,
            parser UNINDEXED, text, tokenize='unicode61'
        );
        INSERT INTO documents VALUES ('doc-old', 'old.pdf', 'old.pdf', 'hash', 1, 'ready', 'now', NULL);
        INSERT INTO chunks VALUES ('chunk-old', 'doc-old', 1, 'native', 'hierarchical', 'legacy', 'text', 'migration preserved this record', 'now');
        INSERT INTO chunks_fts VALUES ('chunk-old', 'doc-old', 1, 'native', 'migration preserved this record');
        """
    )
    connection.commit()
    connection.close()

    monkeypatch.setenv("SQLITE_PATH", str(path))
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    get_settings.cache_clear()
    try:
        db = Database()
        rows = db.search_fts("migration preserved", "native", "hierarchical", None, 5)
        assert [row["chunk_id"] for row in rows] == ["chunk-old"]
        with db.connect() as conn:
            columns = {row["name"] for row in conn.execute("PRAGMA table_info(chunks_fts)")}
        assert "strategy" in columns
    finally:
        get_settings.cache_clear()


def test_ingestion_job_status_roundtrip(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "jobs.db"))
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    get_settings.cache_clear()
    try:
        db = Database()
        db.create_document(
            "doc-job", "report.pdf", str(tmp_path / "report.pdf"), "hash",
            source_type="pdf", file_size=123, status="queued",
        )
        db.create_ingestion_job("job-1", "doc-job")
        assert db.get_document("doc-job")["status"] == "queued"
        assert db.get_ingestion_job("job-1")["status"] == "queued"

        db.update_ingestion_job("job-1", "completed", result={"page_count": 12})
        job = db.get_ingestion_job("job-1")
        assert job["status"] == "completed"
        assert job["result"] == {"page_count": 12}
    finally:
        get_settings.cache_clear()
