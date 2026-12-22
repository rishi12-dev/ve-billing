from decimal import Decimal
from datetime import datetime
from pathlib import Path
import re
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import Image as RLImage
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from models.core import CompanySetting
from utils.money import amount_in_words

NAVY = colors.HexColor("#142446")
TEAL = colors.HexColor("#147D83")
RED = colors.HexColor("#9c2f24")
LIGHT = colors.HexColor("#edf1f6")
PALE_TEAL = colors.HexColor("#eef7f6")
GRID = colors.HexColor("#606875")
HEADER_IMAGE = Path(__file__).resolve().parents[1] / "static" / "images" / "vishwakarma_header.png"
WATERMARK_IMAGE = Path(__file__).resolve().parents[1] / "static" / "images" / "vishwakarma_watermark.png"
QUOTATION_DEFAULT_TERMS = """Validity: This quotation shall remain valid for 90 days from the date of issue, unless otherwise specified.
Payment: Payment shall be made as per the agreed terms and conditions of the Purchase Order / Work Order.
Scope of Work: Any work or service outside the approved scope shall be undertaken only with prior approval and shall be charged separately, wherever applicable.
Force Majeure: Any delay arising due to circumstances beyond the reasonable control of the supplier, including natural calamities or government restrictions, shall be dealt with as per the applicable terms of the Purchase Order / Work Order."""


def _company():
    company = CompanySetting.query.first() or CompanySetting()
    return {
        "name": "VISHWAKARMA ENTERPRISES",
        "tagline": "ALL KINDS OF FURNITURE WORKS, SUPPLIER & REPAIRING WORK",
        "address": "No.12/106, West Madha Church Street, Royapuram",
        "city_line": "Chennai - 600 013",
        "gstin": "33QQIPS2785G1Z3",
        "phone": "95141 27830, 72006 03698, 044-4666 5884",
        "email": "viswakarmaenterprises543@gmail.com",
        "bank_name": company.bank_name or "State Bank of India",
        "account_number": company.account_number or "12345678901",
        "ifsc": company.ifsc or "SBIN0001234",
        "branch": company.branch or "Royapuram, Chennai",
        "terms": company.terms or "Goods once sold will not be taken back.\nPrices are in Indian Rupees and are firm.\nGST as applicable has been charged.\nDelivery: Within 7-10 days from the date of PO.\nPayment: As per your terms.\nSubject to Chennai jurisdiction only.",
        "signatory": company.signatory_name or "Authorized Signatory",
    }


def generate_document_pdf(kind, document, output_dir):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    number = getattr(document, "invoice_number", None) or getattr(document, "quotation_number", "document")
    stamp = datetime.now().strftime("%Y%m%d%H%M%S%f")
    path = output_dir / f"{kind.lower()}-{number.replace('/', '-')}-{stamp}.pdf"
    doc = SimpleDocTemplate(
        str(path),
        pagesize=A4,
        rightMargin=10 * mm,
        leftMargin=10 * mm,
        topMargin=8 * mm,
        bottomMargin=8 * mm,
    )
    styles = _styles()
    is_labour_bill = kind == "Invoice" and getattr(document, "bill_type", "gst") == "labour"
    title = "LABOUR BILL" if is_labour_bill else "TAX INVOICE" if kind == "Invoice" else "QUOTATION"
    story = [
        _header(styles),
        Spacer(1, 5),
        _title_block(title, styles),
        Spacer(1, 6),
        _party_block(kind, document, styles),
        Spacer(1, 7),
        _items_table(document, styles),
        Spacer(1, 5),
        _totals_table(document, styles),
        Spacer(1, 5),
        _amount_words_block(document, styles),
        *_optional_terms(document, styles),
        Spacer(1, 7),
        _signature_block(styles),
        Spacer(1, 4),
        _footer_note(styles),
    ]
    doc.build(story, onFirstPage=_draw_page_border, onLaterPages=_draw_page_border)
    return path


