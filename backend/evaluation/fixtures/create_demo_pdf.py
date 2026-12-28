from pathlib import Path
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
from reportlab.platypus import Image
from PIL import Image as PILImage, ImageDraw, ImageFont

OUT = Path(__file__).with_name("demo_company_report.pdf")
styles = getSampleStyleSheet()
styles.add(ParagraphStyle(name="DocTitle", parent=styles["Title"], fontSize=23, leading=28, textColor=colors.HexColor("#14213d"), alignment=TA_CENTER, spaceAfter=10))
styles.add(ParagraphStyle(name="Subtle", parent=styles["Normal"], fontSize=9, leading=14, textColor=colors.HexColor("#5b6577")))
styles.add(ParagraphStyle(name="Section", parent=styles["Heading2"], textColor=colors.HexColor("#1d4ed8"), spaceBefore=10, spaceAfter=8))
styles.add(ParagraphStyle(name="BodyLarge", parent=styles["BodyText"], fontSize=11, leading=17, spaceAfter=8))

doc = SimpleDocTemplate(str(OUT), pagesize=A4, rightMargin=22*mm, leftMargin=22*mm, topMargin=20*mm, bottomMargin=20*mm)
story = []

# Page 1: overview
story += [
    Spacer(1, 22*mm),
    Paragraph("NORTHSTAR INDUSTRIES", styles["DocTitle"]),
    Paragraph("Annual Performance Brief · Financial Year 2025", ParagraphStyle("center", parent=styles["Subtle"], alignment=TA_CENTER, fontSize=11)),
    Spacer(1, 18*mm),
    Paragraph("Executive summary", styles["Section"]),
    Paragraph("Northstar Industries reported total revenue of INR 125 crore in FY2025. The business operated across Retail, Manufacturing and Services. Retail was the largest revenue segment. The company reported an operating profit of INR 18 crore.", styles["BodyLarge"]),
    Paragraph("Key figures", styles["Section"]),
]
summary_data = [["Measure", "FY2025 result"], ["Total revenue", "INR 125 crore"], ["Operating profit", "INR 18 crore"], ["Reporting period", "1 April 2024 – 31 March 2025"]]
t = Table(summary_data, colWidths=[75*mm, 85*mm])
t.setStyle(TableStyle([
    ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#14213d")),
    ("TEXTCOLOR", (0,0), (-1,0), colors.white),
    ("FONTNAME", (0,0), (-1,0), "Helvetica-Bold"),
    ("GRID", (0,0), (-1,-1), 0.5, colors.HexColor("#d7deea")),
    ("BACKGROUND", (0,1), (-1,-1), colors.HexColor("#f6f8fb")),
    ("PADDING", (0,0), (-1,-1), 10),
]))
story += [t, Spacer(1, 16*mm), Paragraph("This sample report is a fictional, synthetic benchmark fixture. It is designed to test retrieval, table understanding, chart reading and abstention; it does not describe a real company.", styles["Subtle"]), PageBreak()]

# Page 2: table
story += [Paragraph("2. Financial performance", styles["Heading1"]),
          Paragraph("The following table reports FY2025 revenue by operating segment. Amounts are shown in crore.", styles["BodyLarge"])]
financial_data = [
    ["Business segment", "FY2025 revenue (INR crore)", "Share of total"],
    ["Retail", "62", "49.6%"],
    ["Manufacturing", "38", "30.4%"],
    ["Services", "25", "20.0%"],
    ["Total", "125", "100.0%"],
]
t = Table(financial_data, colWidths=[58*mm, 63*mm, 39*mm], repeatRows=1)
t.setStyle(TableStyle([
    ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#14213d")),
    ("TEXTCOLOR", (0,0), (-1,0), colors.white),
    ("FONTNAME", (0,0), (-1,0), "Helvetica-Bold"),
    ("FONTNAME", (0,-1), (-1,-1), "Helvetica-Bold"),
    ("BACKGROUND", (0,-1), (-1,-1), colors.HexColor("#e8efff")),
    ("GRID", (0,0), (-1,-1), 0.5, colors.HexColor("#cad3e0")),
    ("ALIGN", (1,1), (-1,-1), "RIGHT"),
    ("PADDING", (0,0), (-1,-1), 10),
]))
story += [t, Spacer(1, 14*mm), Paragraph("Operating profit", styles["Heading2"]),
          Paragraph("Operating profit for FY2025 was INR 18 crore. The report does not provide a CEO date of birth or other personal biographical information.", styles["BodyLarge"]),
          Paragraph("Interpretation note: Retail contributed the largest portion of segment revenue, at INR 62 crore (49.6% of total revenue).", styles["Subtle"]), PageBreak()]

