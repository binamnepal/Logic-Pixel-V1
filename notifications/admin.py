from django.contrib import admin
from unfold.admin import ModelAdmin
from businesses.models import scope_queryset
from .models import Notification


@admin.register(Notification)
class NotificationAdmin(ModelAdmin):
    list_display = ("created_at", "business", "contact", "trigger", "channel", "ok", "error")
    list_filter = ("business", "trigger", "channel", "ok")

    def get_queryset(self, request):
        return scope_queryset(super().get_queryset(request), request.user)
