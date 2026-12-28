# Arth — Multilingual Document Intelligence

**Arth** is an evidence-first, multi-document question-answering workspace. Upload documents, ask questions in natural language, and inspect the source pages or sections behind each answer.

The application uses **React + Vite** for the interface and **FastAPI** for the API. Its retrieval pipeline combines multilingual E5 embeddings, Qdrant, SQLite FTS5, reciprocal-rank fusion (RRF), optional cross-encoder reranking, and Patram 1.5 for document understanding and answer generation.

> Arth is a project name change from DocuMind. The underlying application architecture and existing environment-variable names are retained.

## Features

- **Multi-format ingestion:** PDF, DOCX, PPTX, XLSX, CSV, HTML/HTM, Markdown and TXT.
- **Page-aware citations:** PDF page numbers, PowerPoint slide numbers, Excel worksheet names, and logical section labels for formats without stable page numbers.
- **Visual PDF understanding:** PDF pages are rendered with PyMuPDF and sent to Patram when the configured endpoint is reachable. Embedded Office-document images are extracted and can be described by Patram.
- **Hybrid retrieval:** multilingual dense-vector search in Qdrant + lexical search in SQLite FTS5, fused with reciprocal-rank fusion.
- **Context expansion:** searchable child chunks retain parent-section context and can include relevant neighbouring pages, slides or sections.
- **Collections:** save document sets and ask questions across selected documents.
- **Conversation history:** conversations and messages are persisted in SQLite. Recent turns help resolve follow-up references; they are not treated as evidence.
- **Long-document summaries:** bounded map/reduce summarization avoids sending an entire long document in one prompt.
- **Background indexing:** uploads are queued for indexing and the interface can show job/document status.
- **Source inspection:** citations can open a rendered page image or extracted text preview; the original file remains available.
- **Optional reranker:** enable a Sentence-Transformers cross-encoder without replacing the default hybrid retrieval path.
- **Responsive interface:** dark workspace, animated visual details, multi-file upload, thread history, collections, summaries and citation previews.

## Architecture

```text
React + Vite
    |
    | HTTP /api
    v
FastAPI
    |
    +--> Document parsers
    |      PDF / DOCX / PPTX / XLSX / CSV / HTML / MD / TXT
    |
    +--> Chunking + parent/child context
    |
    +--> Multilingual E5 embeddings ---> Qdrant
    |
    +--> SQLite metadata + FTS5 lexical index
    |
    +--> Hybrid RRF retrieval ---> optional cross-encoder reranker
    |
    +--> Patram 1.5 ---> grounded answer + source citations
```

The Patram model is served separately from the API process. Arth supports either:
- a Hugging Face Gradio Space, using the Space's named Gradio endpoints; or
- an OpenAI-compatible local/remote model server.

For a Hugging Face Space, configure `PATRAM_BASE_URL` with the **Space root URL**, for example `https://YOUR-SPACE-NAME.hf.space`. Do not append `/v1` to a Gradio Space URL. If the Space is private, provide a Hugging Face read token through `PATRAM_API_KEY` (or `HF_TOKEN` as supported by the client). For a public Space, `PATRAM_API_KEY=EMPTY` is generally sufficient.

## Supported formats and citation labels

| Format | Extraction | Citation label |
|---|---|---|
| PDF | PyMuPDF text extraction and rendered-page visual parsing with Patram | Original PDF page number |
| DOCX | python-docx | Heading/section unit |
| PPTX | python-pptx | Slide number and title |
| XLSX | openpyxl | Worksheet name |
| CSV | Python CSV parser | CSV table |
| HTML / HTM | BeautifulSoup | Heading-based section unit |
| Markdown | Markdown heading parser | Heading-based section unit |
| TXT | Paragraph parser | Logical text section |

Scanned/image-only PDFs require a reachable Patram endpoint. If Patram is unavailable, PDFs with a usable text layer can still be indexed; scanned-only pages cannot be reliably indexed as text.

Legacy `.doc` and `.xls`, standalone image uploads, and arbitrary archives are not supported by the current ingestion pipeline. Convert these to supported formats first. DOCX/HTML/TXT sections are logical units and do not claim exact printed-page positions.

