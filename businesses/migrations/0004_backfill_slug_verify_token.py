import secrets
from django.db import migrations
from django.utils.text import slugify


def backfill(apps, schema_editor):
    Business = apps.get_model("businesses", "Business")
    for b in Business.objects.all():
        changed = False
        if not b.slug:
            base = slugify(b.name) or "business"
            slug, n = base, 2
            while Business.objects.filter(slug=slug).exclude(pk=b.pk).exists():
                slug = f"{base}-{n}"
                n += 1
            b.slug = slug
            changed = True
        if not b.verify_token:
            b.verify_token = secrets.token_urlsafe(24)
            changed = True
        if changed:
            b.save(update_fields=["slug", "verify_token"])


class Migration(migrations.Migration):
    dependencies = [("businesses", "0003_webhook_per_business")]
    operations = [migrations.RunPython(backfill, migrations.RunPython.noop)]
