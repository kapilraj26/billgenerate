"""PDF invoice generation using ReportLab and local Noto Sans Tamil fonts."""

import os
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Image as PDFImage,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOGO_PATH = os.path.join(BASE_DIR, "static", "amman.png")
FONT_DIR = os.path.join(BASE_DIR, "fonts")
TAMIL_REGULAR = os.path.join(FONT_DIR, "NotoSansTamil-Regular.ttf")
TAMIL_BOLD = os.path.join(FONT_DIR, "NotoSansTamil-Bold.ttf")

FONT_NORMAL = "Helvetica"
FONT_BOLD = "Helvetica-Bold"

if os.path.exists(TAMIL_REGULAR):
    pdfmetrics.registerFont(TTFont("NotoTamil", TAMIL_REGULAR))
    FONT_NORMAL = "NotoTamil"

if os.path.exists(TAMIL_BOLD):
    pdfmetrics.registerFont(TTFont("NotoTamilBold", TAMIL_BOLD))
    FONT_BOLD = "NotoTamilBold"

PURPLE = colors.HexColor("#4B0082")
CREAM = colors.HexColor("#FCE4D6")
HEADER_BG = colors.HexColor("#E5E5E7")


def build_invoice_pdf(bill):
    """Return PDF bytes for a bill dictionary."""
    buffer = BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=8 * mm,
        leftMargin=8 * mm,
        topMargin=7 * mm,
        bottomMargin=7 * mm,
        title=f"Invoice {bill.get('bill_no', '')}",
    )

    title_style = ParagraphStyle(
        "TamilTitle",
        fontName=FONT_BOLD,
        fontSize=18,
        leading=22,
        alignment=TA_LEFT,
        textColor=PURPLE,
        spaceAfter=2,
    )
    shop_style = ParagraphStyle(
        "ShopName",
        fontName=FONT_BOLD,
        fontSize=11,
        leading=14,
        alignment=TA_LEFT,
        textColor=colors.red,
    )
    phone_style = ParagraphStyle(
        "ShopPhone",
        fontName=FONT_BOLD,
        fontSize=11,
        leading=14,
        alignment=TA_LEFT,
        textColor=PURPLE,
    )
    normal_style = ParagraphStyle(
        "NormalTamil",
        fontName=FONT_NORMAL,
        fontSize=9.5,
        leading=13,
    )
    header_style = ParagraphStyle(
        "Header",
        fontName=FONT_BOLD,
        fontSize=9.5,
        leading=12,
        textColor=PURPLE,
    )
    table_header_style = ParagraphStyle(
        "TableHeader",
        fontName=FONT_BOLD,
        fontSize=9.5,
        leading=12,
        alignment=TA_CENTER,
        textColor=PURPLE,
    )
    left_style = ParagraphStyle(
        "Left",
        fontName=FONT_NORMAL,
        fontSize=9.5,
        leading=13,
        alignment=TA_LEFT,
    )
    center_style = ParagraphStyle(
        "Center",
        fontName=FONT_NORMAL,
        fontSize=9.5,
        leading=13,
        alignment=TA_CENTER,
    )
    right_style = ParagraphStyle(
        "Right",
        fontName=FONT_NORMAL,
        fontSize=9.5,
        leading=13,
        alignment=TA_RIGHT,
    )
    summary_label_style = ParagraphStyle(
        "SummaryLabel",
        fontName=FONT_BOLD,
        fontSize=9.5,
        leading=13,
        textColor=PURPLE,
    )
    summary_value_style = ParagraphStyle(
        "SummaryValue",
        fontName=FONT_BOLD,
        fontSize=9.5,
        leading=13,
        alignment=TA_RIGHT,
    )
    bill_no_style = ParagraphStyle(
        "BillNo",
        fontName=FONT_BOLD,
        fontSize=9.5,
        leading=12,
        alignment=TA_RIGHT,
        textColor=PURPLE,
    )
    footer_style = ParagraphStyle(
        "Footer",
        fontName=FONT_BOLD,
        fontSize=9.5,
        leading=13,
        alignment=TA_CENTER,
        textColor=PURPLE,
    )
    balance_label_style = ParagraphStyle(
        "BalanceLabel",
        fontName=FONT_BOLD,
        fontSize=10.5,
        leading=14,
        textColor=PURPLE,
    )
    balance_value_style = ParagraphStyle(
        "BalanceValue",
        fontName=FONT_BOLD,
        fontSize=10.5,
        leading=14,
        alignment=TA_RIGHT,
        textColor=PURPLE,
    )

    elements = []

    # Date / Bill number row
    top_table = Table(
        [
            [
                Paragraph(
                    f"<b>Date :</b> {escape(str(bill.get('bill_date', '')))}",
                    header_style,
                ),
                Paragraph(
                    f"<b>Bill No. :</b> {escape(str(bill.get('bill_no', '')))}",
                    bill_no_style,
                ),
            ]
        ],
        colWidths=[90 * mm, 90 * mm],
    )
    top_table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    elements.append(top_table)
    elements.append(Spacer(1, 3))

    # Shop header (logo beside shop name and phone)
    shop_text = [
        Paragraph(escape(str(bill.get("shop_tamil", "ஸ்ரீ கருப்பையா துணை"))), title_style),
        Paragraph(escape(str(bill.get("shop_name", "G.மனோகரன்"))), shop_style),
        Paragraph(escape(str(bill.get("shop_phone", "9094415150"))), phone_style),
    ]
    if os.path.exists(LOGO_PATH):
        logo = PDFImage(LOGO_PATH, width=20 * mm, height=20 * mm)
        shop_header = Table([[logo, shop_text]], colWidths=[24 * mm, 156 * mm])
        shop_header.setStyle(
            TableStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("ALIGN", (0, 0), (0, 0), "CENTER"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                    ("TOPPADDING", (0, 0), (-1, -1), 0),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                ]
            )
        )
        elements.append(shop_header)
    else:
        elements.extend(shop_text)
    elements.append(Spacer(1, 7))

    # Customer details
    customer_table = Table(
        [
            [
                Paragraph(
                    f"<b>Name :</b> {escape(str(bill.get('customer', '')))}",
                    normal_style,
                )
            ],
            [
                Paragraph(
                    f"<b>Ph. No. :</b> {escape(str(bill.get('phone') or ''))}",
                    normal_style,
                )
            ],
        ],
        colWidths=[180 * mm],
    )
    customer_table.setStyle(
        TableStyle(
            [
                ("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.black),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    elements.append(customer_table)
    elements.append(Spacer(1, 5))

    # Product table
    data = [
        [
            Paragraph("Item", table_header_style),
            Paragraph("Qty.", table_header_style),
            Paragraph("Rate", table_header_style),
            Paragraph("Total", table_header_style),
        ]
    ]
    calculated_qty = 0.0
    calculated_total = 0.0

    for item in bill.get("items", []):
        product = escape(str(item.get("product", "")))
        qty = float(item.get("qty", item.get("quantity", 0)) or 0)
        rate = float(item.get("rate", 0) or 0)
        amount = float(item.get("amount", qty * rate) or 0)
        calculated_qty += qty
        calculated_total += amount
        data.append(
            [
                Paragraph(product, left_style),
                Paragraph(f"{qty:g}", center_style),
                Paragraph(f"{rate:g}", center_style),
                Paragraph(f"{amount:.2f}", right_style),
            ]
        )

    data.append(["", "", "", ""])

    product_table = Table(
        data,
        colWidths=[60 * mm, 30 * mm, 30 * mm, 60 * mm],
        repeatRows=1,
    )
    product_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), HEADER_BG),
                ("GRID", (0, 0), (-1, -1), 0.8, colors.black),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 3),
                ("RIGHTPADDING", (0, 0), (-1, -1), 3),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(product_table)
    elements.append(Spacer(1, 4))

    # Total row
    total_row = Table(
        [
            [
                Paragraph(
                    f"<b>Total Qty. : {calculated_qty:.2f}</b>", summary_label_style
                ),
                Paragraph("<b>Total :</b>", summary_label_style),
                Paragraph(f"<b>{calculated_total:.2f}</b>", summary_value_style),
            ]
        ],
        colWidths=[75 * mm, 45 * mm, 60 * mm],
    )
    total_row.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), CREAM),
                ("BOX", (0, 0), (-1, -1), 0.8, colors.black),
                ("INNERGRID", (0, 0), (-1, -1), 0.8, colors.black),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    elements.append(total_row)

    # Balance summary
    pending = float(bill.get("pending", 0) or 0)
    net_bill = float(bill.get("net_bill", 0) or 0)
    received = float(bill.get("received", 0) or 0)
    balance = float(bill.get("balance", 0) or 0)

    summary_table = Table(
        [
            [Paragraph("Previous Balance :", summary_label_style), Paragraph(f"{pending:.2f}", summary_value_style)],
            [Paragraph("Net Bill Amount :", summary_label_style), Paragraph(f"{net_bill:.2f}", summary_value_style)],
            [Paragraph("Received :", summary_label_style), Paragraph(f"{received:.2f}", summary_value_style)],
            [Paragraph("Balance :", balance_label_style), Paragraph(f"<b>{balance:.2f}</b>", balance_value_style)],
        ],
        colWidths=[90 * mm, 90 * mm],
    )
    summary_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), CREAM),
                ("BOX", (0, 0), (-1, -1), 0.8, colors.black),
                ("INNERGRID", (0, 0), (-1, -1), 0.8, colors.black),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    elements.append(Spacer(1, 4))
    elements.append(summary_table)
    elements.append(Spacer(1, 7))
    elements.append(Paragraph("நன்றி / Thank You", footer_style))

    doc.build(elements)
    return buffer.getvalue()
