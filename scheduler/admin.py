"""Re-register third-party admin pages with the Unfold theme so they match the rest.

scheduler is listed after django_q in INSTALLED_APPS, so django_q's admin is already loaded here.
"""
from django.contrib import admin
from django.contrib.auth.admin import GroupAdmin as BaseGroupAdmin, UserAdmin as BaseUserAdmin
from django.contrib.auth.models import Group, User
from unfold.admin import ModelAdmin
from unfold.forms import AdminPasswordChangeForm, UserChangeForm, UserCreationForm


def _restyle(model):
    """Swap a registered ModelAdmin for the same class mixed with Unfold's ModelAdmin."""
    if model not in admin.site._registry:
        return
    original = type(admin.site._registry[model])
    if issubclass(original, ModelAdmin):
        return
    admin.site.unregister(model)
    admin.site.register(model, type(original.__name__, (original, ModelAdmin), {}))


try:
    from django_q.models import Failure, OrmQ, Schedule, Success
    for _m in (Failure, OrmQ, Schedule, Success):
        _restyle(_m)
except ImportError:  # django_q not installed
    pass

admin.site.unregister(User)
admin.site.unregister(Group)


@admin.register(User)
class UserAdmin(BaseUserAdmin, ModelAdmin):
    form = UserChangeForm
    add_form = UserCreationForm
    change_password_form = AdminPasswordChangeForm


@admin.register(Group)
class GroupAdmin(BaseGroupAdmin, ModelAdmin):
    pass
