"""Dashboard cards for the admin home page. Numbers respect each user's business scope."""
from datetime import timedelta

from django.utils import timezone

from businesses.models import scope_queryset
from conversations.models import Contact, Handover, Message


def dashboard_callback(request, context):
    user = request.user
    contacts = scope_queryset(Contact.objects.all(), user)
    handovers = scope_queryset(Handover.objects.all(), user, path="contact__business")
    messages = scope_queryset(Message.objects.all(), user, path="contact__business")

    now = timezone.now()
    week = now - timedelta(days=7)
    S = Contact.Status

    status_rows = []
    total = contacts.count()
    for value, label in S.choices:
        n = contacts.filter(status=value).count()
        status_rows.append({"label": label, "count": n,
                            "pct": round(n * 100 / total) if total else 0})

    context.update({
        "kpis": [
            {"title": "Total students", "value": total, "icon": "groups",
             "href": "/admin/conversations/contact/"},
            {"title": "New this week", "value": contacts.filter(created_at__gte=week).count(),
             "icon": "person_add", "href": "/admin/conversations/contact/"},
            {"title": "Consultation ready",
             "value": contacts.filter(status=S.READY).count(), "icon": "event_available",
             "href": "/admin/conversations/contact/?status__exact=consultation_ready"},
            {"title": "Need staff now", "value": contacts.filter(handover_active=True).count(),
             "icon": "support_agent",
             "href": "/admin/conversations/contact/?handover_active__exact=1"},
        ],
        "status_rows": status_rows,
        "recent_contacts": contacts.order_by("-last_contact_msg_at", "-created_at")[:8],
        "open_handovers": handovers.filter(resolved_at__isnull=True)
                                   .select_related("contact").order_by("-started_at")[:6],
        "messages_week": messages.filter(created_at__gte=week).count(),
    })
    return context
