import hashlib
import hmac
import json
import logging

from cryptography.fernet import InvalidToken
from django.db import transaction
from django.http import HttpResponse, HttpResponseForbidden
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django_q.tasks import async_task
from businesses.models import Business
from conversations.models import Contact, Handover, Message, ProcessedEvent


log = logging.getLogger(__name__)


def _valid_signature(business, request) -> bool:
    try:
        secret = business.get_app_secret()
    except InvalidToken:
        log.error("Cannot decrypt app secret for %s (wrong FERNET_KEY?)", business.slug)
        return False
    if not secret:
        log.error("No app secret stored for %s", business.slug)
        return False
    sig = request.headers.get("X-Hub-Signature-256", "")
    expected = "sha256=" + hmac.new(secret.encode(), request.body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(sig, expected)


@csrf_exempt
def webhook(request, slug):
    business = Business.objects.filter(slug=slug, active=True).first()
    if not business:
        log.warning("Webhook called for unknown or inactive business slug=%s", slug)
        return HttpResponse(status=404)

    if request.method == "GET":
        token = request.GET.get("hub.verify_token", "")
        if (request.GET.get("hub.mode") == "subscribe"
                and business.verify_token
                and hmac.compare_digest(token, business.verify_token)):
            return HttpResponse(request.GET.get("hub.challenge", ""))
        return HttpResponseForbidden()
    if request.method != "POST":
        return HttpResponse(status=405)
    if not _valid_signature(business, request):
        log.warning("Bad webhook signature for %s", slug)
        return HttpResponseForbidden()
    try:
        payload = json.loads(request.body)
    except ValueError:
        return HttpResponse(status=400)
    if not isinstance(payload, dict):
        return HttpResponse(status=400)
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            _handle_value(business, change.get("value", {}))
    return HttpResponse("ok")  # always 200 fast; real work is queued


def _handle_value(business, value: dict):
    pnid = value.get("metadata", {}).get("phone_number_id")
    if pnid != business.phone_number_id:
        log.warning("Ignored event: payload phone_number_id=%r but business %s has %r",
                    pnid, business.slug, business.phone_number_id)
        return  # event is not for this business's number
    names = {c.get("wa_id"): c.get("profile", {}).get("name", "") for c in value.get("contacts", [])}

    for st in value.get("statuses", []):
        Message.objects.filter(wa_msg_id=st.get("id"), contact__business=business).update(
            delivery_status=st.get("status", ""),
            error_code=str((st.get("errors") or [{}])[0].get("code", "")))

    for e in value.get("message_echoes", []):
        _handle_echo(business, e)

    for m in value.get("messages", []):
        wamid, sender = m.get("id"), m.get("from")
        mtype = m.get("type", "text")
        if not wamid or not sender or mtype == "reaction":
            continue  # malformed, or an emoji reaction (not a question; don't answer it)
        # All-or-nothing: the dedupe row, the message and the queued task commit together. If
        # anything fails, Meta's retry is processed again instead of being skipped as a duplicate.
        with transaction.atomic():
            _, created = ProcessedEvent.objects.get_or_create(event_id=wamid)
            if not created:
                log.info("Duplicate event %s skipped", wamid)
                continue  # duplicate delivery
            contact, _ = Contact.objects.get_or_create(
                business=business, wa_phone=sender, defaults={"name": names.get(sender, "")[:120]})
            contact.last_contact_msg_at = timezone.now()
            contact.followup_sent = False
            contact.save(update_fields=["last_contact_msg_at", "followup_sent", "updated_at"])
            body = m.get("text", {}).get("body", "") if mtype == "text" else f"[{mtype}]"
            msg = Message.objects.create(contact=contact, wa_msg_id=wamid, direction="in",
                                         sender="contact", body=body, msg_type=mtype)
            task_id = async_task("agents.runner.handle_inbound", msg.id)  # ORM broker: same transaction
            log.info("Queued handle_inbound for message %s (task %s)", msg.id, task_id)


def _handle_echo(business, e: dict):
    """Message typed by staff in the WhatsApp Business app (coexistence): AI goes silent."""
    wamid = e.get("id")
    if not wamid or Message.objects.filter(wa_msg_id=wamid).exists():
        return
    _, created = ProcessedEvent.objects.get_or_create(event_id=wamid)
    if not created or not e.get("to"):
        return
    contact, _ = Contact.objects.get_or_create(business=business, wa_phone=e["to"])
    etype = e.get("type", "text")
    body = e.get("text", {}).get("body", "") if etype == "text" else f"[{etype}]"
    Message.objects.create(contact=contact, wa_msg_id=wamid, direction="out", sender="staff",
                           body=body, msg_type=etype, delivery_status="sent")
    if not contact.handover_active:
        contact.handover_active = True
        contact.save(update_fields=["handover_active", "updated_at"])
    if not Handover.objects.filter(contact=contact, resolved_at__isnull=True).exists():
        Handover.objects.create(contact=contact, reason="staff replied from WhatsApp app")