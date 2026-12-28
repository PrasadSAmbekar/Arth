"""Evaluate DocuMind over a JSONL gold set.

Example:
  python scripts/run_benchmark.py --dataset evaluation/sample_eval.jsonl --pipelines patram,native

The Patram and native pipelines share the same Patram answer model. The experiment
therefore isolates the effect of page-image/Patram parsing and visual evidence versus
native PDF text extraction, rather than comparing two unrelated answer LLMs.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path
from typing import Any

import httpx

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

from app.metrics import (  # noqa: E402
    anls,
    citation_precision_recall,
    exact_match,
    numeric_relaxed_accuracy,
    page_key,
    recall_at_k,
    reciprocal_rank,
    token_f1,
)


def load_dataset(path: Path) -> list[dict[str, Any]]:
    rows = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON at {path}:{line_no}: {exc}") from exc
        if "question" not in row:
            raise ValueError(f"Missing question at {path}:{line_no}")
        rows.append(row)
    return rows


def evaluate_pipeline(
    client: httpx.Client, rows: list[dict[str, Any]], pipeline: str, chunk_strategy: str, top_k: int
) -> dict[str, Any]:
    details = []
    metric_names = (
        "retrieval_recall_at_k", "mrr_at_k", "answer_exact_match", "answer_token_f1",
        "answer_anls", "numeric_relaxed_accuracy", "citation_precision", "citation_recall",
        "not_found_accuracy", "latency_ms",
    )
    metrics = {name: [] for name in metric_names}
    by_category: dict[str, dict[str, list[float]]] = {}

    def record(target: dict[str, list[float]], name: str, value: float) -> None:
        target[name].append(value)

    for row in rows:
        question = row["question"]
        category = str(row.get("category", "uncategorized"))
        category_metrics = by_category.setdefault(category, {name: [] for name in metric_names})
        relevant = {
            page_key(item["document_name"], item["page_number"])
            for item in row.get("relevant_pages", [])
        }
        answerable = bool(row.get("answerable", True))
        payload = {
            "question": question, "pipeline": pipeline,
            "chunk_strategy": chunk_strategy, "top_k": top_k,
        }
        retrieval_response = client.post("/api/retrieve", json=payload)
        retrieval_response.raise_for_status()
        retrieval_data = retrieval_response.json()
        retrieved = retrieval_data["results"]
        retrieved_pages = [page_key(hit["filename"], hit["page_number"]) for hit in retrieved]
        result_response = client.post("/api/ask", json=payload)
        result_response.raise_for_status()
        result = result_response.json()
        predicted_citations = [page_key(item["filename"], item["page_number"]) for item in result["citations"]]

        not_found_correct = bool(result["not_found"]) == (not answerable)
        record(metrics, "not_found_accuracy", float(not_found_correct))
        record(category_metrics, "not_found_accuracy", float(not_found_correct))
        record(metrics, "latency_ms", float(result["latency_ms"]))
        record(category_metrics, "latency_ms", float(result["latency_ms"]))
        if answerable:
            recall = recall_at_k(retrieved_pages, relevant)
            mrr = reciprocal_rank(retrieved_pages, relevant)
            raw_references = row.get("reference_answers") or [row.get("reference_answer", "")]
            references = [str(value) for value in raw_references if str(value).strip()] or [""]
            # Datasets such as DocVQA provide several accepted human answers.
            em = max(exact_match(result["answer"], value) for value in references)
            f1 = max(token_f1(result["answer"], value) for value in references)
            nls = anls(result["answer"], references)
            numeric_score = numeric_relaxed_accuracy(result["answer"], references)
            precision, citation_recall = citation_precision_recall(predicted_citations, relevant)
            values = [
                ("retrieval_recall_at_k", recall), ("mrr_at_k", mrr),
                ("answer_exact_match", em), ("answer_token_f1", f1),
                ("answer_anls", nls), ("citation_precision", precision), ("citation_recall", citation_recall),
            ]
            if numeric_score is not None:
                values.append(("numeric_relaxed_accuracy", numeric_score))
            for name, value in values:
                record(metrics, name, value)
                record(category_metrics, name, value)
        details.append(
            {
                "id": row.get("id", f"case-{len(details) + 1}"),
                "category": category,
                "question": question,
                "pipeline": pipeline,
                "chunk_strategy": chunk_strategy,
                "answer": result["answer"],
                "expected_answer": row.get("reference_answers") or row.get("reference_answer"),
                "not_found": result["not_found"],
                "not_found_correct": not_found_correct,
                "retrieved_pages": [{"document": hit["filename"], "page": hit["page_number"], "score": hit.get("score")} for hit in retrieved],
                "citations": [{"document": item["filename"], "page": item["page_number"]} for item in result["citations"]],
                "total_latency_ms": result["latency_ms"],
            }
        )

    def summarize(values_by_name: dict[str, list[float]]) -> dict[str, float | None]:
        return {name: round(statistics.mean(values), 4) if values else None for name, values in values_by_name.items()}

    summary = summarize(metrics)
    summary["total_examples"] = len(rows)
    summary["answerable_examples"] = sum(bool(row.get("answerable", True)) for row in rows)
    summary["unanswerable_examples"] = sum(not bool(row.get("answerable", True)) for row in rows)
    category_summary = {category: summarize(values) for category, values in by_category.items()}
    latency_values = metrics["latency_ms"]
    if latency_values:
        ordered = sorted(latency_values)
        summary["latency_p50_ms"] = round(ordered[int((len(ordered) - 1) * 0.50)], 2)
        summary["latency_p95_ms"] = round(ordered[int((len(ordered) - 1) * 0.95)], 2)
    return {
        "pipeline": pipeline, "chunk_strategy": chunk_strategy,
        "metrics": summary, "by_category": category_summary, "examples": details,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate Patram-RAG and native-text RAG against a JSONL gold set.")
    parser.add_argument("--dataset", type=Path, required=True, help="JSONL file containing questions and gold page citations")
    parser.add_argument("--pipelines", default="patram,native", help="Comma-separated subset of patram,native")
    parser.add_argument("--strategies", default="hierarchical,fixed", help="Comma-separated subset of hierarchical,fixed")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--api-url", default="http://localhost:8000", help="Running DocuMind FastAPI base URL")
    parser.add_argument("--output", type=Path, default=Path("evaluation/results.json"))
    args = parser.parse_args()

    rows = load_dataset(args.dataset)
    if not rows:
        raise SystemExit("Dataset is empty")
    selected = [value.strip() for value in args.pipelines.split(",") if value.strip()]
    invalid = set(selected) - {"patram", "native"}
    if invalid:
        raise SystemExit(f"Unknown pipeline(s): {', '.join(sorted(invalid))}")

    selected_strategies = [value.strip() for value in args.strategies.split(",") if value.strip()]
    invalid_strategies = set(selected_strategies) - {"hierarchical", "fixed"}
    if invalid_strategies:
        raise SystemExit(f"Unknown chunking strategy(s): {', '.join(sorted(invalid_strategies))}")

    with httpx.Client(base_url=args.api_url.rstrip("/"), timeout=300) as client:
        health = client.get("/api/health")
        health.raise_for_status()
        if not health.json().get("patram", {}).get("available"):
            raise SystemExit("Patram endpoint is not available according to /api/health")
        runs = [
            evaluate_pipeline(client, rows, pipeline, strategy, args.top_k)
            for pipeline in selected for strategy in selected_strategies
        ]

    results = {
        "dataset": str(args.dataset),
        "api_url": args.api_url,
        "top_k": args.top_k,
        "evaluation_note": (
            "Patram pipeline uses Patram page parsing and page images; native pipeline uses "
            "PyMuPDF text only. Both use the same Patram answer model. Hierarchical and fixed "
            "chunking are indexed independently and selected at query time."
        ),
        "runs": runs,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "output": str(args.output),
        "runs": [
            {"pipeline": run["pipeline"], "chunk_strategy": run["chunk_strategy"], "metrics": run["metrics"]}
            for run in results["runs"]
        ],
    }, indent=2))


if __name__ == "__main__":
    main()
