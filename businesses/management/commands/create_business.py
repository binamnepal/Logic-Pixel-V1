from django.core.management.base import BaseCommand
from businesses.models import Business


class Command(BaseCommand):
    help = (
        "Create or update a business: create_business NAME PHONE_NUMBER_ID TOKEN "
        "[--slug x] [--waba-id x] [--app-secret x] [--email x] [--telegram id] [--type x]"
    )

    def add_arguments(self, parser):
        parser.add_argument("name")
        parser.add_argument("phone_number_id")
        parser.add_argument("token")
        parser.add_argument("--slug", default=None)
        parser.add_argument("--waba-id", default=None)
        parser.add_argument("--app-secret", default=None)
        parser.add_argument("--email", default=None)
        parser.add_argument("--telegram", default=None)
        parser.add_argument("--type", default=None)

    def handle(self, *a, **o):
        b, created = Business.objects.get_or_create(
            phone_number_id=o["phone_number_id"], defaults={"name": o["name"]})
        b.name = o["name"]
        if o["type"] is not None:
            b.business_type = o["type"]
        if o["email"] is not None:
            b.staff_email = o["email"]
        if o["telegram"] is not None:
            b.telegram_chat_id = o["telegram"]
        if o["slug"]:
            b.slug = o["slug"]
        if o["waba_id"] is not None:
            b.waba_id = o["waba_id"]
        b.set_token(o["token"])
        if o["app_secret"]:
            b.set_app_secret(o["app_secret"])
        b.save()  # also generates slug and verify token if empty

        self.stdout.write(f"{'created' if created else 'updated'}: {b}")
        self.stdout.write(f"Webhook path: /webhook/{b.slug}/")
        self.stdout.write(f"Verify token: {b.verify_token}")
        if not b.app_secret_enc:
            self.stdout.write(self.style.WARNING(
                "No app secret set yet, so webhook POSTs will be rejected. "
                "Re-run with --app-secret <secret>."))
