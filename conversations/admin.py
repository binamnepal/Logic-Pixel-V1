import re
from django import forms
from django.contrib import admin
from django.utils import timezone
from unfold.admin import ModelAdmin, TabularInline
from businesses.models import scope_queryset
from .export import export_contacts_excel
from .models import Contact, Handover, Message


def _own_business(user):
    """The one business a non-superuser belongs to (None for superusers / unlinked users)."""
    profile = getattr(user, "staff_profile", None)
    return profile.business if profile else None


class ContactForm(forms.ModelForm):
    class Meta:
        model = Contact
        fields = "__all__"

    def clean_wa_phone(self):
        # WhatsApp sends numbers as digits with country code, e.g. 9779800000000
        phone = re.sub(r"[\s\-()+]", "", self.cleaned_data["wa_phone"])
        if not phone.isdigit() or not 8 <= len(phone) <= 15:
            raise forms.ValidationError(
                "Enter the number with country code, digits only (e.g. 9779800000000).")
        return phone


class MessageInline(TabularInline):
    model = Message
    extra = 0
    can_delete = False
    readonly_fields = ("direction", "sender", "body", "delivery_status", "created_at")
    fields = readonly_fields

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Contact)
class ContactAdmin(ModelAdmin):
    form = ContactForm
    list_display = ("name", "wa_phone", "business", "country", "status", "handover_active", "last_contact_msg_at")
    list_filter = ("business", "status", "handover_active")
    search_fields = ("name", "wa_phone")
    inlines = [MessageInline]
    list_per_page = 50
    list_filter_submit = True
    actions = ["take_over", "hand_back_to_ai", export_contacts_excel]

    @admin.display(description="Country")
    def country(self, obj):
        return (obj.attributes or {}).get("country", "")

    def get_queryset(self, request):
        return scope_queryset(super().get_queryset(request), request.user)

    # --- non-superusers only ever work inside their own business -----------------
    def get_exclude(self, request, obj=None):
        return None if request.user.is_superuser else ("business",)

    def get_list_filter(self, request):
        return self.list_filter if request.user.is_superuser else ("status", "handover_active")

    def has_add_permission(self, request):
        if not request.user.is_superuser and not _own_business(request.user):
            return False
        return super().has_add_permission(request)

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        if request.user.is_superuser:
            return form
        business = _own_business(request.user)

        class ScopedForm(form):
            def clean(self):
                data = super().clean()
                phone = data.get("wa_phone")
                if phone and Contact.objects.filter(business=business, wa_phone=phone).exclude(
                        pk=self.instance.pk).exists():
                    raise forms.ValidationError("You already have a contact with this phone number.")
                return data
        return ScopedForm

    def save_model(self, request, obj, form, change):
        if not request.user.is_superuser:
            obj.business = _own_business(request.user)
        super().save_model(request, obj, form, change)

    @admin.action(description="Take over (AI goes silent)")
    def take_over(self, request, queryset):
        # Record it as a Handover too, so it shows in the Handover list and auto-release applies.
        for c in queryset:
            Handover.objects.get_or_create(
                contact=c, resolved_at__isnull=True,
                defaults={"reason": f"taken over by {request.user.get_username()}"})
        queryset.update(handover_active=True)

    @admin.action(description="Hand back to AI")
    def hand_back_to_ai(self, request, queryset):
        Handover.objects.filter(contact__in=queryset, resolved_at__isnull=True).update(
            resolved_at=timezone.now(), resolved_by=request.user.get_username())
        queryset.update(handover_active=False)


@admin.register(Handover)
class HandoverAdmin(ModelAdmin):
    list_display = ("contact", "reason", "started_at", "resolved_at", "resolved_by")

    def get_queryset(self, request):
        return scope_queryset(super().get_queryset(request), request.user, path="contact__business")