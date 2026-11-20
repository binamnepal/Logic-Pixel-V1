from unittest.mock import MagicMock, patch
from django.test import SimpleTestCase, override_settings
from notifications import email as email_channel


@override_settings(BREVO_API_KEY="k", EMAIL_FROM="bot@example.com", EMAIL_FROM_NAME="Bot")
class BrevoEmailTests(SimpleTestCase):
    @patch("notifications.email.requests.post")
    def test_sends_via_brevo_api(self, post):
        post.return_value = MagicMock(ok=True)
        ok, err = email_channel.send(["a@x.com", "b@x.com"], "Subj", "Body")
        self.assertTrue(ok)
        kw = post.call_args.kwargs
        self.assertEqual(kw["headers"]["api-key"], "k")
        self.assertEqual(kw["json"]["to"], [{"email": "a@x.com"}, {"email": "b@x.com"}])
        self.assertEqual(kw["json"]["sender"]["email"], "bot@example.com")

    @patch("notifications.email.requests.post")
    def test_api_error_returns_false_not_crash(self, post):
        post.return_value = MagicMock(ok=False, status_code=401, text="bad key")
        self.assertEqual(email_channel.send("a@x.com", "S", "B"), (False, "Brevo401"))

    @patch("notifications.email.requests.post", side_effect=TimeoutError)
    def test_network_error_returns_false(self, post):
        self.assertEqual(email_channel.send("a@x.com", "S", "B"), (False, "TimeoutError"))


class FallbackTests(SimpleTestCase):
    @override_settings(BREVO_API_KEY="", EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_no_brevo_key_uses_django_mail(self):
        from django.core import mail
        self.assertEqual(email_channel.send("a@x.com", "S", "B"), (True, ""))
        self.assertEqual(len(mail.outbox), 1)
