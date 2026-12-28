# Evaluation protocol

The hackathon asks for a measurable finding and at least one alternative document-reading approach. Use a controlled comparison rather than reporting only a successful demo.

## 1. What the included benchmark runner compares

`backend/scripts/run_benchmark.py` runs the same questions against two indexed pipelines:

| Pipeline | Indexed content | Evidence sent to Patram for answer generation |
|---|---|---|
| `patram` | Patram 1.5 page parse (Markdown/HTML/JSON normalized for search) | Retrieved Patram chunks **and page images** |
| `native` | PyMuPDF native PDF text layer | Retrieved native-text chunks only; no page images |

Both pipelines use the same multilingual E5 embedding model, Qdrant + FTS5 hybrid retrieval, RRF, Patram answer model and citation-validation code. This is an intentionally controlled comparison: it mainly tests the impact of visual page reading and Patram indexing versus ordinary PDF text extraction. It is not a comparison of two unrelated LLMs.

The native baseline will be weak on scans and visual-only charts because it cannot access page pixels. That is an expected property of the baseline, not a reason to hide the result. Report the scope clearly.

## 2. Included synthetic smoke-test dataset

The smoke-test corpus contains two fictional PDFs: `demo_company_report.pdf` (3 pages) and `fy2026_plan.pdf` (1 page). The dataset at `backend/evaluation/sample_eval.jsonl` contains:

- A value lookup from a summary page.
- A row/column table lookup.
- A financial metric lookup.
- A chart/quarterly value lookup whose numeric labels exist only in image pixels (not the PDF text layer).
- A synthesis question requiring FY2025 actual revenue from one PDF and the FY2026 target from another.
- An absent-field question for abstention.

### Run it

1. Start Patram and the FastAPI backend. Keep the backend process running during evaluation.
2. Upload both `demo_company_report.pdf` and `fy2026_plan.pdf` through the UI in the same batch. Keep the native baseline checkbox enabled.
3. From the `backend/` directory, run:

```bash
python scripts/run_benchmark.py --dataset evaluation/sample_eval.jsonl --pipelines patram,native --strategies hierarchical,fixed --top-k 5 --output evaluation/results.json
```

The JSON report contains per-question predictions, aggregate metrics and metrics broken out by the optional `category` field. By default it tests four controlled conditions: Patram/native parsing crossed with hierarchical/fixed-size chunking. It is deliberately not pre-populated with invented scores.

## 3. JSONL schema for your own test set

One JSON object per line:

```json
{
  "id": "table-total-01",
  "category": "table_and_financial",
  "question": "What was the total revenue in FY2025?",
  "reference_answer": "INR 125 crore",
  "reference_answers": ["INR 125 crore", "125 crore"],
  "answerable": true,
  "relevant_pages": [
    {"document_name": "annual_report.pdf", "page_number": 42}
  ]
}
```

Use `reference_answers` when a benchmark has multiple accepted answers (the runner scores against the best matching reference). `reference_answer` remains the simple single-answer form.

For a question that the corpus cannot answer:

```json
{
  "id": "missing-01",
  "question": "What is the CFO's home address?",
  "reference_answer": "",
  "answerable": false,
  "relevant_pages": []
}
```

Rules:

- Upload the documents first. `document_name` must exactly match the filename shown in the app (case-insensitive during metric calculation).
- Page numbers are 1-based PDF pages.
- `relevant_pages` should contain all pages necessary to support the reference answer, not merely the page that happens to mention a related keyword.
- Use a fixed, held-out evaluation split. Do not tune prompts on the test split and then report it as blind evaluation.
- Add several paraphrases and multilingual queries per fact. Hindi/Marathi should be written naturally, not only translated word-for-word.
- Keep unanswerable examples in the set; otherwise the system's abstention behavior is not measured.

## 4. Metrics

- **Recall@k:** fraction of gold relevant pages present in the top-k retrieved pages.
- **MRR@k:** reciprocal rank of the first retrieved gold page.
- **Answer exact match:** normalized exact string match against the reference answer. Numeric variants and equivalent phrasings can make EM strict.
- **Token F1:** overlap-based answer metric.
- **ANLS:** average normalized Levenshtein similarity, useful for text extraction answers with minor character differences.
- **Numeric relaxed accuracy:** checks whether an extracted numeric answer falls within a 5% tolerance of any numeric reference; inspect units and scale manually. It is useful for short answers but does not prove semantic correctness.
- **Citation precision:** fraction of cited pages that are gold relevant pages.
- **Citation recall:** fraction of gold relevant pages that were cited.
- **Not-found accuracy:** fraction of answerable/unanswerable examples for which the system's abstention decision matches the gold label.
- **Latency:** end-to-end retrieval + Patram answer latency, including server call time.

For financial/table/chart questions, manually audit numeric correctness and units. EM/F1 can miss a wrong unit or fail to credit a mathematically equivalent response. Also report p50/p95 latency and GPU memory in the final paper if you have enough examples.

## 5. Recommended public benchmark coverage

Use at least one public dataset that fits the target subproblem. The following are relevant:

