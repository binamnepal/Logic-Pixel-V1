"""Regression tests for the hand-over race, lost-message, repeat-alert and throttle fixes."""
from types import SimpleNamespace
from unittest.mock import patch

from cryptography.fernet import Fernet
from django.contrib.admin.sites import AdminSite
from django.test import TestCase, override_settings
from django.utils import timezone

from agents.runner import handle_inbound
from businesses.models import Business
from conversations.admin import ContactAdmin
from conversations.models import Contact, Handover, Message, ProcessedEvent
from notifications.notify import notify_staff
from tests.test_webhook import SECRET, URL, _payload, _post


def _result(**kw):
    base = {"reply": "ok", "details": {}, "needs_staff": False, "pause_ai": False,
            "reason": "", "wants_consultation": False}
    base.update(kw)
    return base


class RunnerTests(TestCase):
    def setUp(self):
        self.b = Business.objects.create(name="T", phone_number_id="1", access_token_enc="x")
        self.c = Contact.objects.create(business=self.b, wa_phone="977",
                                        last_contact_msg_at=timezone.now())

    def _inbound(self, text="hello"):
        return Message.objects.create(contact=self.c, direction="in", sender="contact", body=text)

    def test_takeover_during_ai_call_is_not_overwritten_and_no_reply_sent(self):
        msg = self._inbound()

        def slow_ai(*a, **k):  # staff presses "Take over" while the AI is thinking
            Contact.objects.filter(pk=self.c.pk).update(handover_active=True)
            return _result()

        with patch("agents.runner.ask", side_effect=slow_ai), \
                patch("agents.runner.send_text", return_value=(True, "w1", None)) as send:
            handle_inbound(msg.id)
        self.assertEqual(send.call_count, 0)
        self.assertTrue(Contact.objects.get(pk=self.c.pk).handover_active)

    def test_ready_alert_only_on_transition(self):
        details = {"name": "Ram", "country": "UK", "study_level": "Bachelor"}
        ids = iter(["w1", "w2"])  # wa_msg_id is unique, so each fake send needs its own id
        with patch("agents.runner.ask", return_value=_result(details=details, wants_consultation=True)), \
                patch("agents.runner.send_text", side_effect=lambda *a: (True, next(ids), None)), \
                patch("agents.runner.notify_staff") as notify:
            handle_inbound(self._inbound("first").id)
            handle_inbound(self._inbound("second").id)
        self.assertEqual(Contact.objects.get(pk=self.c.pk).status, Contact.Status.READY)
        self.assertEqual(notify.call_count, 1)
        self.assertEqual(notify.call_args.args[3], "ready")

    def test_pause_uses_its_own_alert_trigger(self):
        with patch("agents.runner.ask", return_value=_result(needs_staff=True, pause_ai=True, reason="wants a human")), \
                patch("agents.runner.send_text", return_value=(True, "w", None)), \
                patch("agents.runner.notify_staff") as notify:
            handle_inbound(self._inbound().id)
        self.assertEqual(notify.call_args.args[3], "pause")
        self.assertTrue(Contact.objects.get(pk=self.c.pk).handover_active)


class NotifyTests(TestCase):
    def setUp(self):
        self.b = Business.objects.create(name="T", phone_number_id="1", access_token_enc="x",
                                         telegram_chat_id="99")
        self.c = Contact.objects.create(business=self.b, wa_phone="977")

    @patch("notifications.notify.telegram.send", return_value=(True, ""))
    def test_pause_alert_not_swallowed_by_earlier_handover_alert(self, send):
        notify_staff(self.b, self.c, "fees question", "handover")
        notify_staff(self.b, self.c, "wants a human", "pause")
        self.assertEqual(send.call_count, 2)

    def test_no_channel_logs_warning(self):
        b = Business.objects.create(name="Bare", phone_number_id="2", access_token_enc="x")
        c = Contact.objects.create(business=b, wa_phone="978")
        with self.assertLogs("notifications.notify", level="WARNING"):
            notify_staff(b, c, "needs staff", "handover")


class AdminTests(TestCase):
    def test_take_over_creates_one_open_handover(self):
        b = Business.objects.create(name="T", phone_number_id="1", access_token_enc="x")
        c = Contact.objects.create(business=b, wa_phone="977")
        admin = ContactAdmin(Contact, AdminSite())
        req = SimpleNamespace(user=SimpleNamespace(get_username=lambda: "staff1"))
        admin.take_over(req, Contact.objects.filter(pk=c.pk))
        admin.take_over(req, Contact.objects.filter(pk=c.pk))  # idempotent
        c.refresh_from_db()
        self.assertTrue(c.handover_active)
        self.assertEqual(Handover.objects.filter(contact=c, resolved_at__isnull=True).count(), 1)


@override_settings(FERNET_KEY=Fernet.generate_key().decode())
class WebhookRobustnessTests(TestCase):
    def setUp(self):
        b = Business(name="T", slug="test-biz", phone_number_id="PN1")
        b.set_token("x")
        b.set_app_secret(SECRET)
        b.save()

    def test_failed_queueing_does_not_burn_the_message_id(self):
        with patch("whatsapp.views.async_task", side_effect=RuntimeError("db blip")):
            with self.assertRaises(RuntimeError):
                _post(self.client, _payload(msg_id="wamid.retry"))
        self.assertEqual(ProcessedEvent.objects.count(), 0)
        self.assertEqual(Message.objects.count(), 0)
        with patch("whatsapp.views.async_task") as task:  # Meta's retry now succeeds
            self.assertEqual(_post(self.client, _payload(msg_id="wamid.retry")).status_code, 200)
        self.assertEqual(task.call_count, 1)
        self.assertEqual(Message.objects.filter(wa_msg_id="wamid.retry").count(), 1)

    @patch("whatsapp.views.async_task")
    def test_reaction_is_ignored(self, task):
        p = _payload(msg_id="wamid.r")
        p["entry"][0]["changes"][0]["value"]["messages"][0]["type"] = "reaction"
        self.assertEqual(_post(self.client, p).status_code, 200)
        self.assertEqual(Message.objects.count(), 0)
        self.assertEqual(task.call_count, 0)

    @patch("whatsapp.views.async_task")
    def test_malformed_message_does_not_500(self, task):
        p = _payload()
        del p["entry"][0]["changes"][0]["value"]["messages"][0]["from"]
        self.assertEqual(_post(self.client, p).status_code, 200)
        self.assertEqual(_post(self.client, ["not", "a", "dict"]).status_code, 400)
