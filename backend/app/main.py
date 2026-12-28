import hashlib
import mimetypes
import shutil
import threading
import uuid
from pathlib import Path

from fastapi import (
    BackgroundTasks,
    FastAPI,
    File,
    Form,
    HTTPException,
    UploadFile,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from .config import get_settings
from .database import get_db
from .document_parsers import SUPPORTED_EXTENSIONS
from .ingestion import DocumentIngestor
from .patram import PatramClient, PatramError
from .retrieval import hybrid_search
from .schemas import AskRequest, AskResponse
from .service import QuestionAnswerService
from .vector_store import delete_document_vectors


settings = get_settings()
_INGESTION_LOCK = threading.Lock()

app = FastAPI(
    title="Arth API",
    version="2.0.0",
    description=(
        "Arth multilingual document intelligence API powered by "
        "Patram, hybrid retrieval and source citations."
    ),
)


# ---------------------------------------------------------
# Health check
# ---------------------------------------------------------

@app.get("/health")
def basic_health() -> dict:
    """
    Lightweight health check for Vercel.
    Does not connect to the database, vector store or Patram.
    """
    return {
        "status": "ok",
        "app": "Arth",
        "message": "API is running",
    }


# ---------------------------------------------------------
# CORS
# ---------------------------------------------------------

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------
# Background ingestion
# ---------------------------------------------------------

def _run_ingestion_job(
    job_id: str,
    document_id: str,
    stored_path: Path,
    filename: str,
    parse_format: str,
    include_native_baseline: bool,
) -> None:

    db = get_db()

    with _INGESTION_LOCK:
        db.update_ingestion_job(job_id, "processing")

        try:
            result = DocumentIngestor(
                db,
                PatramClient(),
            ).ingest(
                stored_path,
                filename,
                parse_format=parse_format,
                include_native_baseline=include_native_baseline,
                document_id=document_id,
                existing_record=True,
            )

            db.update_ingestion_job(
                job_id,
                "completed",
                result=result,
            )

        except Exception as exc:
            db.set_document_status(
                document_id,
                "failed",
                str(exc),
            )

            db.update_ingestion_job(
                job_id,
                "failed",
                error=str(exc),
            )


# ---------------------------------------------------------
# Full health check
# ---------------------------------------------------------

@app.get("/api/health")
def health() -> dict:

    db = get_db()

    patram_ok, patram_message = PatramClient().ping()

    return {
        "status": "ok",
        "app": settings.app_name,

        "patram": {
            "available": patram_ok,
            "message": patram_message,
            "model": settings.patram_model,
        },

        "storage": {
            "database": str(settings.sqlite_path),
            "qdrant": str(
                settings.qdrant_url or settings.qdrant_path
            ),
        },

        "indexed_chunks": db.chunk_counts(),

        "supported_extensions": sorted(
            SUPPORTED_EXTENSIONS
        ),

        "reranker": {
            "enabled": bool(settings.reranker_model),
            "model": settings.reranker_model or None,
        },

        "features": [
            "multi-format-ingestion",
            "parent-child-context",
            "hybrid-rrf",
            "optional-cross-encoder-reranking",
            "conversation-memory",
            "page-citations",
        ],
    }


# ---------------------------------------------------------
# Documents
# ---------------------------------------------------------

@app.get("/api/documents")
def list_documents() -> list[dict]:
    return get_db().list_documents()


@app.post("/api/documents")
def upload_documents(
    background_tasks: BackgroundTasks,
    files: list[UploadFile] = File(...),
    parse_format: str = Form("markdown"),
    include_native_baseline: bool = Form(True),
) -> dict:

    if parse_format not in {"markdown", "html", "json"}:
        raise HTTPException(
            status_code=400,
            detail="parse_format must be markdown, html, or json",
        )

    if not files:
        raise HTTPException(
            status_code=400,
            detail="Choose at least one document",
        )

    db = get_db()

    results = []
    failures = []

    for upload in files:

        filename = Path(
            upload.filename or "document"
        ).name

        extension = Path(filename).suffix.lower()

        if extension not in SUPPORTED_EXTENSIONS:
            failures.append({
                "filename": filename,
                "error": (
                    "Unsupported format. Supported: "
                    + ", ".join(sorted(SUPPORTED_EXTENSIONS))
                ),
            })
            continue

        content = upload.file.read()

        if not content:
            failures.append({
                "filename": filename,
                "error": "The uploaded file is empty.",
            })
            continue

        if len(content) > settings.max_upload_mb * 1024 * 1024:
            failures.append({
                "filename": filename,
                "error": (
                    f"File exceeds {settings.max_upload_mb} MB."
                ),
            })
            continue

        if extension == ".pdf" and not content.startswith(b"%PDF"):
            failures.append({
                "filename": filename,
                "error": (
                    "The uploaded file does not have "
                    "a valid PDF header."
                ),
            })
            continue

        document_id = str(uuid.uuid4())
        job_id = str(uuid.uuid4())

        stored_path = (
            settings.upload_dir / f"{document_id}{extension}"
        )

        try:
            stored_path.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

            stored_path.write_bytes(content)

            db.create_document(
                document_id,
                filename,
                str(stored_path.resolve()),
                hashlib.sha256(content).hexdigest(),
                extension.lstrip("."),
                len(content),
                status="queued",
            )

            db.create_ingestion_job(
                job_id,
                document_id,
            )

            background_tasks.add_task(
                _run_ingestion_job,
                job_id,
                document_id,
                stored_path,
                filename,
                parse_format,
                include_native_baseline,
            )

            results.append({
                "id": document_id,
                "job_id": job_id,
                "filename": filename,
                "source_type": extension.lstrip("."),
                "status": "queued",
            })

        except Exception as exc:

            if db.get_document(document_id):
                db.set_document_status(
                    document_id,
                    "failed",
                    str(exc),
                )

            failures.append({
                "filename": filename,
                "error": str(exc),
            })

            stored_path.unlink(missing_ok=True)

    return {
        "uploaded": results,
        "failed": failures,
    }


# ---------------------------------------------------------
# Ingestion jobs
# ---------------------------------------------------------

@app.get("/api/jobs/{job_id}")
def get_ingestion_job(job_id: str) -> dict:

    job = get_db().get_ingestion_job(job_id)

    if not job:
        raise HTTPException(
            status_code=404,
            detail="Ingestion job not found",
        )

    return job


# ---------------------------------------------------------
# Retrieval
# ---------------------------------------------------------

@app.post("/api/retrieve")
def retrieve(request: AskRequest) -> dict:

    document_ids = request.document_ids

    if request.collection_id:
        document_ids = get_db().collection_document_ids(
            request.collection_id
        )

    hits = hybrid_search(
        get_db(),
        request.question,
        parser=request.pipeline,
        strategy=request.chunk_strategy,
        top_k=request.top_k,
        document_ids=document_ids,
    )

    return {
        "pipeline": request.pipeline,
        "chunk_strategy": request.chunk_strategy,
        "question": request.question,

        "results": [
            {
                "document_id": item["document_id"],
                "filename": item["filename"],
                "page_number": int(item["page_number"]),
                "page_label": item.get("page_label"),
                "source_type": item.get("source_type"),
                "section": item.get("section"),
                "content_type": item.get("content_type"),
                "score": item.get(
                    "rrf_score",
                    item.get("score"),
                ),
            }
            for item in hits
        ],
    }


# ---------------------------------------------------------
# Ask questions
# ---------------------------------------------------------

@app.post("/api/ask", response_model=AskResponse)
def ask(request: AskRequest) -> dict:

    db = get_db()

    document_ids = request.document_ids

    if request.collection_id:
        document_ids = db.collection_document_ids(
            request.collection_id
        )

    conversation_id = request.conversation_id

    if conversation_id and not db.conversation_exists(
        conversation_id
    ):
        db.create_conversation(
            conversation_id,
            request.question[:80],
        )

    try:
        return QuestionAnswerService(
            db,
            PatramClient(),
        ).ask(
            request.question,
            request.pipeline,
            request.chunk_strategy,
            request.top_k,
            document_ids,
            conversation_id,
        )

    except PatramError as exc:
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Question answering failed: {exc}",
        ) from exc


