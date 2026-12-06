from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path
from django.views.generic import RedirectView

from .profile import edit_profile

urlpatterns = [
    path("admin/profile/", admin.site.admin_view(edit_profile), name="edit_profile"),
    path("admin/", admin.site.urls),
    path("", RedirectView.as_view(url="/admin/")),  # base URL opens the admin instead of a 404
    path("health", lambda request: JsonResponse({"ok": True})),
    path("", include("whatsapp.urls")),  # gives /webhook/<slug>/
]
