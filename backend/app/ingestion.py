import hashlib
import json
import shutil
import uuid
from pathlib import Path
from typing import Any

import fitz

from .chunking import chunk_page, chunk_page_fixed
from .config import get_settings
from .database import Database, utc_now
from .document_parsers import SUPPORTED_EXTENSIONS, DocumentUnit, extract_document_units
from .embeddings import embed_documents
from .patram import PatramClient, PatramError
from .vector_store import delete_document_vectors, upsert_chunk


class IngestionError(RuntimeError):
    pass


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def normalize_for_index(raw: str, parse_format: str) -> str:
    if parse_format == "html":
        from bs4 import BeautifulSoup
        return BeautifulSoup(raw, "html.parser").get_text("\n", strip=True)
    if parse_format == "json":
        try:
            payload = json.loads(raw)
            return json.dumps(payload, ensure_ascii=False, indent=2)
        except json.JSONDecodeError:
            return raw
    return raw


class DocumentIngestor:
    """Ingests PDF and office/text formats into the same page-aware index."""

    def __init__(self, db: Database, patram: PatramClient | None = None) -> None:
        self.db = db
        self.patram = patram or PatramClient()
        self.settings = get_settings()

    def _pdf_units(self, file_path: Path, document_id: str, parse_format: str) -> list[DocumentUnit]:
        units: list[DocumentUnit] = []
        page_dir = self.settings.page_dir / document_id
        page_dir.mkdir(parents=True, exist_ok=True)
        try:
            pdf = fitz.open(file_path)
        except Exception as exc:
            raise IngestionError(f"Could not open PDF: {exc}") from exc
        try:
            if pdf.page_count > self.settings.max_pdf_pages:
                raise IngestionError(
                    f"PDF has {pdf.page_count} pages; configured maximum is {self.settings.max_pdf_pages}. "
                    "Split the PDF and upload the parts."
                )
            patram_online, _ = self.patram.ping()
            matrix = fitz.Matrix(self.settings.render_dpi / 72, self.settings.render_dpi / 72)
            for page_index in range(pdf.page_count):
                page = pdf.load_page(page_index)
                page_number = page_index + 1
                image_path = page_dir / f"page-{page_number:04d}.png"
                page.get_pixmap(matrix=matrix, alpha=False).save(image_path)
                native_text = page.get_text("text", sort=True).strip()
                patram_text = native_text
                if patram_online:
                    try:
                        patram_text = self.patram.parse_page(image_path, parse_format)
                    except PatramError:
                        if len(native_text) < 20:
                            raise
                        patram_text = native_text
                elif len(native_text) < 20:
                    raise IngestionError(
                        f"Page {page_number} appears to be scanned/image-only and has no usable text layer. "
                        "Start the Patram endpoint and re-upload to extract this page."
                    )
                if not patram_text.strip() and native_text:
                    patram_text = native_text
                label = f"Page {page_number}"
                units.append(DocumentUnit(
                    page_number, label, patram_text or native_text, "", {
                        "native_text": native_text, "patram_text": patram_text,
                        "page_width": float(page.rect.width), "page_height": float(page.rect.height),
                    }, [str(image_path.resolve())],
                ))
        finally:
            pdf.close()
        return units

    def _write_page_and_chunks(
        self,
        document_id: str,
        filename: str,
        source_type: str,
        unit: DocumentUnit,
        include_native_baseline: bool,
        parse_format: str,
        total_chunks: dict[str, int],
    ) -> None:
        native_text = str(unit.metadata.get("native_text", unit.text))
        patram_text = str(unit.metadata.get("patram_text", unit.text))
        image_paths = [str(value) for value in unit.image_paths if value]
        image_path = image_paths[0] if image_paths else ""
        section_name = unit.section or unit.page_label or f"Page {unit.page_number}"
        section_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{document_id}:{section_name.casefold()}"))
        self.db.add_page({
            "id": str(uuid.uuid4()), "document_id": document_id, "page_number": unit.page_number,
            "image_path": image_path, "native_text": native_text, "patram_text": patram_text,
            "parse_format": parse_format, "created_at": utc_now(), "page_label": unit.page_label,
            "section_id": section_id, "metadata": {**unit.metadata, "image_paths": image_paths, "source_type": source_type, "section": section_name},
        })

        parser_content = [("patram", normalize_for_index(patram_text, parse_format))]
        if include_native_baseline:
            parser_content.append(("native", normalize_for_index(native_text, parse_format)))

        for parser, content in parser_content:
            if not content.strip():
                continue
            for strategy, chunks in (
                ("hierarchical", chunk_page(content, self.settings.chunk_max_chars, self.settings.chunk_overlap_chars)),
                ("fixed", chunk_page_fixed(content, self.settings.chunk_max_chars, self.settings.chunk_overlap_chars)),
            ):
                # Create a non-searchable parent for each section on this page. Child chunks
                # remain small and searchable; context expansion can then restore the parent.
                groups: dict[str, list[Any]] = {}
                for chunk in chunks:
                    key = chunk.section or section_name
                    groups.setdefault(key, []).append(chunk)
                parents: dict[str, str] = {}
                section_ids: dict[str, str] = {}
                for key, group in groups.items():
                    parent_id = str(uuid.uuid4())
                    parents[key] = parent_id
                    section_ids[key] = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{document_id}:{key.casefold()}"))
                    parent_text = "\n\n".join(item.text for item in group)[: self.settings.parent_context_max_chars]
                    self.db.add_chunk({
                        "id": parent_id, "document_id": document_id, "page_number": unit.page_number,
                        "parser": parser, "strategy": "parent", "section": key, "content_type": "section_context",
                        "text": parent_text, "created_at": utc_now(), "section_id": section_ids[key],
                        "page_label": unit.page_label, "metadata": {"role": "parent", "source_type": source_type},
                    }, searchable=False)

                child_rows: list[dict[str, Any]] = []
                for chunk in chunks:
                    section_key = chunk.section or section_name
                    child_rows.append({
                        "id": str(uuid.uuid4()), "document_id": document_id, "page_number": unit.page_number,
                        "parser": parser, "strategy": strategy, "section": section_key,
                        "content_type": chunk.content_type, "text": chunk.text,
                        "created_at": utc_now(), "parent_chunk_id": parents.get(section_key, ""),
                        "section_id": section_ids.get(section_key, section_id), "page_label": unit.page_label,
                        "filename": filename, "source_type": source_type, "image_path": image_path,
                        "image_paths": image_paths,
                    })
                if not child_rows:
                    continue
                vectors = embed_documents(row["text"] for row in child_rows)
                for row, vector in zip(child_rows, vectors):
                    self.db.add_chunk(row)
                    payload = {key: row.get(key) for key in (
                        "document_id", "page_number", "parser", "strategy", "section", "content_type",
                        "text", "filename", "source_type", "image_path", "parent_chunk_id", "section_id", "page_label",
                    )}
                    upsert_chunk(row["id"], vector, payload)
                    total_chunks[f"{row['parser']}_{row['strategy']}"] += 1

    def ingest(
        self,
        file_path: Path,
        filename: str,
        parse_format: str = "markdown",
        include_native_baseline: bool = True,
        document_id: str | None = None,
        existing_record: bool = False,
    ) -> dict[str, Any]:
        file_path = Path(file_path)
        extension = file_path.suffix.lower()
        if extension not in SUPPORTED_EXTENSIONS:
            raise IngestionError(f"Unsupported file type: {extension or 'no extension'}")
        if extension == ".pdf" and parse_format not in {"markdown", "html", "json"}:
            raise IngestionError("PDF parse format must be markdown, html, or json")

        document_id = document_id or str(uuid.uuid4())
        document_sha = sha256_file(file_path)
        source_type = extension.lstrip(".")
        if existing_record:
            self.db.set_document_status(document_id, "processing")
        else:
            self.db.create_document(
                document_id, filename, str(file_path.resolve()), document_sha,
                source_type, file_path.stat().st_size,
            )
        page_dir = self.settings.page_dir / document_id
        total_chunks = {
            "patram_hierarchical": 0, "patram_fixed": 0,
            "native_hierarchical": 0, "native_fixed": 0,
        }
        try:
            if extension == ".pdf":
                units = self._pdf_units(file_path, document_id, parse_format)
            else:
                units = extract_document_units(file_path, page_dir / "assets")
                # Analyze embedded diagrams/photos with Patram when it is reachable. The
                # extracted text stays authoritative; image descriptions are additive.
                if units and any(unit.image_paths for unit in units):
                    online, _ = self.patram.ping()
                    if online:
                        for unit in units:
                            visual_notes = []
                            for image_path in unit.image_paths[:4]:
                                try:
                                    visual_notes.append(self.patram.parse_page(image_path, "markdown"))
                                except PatramError:
                                    continue
                            if visual_notes:
                                unit.text += "\n\n## Embedded visual content\n" + "\n\n".join(visual_notes)
                for unit in units:
                    unit.metadata.setdefault("native_text", unit.text)
                    unit.metadata.setdefault("patram_text", unit.text)
            if not units:
                raise IngestionError("No readable text or document structure was found in this file.")

            for unit in units:
                self._write_page_and_chunks(
                    document_id, filename, source_type, unit,
                    include_native_baseline, parse_format, total_chunks,
                )
            self.db.finish_document(document_id, len(units))
            return {
                "id": document_id, "filename": filename, "source_type": source_type,
                "page_count": len(units), "chunk_counts": total_chunks, "sha256": document_sha,
            }
        except Exception as exc:
            try:
                delete_document_vectors(document_id)
            except Exception:
                pass
            self.db.clear_document_content(document_id)
            self.db.fail_document(document_id, str(exc))
            if page_dir.exists():
                shutil.rmtree(page_dir, ignore_errors=True)
            if isinstance(exc, IngestionError):
                raise
            raise IngestionError(f"Could not index {filename}: {exc}") from exc
