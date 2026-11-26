from django import forms
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.core.exceptions import PermissionDenied
from django.utils.html import format_html
from unfold.admin import ModelAdmin
from unfold.forms import AdminPasswordChangeForm, UserChangeForm, UserCreationForm
from .groups import ensure_groups
from .models import Business, StaffProfile, TeamMember, scope_queryset


class BusinessForm(forms.ModelForm):
    access_token = forms.CharField(required=False, widget=forms.PasswordInput(render_value=False),
                                   help_text="Leave blank to keep the current token.")
    app_secret = forms.CharField(required=False, widget=forms.PasswordInput(render_value=False),
                                 help_text="Meta app secret for this business's app. Leave blank to keep the current one.")

    class Meta:
        model = Business
        exclude = ("access_token_enc", "app_secret_enc")

    def save(self, commit=True):
        obj = super().save(commit=False)
        if self.cleaned_data.get("access_token"):
            obj.set_token(self.cleaned_data["access_token"])
        if self.cleaned_data.get("app_secret"):
            obj.set_app_secret(self.cleaned_data["app_secret"])
        if commit:
            obj.save()
        return obj


@admin.register(Business)
class BusinessAdmin(ModelAdmin):
    form = BusinessForm
    list_display = ("name", "slug", "business_type", "phone_number_id", "active")

    def get_queryset(self, request):
        return scope_queryset(super().get_queryset(request), request.user, path="pk")


@admin.register(StaffProfile)
class StaffProfileAdmin(ModelAdmin):
    list_display = ("user", "business", "is_manager")
    list_filter = ("business", "is_manager")


def manager_business(user):
    """The business a (non-superuser) manager may administer, else None."""
    profile = getattr(user, "staff_profile", None)
    return profile.business if profile and profile.is_manager else None


class TeamMemberCreationForm(UserCreationForm):
    """Add form for team members. Email is required: it is where their alerts are sent."""
    email = forms.EmailField(required=True, help_text="Handover alerts are sent to this address.")

    class Meta(UserCreationForm.Meta):
        model = TeamMember
        fields = ("username", "email")


@admin.register(TeamMember)
class TeamMemberAdmin(UserAdmin, ModelAdmin):
    """Lets a business manager add/manage staff for THEIR business only.

    A manager can never: see other businesses' users, see managers or superusers, grant
    superuser/permissions, or pick another business. Those fields are not in the form at all.
    Superusers get the normal full user form here.
    """
    form = UserChangeForm
    add_form = TeamMemberCreationForm
    change_password_form = AdminPasswordChangeForm
    list_display = ("username", "first_name", "last_name", "email", "is_active")
    list_filter = ("is_active",)
    readonly_fields = ("set_password_link",)
    manager_fieldsets = (
        (None, {"fields": ("username", "set_password_link")}),
        ("Personal info", {"fields": ("first_name", "last_name", "email")}),
        ("Access", {"fields": ("is_active",)}),
    )
    manager_add_fieldsets = (
        (None, {"classes": ("wide",), "fields": ("username", "email", "password1", "password2")}),
    )

    @admin.display(description="Password")
    def set_password_link(self, obj):
        if not obj or not obj.pk:
            return "-"
        return format_html('<a href="{}">Set a new password</a>', "../password/")

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if request.user.is_superuser:
            return qs
        business = manager_business(request.user)
        if not business:
            return qs.none()
        return qs.filter(staff_profile__business=business, staff_profile__is_manager=False,
                         is_superuser=False)

    def get_fieldsets(self, request, obj=None):
        if request.user.is_superuser:
            return super().get_fieldsets(request, obj)
        return self.manager_fieldsets if obj else self.manager_add_fieldsets

    def has_add_permission(self, request):
        if request.user.is_superuser:
            return True
        return bool(manager_business(request.user)) and super().has_add_permission(request)

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser  # managers deactivate ("Active" off) instead of deleting

    def save_model(self, request, obj, form, change):
        if request.user.is_superuser:
            return super().save_model(request, obj, form, change)
        business = manager_business(request.user)
        if not business:
            raise PermissionDenied
        if not change:
            obj.is_staff = True
            obj.is_superuser = False
        super().save_model(request, obj, form, change)
        if not change:
            StaffProfile.objects.create(user=obj, business=business, is_manager=False)
            staff_group, _ = ensure_groups()
            obj.groups.add(staff_group)