def _draw_page_border(canvas, doc):
    canvas.saveState()
    if WATERMARK_IMAGE.exists():
        mark_size = 68 * mm
        canvas.drawImage(
            str(WATERMARK_IMAGE),
            (A4[0] - mark_size) / 2,
            (A4[1] - mark_size) / 2,
            width=mark_size,
            height=mark_size,
            mask="auto",
        )
    canvas.setStrokeColor(colors.HexColor("#cbd8e5"))
    canvas.setLineWidth(0.65)
    canvas.roundRect(5 * mm, 5 * mm, A4[0] - 10 * mm, A4[1] - 10 * mm, 2 * mm, stroke=1, fill=0)
    canvas.restoreState()


def _styles():
    base = getSampleStyleSheet()
    base.add(ParagraphStyle("Brand", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=25, leading=27, textColor=RED, alignment=TA_CENTER))
    base.add(ParagraphStyle("Tagline", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=10.5, leading=12, textColor=NAVY, alignment=TA_CENTER))
    base.add(ParagraphStyle("SmallCenter", parent=base["Normal"], fontSize=8.5, leading=10.5, textColor=NAVY, alignment=TA_CENTER))
    base.add(ParagraphStyle("TitleBand", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=14, leading=16, textColor=NAVY, alignment=TA_CENTER))
    base.add(ParagraphStyle("Cell", parent=base["Normal"], fontSize=9.1, leading=11.2))
    base.add(ParagraphStyle("CellBold", parent=base["Cell"], fontName="Helvetica-Bold"))
    base.add(ParagraphStyle("CellHeaderCenter", parent=base["CellBold"], alignment=TA_CENTER))
    base.add(ParagraphStyle("PartyCell", parent=base["Cell"], fontSize=8.7, leading=10.4))
    base.add(ParagraphStyle("PartyCellBold", parent=base["PartyCell"], fontName="Helvetica-Bold"))
    base.add(ParagraphStyle("PartyLabel", parent=base["PartyCell"], fontName="Helvetica-Bold", fontSize=7, leading=8, textColor=TEAL))
    base.add(ParagraphStyle("PartyCenter", parent=base["PartyCell"], alignment=TA_CENTER))
    base.add(ParagraphStyle("PartyCenterBold", parent=base["PartyCenter"], fontName="Helvetica-Bold"))
    base.add(ParagraphStyle("PartyCenterLabel", parent=base["PartyLabel"], alignment=TA_CENTER))
    base.add(ParagraphStyle("TotalLabel", parent=base["PartyCell"], fontName="Helvetica-Bold", fontSize=7.2, leading=9, textColor=colors.HexColor("#d8e3f0"), alignment=TA_RIGHT))
    base.add(ParagraphStyle("TotalValue", parent=base["CellBold"], fontSize=9, leading=11, alignment=TA_RIGHT, textColor=colors.white))
    base.add(ParagraphStyle("GrandValue", parent=base["CellBold"], fontSize=10, leading=12, alignment=TA_RIGHT, textColor=colors.white))
    base.add(ParagraphStyle("Terms", parent=base["Normal"], fontSize=8.8, leading=11.5))
    base.add(ParagraphStyle("Signature", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=10.5, leading=12, textColor=NAVY))
    return base


def _header(styles):
    if HEADER_IMAGE.exists():
        image = RLImage(str(HEADER_IMAGE), width=190 * mm, height=34.4 * mm)
        image.hAlign = "CENTER"
        return image

    company = _company()
    left_mark = Paragraph(
        "<b>V</b>",
        ParagraphStyle("MarkLeft", fontName="Helvetica-Bold", fontSize=30, textColor=colors.HexColor("#b05a47"), alignment=TA_CENTER),
    )
    right_mark = Paragraph(
        "<b>ANCHOR</b>",
        ParagraphStyle("MarkRight", fontName="Helvetica-Bold", fontSize=12, leading=14, textColor=colors.HexColor("#b05a47"), alignment=TA_CENTER),
    )
    center = [
        Paragraph(f"GSTIN: {company['gstin']}", ParagraphStyle("GST", fontName="Helvetica-Bold", fontSize=8.5, textColor=NAVY, alignment=TA_RIGHT)),
        Paragraph(company["name"], styles["Brand"]),
        Paragraph(company["tagline"], styles["Tagline"]),
        Paragraph(f"{company['address']}, {company['city_line']}", styles["SmallCenter"]),
        Paragraph(f"Email: {company['email']}  |  Mobile: {company['phone']}", styles["SmallCenter"]),
    ]
    table = Table([[left_mark, center, right_mark]], colWidths=[31 * mm, 124 * mm, 35 * mm])
    table.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (-1, -1), 0.8, colors.HexColor("#d8c7a6")),
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fff7e8")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("PADDING", (0, 0), (-1, -1), 5),
                ("LINEABOVE", (0, 0), (-1, 0), 0.5, colors.HexColor("#ead9bd")),
                ("LINEBELOW", (0, 0), (-1, 0), 0.5, colors.HexColor("#ead9bd")),
            ]
        )
    )
    return table


