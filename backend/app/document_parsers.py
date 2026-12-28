"""Format adapters that normalize office and text documents into page-like units.

PDF remains on the original PyMuPDF + Patram visual path. Office documents use
logical pages (slides, worksheets, or heading-delimited sections) so citations
remain stable even when a renderer is unavailable on the host.
"""
from __future__ import annotations

import csv
import html
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class DocumentUnit:
    page_number: int
    page_label: str
    text: str
    section: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    image_paths: list[str] = field(default_factory=list)


def _markdown_table(rows: list[list[Any]]) -> str:
    clean = [[str(value if value is not None else "").replace("|", "\\|").replace("\n", " ").strip() for value in row] for row in rows]
    if not clean:
        return ""
    width = max(len(row) for row in clean)
    clean = [row + [""] * (width - len(row)) for row in clean]
    lines = ["| " + " | ".join(clean[0]) + " |", "| " + " | ".join(["---"] * width) + " |"]
    lines.extend("| " + " | ".join(row) + " |" for row in clean[1:])
    return "\n".join(lines)


def _group_sections(blocks: list[tuple[str, str]], default_label: str, max_chars: int = 8500) -> list[DocumentUnit]:
    units: list[DocumentUnit] = []
    current_title = default_label
    current: list[str] = []
    size = 0

    def flush() -> None:
        nonlocal current, size
        text = "\n\n".join(value for value in current if value.strip()).strip()
        if text:
            number = len(units) + 1
            label = current_title if current_title != default_label else f"Section {number}"
            units.append(DocumentUnit(number, label, text, current_title, {"logical_page": True}))
        current = []
        size = 0

    for block, title in blocks:
        if title and title != current_title:
            flush()
            current_title = title
        if current and size + len(block) > max_chars:
            flush()
        current.append(block)
        size += len(block)
    flush()
    return units


def _extract_docx(path: Path, assets_dir: Path) -> list[DocumentUnit]:
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    document = Document(path)
    blocks: list[tuple[str, str]] = []
    current_title = path.stem
    for child in document.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            paragraph = Paragraph(child, document)
            text = paragraph.text.strip()
            if not text:
                continue
            style_name = (paragraph.style.name if paragraph.style else "").lower()
            if style_name.startswith("heading") or style_name in {"title", "subtitle"}:
                current_title = text
                blocks.append((f"# {text}", current_title))
            else:
                blocks.append((text, current_title))
        elif tag == "tbl":
            table = Table(child, document)
            rows = [[cell.text for cell in row.cells] for row in table.rows]
            table_text = _markdown_table(rows)
            if table_text:
                blocks.append(("### Table\n" + table_text, current_title))

    units = _group_sections(blocks, path.stem)
    assets_dir.mkdir(parents=True, exist_ok=True)
    asset_paths: list[str] = []
    for index, (rel_id, part) in enumerate(document.part.related_parts.items(), start=1):
        content_type = getattr(part, "content_type", "")
        if not content_type.startswith("image/"):
            continue
        suffix = Path(getattr(part, "partname", f"image-{index}.png")).suffix or ".png"
        out = assets_dir / f"docx-image-{index:03d}{suffix}"
        out.write_bytes(part.blob)
        asset_paths.append(str(out.resolve()))
    if units and asset_paths:
        units[0].image_paths.extend(asset_paths[:8])
    return units


def _extract_pptx(path: Path, assets_dir: Path) -> list[DocumentUnit]:
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE_TYPE

    presentation = Presentation(path)
    units: list[DocumentUnit] = []
    assets_dir.mkdir(parents=True, exist_ok=True)
    for slide_number, slide in enumerate(presentation.slides, start=1):
        blocks: list[str] = []
        images: list[str] = []
        title = ""
        for shape_index, shape in enumerate(slide.shapes, start=1):
            if getattr(shape, "has_text_frame", False):
                value = "\n".join(p.text.strip() for p in shape.text_frame.paragraphs if p.text.strip())
                if value:
                    if getattr(shape, "is_placeholder", False) and getattr(shape, "placeholder_format", None) and shape.placeholder_format.type == 1:
                        title = value.splitlines()[0]
                        blocks.insert(0, f"# {value}")
                    else:
                        blocks.append(value)
            if getattr(shape, "has_table", False):
                rows = [[cell.text for cell in row.cells] for row in shape.table.rows]
                table_text = _markdown_table(rows)
                if table_text:
                    blocks.append("### Slide table\n" + table_text)
            if getattr(shape, "has_chart", False):
                chart = shape.chart
                chart_title = ""
                if chart.has_title:
                    chart_title = chart.chart_title.text_frame.text.strip()
                chart_lines = [f"### Chart: {chart_title or 'Untitled chart'}"]
                try:
                    plot = chart.plots[0]
                    categories = [str(item.label) for item in plot.categories]
                except (AttributeError, IndexError, TypeError):
                    categories = []
                for series in chart.series:
                    values = list(series.values)
                    pairs = [f"{categories[i] if i < len(categories) else i + 1}: {value}" for i, value in enumerate(values)]
                    chart_lines.append(f"Series {series.name}: " + "; ".join(pairs))
                blocks.append("\n".join(chart_lines))
            if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                image = shape.image
                suffix = image.ext or "png"
                out = assets_dir / f"slide-{slide_number:03d}-image-{shape_index:02d}.{suffix}"
                out.write_bytes(image.blob)
                images.append(str(out.resolve()))
        try:
            notes = slide.notes_slide.notes_text_frame.text.strip()
            if notes:
                blocks.append("### Speaker notes\n" + notes)
        except (AttributeError, KeyError):
            pass
        slide_text = "\n\n".join(blocks).strip() or f"Slide {slide_number} contains visual content without extractable text."
        units.append(DocumentUnit(
            slide_number, f"Slide {slide_number}" + (f": {title}" if title else ""), slide_text,
            title or f"Slide {slide_number}", {"slide_number": slide_number}, images[:8],
        ))
    return units


