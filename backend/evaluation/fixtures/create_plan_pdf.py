"""Create the second synthetic document used by the cross-document smoke test."""
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

OUT = Path(__file__).with_name("fy2026_plan.pdf")
styles = getSampleStyleSheet()
styles.add(ParagraphStyle(
    name="PlanTitle", parent=styles["Title"], fontSize=22, leading=27,
    textColor=colors.HexColor("#14213d"), alignment=TA_CENTER, spaceAfter=10,
))
styles.add(ParagraphStyle(
    name="PlanBody", parent=styles["BodyText"], fontSize=11, leading=17, spaceAfter=9,
))

story = [
    Spacer(1, 24 * mm),
    Paragraph("NORTHSTAR INDUSTRIES", styles["PlanTitle"]),
    Paragraph("Board-approved business plan · Financial Year 2026", ParagraphStyle(
        "plan-subtitle", parent=styles["Normal"], alignment=TA_CENTER,
        textColor=colors.HexColor("#64748b"), fontSize=10,
    )),
    Spacer(1, 18 * mm),
    Paragraph("FY2026 revenue target", styles["Heading2"]),
    Paragraph(
        "The board-approved total revenue target for FY2026 is <b>INR 150 crore</b>. "
        "This figure is a forward-looking management target, not a reported actual result.",
        styles["PlanBody"],
    ),
    Table(
        [["Planning measure", "FY2026 target"], ["Total revenue", "INR 150 crore"], ["Status", "Board-approved target"]],
        colWidths=[75 * mm, 85 * mm],
        style=TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#14213d")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#d7deea")),
            ("BACKGROUND", (0, 1), (-1, -1), colors.HexColor("#f6f8fb")),
            ("PADDING", (0, 0), (-1, -1), 10),
        ]),
    ),
    Spacer(1, 14 * mm),
    Paragraph(
        "For year-over-year comparisons, use the reported FY2025 actual revenue from the "
        "separate Annual Performance Brief. Do not treat this plan target as an audited result.",
        styles["PlanBody"],
    ),
    Spacer(1, 8 * mm),
    Paragraph(
        "This is a fictional synthetic fixture created for multi-document retrieval tests.",
        ParagraphStyle("plan-note", parent=styles["Normal"], fontSize=9, textColor=colors.HexColor("#64748b")),
    ),
]

doc = SimpleDocTemplate(
    str(OUT), pagesize=A4, rightMargin=22 * mm, leftMargin=22 * mm,
    topMargin=20 * mm, bottomMargin=20 * mm,
)
doc.build(story)
print(OUT)
