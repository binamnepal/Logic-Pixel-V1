import secrets

from cryptography.fernet import Fernet
from django.conf import settings
from django.contrib.auth.models import User
from django.db import models
from django.utils.text import slugify


def _fernet():
    return Fernet(settings.FERNET_KEY.encode())


class Business(models.Model):
    TYPES = [("education", "Study-abroad consultancy"), ("other", "Other")]
    name = models.CharField(max_length=120)
    slug = models.SlugField(unique=True, null=True, blank=True,
                            help_text="Used in the webhook URL. Auto-generated from the name.")
    business_type = models.CharField(max_length=32, choices=TYPES, default="education")
    phone_number_id = models.CharField(max_length=64, unique=True)
    waba_id = models.CharField(max_length=64, blank=True)
    verify_token = models.CharField(max_length=64, blank=True,
                                    help_text="Entered in Meta's webhook setup. Auto-generated.")
    access_token_enc = models.TextField(blank=True)
    app_secret_enc = models.TextField(blank=True)
    knowledge_base = models.TextField(blank=True, help_text="Approved fees, countries, intakes, documents, hours.")
    bot_persona = models.TextField(blank=True, help_text="Bot name, tone, languages.")
    staff_email = models.CharField(
        max_length=500,
        blank=True,
        help_text="One or more emails, separated by commas.",
    )
    telegram_chat_id = models.CharField(max_length=64, blank=True)
    active = models.BooleanField(default=True)

    class Meta:
        verbose_name_plural = "businesses"

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.name) or "business"
            slug, n = base, 2
            while Business.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f"{base}-{n}"
                n += 1
            self.slug = slug
        if not self.verify_token:
            self.verify_token = secrets.token_urlsafe(24)
        super().save(*args, **kwargs)

    def get_staff_emails(self):
        """Emails typed in the Staff email field, plus every ACTIVE team member's account email.
        Adding a staff account (with an email) therefore subscribes them to alerts automatically,
        and deactivating the account unsubscribes them."""
        emails = [e.strip() for e in self.staff_email.split(",") if e.strip()]
        if self.pk:
            for e in self.staffprofile_set.filter(user__is_active=True).values_list("user__email", flat=True):
                e = (e or "").strip()
                if e:
                    emails.append(e)
        seen, result = set(), []
        for e in emails:  # de-duplicate, keep order
            if e.lower() not in seen:
                seen.add(e.lower())
                result.append(e)
        return result

    def set_token(self, token: str):
        self.access_token_enc = _fernet().encrypt(token.encode()).decode()

    def get_token(self) -> str:
        return _fernet().decrypt(self.access_token_enc.encode()).decode()

    def set_app_secret(self, secret: str):
        self.app_secret_enc = _fernet().encrypt(secret.encode()).decode()

    def get_app_secret(self) -> str:
        if not self.app_secret_enc:
            return ""
        return _fernet().decrypt(self.app_secret_enc.encode()).decode()


class StaffProfile(models.Model):
    """Links a staff user to ONE business so they only see that business's data."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="staff_profile")
    business = models.ForeignKey(Business, on_delete=models.CASCADE)
    is_manager = models.BooleanField(
        default=False,
        help_text="Managers can add and manage staff accounts for THIS business only. "
                  "Only a superuser can set this.")

    def __str__(self):
        return f"{self.user} -> {self.business}"


class TeamMember(User):
    """Proxy of User, used only so a business manager can manage their own staff
    through a restricted admin page (see businesses/admin.py)."""

    class Meta:
        proxy = True
        verbose_name = "team member"
        verbose_name_plural = "team members"


def scope_queryset(qs, user, path="business"):
    """Superusers see everything; staff see only their business; others see nothing."""
    if user.is_superuser:
        return qs
    profile = getattr(user, "staff_profile", None)
    return qs.filter(**{path: profile.business}) if profile else qs.none()


class ProfilePhoto(models.Model):
    """A small square photo kept in the database as a data URI, so it survives redeploys on hosts
    whose disk is wiped (e.g. Render's free tier) and needs no file storage service."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile_photo")
    image = models.TextField()
