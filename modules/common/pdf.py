"""A4 document builder shared by the evidence and receipt PDFs (reportlab, Cyrillic-safe font)."""
from __future__ import annotations

import io
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

FONT_DIR = Path(__file__).parent / "fonts"
FONT = "DejaVuSans"
FONT_BOLD = "DejaVuSans-Bold"
_registered = False


def _fonts() -> None:
    global _registered
    if _registered:
        return
    pdfmetrics.registerFont(TTFont(FONT, str(FONT_DIR / "DejaVuSans.ttf")))
    pdfmetrics.registerFont(TTFont(FONT_BOLD, str(FONT_DIR / "DejaVuSans-Bold.ttf")))
    _registered = True


def _styles():
    return {
        "title": ParagraphStyle("t", fontName=FONT_BOLD, fontSize=16, leading=20, spaceAfter=4),
        "note": ParagraphStyle("n", fontName=FONT_BOLD, fontSize=10.5, leading=14,
                               textColor=colors.HexColor("#b4231a")),
        "label": ParagraphStyle("l", fontName=FONT, fontSize=9, leading=12,
                                textColor=colors.HexColor("#555555")),
        "value": ParagraphStyle("v", fontName=FONT, fontSize=10, leading=13),
        "caption": ParagraphStyle("c", fontName=FONT, fontSize=8, leading=10,
                                  textColor=colors.HexColor("#555555")),
        "small": ParagraphStyle("s", fontName=FONT, fontSize=8, leading=11,
                                textColor=colors.HexColor("#444444")),
    }


def _photo(data: bytes | None, width: float, height: float, missing: str, st):
    if data:
        try:
            reader = ImageReader(io.BytesIO(data))
            iw, ih = reader.getSize()
            scale = min(width / iw, height / ih)
            return Image(io.BytesIO(data), width=iw * scale, height=ih * scale)
        except Exception:
            pass
    t = Table([[Paragraph(escape(missing), st["caption"])]], colWidths=[width], rowHeights=[height])
    t.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#999999")),
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f0f0f0")),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    return t


def build_pdf(*, title: str, note: str | None, rows: list[tuple[str, str]],
              photos: list[tuple[str, bytes | None]], footer: list[str], missing_photo: str,
              small_photo: tuple[str, bytes | None] | None = None) -> bytes:
    """rows: label/value pairs. photos: up to two large captioned images side by side.
    small_photo: an optional narrow captioned image placed under them."""
    _fonts()
    st = _styles()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm,
                            topMargin=14 * mm, bottomMargin=14 * mm, title=title)
    story: list = [Paragraph(escape(title), st["title"])]
    if note:
        story.append(Paragraph(escape(note), st["note"]))
    story.append(Spacer(1, 4 * mm))

    if photos:
        col = (doc.width - 4 * mm) / max(1, len(photos))
        cells = [_photo(d, col - 2 * mm, 62 * mm, missing_photo, st) for _, d in photos]
        caps = [Paragraph(escape(c), st["caption"]) for c, _ in photos]
        t = Table([cells, caps], colWidths=[col] * len(photos))
        t.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "CENTER"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
        story += [t, Spacer(1, 2 * mm)]
    if small_photo:
        cap, data = small_photo
        t = Table([[_photo(data, 50 * mm, 16 * mm, missing_photo, st), Paragraph(escape(cap), st["caption"])]],
                  colWidths=[54 * mm, doc.width - 54 * mm])
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
        story += [t, Spacer(1, 3 * mm)]

    data = [[Paragraph(escape(k), st["label"]), Paragraph(escape(v), st["value"])] for k, v in rows]
    t = Table(data, colWidths=[52 * mm, doc.width - 52 * mm])
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#dddddd")),
        ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    story += [t, Spacer(1, 5 * mm)]
    for f in footer:
        story.append(Paragraph(escape(f), st["small"]))
        story.append(Spacer(1, 1.5 * mm))
    doc.build(story)
    return buf.getvalue()
