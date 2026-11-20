from django.urls import path
from . import views

urlpatterns = [
    path("webhook/<slug:slug>/", views.webhook, name="whatsapp-webhook"),
]