| Dataset | Target capability | Fit |
|---|---|---|
| DocVQA | Visual question answering over document pages | Strong test of page parsing and page-level answering |
| MP-DocVQA | Multi-page document question answering | Closest public benchmark for retrieval across pages |
| ChartQA | Reasoning over chart images | Chart reading and numeric reasoning |
| TAT-QA | Table + text reasoning | Structured table retrieval and arithmetic |

Source projects:

- https://www.docvqa.org/
- https://github.com/IBM/MP-DocVQA
- https://github.com/vis-nlp/ChartQA
- https://github.com/NExTplusplus/TAT-QA

These datasets have different tasks and data formats. Do not merge their raw scores into a single number without a justified normalization protocol. Preserve official splits and licenses. To score this application end-to-end, adapt each item to JSONL, index the corresponding source document/page, and populate `relevant_pages` with the gold source pages. For datasets that provide only page images, create a one-page PDF or extend the ingestion endpoint to accept image files, while preserving the original page identity.


### Converting image-first public datasets into this app

For datasets that provide page images rather than source PDFs, `backend/scripts/build_pdf_corpus_from_images.py` packages the supplied pages into one PDF per document and emits the JSONL test set expected by the runner. Create a JSONL manifest with `document_name`, `question`, `pages` (all pages for that document, each containing source `page_number` and `image_path` relative to the manifest), `relevant_pages` (source page numbers), `answers` (accepted reference answers), and optional `category` / `answerable`. Keep all pages for a document in the manifest; the script remaps source page numbers to the generated PDF's 1-based pages.

```bash
python scripts/build_pdf_corpus_from_images.py \
  --manifest evaluation/docvqa_validation_manifest.jsonl \
  --output-dir evaluation/docvqa_validation_pdfs \
  --eval-output evaluation/docvqa_validation_eval.jsonl
```

Then upload the generated PDFs in the UI and run the normal benchmark runner. This makes image-only public datasets usable without teaching the production upload endpoint to accept arbitrary image files. For MP-DocVQA, ensure the manifest groups the complete multi-page source document under one `document_name`; do not package only the answer page. The script is a packaging adapter, not an official benchmark evaluator. Apply the dataset's official split and scoring rules separately.

## 6. Suggested project-level test set

Build 100–200 held-out examples and balance them across:

| Category | Suggested count | What it tests |
|---|---:|---|
| Paragraph and heading lookup | 30 | Normal retrieval |
| Tables and numeric facts | 25 | Row/column understanding |
| Charts and figures | 20 | Visual data extraction |
| Multi-page / multi-document synthesis | 25 | Cross-page retrieval and reasoning |
| Unanswerable questions | 20 | Abstention |
| Hindi/Marathi queries over English documents | 20 | Cross-lingual retrieval |

The rows may overlap categories; report per-category metrics in addition to the aggregate.

## 7. Experiments worth running

Keep the corpus and test questions fixed while changing only one factor per experiment:

1. **Representation:** Markdown vs HTML vs JSON.
2. **Chunking:** the included app directly compares fixed-size vs page-aware hierarchical chunks. A separate paragraph-only variant can be added by extending `chunk_page`; keep page provenance attached in every condition.
3. **Page input:** whole page vs targeted crops for difficult tables/charts. Whole-page parsing is the production default. `scripts/compare_page_crops.py` runs a reproducible manual crop diagnostic: it parses the full page and specified regions with the same Patram client, and stores each response/latency. It does not automatically detect crop boxes or add crop outputs to the production index.
4. **Retrieval:** dense only vs BM25 only vs hybrid RRF.
5. **Language:** English query vs Hindi query vs Marathi query for the same English evidence.
6. **Abstention:** answerable, missing-field, contradictory and low-quality/blurred pages.

For every condition, capture answer quality, retrieval quality, citation quality, latency, tokens/cost and peak GPU memory. If using crops, record the crop coordinates and map each crop back to its original PDF page. Example crop comparison command (coordinates are PDF points):

```bash
python scripts/compare_page_crops.py --pdf path/to/report.pdf --page 12 \
  --crop "table:40,180,560,620" --crop "chart:60,630,560,780" \
  --format markdown --output evaluation/crop_comparison.json
```

## 8. Results table template for the hackathon write-up

Fill this with actual output from the benchmark. Do not use placeholder numbers in the submitted report.

| Method | Chunking | Recall@5 | Answer F1 | Citation precision | Not-found accuracy | p50 latency |
|---|---|---:|---:|---:|---:|---:|
| Native PDF text + hybrid RAG | Hierarchical | — | — | — | — | — |
| Native PDF text + hybrid RAG | Fixed | — | — | — | — | — |
| Patram page parse + visual RAG | Hierarchical | — | — | — | — | — |
| Patram page parse + visual RAG | Fixed | — | — | — | — | — |
| Optional: OCR baseline + hybrid RAG | — | — | — | — | — |

A useful conclusion is specific and qualified, for example: “On the held-out table/chart subset, Patram visual RAG improved citation-supported answer F1 by X points, while adding Y seconds per page of ingestion time.” Only write a conclusion like this after measuring it.
