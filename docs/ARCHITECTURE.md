# Arth architecture

## Design goal

Extend the existing Patram + PyMuPDF + multilingual E5 + Qdrant + SQLite/FTS5 implementation with format normalization, explicit document provenance, parent/child context, cross-document collections and persistent follow-up history. Patram remains the document reader and answer model; no replacement LLM framework is introduced.

## Ingestion path

1. `POST /api/documents` validates extension, size and the PDF signature, writes the original upload under `UPLOAD_DIR`, creates a queued document/job record and schedules ingestion using FastAPI background tasks. The response does not wait for multipage parsing.
2. `document_parsers.py` dispatches by extension. PDF is handled by PyMuPDF and `PatramClient.parse_page`; DOCX, PPTX, XLSX, CSV, HTML, Markdown and TXT are converted to `DocumentUnit` records.
3. A `DocumentUnit` contains a stable 1-based unit number, a human-readable source label, extracted text, section metadata, and optional image paths. PDF labels are physical page labels; PowerPoint uses slide labels; Excel uses sheet labels; Word and prose formats use logical section labels.
4. Embedded DOCX/PPTX/XLSX images are saved under the document's page asset directory. Where available and Patram is online, extracted images are described and appended as visual notes. PPTX charts and XLSX chart ranges are also represented as text metadata.
5. Text is normalized, then sent through the existing hierarchical and fixed chunkers. For each parser/strategy/section, a non-searchable parent record is stored in SQLite. Searchable child chunks reference that parent via `parent_chunk_id`.
6. Child embeddings are stored in Qdrant with document/page/section/source metadata. The same child text is stored in SQLite and FTS5. Parent records are not added to dense or lexical search.
7. The document is marked ready only after all logical units have been indexed. The UI polls document status while the job is queued/processing. On failure, partial vectors, chunks, pages and page assets are removed; the failed document and job records remain for troubleshooting.

## Question-answering path

1. Optional collection scope resolves to document IDs. An explicit empty scope returns no results; `None` means unrestricted search across the user's current library.
2. Query embedding and SQLite FTS5 keyword retrieval run over the requested parser and chunk strategy.
3. Reciprocal Rank Fusion combines dense and lexical ranks. Query-term coverage provides a small tie-break. If `RERANKER_MODEL` is configured and `sentence-transformers` is installed, an optional CrossEncoder reranks the fused shortlist. The default remains RRF only.
4. Page-level duplicate hits are removed. `ContextEngine` loads each hit's parent section context and relevant neighbouring pages/slides/sheets if the neighbour contains sufficient query-term overlap.
5. Expanded evidence remains a set of distinct source units. Each item retains its own source document and page/slide/sheet label so citations map to the real location.
6. Patram receives bounded evidence, a bounded recent conversation context (clearly marked as non-evidence), and available source images when the Patram pipeline is selected. It must return allowed IDs `S1`, `S2`, etc.
7. Citation IDs are validated by the backend. An invalid response, missing citation, or explicit abstention becomes `Not found in the provided documents.`
8. User/assistant messages, citation metadata, and timestamps are persisted in SQLite for follow-up turns.

## Long-document summaries

`PatramClient.summarize` maps logical units into bounded groups, asks Patram to summarize each group, then reduces the partial summaries. This avoids submitting all pages in one inference request. The cached document brief is stored in `documents.summary`.

## Storage

### SQLite

- `documents`: filename, source format, hash, stored path, unit count, status, file size and cached summary.
- `pages`: one row per physical/logical source unit, with source label, text, render/extracted image path, section ID and metadata JSON.
- `chunks`: searchable child chunks plus non-searchable parent context chunks, parser, strategy, provenance and metadata.
- `chunks_fts`: SQLite FTS5 lexical index over searchable child chunks only.
- `conversations` and `messages`: persistent threads and recent-turn context.
- `collections` and `collection_documents`: saved document scopes.

The schema migration adds columns and tables; it does not delete existing records. Older FTS tables without a `strategy` column are rebuilt from the existing `chunks` table.

### Qdrant

The `document_chunks` collection stores one vector per searchable child chunk. Payload includes `document_id`, `page_number`, `parser`, `strategy`, `section`, `content_type`, `text`, `filename`, `source_type`, `parent_chunk_id`, `section_id` and `page_label`. Parent context lives in SQLite and is looked up after retrieval.

The default local mode uses persistent Qdrant under `QDRANT_PATH` and is intended for a single API process. Background ingestion is serialized with a process-local lock. For concurrent or horizontally scaled API instances, use Qdrant server mode via the existing `QDRANT_URL` and `QDRANT_API_KEY` settings.

## Context-window budget

The model must not receive an entire long PDF by default. `ANSWER_MAX_PAGES` bounds evidence units; `ANSWER_MAX_EVIDENCE_CHARS` bounds each excerpt; `PARENT_CONTEXT_MAX_CHARS` bounds restored parent context; `CONTEXT_NEIGHBOR_PAGES` bounds adjacency expansion; and `CONVERSATION_CONTEXT_MESSAGES` bounds chat history. Keep these limits tuned to the deployed Patram context window and image-token cost.

## Known limitations

- DOCX/HTML/Markdown/TXT page labels are logical section labels, not rendered physical pagination.
- Scanned PDF ingestion depends on a reachable Patram image endpoint; no separate Tesseract OCR service is bundled.
- Charts and embedded visuals are extracted where the underlying file structure exposes them; arbitrary visual layouts may require a richer slide/sheet renderer.
- Background indexing uses in-process FastAPI tasks in this iteration. A process restart can interrupt an active job; use Redis/RQ/Celery or another durable queue before high-volume or multi-instance production use.
- Authentication, tenant isolation, fine-grained file permissions, quotas, malware scanning and public-host hardening are not implemented.
