"""Build searchable PDF documents from public VQA image manifests.

A small bridge for image-first public datasets (DocVQA / ChartQA / MP-DocVQA).
This script does not download datasets and does not alter their official split.
It packages all supplied pages for each document into a PDF and emits the JSONL
schema consumed by run_benchmark.py.

Manifest JSONL example:
{
  "id": "q-001",
  "document_name": "doc_123.pdf",
  "question": "What is the invoice total?",
  "answers": ["125.00", "125"],
  "category": "text_lookup",
  "answerable": true,
  "pages": [
    {"page_number": 1, "image_path": "images/doc_123_page_1.png"},
    {"page_number": 2, "image_path": "images/doc_123_page_2.png"}
  ],
  "relevant_pages": [1]
}

The `pages` array must contain the complete document page set in source page order.
`relevant_pages` refers to original 1-based source page numbers.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

import fitz


def safe_filename(value: str) -> str:
    name = Path(value).name
    if not name.lower().endswith(".pdf"):
        name += ".pdf"
    name = re.sub(r"[^A-Za-z0-9._ -]", "_", name)
    return name or "document.pdf"


def load_manifest(path: Path) -> list[dict[str, Any]]:
    rows = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if line.strip():
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON on line {line_number}: {exc}") from exc
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="Package image-based VQA documents as PDFs and build evaluation JSONL.")
    parser.add_argument("--manifest", type=Path, required=True, help="Input JSONL manifest")
    parser.add_argument("--output-dir", type=Path, default=Path("evaluation/public_corpus"))
    parser.add_argument("--eval-output", type=Path, default=Path("evaluation/public_eval.jsonl"))
    args = parser.parse_args()

    rows = load_manifest(args.manifest)
    if not rows:
        raise SystemExit("Manifest contains no examples")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    args.eval_output.parent.mkdir(parents=True, exist_ok=True)

    documents: dict[str, dict[int, Path]] = {}
    for row in rows:
        document_name = safe_filename(str(row["document_name"]))
        page_map = documents.setdefault(document_name, {})
        for page in row["pages"]:
            source_page = int(page["page_number"])
            image_path = (args.manifest.parent / page["image_path"]).resolve()
            if not image_path.exists():
                raise FileNotFoundError(f"Missing image for {document_name}, page {source_page}: {image_path}")
            existing = page_map.get(source_page)
            if existing is not None and existing != image_path:
                raise ValueError(f"Conflicting image paths for {document_name}, page {source_page}")
            page_map[source_page] = image_path

    page_number_maps: dict[str, dict[int, int]] = {}
    for document_name, page_map in documents.items():
        pdf = fitz.open()
        mapping: dict[int, int] = {}
        for generated_number, (source_number, image_path) in enumerate(sorted(page_map.items()), start=1):
            image = fitz.Pixmap(str(image_path))
            # Convert pixel dimensions to a reasonable page size (max side about A4
            # at 72 points/inch) so later 150-DPI rendering does not explode in size.
            scale = max(image.width, image.height) / 842.0
            page_width = image.width / scale
            page_height = image.height / scale
            page = pdf.new_page(width=page_width, height=page_height)
            page.insert_image(page.rect, filename=str(image_path))
            mapping[source_number] = generated_number
        output_path = args.output_dir / document_name
        pdf.save(output_path, deflate=True)
        pdf.close()
        page_number_maps[document_name] = mapping

    with args.eval_output.open("w", encoding="utf-8") as handle:
        for row in rows:
            document_name = safe_filename(str(row["document_name"]))
            page_map = page_number_maps[document_name]
            relevant_pages = [
                {"document_name": document_name, "page_number": page_map[int(source_page)]}
                for source_page in row.get("relevant_pages", [])
            ]
            answers = row.get("answers") or row.get("reference_answers") or []
            output_row = {
                "id": row.get("id"),
                "category": row.get("category", "public_benchmark"),
                "question": row["question"],
                "reference_answers": answers,
                "reference_answer": row.get("reference_answer", answers[0] if answers else ""),
                "answerable": bool(row.get("answerable", True)),
                "relevant_pages": relevant_pages,
            }
            handle.write(json.dumps(output_row, ensure_ascii=False) + "\n")

    print(f"Created {len(documents)} PDFs in {args.output_dir}")
    print(f"Created evaluation file: {args.eval_output} ({len(rows)} examples)")
    print("Next: upload every generated PDF in the UI, then run scripts/run_benchmark.py with --dataset pointing to the eval file.")


if __name__ == "__main__":
    main()
