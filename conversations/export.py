"""Excel export for the Contacts admin.

Columns: Name, WhatsApp phone, (Business, superusers only), Status, Handover
active, every key found in Contact.attributes (country, study_level, intake,
email ...), then the date columns.
"""
from datetime import datetime

from django.contrib import admin
from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
PREFERRED_ATTRS = ["email", "country", "study_level", "course", "intake", "ielts", "budget"]


def _cell(value):
    """Make a value safe for Excel (no tz-aware datetimes, no formula injection)."""
    if value is None:
        return ""
    if isinstance(value, datetime):
        if timezone.is_aware(value):
            value = timezone.localtime(value)
        return value.replace(tzinfo=None)
    if isinstance(value, (bool, int, float)):
        return value
    text = str(value)
    if text and text[0] in "=+-@":
        text = "'" + text
    return text


def _label(key):
    return str(key).replace("_", " ").strip().title()


@admin.action(description="Download selected as Excel")
def export_contacts_excel(modeladmin, request, queryset):
    contacts = list(queryset.select_related("business").order_by("-created_at"))

    # Every attribute key used by any selected contact, common ones first.
    found = []
    for c in contacts:
        for k in (c.attributes or {}):
            if k not in found:
                found.append(k)
    attr_keys = [k for k in PREFERRED_ATTRS if k in found] + sorted(
        k for k in found if k not in PREFERRED_ATTRS)

    show_business = request.user.is_superuser
    header = ["Name", "WhatsApp Phone"]
    if show_business:
        header.append("Business")
    header += ["Status", "Handover Active"]
    header += [_label(k) for k in attr_keys]
    header += ["Last Message From Student", "Last Bot Message", "Follow-up Sent",
               "First Contact", "Updated"]

    wb = Workbook()
    ws = wb.active
    ws.title = "Contacts"
    ws.append(header)
    for cell in ws[1]:
        cell.font = Font(bold=True)

    for c in contacts:
        attrs = c.attributes or {}
        row = [c.name, c.wa_phone]
        if show_business:
            row.append(str(c.business))
        row += [c.get_status_display(), "Yes" if c.handover_active else "No"]
        row += [attrs.get(k, "") for k in attr_keys]
        row += [c.last_contact_msg_at, c.last_bot_msg_at,
                "Yes" if c.followup_sent else "No", c.created_at, c.updated_at]
        ws.append([_cell(v) for v in row])

    # Keep phone numbers as text so Excel doesn't show 9.78E+11.
    for r in range(2, ws.max_row + 1):
        ws.cell(row=r, column=2).number_format = "@"

    ws.freeze_panes = "A2"
    for i in range(1, len(header) + 1):
        longest = max(len(str(ws.cell(row=r, column=i).value or ""))
                      for r in range(1, min(ws.max_row, 200) + 1))
        ws.column_dimensions[get_column_letter(i)].width = min(max(longest + 3, 12), 45)

    stamp = timezone.localtime().strftime("%Y%m%d-%H%M")
    resp = HttpResponse(content_type=XLSX_TYPE)
    resp["Content-Disposition"] = f'attachment; filename="contacts-{stamp}.xlsx"'
    wb.save(resp)
    return resp