## Requirements

- Python **3.11+**
- Node.js **18+** and npm
- A reachable Patram 1.5 endpoint (Hugging Face Space or OpenAI-compatible server)
- Internet access on first run to download the embedding model
- Optional: Docker Engine and Docker Compose plugin

## Run locally

### 1. Clone the repository

```bash
git clone https://github.com/YOUR_GITHUB_USERNAME/arth.git
cd arth
```

Replace the URL with your own GitHub repository URL after creating it.

### 2. Configure and start the backend

From the repository root:

**Windows PowerShell**
```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
Copy-Item .env.example .env
python -m pip install --upgrade pip
pip install -r requirements.txt
```

**Linux / macOS**
```bash
cd backend
python -m venv .venv
source .venv/bin/activate
cp .env.example .env
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Edit `backend/.env` and set at least:

```env
PATRAM_BASE_URL=https://YOUR-SPACE-NAME.hf.space
PATRAM_API_KEY=EMPTY
PATRAM_MODEL=patram
```

For a private Hugging Face Space, replace `EMPTY` with a Hugging Face access token that has permission to read the Space. Keep tokens private and never commit `.env`.

Start FastAPI (from the `backend` directory):

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

API documentation: `http://localhost:8000/docs`

### 3. Start the frontend

Open a second terminal from the repository root:

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

The existing `VITE_API_URL` variable is retained. For local development it defaults to `http://localhost:8000`. For the Docker/Nginx setup, leave it empty so requests use the same-origin `/api` reverse proxy.

## Environment configuration

The original environment-variable names are preserved. Configure them in `backend/.env` and `frontend/.env` as applicable.

| Variable | Purpose |
|---|---|
| `PATRAM_BASE_URL` | Patram Hugging Face Space root URL or OpenAI-compatible API base URL |
| `PATRAM_API_KEY` | Model-server key or Hugging Face read token; use `EMPTY` only when no key is required |
| `PATRAM_MODEL` | Model name for OpenAI-compatible servers |
| `PATRAM_TIMEOUT_SECONDS` | Patram request timeout |
| `PATRAM_MAX_NEW_TOKENS` | Generation token limit |
| `DATA_DIR`, `UPLOAD_DIR`, `PAGE_DIR` | Application data, uploaded files and page/image assets |
| `SQLITE_PATH` | SQLite database path |
| `QDRANT_PATH` | Embedded Qdrant storage path |
| `QDRANT_URL`, `QDRANT_API_KEY` | Optional remote Qdrant server configuration |
| `QDRANT_COLLECTION` | Qdrant collection name |
| `EMBEDDING_MODEL`, `EMBEDDING_DIMENSION` | Embedding model and vector dimension |
| `CHUNK_MAX_CHARS`, `CHUNK_OVERLAP_CHARS` | Chunk sizing |
| `RETRIEVAL_TOP_K`, `RETRIEVAL_CANDIDATES` | Retrieval limits |
| `ANSWER_MAX_PAGES`, `ANSWER_MAX_EVIDENCE_CHARS` | Answer evidence bounds |
| `RENDER_DPI`, `MAX_PDF_PAGES`, `MAX_UPLOAD_MB` | PDF rendering and upload limits |
| `CORS_ORIGINS` | Comma-separated allowed frontend origins |
| `PARENT_CONTEXT_MAX_CHARS` | Maximum parent context per retrieved source |
| `CONTEXT_NEIGHBOR_PAGES` | Neighbouring logical units considered during context expansion |
| `CONVERSATION_CONTEXT_MESSAGES` | Recent conversation messages used for follow-up resolution |
| `RERANKER_MODEL` | Optional Sentence-Transformers CrossEncoder model ID |
| `RERANKER_CANDIDATE_LIMIT` | Maximum candidates passed to the optional reranker |
| `VITE_API_URL` | Frontend API base URL |

See `backend/.env.example` and `frontend/.env.example` for the complete defaults. Do not rename existing variables when configuring deployment.