def _extract_xlsx(path: Path, assets_dir: Path) -> list[DocumentUnit]:
    from openpyxl import load_workbook

    # Non-read-only mode is intentional: it exposes embedded images and chart objects.
    workbook = load_workbook(path, read_only=False, data_only=False)
    assets_dir.mkdir(parents=True, exist_ok=True)
    units: list[DocumentUnit] = []
    for sheet_index, sheet in enumerate(workbook.worksheets, start=1):
        lines = [f"# Worksheet: {sheet.title}"]
        for row in sheet.iter_rows():
            values = []
            for cell in row:
                value = cell.value
                if value is None:
                    values.append("")
                elif isinstance(value, str):
                    values.append(value.replace("\n", " ").strip())
                else:
                    values.append(str(value))
            while values and not values[-1]:
                values.pop()
            if values:
                lines.append(" | ".join(values))

        for chart_index, chart in enumerate(getattr(sheet, "_charts", []), start=1):
            title = ""
            try:
                title = chart.title.tx.rich.p[0].r[0].t
            except (AttributeError, IndexError, TypeError):
                pass
            lines.append(f"### Chart {chart_index}: {title or 'Untitled chart'}")
            for series in chart.series:
                try:
                    formula = series.val.numRef.f if series.val and series.val.numRef else ""
                except AttributeError:
                    formula = ""
                lines.append(f"Series {series.title or 'Unnamed'}; data range: {formula or 'embedded series'}")

        images: list[str] = []
        for image_index, image in enumerate(getattr(sheet, "_images", []), start=1):
            suffix = str(getattr(image, "format", "png") or "png").lower()
            out = assets_dir / f"sheet-{sheet_index:03d}-image-{image_index:02d}.{suffix}"
            try:
                out.write_bytes(image._data())
                images.append(str(out.resolve()))
            except (AttributeError, OSError, ValueError):
                continue
        content = "\n".join(lines).strip()
        if content or images:
            units.append(DocumentUnit(
                sheet_index, f"Sheet: {sheet.title}", content or f"Worksheet {sheet.title} contains visual content.",
                sheet.title, {"sheet_name": sheet.title}, images[:8],
            ))
    workbook.close()
    return units


def _extract_csv(path: Path) -> list[DocumentUnit]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.reader(handle))
    text = _markdown_table(rows) or ""
    return [DocumentUnit(1, "CSV table", "# " + path.stem + "\n\n" + text, path.stem, {"table": True})] if text else []


def _extract_html(path: Path) -> list[DocumentUnit]:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(path.read_text(encoding="utf-8", errors="replace"), "html.parser")
    blocks: list[tuple[str, str]] = []
    title = path.stem
    for element in soup.find_all(["h1", "h2", "h3", "h4", "p", "ul", "ol", "table"]):
        name = element.name or ""
        value = element.get_text(" ", strip=True)
        if not value:
            continue
        if name.startswith("h"):
            title = value
            blocks.append(("#" * int(name[1]) + " " + value, title))
        elif name == "table":
            rows = [[cell.get_text(" ", strip=True) for cell in row.find_all(["th", "td"], recursive=False)] for row in element.find_all("tr")]
            table_text = _markdown_table([row for row in rows if row])
            if table_text:
                blocks.append(("### Table\n" + table_text, title))
        elif name in {"ul", "ol"}:
            items = ["- " + li.get_text(" ", strip=True) for li in element.find_all("li", recursive=False)]
            if items:
                blocks.append(("\n".join(items), title))
        else:
            blocks.append((value, title))
    return _group_sections(blocks, path.stem) or [DocumentUnit(1, "HTML document", soup.get_text("\n", strip=True), path.stem)]


def _extract_markdown_or_text(path: Path) -> list[DocumentUnit]:
    raw = path.read_text(encoding="utf-8-sig", errors="replace").strip()
    if not raw:
        return []
    if path.suffix.lower() in {".md", ".markdown"}:
        blocks: list[tuple[str, str]] = []
        current_title = path.stem
        current: list[str] = []
        for line in raw.splitlines():
            match = re.match(r"^#{1,6}\s+(.+)$", line.strip())
            if match:
                if current:
                    blocks.append(("\n".join(current).strip(), current_title))
                    current = []
                current_title = match.group(1).strip()
            current.append(line)
        if current:
            blocks.append(("\n".join(current).strip(), current_title))
        return _group_sections(blocks, path.stem)
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", raw) if p.strip()]
    blocks = [(p, path.stem) for p in paragraphs]
    return _group_sections(blocks, path.stem)


def extract_document_units(path: Path, assets_dir: Path) -> list[DocumentUnit]:
    extension = path.suffix.lower()
    if extension == ".docx":
        return _extract_docx(path, assets_dir)
    if extension == ".pptx":
        return _extract_pptx(path, assets_dir)
    if extension == ".xlsx":
        return _extract_xlsx(path, assets_dir)
    if extension == ".csv":
        return _extract_csv(path)
    if extension in {".html", ".htm"}:
        return _extract_html(path)
    if extension in {".md", ".markdown", ".txt"}:
        return _extract_markdown_or_text(path)
    raise ValueError(f"Unsupported file type: {extension}")


SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".pptx", ".xlsx", ".csv", ".html", ".htm", ".md", ".markdown", ".txt"}
