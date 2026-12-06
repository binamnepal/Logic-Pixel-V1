import base64
from io import BytesIO

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from PIL import Image

from businesses.models import ProfilePhoto


class EditProfileTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("staff", password="pw-12345-x", is_staff=True)
        self.other = User.objects.create_user("other", password="pw-12345-x", is_staff=True)

    def test_requires_login(self):
        self.assertEqual(self.client.get("/admin/profile/").status_code, 302)

    def test_updates_only_own_name_and_email(self):
        self.client.force_login(self.user)
        r = self.client.post("/admin/profile/", {
            "first_name": "Asha", "last_name": "K", "email": "asha@example.com",
            "is_superuser": "on", "username": "hacker", "id": self.other.pk})
        self.assertEqual(r.status_code, 302)
        self.user.refresh_from_db()
        self.other.refresh_from_db()
        self.assertEqual((self.user.first_name, self.user.email), ("Asha", "asha@example.com"))
        self.assertEqual(self.user.username, "staff")
        self.assertFalse(self.user.is_superuser)
        self.assertEqual(self.other.first_name, "")

    def _upload(self, name, data):
        self.client.force_login(self.user)
        return self.client.post("/admin/profile/", {"photo": SimpleUploadedFile(name, data)})

    def test_photo_is_resized_shown_and_removable(self):
        buf = BytesIO()
        Image.new("RGB", (900, 600), "red").save(buf, "PNG")
        self.assertEqual(self._upload("me.png", buf.getvalue()).status_code, 302)
        photo = ProfilePhoto.objects.get(user=self.user)
        raw = base64.b64decode(photo.image.split(",", 1)[1])
        self.assertEqual(Image.open(BytesIO(raw)).size, (160, 160))
        self.assertContains(self.client.get("/admin/profile/"), "data:image/jpeg;base64,")
        self.client.post("/admin/profile/", {"remove_photo": "on"})
        self.assertFalse(ProfilePhoto.objects.exists())

    def test_non_image_is_rejected(self):
        self.assertEqual(self._upload("x.png", b"not an image").status_code, 200)
        self.assertFalse(ProfilePhoto.objects.exists())