# ---------------------------------------------------------
# Conversations
# ---------------------------------------------------------

@app.get("/api/conversations")
def list_conversations() -> list[dict]:
    return get_db().list_conversations()


@app.post("/api/conversations")
def create_conversation(payload: dict | None = None) -> dict:

    conversation_id = str(uuid.uuid4())

    title = str(
        (payload or {}).get("title") or "New conversation"
    )[:120]

    get_db().create_conversation(
        conversation_id,
        title,
    )

    return {
        "id": conversation_id,
        "title": title,
    }


@app.get("/api/conversations/{conversation_id}/messages")
def get_conversation_messages(
    conversation_id: str,
) -> list[dict]:

    db = get_db()

    if not db.conversation_exists(conversation_id):
        raise HTTPException(
            status_code=404,
            detail="Conversation not found",
        )

    return db.get_messages(conversation_id)


# ---------------------------------------------------------
# Collections
# ---------------------------------------------------------

@app.get("/api/collections")
def list_collections() -> list[dict]:
    return get_db().list_collections()


@app.post("/api/collections")
def create_collection(payload: dict) -> dict:

    name = str(
        payload.get("name", "")
    ).strip()

    if not name:
        raise HTTPException(
            status_code=400,
            detail="Collection name is required",
        )

    collection_id = str(uuid.uuid4())

    get_db().create_collection(
        collection_id,
        name,
        str(payload.get("description", "")),
    )

    return {
        "id": collection_id,
        "name": name,
    }