def _title_block(title, styles):
    data = [[Paragraph(title, styles["TitleBand"])]]
    if title == "TAX INVOICE":
        data.append([Paragraph("(ORIGINAL FOR RECIPIENT)", styles["SmallCenter"])])
    table = Table(data, colWidths=[68 * mm], hAlign="CENTER")
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, 0), colors.HexColor("#e4edf7")),
                ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#c4d2e2")),
                ("BACKGROUND", (0, 1), (0, 1), PALE_TEAL),
                ("PADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    return table


def _party_block(kind, document, styles):
    customer = document.customer
    date_value = getattr(document, "invoice_date", None) or getattr(document, "date", "")
    doc_number = getattr(document, "invoice_number", None) or getattr(document, "quotation_number", "")
    company_name = (customer.company_name or "").strip()
    left = [Paragraph("BILL TO", styles["PartyCenterLabel"])]
    if company_name:
        left.append(Paragraph(f"<b>{_safe(company_name)}</b>", styles["PartyCenterBold"]))
        if customer.customer_name and customer.customer_name.strip().lower() != company_name.lower():
            left.append(Paragraph(f"Attn: {_safe(customer.customer_name)}", styles["PartyCenter"]))
    else:
        left.append(Paragraph(f"<b>{_safe(customer.customer_name)}</b>", styles["PartyCenterBold"]))
    address = _address(customer)
    if address:
        left.append(Paragraph(address, styles["PartyCenter"]))
    if customer.gstin:
        left.append(Paragraph(f"GSTIN: {_safe(customer.gstin)}", styles["PartyCenter"]))
    if customer.contact_person:
        left.append(Paragraph(f"Contact: {_safe(customer.contact_person)}", styles["PartyCenter"]))
    if customer.phone:
        left.append(Paragraph(f"Phone: {_safe(customer.phone)}", styles["PartyCenter"]))
    if customer.email:
        left.append(Paragraph(f"Email: {_safe(customer.email)}", styles["PartyCenter"]))
    if getattr(document, "subject", ""):
        left.append(Paragraph(f"<b>Subject:</b> {_safe(document.subject)}", styles["PartyCenter"]))
    label = "Invoice No." if kind == "Invoice" else "Quotation No."
    right_rows = [
        [label, _safe(doc_number)],
        ["Reference", _safe(getattr(document, "reference_number", "") or "-")],
        ["Date", date_value.strftime("%d %b %Y") if hasattr(date_value, "strftime") else _safe(date_value)],
        ["Place of Supply", _safe(customer.state or "Tamil Nadu")],
    ]
    right = Table([[Paragraph(_safe(k), styles["PartyLabel"]), Paragraph(_safe(v), styles["PartyCellBold"])] for k, v in right_rows], colWidths=[30 * mm, 46 * mm])
    right.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3), ("TOPPADDING", (0, 0), (-1, -1), 1), ("BOTTOMPADDING", (0, 0), (-1, -1), 1)]))
    table = Table([[left, right]], colWidths=[105 * mm, 85 * mm])
    table.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#cbd5e1")),
                ("LINEBEFORE", (1, 0), (1, 0), 0.6, colors.HexColor("#cbd5e1")),
                ("BACKGROUND", (0, 0), (0, 0), PALE_TEAL),
                ("BACKGROUND", (1, 0), (1, 0), colors.HexColor("#f8fafc")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("PADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    return table


def _items_table(document, styles):
    items = list(document.items)
    is_labour_bill = getattr(document, "bill_type", "gst") == "labour"
    has_hsn = any(getattr(item, "hsn_code", "").strip() for item in items)
    has_unit = any((getattr(item, "unit", "Nos") or "Nos").strip().lower() != "nos" for item in items)
    has_discount = any(Decimal(str(getattr(item, "discount", 0) or 0)) != 0 for item in items)
    has_labour_period = is_labour_bill and any(getattr(item, "labour_start_date", None) or getattr(item, "labour_end_date", None) for item in items)
    columns = [("serial", "S.No."), ("description", "Labour Description" if is_labour_bill else "Description")]
    if has_labour_period:
        columns.append(("work_period", "Work Period"))
    elif has_hsn and not is_labour_bill:
        columns.append(("hsn", "HSN/SAC"))
    columns.append(("quantity", "Days" if is_labour_bill else "Qty."))
    if has_unit and not is_labour_bill:
        columns.append(("unit", "Unit"))
    columns.append(("rate", "Rate/Day" if is_labour_bill else "Rate"))
    if has_discount and not is_labour_bill:
        columns.append(("discount", "Discount"))
    columns.append(("amount", "Amount"))
    rows = [[
        Paragraph(f"<b>{heading}</b>", styles["CellBold"] if key == "description" else styles["CellHeaderCenter"])
        for key, heading in columns
    ]]
    subtotal = Decimal("0.00")
    for index, item in enumerate(items, start=1):
        taxable = Decimal(str(item.taxable_amount or 0))
        if not taxable:
            taxable = max(Decimal("0.00"), Decimal(str(item.quantity or 0)) * Decimal(str(item.rate or 0)) - Decimal(str(getattr(item, "discount", 0) or 0)))
        subtotal += taxable
        value_map = {
            "serial": str(index),
            "description": Paragraph(_safe(item.description), styles["Cell"]),
            "hsn": _safe(getattr(item, "hsn_code", "") or ""),
            "work_period": _work_period(item),
            "quantity": _number(item.quantity),
            "unit": _safe(getattr(item, "unit", "Nos") or "Nos"),
            "rate": pdf_money(item.rate),
            "discount": pdf_money(getattr(item, "discount", 0) or 0),
            "amount": pdf_money(item.total if item.total is not None else taxable),
        }
        rows.append([value_map[key] for key, _ in columns])
    table_width = 190 * mm
    weights = {"serial": 0.07, "description": 0.38, "hsn": 0.11, "work_period": 0.21, "quantity": 0.09, "unit": 0.08, "rate": 0.11, "discount": 0.10, "amount": 0.14}
    active_keys = [key for key, _ in columns]
    other_weight = sum(weights[key] for key in active_keys if key != "description")
    longest_description = max((stringWidth(str(item.description or ""), "Helvetica", 9.1) / mm for item in items), default=45)
    description_width = min(76, max(45, longest_description + 5)) * mm
    remaining_width = table_width - description_width
    col_widths = [description_width if key == "description" else remaining_width * weights[key] / other_weight for key in active_keys]
    table = Table(rows, colWidths=col_widths, repeatRows=1)
    table_styles = [
        ("GRID", (0, 0), (-1, -1), 0.55, GRID),
        ("BACKGROUND", (0, 0), (-1, 0), LIGHT),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("ALIGN", (1, 0), (1, -1), "LEFT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]
    table.setStyle(TableStyle(table_styles))
    return table


def _tax_rows(document, subtotal, is_labour_bill=False):
    rows = [("Sub Total", pdf_money(subtotal))]
    if is_labour_bill:
        if Decimal(str(getattr(document, "round_off", 0) or 0)) != 0:
            rows.append(("Round Off", pdf_tax_money(document.round_off)))
        rows.append(("Grand Total", pdf_money(document.grand_total)))
        return rows
    cgst = sum((Decimal(str(item.cgst or 0)) for item in document.items), Decimal("0.00"))
    sgst = sum((Decimal(str(item.sgst or 0)) for item in document.items), Decimal("0.00"))
    igst = sum((Decimal(str(item.igst or 0)) for item in document.items), Decimal("0.00"))
    rates = sorted({Decimal(str(item.gst_rate or 0)) for item in document.items})
    rate_label = _rate_label(rates)
    grand = document.grand_total
    round_off = Decimal(str(getattr(document, "round_off", 0) or 0))
    if igst:
        rows.append((f"IGST {rate_label}".strip(), pdf_tax_money(igst)))
    else:
        rows.extend([(f"CGST {rate_label}".strip(), pdf_tax_money(cgst)), (f"SGST {rate_label}".strip(), pdf_tax_money(sgst))])
    if round_off != 0:
        rows.append(("Round Off", pdf_tax_money(round_off)))
    rows.append(("Grand Total", pdf_money(grand)))
    return rows


def _totals_table(document, styles):
    subtotal = Decimal("0.00")
    for item in document.items:
        taxable = Decimal(str(item.taxable_amount or 0))
        if not taxable:
            taxable = max(Decimal("0.00"), Decimal(str(item.quantity or 0)) * Decimal(str(item.rate or 0)) - Decimal(str(getattr(item, "discount", 0) or 0)))
        subtotal += taxable
    is_labour_bill = getattr(document, "bill_type", "gst") == "labour"
    rows = _tax_rows(document, subtotal, is_labour_bill)
    rows_data = []
    for label, value in rows:
        grand = label == "Grand Total"
        rows_data.append([
            Paragraph(_safe(label), styles["TotalLabel"]),
            Paragraph(_safe(value), styles["GrandValue"] if grand else styles["TotalValue"]),
        ])
    # Put totals in the same final columns as Rate and Amount, with the figure
    # ending exactly at the Amount column edge.
    has_hsn = any(getattr(item, "hsn_code", "").strip() for item in document.items)
    has_unit = any((getattr(item, "unit", "Nos") or "Nos").strip().lower() != "nos" for item in document.items)
    has_discount = any(Decimal(str(getattr(item, "discount", 0) or 0)) != 0 for item in document.items)
    has_labour_period = is_labour_bill and any(getattr(item, "labour_start_date", None) or getattr(item, "labour_end_date", None) for item in document.items)
    columns = ["serial", "description"]
    if has_labour_period:
        columns.append("work_period")
    elif has_hsn and not is_labour_bill:
        columns.append("hsn")
    columns.append("quantity")
    if has_unit and not is_labour_bill:
        columns.append("unit")
    columns.append("rate")
    if has_discount and not is_labour_bill:
        columns.append("discount")
    columns.append("amount")
    weights = {"serial": 0.07, "description": 0.38, "hsn": 0.11, "work_period": 0.21, "quantity": 0.09, "unit": 0.08, "rate": 0.11, "discount": 0.10, "amount": 0.14}
    all_weight = sum(weights[key] for key in columns)
    amount_width = 190 * mm * weights["amount"] / all_weight
    label_keys = columns[columns.index("rate"):-1]
    label_width = 190 * mm * sum(weights[key] for key in label_keys) / all_weight
    table = Table(rows_data, colWidths=[label_width, amount_width], hAlign="RIGHT")
    commands = [("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("ALIGN", (0, 0), (-1, -1), "RIGHT"), ("BOX", (0, 0), (-1, -1), 0.65, colors.HexColor("#526987")), ("INNERGRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#344a6b")), ("PADDING", (0, 0), (-1, -1), 4)]
    for index, (label, _) in enumerate(rows):
        shade = colors.HexColor("#101d37") if label == "Grand Total" else NAVY if index % 2 == 0 else colors.HexColor("#203454")
        commands.append(("BACKGROUND", (0, index), (-1, index), shade))
        if label == "Grand Total":
            commands.append(("LINEABOVE", (0, index), (-1, index), 0.8, TEAL))
    table.setStyle(TableStyle(commands))
    return table


def _amount_words_block(document, styles):
    words = amount_in_words(document.grand_total)
    table = Table(
        [[Paragraph("<b>Amount in Words :</b>", styles["CellBold"]), Paragraph(words, styles["CellBold"])]],
        colWidths=[36 * mm, 154 * mm],
    )
    table.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.55, GRID), ("PADDING", (0, 0), (-1, -1), 7), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    return table


def _terms_block(document, styles):
    company = _company()
    is_quotation = hasattr(document, "quotation_number")
    terms_source = getattr(document, "terms", "") or (QUOTATION_DEFAULT_TERMS if is_quotation else company["terms"])
    terms = [line.strip() for line in terms_source.splitlines() if line.strip()]
    terms_rows = [[Paragraph("<b>Terms & Conditions :</b>", styles["CellBold"])]]
    for index, term in enumerate(terms, start=1):
        clean_term = re.sub(r"^\s*\d+[.)]\s*", "", term)
        terms_rows.append([Paragraph(f"{index}. &nbsp; {_safe(clean_term)}", styles["Terms"])])
    terms_table = Table(terms_rows, colWidths=[190 * mm])
    terms_table.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (-1, -1), 0.55, GRID),
                ("BACKGROUND", (0, 0), (0, 0), LIGHT),
                ("FONTSIZE", (0, 0), (-1, -1), 8.2),
                ("LEADING", (0, 0), (-1, -1), 10.5),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return terms_table


def _optional_terms(document, styles):
    return [Spacer(1, 7), _terms_block(document, styles)]


def _signature_block(styles):
    company = _company()
    service = Paragraph("<i>Committed to Service</i>", ParagraphStyle("Service", fontName="Helvetica-Oblique", fontSize=10.5, textColor=NAVY, alignment=TA_RIGHT))
    left = [
        Paragraph(f"<b>For {company['name']}</b>", styles["Signature"]),
        Spacer(1, 38),
        Paragraph(_safe(company["signatory"]), styles["CellBold"]),
    ]
    table = Table([[left, service]], colWidths=[95 * mm, 95 * mm])
    table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "BOTTOM"), ("PADDING", (0, 0), (-1, -1), 4), ("MINROWHEIGHT", (0, 0), (-1, -1), 34 * mm)]))
    return table


