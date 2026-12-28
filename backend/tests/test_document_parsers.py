from pathlib import Path

from docx import Document
from openpyxl import Workbook
from pptx import Presentation
from pptx.util import Inches

from app.document_parsers import SUPPORTED_EXTENSIONS, extract_document_units


def test_docx_is_split_into_heading_aware_sections(tmp_path: Path):
    path = tmp_path / "architecture.docx"
    document = Document()
    document.add_heading("Architecture", level=1)
    document.add_paragraph("The service uses a modular retrieval pipeline.")
    document.add_heading("Storage", level=1)
    document.add_paragraph("SQLite stores metadata and Qdrant stores vectors.")
    document.save(path)

    units = extract_document_units(path, tmp_path / "assets")

    assert len(units) == 2
    assert units[0].section == "Architecture"
    assert "modular retrieval pipeline" in units[0].text
    assert units[1].page_label == "Storage"


def test_pptx_uses_slide_numbers_and_extracts_text(tmp_path: Path):
    path = tmp_path / "review.pptx"
    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[5])
    box = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(6), Inches(1))
    box.text = "Quarterly performance"
    presentation.save(path)

    units = extract_document_units(path, tmp_path / "assets")

    assert len(units) == 1
    assert units[0].page_number == 1
    assert units[0].page_label.startswith("Slide 1")
    assert "Quarterly performance" in units[0].text


def test_xlsx_creates_one_citable_unit_per_sheet(tmp_path: Path):
    path = tmp_path / "metrics.xlsx"
    workbook = Workbook()
    first = workbook.active
    first.title = "Revenue"
    first.append(["Year", "Revenue"])
    first.append([2025, 120])
    second = workbook.create_sheet("Costs")
    second.append(["Category", "Amount"])
    second.append(["Cloud", 25])
    workbook.save(path)

    units = extract_document_units(path, tmp_path / "assets")

    assert [unit.page_label for unit in units] == ["Sheet: Revenue", "Sheet: Costs"]
    assert "2025 | 120" in units[0].text
    assert "Cloud | 25" in units[1].text


def test_csv_and_markdown_are_supported(tmp_path: Path):
    csv_path = tmp_path / "table.csv"
    csv_path.write_text("name,value\nalpha,10\nbeta,20\n", encoding="utf-8")
    md_path = tmp_path / "notes.md"
    md_path.write_text("# Summary\nA useful summary.\n\n# Risks\nA known risk.", encoding="utf-8")

    csv_units = extract_document_units(csv_path, tmp_path / "assets")
    md_units = extract_document_units(md_path, tmp_path / "assets")

    assert "| name | value |" in csv_units[0].text
    assert len(md_units) == 2
    assert md_units[1].section == "Risks"
    assert {".pdf", ".docx", ".pptx", ".xlsx", ".csv", ".html", ".md", ".txt"}.issubset(SUPPORTED_EXTENSIONS)
