import hashlib
import hmac
import json
from unittest.mock import patch
from django.test import TestCase, override_settings
from cryptography.fernet import Fernet
from businesses.models import Business
from conversations.models import Contact, Message

SECRET = "testsecret"
URL = "/webhook/test-biz/"


def _post(client, payload, sig=None, url=URL, secret=SECRET):
    body = json.dumps(payload).encode()
    sig = sig or "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return client.post(url, data=body, content_type="application/json", HTTP_X_HUB_SIGNATURE_256=sig)


def _payload(msg_id="wamid.1", echo=False, pnid="PN1"):
    value = {"metadata": {"phone_number_id": pnid}}
    if echo:
        value["message_echoes"] = [{"id": msg_id, "to": "977980", "type": "text", "text": {"body": "hi from staff"}}]
    else:
        value["messages"] = [{"from": "977980", "id": msg_id, "type": "text", "text": {"body": "hello"}}]
    return {"entry": [{"changes": [{"field": "messages", "value": value}]}]}


@override_settings(FERNET_KEY=Fernet.generate_key().decode())
class WebhookTests(TestCase):
    def setUp(self):
        b = Business(name="T", slug="test-biz", phone_number_id="PN1")
        b.set_token("x")
        b.set_app_secret(SECRET)
        b.save()
        self.b = b

    def test_verification_handshake(self):
        r = self.client.get(URL, {"hub.mode": "subscribe", "hub.verify_token": self.b.verify_token, "hub.challenge": "42"})
        self.assertEqual(r.content, b"42")

    def test_wrong_verify_token_rejected(self):
        r = self.client.get(URL, {"hub.mode": "subscribe", "hub.verify_token": "nope", "hub.challenge": "42"})
        self.assertEqual(r.status_code, 403)

    def test_unknown_slug_404(self):
        self.assertEqual(_post(self.client, _payload(), url="/webhook/nope/").status_code, 404)

    def test_bad_signature_rejected(self):
        self.assertEqual(_post(self.client, _payload(), sig="sha256=bad").status_code, 403)

    def test_other_businesses_secret_rejected(self):
        self.assertEqual(_post(self.client, _payload(), secret="someone-elses-secret").status_code, 403)

    @patch("whatsapp.views.async_task")
    def test_event_for_other_phone_number_ignored(self, task):
        r = _post(self.client, _payload(pnid="OTHER"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Message.objects.count(), 0)
        self.assertEqual(task.call_count, 0)

    @patch("whatsapp.views.async_task")
    def test_duplicate_event_stored_once(self, task):
        _post(self.client, _payload())
        _post(self.client, _payload())
        self.assertEqual(Message.objects.filter(wa_msg_id="wamid.1").count(), 1)
        self.assertEqual(task.call_count, 1)

    @patch("whatsapp.views.async_task")
    def test_staff_echo_pauses_ai(self, task):
        _post(self.client, _payload(msg_id="wamid.2", echo=True))
        self.assertTrue(Contact.objects.get(wa_phone="977980").handover_active)