def _footer_note(styles):
    line = Table(
        [["", Paragraph("<i>Thank you for your business!</i>", styles["SmallCenter"]), ""]],
        colWidths=[70 * mm, 50 * mm, 70 * mm],
    )
    line.setStyle(TableStyle([("LINEABOVE", (0, 0), (0, 0), 0.8, NAVY), ("LINEABOVE", (2, 0), (2, 0), 0.8, NAVY), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    return line


def _address(customer):
    parts = [customer.ship_name, customer.address, customer.city, customer.pin, customer.state]
    return "<br/>".join(_safe(part) for part in parts if part)


def _safe(value):
    return escape(str(value or ""), {'"': "&quot;", "'": "&#x27;"})


def _number(value):
    if value is None:
        return ""
    value = Decimal(str(value))
    return str(int(value)) if value == value.to_integral() else str(value)


def _work_period(item):
    start = getattr(item, "labour_start_date", None)
    end = getattr(item, "labour_end_date", None)
    format_date = lambda value: value.strftime("%d/%m/%Y") if value else ""
    if start and end:
        return f"{format_date(start)} to {format_date(end)}"
    return format_date(start or end) or "-"


def _rate_label(rates):
    if len(rates) == 1:
        half = rates[0] / 2
        if half == half.to_integral():
            return f"@ {int(half)}%"
        return f"@ {half}%"
    return ""


def pdf_money(value):
    value = Decimal(str(value or 0)).quantize(Decimal("0.01"))
    return f"Rs. {value:,.2f}"


def pdf_tax_money(value):
    value = Decimal(str(value or 0)).quantize(Decimal("0.01"))
    return f"Rs. {value:,.2f}"
