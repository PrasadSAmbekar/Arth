# Arth — two-page technical write-up template

> Replace every bracketed item with measured facts. Delete any claim that is not supported by your run logs. Do not submit placeholder or illustrative numbers as experimental results.

## 1. Problem and finding

**Problem.** [Describe the document collection, question types and the challenge of retrieving correct evidence from long, mixed-layout PDFs.]

**Research question.** Does Patram 1.5 page-image understanding improve evidence retrieval and answer quality over native PDF text extraction, and how does page-aware chunking compare with fixed-size windows?

**Main finding.** [One sentence with the measured result, dataset size, and an important caveat. Example structure: “On N held-out [dataset/task] questions, method A improved [metric] by X points over method B, while increasing p50 query latency by Y seconds.”]

## 2. System and methods

Arth uses React + Vite, FastAPI, Patram 1.5, multilingual E5 embeddings, Qdrant, SQLite FTS5 and Reciprocal Rank Fusion. PDF pages are rendered individually and parsed by Patram as [Markdown / HTML / JSON]. Each page is indexed twice using [hierarchical / fixed] chunking. Every chunk retains the original document ID and one-based PDF page number.

The answering path retrieves candidate pages using dense and lexical search, merges rankings with RRF, and sends the selected evidence to Patram. The answer is displayed only with validated source IDs and page citations; otherwise the system abstains. [Describe the exact inference hardware, software versions, image DPI, model precision/quantization, top-k, embedding model and prompts used.]

**Compared methods.**

1. Native PDF text + hybrid retrieval + Patram answering.
2. Patram page parse + visual evidence + hybrid retrieval + Patram answering.
3. [Optional: OCR-based approach, specify OCR engine and exact configuration.]

The included benchmark also compares [hierarchical] versus [fixed] chunking under the same parser and answer model.

## 3. Evaluation

**Datasets and splits.** [Name each public benchmark, version, official split and number of examples. Explain how pages and gold citations were mapped into the PDF/JSONL format. Add the size and creation protocol for any custom Hindi/Marathi or not-found set.]

**Metrics.** Retrieval Recall@5 and MRR; answer exact match, token F1 and ANLS; citation precision/recall; not-found accuracy; p50/p95 end-to-end latency; ingestion time and peak GPU memory. [Mention any official dataset-specific scorer used.]

### Results

| Method | Chunking | N | Recall@5 | Answer F1 / official score | Citation precision | Not-found accuracy | p50 latency |
|---|---|---:|---:|---:|---:|---:|---:|
| Native PDF text | Hierarchical | [ ] | [ ] | [ ] | [ ] | [ ] | [ ] |
| Native PDF text | Fixed | [ ] | [ ] | [ ] | [ ] | [ ] | [ ] |
| Patram page parse | Hierarchical | [ ] | [ ] | [ ] | [ ] | [ ] | [ ] |
| Patram page parse | Fixed | [ ] | [ ] | [ ] | [ ] | [ ] | [ ] |

[Add separate Markdown/HTML/JSON, whole-page/crop, table/chart and Hindi/Marathi results only if you actually ran those conditions.]

## 4. Discussion and limitations

**What improved?** [Explain the strongest measured difference with examples and error analysis.]

**Where did the system fail?** [Discuss missed pages, numeric errors, chart parsing, language transfer, ambiguous questions and false abstentions.]

**Efficiency.** [Report page-ingestion cost/time, query latency, GPU memory, and any trade-off between accuracy and resources.]

**Limitations.** [Describe the size/composition of the dataset, whether the test set is representative, manual crop selection, lack of automatic layout detection, and any untested deployment assumptions.]

## 5. Reproducibility

Repository: [public GitHub URL]

Commit: [commit hash]

Exact benchmark command: [command]

Environment: [OS, Python, Node, Patram version/commit, vLLM launch path, GPU, RAM, dependency lock versions]

Raw results: [path to JSON/CSV results and per-example predictions]
