from django import forms
from django.contrib import admin
from .models import Business, StaffProfile, scope_queryset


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
class BusinessAdmin(admin.ModelAdmin):
    form = BusinessForm
    list_display = ("name", "slug", "business_type", "phone_number_id", "active")

    def get_queryset(self, request):
        return scope_queryset(super().get_queryset(request), request.user, path="pk")


admin.site.register(StaffProfile)
