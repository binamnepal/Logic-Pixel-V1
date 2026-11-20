from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("health", lambda request: JsonResponse({"ok": True})),
    path("", include("whatsapp.urls")),  # gives /webhook/<slug>/
]
