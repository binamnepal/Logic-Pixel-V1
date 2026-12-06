"""'Edit profile' page: a signed-in staff member edits their OWN name, email and photo only."""
import base64
from io import BytesIO

from django import forms
from django.contrib import admin, messages
from django.contrib.auth.models import User
from django.shortcuts import redirect
from django.template.response import TemplateResponse
from PIL import Image, ImageOps
from unfold.widgets import UnfoldAdminEmailInputWidget, UnfoldAdminTextInputWidget

from businesses.models import ProfilePhoto

MAX_PHOTO_MB = 5
PHOTO_SIZE = 160


def _to_data_uri(upload):
    """Crop to a small square JPEG. Re-encoding also drops metadata such as GPS location."""
    upload.seek(0)
    img = ImageOps.exif_transpose(Image.open(upload)).convert("RGBA")
    img = ImageOps.fit(img, (PHOTO_SIZE, PHOTO_SIZE))
    flat = Image.new("RGB", img.size, "white")
    flat.paste(img, mask=img)
    out = BytesIO()
    flat.save(out, "JPEG", quality=85)
    return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode()


class ProfileForm(forms.ModelForm):
    photo = forms.ImageField(required=False, label="Profile picture",
                             widget=forms.FileInput(attrs={"accept": "image/*"}),
                             help_text=f"JPG or PNG, up to {MAX_PHOTO_MB} MB. It is cropped to a square.")
    remove_photo = forms.BooleanField(required=False, label="Remove current picture")

    class Meta:
        model = User
        # Keep this list narrow: never add is_staff, is_superuser, groups or permissions.
        fields = ("first_name", "last_name", "email")
        widgets = {
            "first_name": UnfoldAdminTextInputWidget,
            "last_name": UnfoldAdminTextInputWidget,
            "email": UnfoldAdminEmailInputWidget,
        }
        help_texts = {"email": "Staff alerts for your business are sent to this address."}

    def clean_photo(self):
        photo = self.cleaned_data.get("photo")
        if photo and photo.size > MAX_PHOTO_MB * 1024 * 1024:
            raise forms.ValidationError(f"Choose an image smaller than {MAX_PHOTO_MB} MB.")
        return photo


def edit_profile(request):
    # A fresh copy of the signed-in user, so an invalid form does not alter request.user.
    user = User.objects.get(pk=request.user.pk)
    form = ProfileForm(request.POST or None, request.FILES or None, instance=user)
    if request.method == "POST" and form.is_valid():
        form.save()
        if form.cleaned_data.get("photo"):
            ProfilePhoto.objects.update_or_create(
                user=user, defaults={"image": _to_data_uri(form.cleaned_data["photo"])})
        elif form.cleaned_data.get("remove_photo"):
            ProfilePhoto.objects.filter(user=user).delete()
        messages.success(request, "Your profile was updated.")
        return redirect("edit_profile")
    context = {**admin.site.each_context(request), "title": "Edit profile", "form": form,
               "photo": ProfilePhoto.objects.filter(user=user).first()}
    return TemplateResponse(request, "admin/edit_profile.html", context)
