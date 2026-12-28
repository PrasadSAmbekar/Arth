"""Compare Patram's whole-page reading with user-selected crops from one PDF page.

Crop rectangles are PDF points (1 point = 1/72 inch), not pixel coordinates.
Example:
  python scripts/compare_page_crops.py --pdf report.pdf --page 12 \
    --crop "table:40,180,560,620" --crop "chart:60,630,560,780" \
    --format markdown --output evaluation/crop_comparison.json

The script is an inspection experiment, not an automatic layout detector. Pick crop
rectangles from a PDF viewer and keep their source page number in any reported result.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import fitz

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

from app.patram import PatramClient  # noqa: E402


def parse_crop(value: str) -> tuple[str, fitz.Rect]:
    try:
        label, coords = value.split(":", 1)
        numbers = [float(part.strip()) for part in coords.split(",")]
        if len(numbers) != 4:
            raise ValueError
        rect = fitz.Rect(*numbers)
        if rect.is_empty or rect.is_infinite:
            raise ValueError
        return label.strip() or "crop", rect
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            "crop must use LABEL:x0,y0,x1,y1 (PDF points), e.g. table:40,180,560,620"
        ) from exc


def render_region(page: fitz.Page, rect: fitz.Rect, path: Path, dpi: int) -> None:
    clipped = rect & page.rect
    if clipped.is_empty:
        raise ValueError(f"Crop {rect} does not intersect page bounds {page.rect}")
    pixmap = page.get_pixmap(matrix=fitz.Matrix(dpi / 72, dpi / 72), clip=clipped, alpha=False)
    pixmap.save(path)


def parse_with_timing(client: PatramClient, image_path: Path, output_format: str) -> dict[str, Any]:
    started = time.perf_counter()
    text = client.parse_page(image_path, output_format)
    elapsed = (time.perf_counter() - started) * 1000
    return {"text": text, "latency_ms": round(elapsed, 2), "characters": len(text)}


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare Patram whole-page and crop parsing for one PDF page.")
    parser.add_argument("--pdf", type=Path, required=True)
    parser.add_argument("--page", type=int, required=True, help="1-based PDF page number")
    parser.add_argument("--crop", action="append", type=parse_crop, required=True, help="LABEL:x0,y0,x1,y1; repeat for multiple regions")
    parser.add_argument("--format", choices=("markdown", "html", "json"), default="markdown")
    parser.add_argument("--dpi", type=int, default=180)
    parser.add_argument("--output", type=Path, default=Path("evaluation/crop_comparison.json"))
    args = parser.parse_args()

    if not args.pdf.is_file():
        raise SystemExit(f"PDF not found: {args.pdf}")
    with fitz.open(args.pdf) as document:
        if args.page < 1 or args.page > document.page_count:
            raise SystemExit(f"Page must be between 1 and {document.page_count}")
        page = document.load_page(args.page - 1)
        client = PatramClient()
        results: dict[str, Any] = {
            "source_pdf": args.pdf.name,
            "source_page": args.page,
            "page_bounds_pdf_points": [round(value, 2) for value in page.rect],
            "format": args.format,
            "dpi": args.dpi,
        }
        with tempfile.TemporaryDirectory(prefix="documind-crops-") as temporary:
            folder = Path(temporary)
            whole_image = folder / "whole-page.png"
            page.get_pixmap(matrix=fitz.Matrix(args.dpi / 72, args.dpi / 72), alpha=False).save(whole_image)
            results["whole_page"] = parse_with_timing(client, whole_image, args.format)
            crop_results = []
            for index, (label, rectangle) in enumerate(args.crop, start=1):
                image_path = folder / f"crop-{index}.png"
                render_region(page, rectangle, image_path, args.dpi)
                parsed = parse_with_timing(client, image_path, args.format)
                crop_results.append({
                    "label": label,
                    "requested_rectangle_pdf_points": [round(value, 2) for value in rectangle],
                    **parsed,
                })
            results["crops"] = crop_results

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "output": str(args.output),
        "whole_page_latency_ms": results["whole_page"]["latency_ms"],
        "crop_latencies_ms": {item["label"]: item["latency_ms"] for item in results["crops"]},
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