@app.put("/api/collections/{collection_id}/documents")
def update_collection_documents(
    collection_id: str,
    payload: dict,
) -> dict:

    try:
        document_ids = [
            str(value)
            for value in payload.get("document_ids", [])
        ]

        get_db().set_collection_documents(
            collection_id,
            document_ids,
        )

        return {
            "collection_id": collection_id,
            "document_ids": document_ids,
        }

    except ValueError as exc:
        raise HTTPException(
            status_code=404,
            detail=str(exc),
        ) from exc


# ---------------------------------------------------------
# Document summary
# ---------------------------------------------------------

@app.get("/api/documents/{document_id}/summary")
def summarize_document(document_id: str) -> dict:

    db = get_db()

    document = db.get_document(document_id)

    if not document:
        raise HTTPException(
            status_code=404,
            detail="Document not found",
        )

    if document.get("summary"):
        return {
            "document_id": document_id,
            "summary": document["summary"],
            "cached": True,
        }

    if document.get("status") != "ready":
        raise HTTPException(
            status_code=409,
            detail=(
                "Wait until document indexing is complete "
                "before summarizing it."
            ),
        )

    pages = db.get_document_pages(
        document_id,
        limit=max(
            settings.max_pdf_pages,
            int(document.get("page_count") or 0),
        ),
    )

    page_texts = []

    for page in pages:

        value = (
            page.get("patram_text")
            or page.get("native_text")
            or ""
        )

        if value.strip():
            page_texts.append((
                page.get("page_label")
                or f"Page {page['page_number']}",
                value,
            ))

    try:
        summary = PatramClient().summarize(
            document["filename"],
            page_texts,
        )

    except PatramError as exc:
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc

    db.set_document_summary(
        document_id,
        summary,
    )

    return {
        "document_id": document_id,
        "summary": summary,
        "cached": False,
    }


# ---------------------------------------------------------
# Page image
# ---------------------------------------------------------

@app.get(
    "/api/documents/{document_id}/pages/{page_number}/image"
)
def get_page_image(
    document_id: str,
    page_number: int,
):

    page = get_db().get_page(
        document_id,
        page_number,
    )

    if not page or not page.get("image_path"):
        raise HTTPException(
            status_code=404,
            detail="Page preview is not available for this source",
        )

    image_path = Path(page["image_path"])

    if not image_path.exists():
        raise HTTPException(
            status_code=404,
            detail="Page preview is missing from local storage",
        )

    media_type = (
        mimetypes.guess_type(image_path.name)[0]
        or "application/octet-stream"
    )

    return FileResponse(
        image_path,
        media_type=media_type,
        filename=image_path.name,
    )


# ---------------------------------------------------------
# Page content
# ---------------------------------------------------------

@app.get(
    "/api/documents/{document_id}/pages/{page_number}/content"
)
def get_page_content(
    document_id: str,
    page_number: int,
) -> dict:

    db = get_db()

    page = db.get_page(
        document_id,
        page_number,
    )

    if not page:
        raise HTTPException(
            status_code=404,
            detail="Page or logical document section not found",
        )

    document = db.get_document(document_id) or {}

    return {
        "document_id": document_id,
        "filename": document.get("filename"),
        "page_number": page_number,
        "page_label": page.get("page_label"),
        "content": (
            page.get("patram_text")
            or page.get("native_text")
            or ""
        ),
        "source_type": document.get("source_type"),
    }


# ---------------------------------------------------------
# Original document
# ---------------------------------------------------------

@app.get("/api/documents/{document_id}/file")
def get_original_file(document_id: str):

    db = get_db()

    document = db.get_document(document_id)

    if not document:
        raise HTTPException(
            status_code=404,
            detail="Document not found",
        )

    path = Path(document["stored_path"])

    if not path.exists():
        raise HTTPException(
            status_code=404,
            detail="Original document is missing from local storage",
        )

    media_type = (
        mimetypes.guess_type(path.name)[0]
        or "application/octet-stream"
    )

    return FileResponse(
        path,
        media_type=media_type,
        filename=document["filename"],
    )


# ---------------------------------------------------------
# Delete document
# ---------------------------------------------------------

@app.delete("/api/documents/{document_id}")
def delete_document(document_id: str) -> dict:

    db = get_db()

    document = db.get_document(document_id)

    if not document:
        raise HTTPException(
            status_code=404,
            detail="Document not found",
        )

    delete_document_vectors(document_id)

    db.delete_document(document_id)

    Path(document["stored_path"]).unlink(
        missing_ok=True
    )

    page_folder = settings.page_dir / document_id

    if page_folder.exists():
        shutil.rmtree(
            page_folder,
            ignore_errors=True,
        )

    return {
        "deleted": document_id,
    }