# Page 3: chart-only evidence. The chart is embedded as a raster image so the native
# PDF text layer cannot extract the plotted numeric values; this makes it a genuine
# visual-reading test for Patram rather than a hidden text/table lookup.
def chart_font(size):
    for name in ("DejaVuSans.ttf", "Arial.ttf", "LiberationSans-Regular.ttf"):
        try:
            return ImageFont.truetype(name, size=size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def create_chart_image(path: Path):
    width, height = 1400, 700
    image = PILImage.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    title_font = chart_font(38)
    label_font = chart_font(27)
    value_font = chart_font(30)
    small_font = chart_font(22)
    draw.text((width // 2, 45), "FY2025 Quarterly Revenue", fill="#14213d", font=title_font, anchor="mm")
    draw.text((width // 2, 105), "Revenue (INR crore)", fill="#526078", font=label_font, anchor="mm")

    left, right, top, bottom = 180, 1320, 165, 585
    max_value = 45
    for value in range(0, max_value + 1, 5):
        y = bottom - (value / max_value) * (bottom - top)
        draw.line((left, y, right, y), fill="#dce2ec", width=2)
        draw.text((left - 22, y), str(value), fill="#526078", font=small_font, anchor="rm")
    draw.line((left, top, left, bottom), fill="#526078", width=3)
    draw.line((left, bottom, right, bottom), fill="#526078", width=3)

    quarters = ["Q1", "Q2", "Q3", "Q4"]
    values = [25, 30, 32, 38]
    centers = [330, 610, 890, 1170]
    bar_width = 150
    for quarter, value, center in zip(quarters, values, centers):
        bar_top = bottom - (value / max_value) * (bottom - top)
        draw.rounded_rectangle(
            (center - bar_width // 2, bar_top, center + bar_width // 2, bottom),
            radius=12, fill="#4263eb", outline="#304fc8", width=2,
        )
        draw.text((center, bar_top - 27), str(value), fill="#14213d", font=value_font, anchor="ms")
        draw.text((center, bottom + 48), quarter, fill="#26364f", font=label_font, anchor="mm")
    image.save(path, format="PNG", optimize=True)


chart_image_path = OUT.with_name(".quarterly_chart_temp.png")
create_chart_image(chart_image_path)
story += [
    Paragraph("3. Quarterly revenue", styles["Heading1"]),
    Paragraph("The chart below shows quarterly revenue for FY2025. Amounts are in INR crore; read each value from its bar label.", styles["BodyLarge"]),
    Spacer(1, 5*mm),
    Image(str(chart_image_path), width=165*mm, height=82.5*mm),
    Spacer(1, 7*mm),
    Paragraph("Compare the labelled values to identify the quarter with the highest revenue.", styles["Subtle"]),
]

def page_footer(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(colors.HexColor("#d7deea"))
    canvas.line(22*mm, 15*mm, A4[0]-22*mm, 15*mm)
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(colors.HexColor("#657084"))
    canvas.drawString(22*mm, 10*mm, "Northstar Industries · Synthetic evaluation fixture")
    canvas.drawRightString(A4[0]-22*mm, 10*mm, f"Page {doc.page}")
    canvas.restoreState()

doc.build(story, onFirstPage=page_footer, onLaterPages=page_footer)
chart_image_path.unlink(missing_ok=True)
print(OUT)
