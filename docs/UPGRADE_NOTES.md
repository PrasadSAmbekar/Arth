# Upgrade notes

This upgrade is based on the most recent complete Arth source archive available in the project Library (`documind-ai.zip`, uploaded 20 December 2026). Later conversation excerpts were available, but not a complete newer repository snapshot. Reconcile any local changes made after that archive before replacing your working folder.

## Preserve your existing setup

1. Back up your current repository and the complete `DATA_DIR` / `QDRANT_PATH` storage.
2. Keep your existing `backend/.env` and `frontend/.env` files. They are intentionally not included in this archive.
3. Compare the examples only for newly added optional settings. Do not rename existing variables.
4. Update backend dependencies with `pip install -r requirements.txt` and frontend dependencies with `npm install`.
5. Start the backend from `backend/` and the frontend from `frontend/` as described in the main README.

## Existing indexed documents

The SQLite schema migration is additive and preserves existing document records, pages and searchable chunks. The application can continue retrieving those older chunks. Existing chunks will not magically gain parent-child links or the new metadata; re-upload/re-index a document from its original file to get the richer context structure. Back up first, and avoid deleting a document until you have confirmed that its original file is available.

## Formats

The new adapters support PDF, DOCX, PPTX, XLSX, CSV, HTML/HTM, Markdown and TXT. For Word and text formats, citations refer to extracted logical sections, not a fabricated printed page number. Legacy `.doc` and `.xls` files are not supported directly; convert them to DOCX/XLSX or PDF first.

## Hosting

Docker Compose and Nginx configuration are included for a later single-host deployment. Nothing has been deployed. The in-process FastAPI background task is suitable for a single-instance prototype; use a durable queue such as Redis-backed RQ/Celery before operating multiple API replicas or requiring jobs to survive restarts. Authentication, tenant isolation, rate limits, malware scanning and TLS termination must be added before public exposure.
