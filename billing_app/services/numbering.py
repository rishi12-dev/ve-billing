from datetime import date

from flask_login import current_user

from models import db
from models.core import Invoice, InvoiceNumberHistory, InvoiceNumberSetting


def generate_invoice_number(bill_type="gst"):
    # Serialize number reservations across devices/workers sharing PostgreSQL.
    bill_type = "labour" if bill_type == "labour" else "gst"
    setting = InvoiceNumberSetting.query.filter_by(bill_type=bill_type).with_for_update().first()
    if not setting:
        prefix = f"VE/LAB/{date.today().year}/" if bill_type == "labour" else f"VE/INV/{date.today().year}/"
        setting = InvoiceNumberSetting(bill_type=bill_type, prefix=prefix, next_number=1, padding=3)
        db.session.add(setting)
        db.session.flush()
    while True:
        number = f"{setting.prefix}{str(setting.next_number).zfill(setting.padding)}"
        setting.next_number += 1
        duplicate = Invoice.query.filter_by(invoice_number=number).first() or InvoiceNumberHistory.query.filter_by(invoice_number=number).first()
        if not duplicate:
            db.session.add(
                InvoiceNumberHistory(
                    invoice_number=number,
                    generated_by=current_user.id if current_user.is_authenticated else None,
                )
            )
            return number


def peek_next_invoice_number(bill_type="gst"):
    """Return the next available number without reserving it."""
    bill_type = "labour" if bill_type == "labour" else "gst"
    setting = InvoiceNumberSetting.query.filter_by(bill_type=bill_type).first()
    if not setting:
        prefix = f"VE/LAB/{date.today().year}/" if bill_type == "labour" else f"VE/INV/{date.today().year}/"
        next_number, padding = 1, 3
    else:
        prefix, next_number, padding = setting.prefix, setting.next_number, setting.padding

    while True:
        number = f"{prefix}{str(next_number).zfill(padding)}"
        used = (
            Invoice.query.filter_by(invoice_number=number).first()
            or InvoiceNumberHistory.query.filter_by(invoice_number=number).first()
        )
        if not used:
            return number
        next_number += 1
