# Three-minute demo video plan

Keep the recording under 3:00. Use a clean browser window and a pre-indexed sample corpus so model startup and PDF ingestion do not consume the demo time. Show a real run; do not fabricate model outputs.

| Time | Screen / action | Narration goal |
|---|---|---|
| 0:00–0:15 | Title slide: Arth and the research question | “We test whether Patram's visual page understanding improves multi-document evidence retrieval.” |
| 0:15–0:40 | Show the architecture diagram / system status | Explain Patram model server, FastAPI, multilingual embeddings, Qdrant and SQLite FTS5. |
| 0:40–1:15 | Show several PDFs in the document library; ask a factual question | Demonstrate an answer with the filename, page number, excerpt and page preview. |
| 1:15–1:40 | Ask a table or chart question | Show the system retrieving the source page and reading a value/relationship from its layout. |
| 1:40–2:00 | Ask a question whose answer is absent | Show the literal “Not found in the provided documents” behavior and no fabricated citation. |
| 2:00–2:30 | Show the evaluation command and actual results JSON/summary | Explain the dataset, comparison methods, and two or three measured metrics. Do not show example numbers unless they came from the recorded run. |
| 2:30–2:50 | Show a small Hindi or Marathi query over English pages | Explain whether it succeeded and show the citation; be candid about errors. |
| 2:50–3:00 | Closing slide: best finding + repo URL | State one measured conclusion and the main limitation. |

## Recording checklist

- [ ] Patram endpoint reachable and model name `patram` verified at `/v1/models`.
- [ ] Backend and frontend are already running.
- [ ] Upload the exact PDF files used by the evaluation JSONL.
- [ ] Run the benchmark once and save the raw `results.json`.
- [ ] Hide secrets, tokens, local user paths and private documents.
- [ ] Keep the public repository URL and a one-sentence finding visible at the end.