### Optional cross-encoder reranker

The default hybrid RRF retrieval works without a second model. To enable reranking:

```bash
cd backend
pip install -r requirements-reranker.txt
```

Set `RERANKER_MODEL` in `backend/.env` to a compatible Sentence-Transformers CrossEncoder model ID. The model is downloaded and cached on first use. If the optional package or model is unavailable, the application continues with the hybrid RRF ordering.

## Docker deployment

The repository includes Dockerfiles and Compose configuration for a **single-host deployment**. This is a deployment option, not a hosted service; you must provide and secure the host yourself.

1. Install Docker Engine and the Docker Compose plugin.
2. Create `backend/.env` from `backend/.env.example` and configure the Patram endpoint, storage and CORS settings.
3. Build and start the application from the repository root:

```bash
docker compose up --build -d
```

4. Open `http://localhost:8080` (or `http://YOUR_SERVER_IP:8080` on your server).

The Nginx frontend container proxies `/api` and `/docs` to FastAPI. The named Docker volume `documind_data` persists backend data.

For a separate Qdrant server, use the included overlay:

```bash
docker compose -f docker-compose.yml -f docker-compose.qdrant.yml up --build -d
```

Then set `QDRANT_URL=http://qdrant:6333` in `backend/.env`. Keep Qdrant private. Do not run multiple API workers with embedded local Qdrant storage; use Qdrant server mode for multi-worker or multi-instance deployments.

### Deployment security notes

The current project does **not** include user authentication, per-user document isolation, quotas, malware scanning, or a production-grade distributed job queue. Do not expose it as a public multi-user service without adding these protections. For a public deployment, use HTTPS and authentication, restrict API/storage access, configure persistent backups, enforce upload limits, isolate users' documents, and keep Patram and Qdrant endpoints private. Store secrets in the hosting provider's secret/environment settings, never in Git.

## Tests and evaluation

Install the development dependencies and run the test suite:

```bash
cd backend
pip install -r requirements-dev.txt
pytest -q
```

The evaluation harness and sample fixtures are under `backend/evaluation/`. Add representative documents and gold questions before interpreting benchmark scores. Tests cover selected database, chunking, parser, context and Patram-response behavior; they do not validate a live Patram model, remote network access, GPU performance or a production deployment.

## Data locations and backups

- Uploaded originals: `UPLOAD_DIR` (default `backend/data/uploads`).
- Rendered page previews and extracted assets: `PAGE_DIR` (default `backend/data/pages`).
- SQLite metadata, FTS5, conversations and collections: `SQLITE_PATH` (default `backend/data/documind.db`).
- Embedded Qdrant vectors: `QDRANT_PATH` (default `backend/data/qdrant`).

These runtime directories are intentionally excluded from the source archive. Back up the full data directory/volume together with its matching environment configuration. Use SQLite's backup API or pause writes before copying a live database.

## Push to GitHub

Create an empty GitHub repository named `arth` (do not initialize it with a README if you are using this project README). From the extracted project folder:

```bash
git init
git add .
git status
git commit -m "Initial release: Arth document intelligence"
git branch -M main
git remote add origin https://github.com/YOUR_GITHUB_USERNAME/arth.git
git push -u origin main
```

Before committing, check `git status` and verify that no `.env`, access token, uploaded document, database, vector-store data, or local dependency folder is staged. The provided `.gitignore` excludes the usual local secrets, runtime data and dependencies. If a secret was ever committed, revoke/rotate it; deleting it in a later commit does not make it safe.

## Project layout

```text
arth/
├── backend/
│   ├── app/                 # FastAPI app, ingestion, retrieval and model client
│   ├── evaluation/          # Evaluation fixtures and sample questions
│   ├── scripts/             # Evaluation and document utilities
│   ├── tests/               # Backend tests
│   ├── .env.example
│   └── requirements.txt
├── frontend/
│   ├── src/                 # React application and styles
│   ├── .env.example
│   └── package.json
├── docs/                    # Architecture and project notes
├── docker-compose.yml
└── README.md
```

## License

See [`LICENSE`](LICENSE).
