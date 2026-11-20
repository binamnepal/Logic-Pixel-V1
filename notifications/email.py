import logging

import requests
from django.conf import settings
from django.core.mail import send_mail

log = logging.getLogger(__name__)
BREVO_URL = "https://api.brevo.com/v3/smtp/email"


def _send_brevo(recipients, subject, text):
    """Brevo HTTPS API (works on Render free tier, where SMTP ports are blocked)."""
    r = requests.post(
        BREVO_URL,
        headers={"api-key": settings.BREVO_API_KEY, "accept": "application/json"},
        json={
            "sender": {"name": settings.EMAIL_FROM_NAME, "email": settings.EMAIL_FROM},
            "to": [{"email": x} for x in recipients],
            "subject": subject,
            "textContent": text,
        },
        timeout=15,
    )
    if r.ok:
        return True, ""
    log.error("Brevo send failed: %s %s", r.status_code, r.text[:300])
    return False, f"Brevo{r.status_code}"


def send(to, subject: str, text: str):
    """`to` can be one address or a list. Returns (ok, error)."""
    recipients = [to] if isinstance(to, str) else list(to)
    recipients = [r for r in recipients if r]
    if not recipients:
        return False, "NoRecipients"
    try:
        if settings.BREVO_API_KEY:
            return _send_brevo(recipients, subject, text)
        send_mail(subject, text, None, recipients, fail_silently=False)  # SMTP or console
        return True, ""
    except Exception as e:
        log.exception("Email send error")
        return False, type(e).__name__
