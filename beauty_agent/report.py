"""Bilan de la consultation en PDF, créé en mémoire."""

import io
from datetime import date
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor, white
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .consultation import Consultation
from .database import BeautyDatabase
from .recommendation import STEPS, ProductRecommendationEngine, euros, total_price

FOREST, INK, MUTED, LINE, TINT = map(HexColor, ("#1f4b3a", "#1c2b24", "#5d6f66", "#d5dfd8", "#eef4ef"))
WIDTH = A4[0] - 36 * mm

BODY = ParagraphStyle("body", fontName="Helvetica", fontSize=10, leading=14.5, textColor=INK)
SMALL = ParagraphStyle("small", BODY, fontSize=8.5, leading=12, textColor=MUTED)
HEADING = ParagraphStyle(
    "heading", BODY, fontName="Helvetica-Bold", fontSize=13, leading=17, textColor=FOREST, spaceBefore=13, spaceAfter=5
)
PRICE = ParagraphStyle("price", BODY, fontName="Helvetica-Bold", alignment=TA_RIGHT)


def _safe(text: str) -> str:
    """Texte affichable avec les polices PDF de base (sans émojis) et sans balises."""
    return escape(text.encode("cp1252", "ignore").decode("cp1252")).strip()


def _header(canvas, document) -> None:
    canvas.saveState()
    if document.page == 1:
        top = A4[1]
        canvas.setFillColor(FOREST)
        canvas.rect(0, top - 34 * mm, A4[0], 34 * mm, stroke=0, fill=1)
        canvas.setFillColor(white)
        canvas.setFont("Helvetica-Bold", 20)
        canvas.drawString(18 * mm, top - 18 * mm, "Votre bilan de peau")
        canvas.setFont("Helvetica", 10)
        canvas.drawString(18 * mm, top - 25 * mm, f"Assistant beauté bio  ·  {date.today():%d/%m/%Y}")
    canvas.setFillColor(MUTED)
    canvas.setFont("Helvetica", 8)
    canvas.drawString(18 * mm, 11 * mm, "Démonstration : marques, produits et prix fictifs.")
    canvas.drawRightString(A4[0] - 18 * mm, 11 * mm, f"Page {document.page}")
    canvas.restoreState()


def _routine_table(routine: dict[str, dict], explain) -> Table:
    rows = []
    for step, product in routine.items():
        guide = STEPS[step]
        details = (
            f"<b>{_safe(product['name'])}</b> · {_safe(product['brand'])}<br/>"
            f"{_safe(guide.gesture)}<br/><font size='8.5' color='#5d6f66'>{_safe(explain(product))}</font>"
        )
        label = f"<b>{guide.title}</b><br/><font size='8.5' color='#5d6f66'>{guide.moment}</font>"
        rows.append([Paragraph(label, BODY), Paragraph(details, BODY), Paragraph(euros(product["price"]), PRICE)])
    rows.append([Paragraph("<b>Total</b>", BODY), "", Paragraph(euros(total_price(routine)), PRICE)])
    table = Table(rows, colWidths=(30 * mm, WIDTH - 52 * mm, 22 * mm))
    table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LINEBELOW", (0, 0), (-1, -2), 0.6, LINE),
                ("BACKGROUND", (0, -1), (-1, -1), TINT),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    return table


def build_report(db: BeautyDatabase, consultation: Consultation) -> bytes:
    diagnosis, photo = consultation.diagnosis, consultation.photo
    engine = ProductRecommendationEngine(db)
    routine = engine.routine(diagnosis, consultation.budget)

    profile = diagnosis.skin_type.name if diagnosis.skin_type else "À préciser"
    story = [Spacer(1, 18 * mm), Paragraph("Votre profil", HEADING), Paragraph(f"<b>{profile}</b>", BODY)]
    if diagnosis.skin_problems:
        story.append(Paragraph("Points repérés : " + ", ".join(diagnosis.problem_names).lower() + ".", BODY))
    if photo and photo.observations:
        story.append(Paragraph("Ce que montre la photo", HEADING))
        story += [Paragraph(f"• {_safe(text)}", BODY) for text in photo.observations]
    if photo and photo.avis_medical:
        story.append(Paragraph("Une zone mérite l'avis d'un ou une dermatologue.", BODY))
    if routine:
        budget = f" (budget : {consultation.budget:g} €)" if consultation.budget else ""
        story.append(Paragraph(f"Votre routine{budget}", HEADING))
        story.append(_routine_table(routine, lambda product: engine.explain(product, diagnosis)))
    tips = db.get_care_tips(diagnosis.skin_type and diagnosis.skin_type.name, diagnosis.problem_names)
    if tips:
        lines = [Paragraph(f"• <b>{_safe(tip['title'])}</b> : {_safe(tip['content'])}", BODY) for tip in tips]
        story.append(KeepTogether([Paragraph("Conseils d'entretien", HEADING), *lines]))
    note = (
        "Ce bilan est une estimation automatique. Il ne remplace pas l'avis d'un ou une dermatologue. "
        "Testez chaque nouveau soin sur une petite zone avant de l'utiliser sur le visage."
    )
    story += [Spacer(1, 6 * mm), Paragraph(note, SMALL)]

    output = io.BytesIO()
    document = SimpleDocTemplate(
        output,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title="Votre bilan de peau",
        author="Assistant beauté bio",
    )
    document.build(story, onFirstPage=_header, onLaterPages=_header)
    return output.getvalue()
