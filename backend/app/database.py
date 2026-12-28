import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import get_settings


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Database:
    """SQLite metadata store with additive migrations for existing DocuMind databases."""

    def __init__(self) -> None:
        self.path: Path = get_settings().sqlite_path
        self.init_db()

    @contextmanager
    def connect(self):
        conn = sqlite3.connect(self.path, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    @staticmethod
    def _add_columns(conn: sqlite3.Connection, table: str, columns: dict[str, str]) -> None:
        existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
        for name, declaration in columns.items():
            if name not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {declaration}")

    def init_db(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS documents (
                    id TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    stored_path TEXT NOT NULL,
                    sha256 TEXT NOT NULL,
                    page_count INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL DEFAULT 'processing',
                    created_at TEXT NOT NULL,
                    error TEXT
                );
                CREATE TABLE IF NOT EXISTS pages (
                    id TEXT PRIMARY KEY,
                    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                    page_number INTEGER NOT NULL,
                    image_path TEXT NOT NULL DEFAULT '',
                    native_text TEXT NOT NULL DEFAULT '',
                    patram_text TEXT NOT NULL DEFAULT '',
                    parse_format TEXT NOT NULL DEFAULT 'markdown',
                    created_at TEXT NOT NULL,
                    UNIQUE(document_id, page_number)
                );
                CREATE TABLE IF NOT EXISTS chunks (
                    id TEXT PRIMARY KEY,
                    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                    page_number INTEGER NOT NULL,
                    parser TEXT NOT NULL,
                    strategy TEXT NOT NULL DEFAULT 'hierarchical',
                    section TEXT NOT NULL DEFAULT '',
                    content_type TEXT NOT NULL DEFAULT 'text',
                    text TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_pages_doc ON pages(document_id, page_number);
                CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
                    chunk_id UNINDEXED, document_id UNINDEXED, page_number UNINDEXED,
                    parser UNINDEXED, strategy UNINDEXED, text, tokenize='unicode61'
                );
                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL DEFAULT 'New conversation',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS messages (
                    id TEXT PRIMARY KEY,
                    conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_messages_conversation ON messages(conversation_id, created_at);
                CREATE TABLE IF NOT EXISTS collections (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS ingestion_jobs (
                    id TEXT PRIMARY KEY,
                    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                    status TEXT NOT NULL DEFAULT 'queued',
                    error TEXT NOT NULL DEFAULT '',
                    result_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_ingestion_jobs_document ON ingestion_jobs(document_id, created_at);
                CREATE TABLE IF NOT EXISTS collection_documents (
                    collection_id TEXT NOT NULL REFERENCES collections(id) ON DELETE CASCADE,
                    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                    PRIMARY KEY(collection_id, document_id)
                );
                """
            )
            self._add_columns(conn, "documents", {
                "source_type": "TEXT NOT NULL DEFAULT 'pdf'",
                "file_size": "INTEGER NOT NULL DEFAULT 0",
                "summary": "TEXT NOT NULL DEFAULT ''",
            })
            self._add_columns(conn, "pages", {
                "page_label": "TEXT NOT NULL DEFAULT ''",
                "section_id": "TEXT NOT NULL DEFAULT ''",
                "metadata_json": "TEXT NOT NULL DEFAULT '{}'",
            })
            self._add_columns(conn, "chunks", {
                "parent_chunk_id": "TEXT NOT NULL DEFAULT ''",
                "section_id": "TEXT NOT NULL DEFAULT ''",
                "page_label": "TEXT NOT NULL DEFAULT ''",
                "metadata_json": "TEXT NOT NULL DEFAULT '{}'",
            })
            conn.execute("CREATE INDEX IF NOT EXISTS idx_chunks_doc_parser_strategy ON chunks(document_id, parser, strategy)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_chunks_parent ON chunks(parent_chunk_id)")
            fts_columns = {row["name"] for row in conn.execute("PRAGMA table_info(chunks_fts)")}
            if "strategy" not in fts_columns:
                conn.execute("DROP TABLE chunks_fts")
                conn.execute(
                    """CREATE VIRTUAL TABLE chunks_fts USING fts5(
                        chunk_id UNINDEXED, document_id UNINDEXED, page_number UNINDEXED,
                        parser UNINDEXED, strategy UNINDEXED, text, tokenize='unicode61'
                    )"""
                )
                conn.execute(
                    """INSERT INTO chunks_fts(chunk_id, document_id, page_number, parser, strategy, text)
                       SELECT id, document_id, page_number, parser, strategy, text
                       FROM chunks WHERE strategy != 'parent'"""
                )

    def create_document(
        self, document_id: str, filename: str, stored_path: str, sha256: str,
        source_type: str = "pdf", file_size: int = 0, status: str = "processing",
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                """INSERT INTO documents
                   (id, filename, stored_path, sha256, created_at, source_type, file_size, status)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (document_id, filename, stored_path, sha256, utc_now(), source_type, file_size, status),
            )

    def finish_document(self, document_id: str, page_count: int) -> None:
        with self.connect() as conn:
            conn.execute("UPDATE documents SET page_count = ?, status = 'ready', error = NULL WHERE id = ?", (page_count, document_id))

    def fail_document(self, document_id: str, error: str) -> None:
        with self.connect() as conn:
            conn.execute("UPDATE documents SET status = 'failed', error = ? WHERE id = ?", (error[:1500], document_id))

    def set_document_status(self, document_id: str, status: str, error: str = "") -> None:
        with self.connect() as conn:
            conn.execute(
                "UPDATE documents SET status = ?, error = ? WHERE id = ?",
                (status, error[:1500], document_id),
            )

    def create_ingestion_job(self, job_id: str, document_id: str) -> None:
        now = utc_now()
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO ingestion_jobs(id, document_id, status, created_at, updated_at) VALUES (?, ?, 'queued', ?, ?)",
                (job_id, document_id, now, now),
            )

    def update_ingestion_job(
        self, job_id: str, status: str, error: str = "", result: dict[str, Any] | None = None,
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                "UPDATE ingestion_jobs SET status = ?, error = ?, result_json = ?, updated_at = ? WHERE id = ?",
                (status, error[:1500], json.dumps(result or {}, ensure_ascii=False), utc_now(), job_id),
            )

    def get_ingestion_job(self, job_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM ingestion_jobs WHERE id = ?", (job_id,)).fetchone()
            if not row:
                return None
            data = dict(row)
            try:
                data["result"] = json.loads(data.pop("result_json", "{}"))
            except json.JSONDecodeError:
                data["result"] = {}
            return data

    def set_document_summary(self, document_id: str, summary: str) -> None:
        with self.connect() as conn:
            conn.execute("UPDATE documents SET summary = ? WHERE id = ?", (summary[:12000], document_id))

    def add_page(self, row: dict[str, Any]) -> None:
        values = {
            "id": row["id"], "document_id": row["document_id"], "page_number": row["page_number"],
            "image_path": row.get("image_path", "") or "", "native_text": row.get("native_text", ""),
            "patram_text": row.get("patram_text", ""), "parse_format": row.get("parse_format", "markdown"),
            "created_at": row.get("created_at", utc_now()), "page_label": row.get("page_label", ""),
            "section_id": row.get("section_id", ""),
            "metadata_json": json.dumps(row.get("metadata", {}), ensure_ascii=False),
        }
        with self.connect() as conn:
            conn.execute(
                """INSERT OR REPLACE INTO pages
                   (id, document_id, page_number, image_path, native_text, patram_text, parse_format,
                    created_at, page_label, section_id, metadata_json)
                   VALUES (:id, :document_id, :page_number, :image_path, :native_text, :patram_text,
                           :parse_format, :created_at, :page_label, :section_id, :metadata_json)""",
                values,
            )

    def add_chunk(self, row: dict[str, Any], searchable: bool = True) -> None:
        values = {
            "id": row["id"], "document_id": row["document_id"], "page_number": row["page_number"],
            "parser": row["parser"], "strategy": row.get("strategy", "hierarchical"),
            "section": row.get("section", ""), "content_type": row.get("content_type", "text"),
            "text": row["text"], "created_at": row.get("created_at", utc_now()),
            "parent_chunk_id": row.get("parent_chunk_id", ""), "section_id": row.get("section_id", ""),
            "page_label": row.get("page_label", ""),
            "metadata_json": json.dumps(row.get("metadata", {}), ensure_ascii=False),
        }
        with self.connect() as conn:
            conn.execute(
                """INSERT INTO chunks
                   (id, document_id, page_number, parser, strategy, section, content_type, text, created_at,
                    parent_chunk_id, section_id, page_label, metadata_json)
                   VALUES (:id, :document_id, :page_number, :parser, :strategy, :section, :content_type,
                           :text, :created_at, :parent_chunk_id, :section_id, :page_label, :metadata_json)""",
                values,
            )
            if searchable and values["strategy"] != "parent":
                conn.execute(
                    "INSERT INTO chunks_fts(chunk_id, document_id, page_number, parser, strategy, text) VALUES (?, ?, ?, ?, ?, ?)",
                    (values["id"], values["document_id"], values["page_number"], values["parser"], values["strategy"], values["text"]),
                )

    def list_documents(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """SELECT id, filename, page_count, status, created_at, error, source_type, file_size, summary
                   FROM documents ORDER BY created_at DESC"""
            ).fetchall()
            return [dict(row) for row in rows]

    def get_document(self, document_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM documents WHERE id = ?", (document_id,)).fetchone()
            return dict(row) if row else None

    def get_documents_by_names(self, names: list[str]) -> dict[str, str]:
        if not names:
            return {}
        placeholders = ",".join("?" for _ in names)
        with self.connect() as conn:
            rows = conn.execute(
                f"SELECT id, filename FROM documents WHERE filename IN ({placeholders}) AND status = 'ready'", names
            ).fetchall()
        return {row["filename"]: row["id"] for row in rows}

    def get_page(self, document_id: str, page_number: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM pages WHERE document_id = ? AND page_number = ?", (document_id, page_number)
            ).fetchone()
            if not row:
                return None
            data = dict(row)
            try:
                data["metadata"] = json.loads(data.pop("metadata_json", "{}"))
            except json.JSONDecodeError:
                data["metadata"] = {}
            return data

    def get_chunk(self, chunk_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM chunks WHERE id = ?", (chunk_id,)).fetchone()
            if not row:
                return None
            data = dict(row)
            try:
                data["metadata"] = json.loads(data.pop("metadata_json", "{}"))
            except json.JSONDecodeError:
                data["metadata"] = {}
            return data

    def get_document_pages(self, document_id: str, limit: int = 250) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM pages WHERE document_id = ? ORDER BY page_number LIMIT ?", (document_id, limit)
            ).fetchall()
            output = []
            for row in rows:
                data = dict(row)
                try:
                    data["metadata"] = json.loads(data.pop("metadata_json", "{}"))
                except json.JSONDecodeError:
                    data["metadata"] = {}
                output.append(data)
            return output

    def search_fts(self, query: str, parser: str, strategy: str, document_ids: list[str] | None, limit: int) -> list[dict[str, Any]]:
        import re
        terms = re.findall(r"[\w\u0900-\u097F]+", query, flags=re.UNICODE)
        if not terms:
            return []
        expression = " OR ".join(f'"{term.replace(chr(34), "")}"' for term in terms[:24])
        params: list[Any] = [expression, parser, strategy]
        where = "chunks_fts MATCH ? AND chunks_fts.parser = ? AND chunks_fts.strategy = ?"
        if document_ids:
            where += " AND chunks_fts.document_id IN (" + ",".join("?" for _ in document_ids) + ")"
            params.extend(document_ids)
        params.append(limit)
        with self.connect() as conn:
            rows = conn.execute(
                f"""SELECT chunks_fts.chunk_id, chunks_fts.document_id, chunks_fts.page_number,
                           chunks_fts.parser, chunks_fts.strategy, chunks_fts.text, bm25(chunks_fts) AS rank,
                           c.section, c.content_type, c.parent_chunk_id, c.section_id, c.page_label,
                           d.filename, d.source_type
                    FROM chunks_fts
                    JOIN chunks c ON c.id = chunks_fts.chunk_id
                    JOIN documents d ON d.id = chunks_fts.document_id
                    WHERE {where}
                    ORDER BY rank ASC LIMIT ?""",
                params,
            ).fetchall()
            return [dict(row) for row in rows]

    def clear_document_content(self, document_id: str) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM chunks_fts WHERE document_id = ?", (document_id,))
            conn.execute("DELETE FROM chunks WHERE document_id = ?", (document_id,))
            conn.execute("DELETE FROM pages WHERE document_id = ?", (document_id,))

    def delete_document(self, document_id: str) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM chunks_fts WHERE document_id = ?", (document_id,))
            conn.execute("DELETE FROM documents WHERE id = ?", (document_id,))

    def chunk_counts(self) -> dict[str, int]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT parser || '_' || strategy AS key, COUNT(*) AS count FROM chunks WHERE strategy != 'parent' GROUP BY parser, strategy"
            ).fetchall()
            return {row["key"]: int(row["count"]) for row in rows}

    # Conversation memory is deliberately stored separately from document chunks.
    def create_conversation(self, conversation_id: str, title: str = "New conversation") -> None:
        now = utc_now()
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO conversations(id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (conversation_id, title[:120], now, now),
            )

    def conversation_exists(self, conversation_id: str) -> bool:
        with self.connect() as conn:
            return conn.execute("SELECT 1 FROM conversations WHERE id = ?", (conversation_id,)).fetchone() is not None

    def list_conversations(self, limit: int = 30) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT id, title, created_at, updated_at FROM conversations ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(row) for row in rows]

    def add_message(self, conversation_id: str, role: str, content: str, metadata: dict[str, Any] | None = None) -> None:
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO messages(id, conversation_id, role, content, metadata_json, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (str(uuid.uuid4()), conversation_id,
                 role, content, json.dumps(metadata or {}, ensure_ascii=False), utc_now()),
            )
            conn.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (utc_now(), conversation_id))

    def get_messages(self, conversation_id: str, limit: int = 30) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT id, role, content, metadata_json, created_at FROM messages WHERE conversation_id = ? ORDER BY created_at DESC LIMIT ?",
                (conversation_id, limit),
            ).fetchall()
            result = []
            for row in reversed(rows):
                item = dict(row)
                try:
                    item["metadata"] = json.loads(item.pop("metadata_json", "{}"))
                except json.JSONDecodeError:
                    item["metadata"] = {}
                result.append(item)
            return result

    def get_recent_context(self, conversation_id: str, limit: int = 8) -> list[dict[str, str]]:
        messages = self.get_messages(conversation_id, limit)
        return [{"role": item["role"], "content": item["content"]} for item in messages]

    def create_collection(self, collection_id: str, name: str, description: str = "") -> None:
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO collections(id, name, description, created_at) VALUES (?, ?, ?, ?)",
                (collection_id, name[:120], description[:500], utc_now()),
            )

    def list_collections(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """SELECT c.id, c.name, c.description, c.created_at, COUNT(cd.document_id) AS document_count
                   FROM collections c LEFT JOIN collection_documents cd ON cd.collection_id = c.id
                   GROUP BY c.id ORDER BY c.created_at DESC"""
            ).fetchall()
            return [dict(row) for row in rows]

    def set_collection_documents(self, collection_id: str, document_ids: list[str]) -> None:
        with self.connect() as conn:
            exists = conn.execute("SELECT 1 FROM collections WHERE id = ?", (collection_id,)).fetchone()
            if not exists:
                raise ValueError("Collection not found")
            if document_ids:
                placeholders = ",".join("?" for _ in document_ids)
                found = {
                    row["id"] for row in conn.execute(
                        f"SELECT id FROM documents WHERE id IN ({placeholders}) AND status = 'ready'",
                        document_ids,
                    ).fetchall()
                }
                missing = set(document_ids) - found
                if missing:
                    raise ValueError("One or more documents do not exist or are not ready")
            conn.execute("DELETE FROM collection_documents WHERE collection_id = ?", (collection_id,))
            for document_id in document_ids:
                conn.execute(
                    "INSERT OR IGNORE INTO collection_documents(collection_id, document_id) VALUES (?, ?)",
                    (collection_id, document_id),
                )

    def collection_document_ids(self, collection_id: str) -> list[str]:
        with self.connect() as conn:
            rows = conn.execute("SELECT document_id FROM collection_documents WHERE collection_id = ?", (collection_id,)).fetchall()
            return [row["document_id"] for row in rows]


_db: Database | None = None


def get_db() -> Database:
    global _db
    if _db is None:
        _db = Database()
    return _db
