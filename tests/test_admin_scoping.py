from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from cryptography.fernet import Fernet
from businesses.groups import ensure_groups, STAFF_GROUP
from businesses.models import Business, StaffProfile
from conversations.models import Contact


INLINE = {"messages-TOTAL_FORMS": "0", "messages-INITIAL_FORMS": "0",
          "messages-MIN_NUM_FORMS": "0", "messages-MAX_NUM_FORMS": "1000"}


def _biz(name, pnid):
    b = Business(name=name, phone_number_id=pnid)
    b.set_token("x")
    b.save()
    return b


def _user(name, business=None, manager=False):
    u = User.objects.create_user(name, password="pw-12345-x", is_staff=True)
    staff, mgr = ensure_groups()
    u.groups.add(mgr if manager else staff)
    if business:
        StaffProfile.objects.create(user=u, business=business, is_manager=manager)
    return u


@override_settings(FERNET_KEY=Fernet.generate_key().decode())
class AdminScopingTests(TestCase):
    def setUp(self):
        self.a, self.b = _biz("A", "PA"), _biz("B", "PB")
        self.mgr_a = _user("mgr_a", self.a, manager=True)
        self.staff_a = _user("staff_a", self.a)
        self.staff_b = _user("staff_b", self.b)
        self.su = User.objects.create_superuser("root", password="pw-12345-x")

    def login(self, name, password="pw-12345-x"):
        self.client.logout()
        self.assertTrue(self.client.login(username=name, password=password))

    # ---- contacts -------------------------------------------------------
    def test_staff_adds_contact_into_own_business_only(self):
        self.login("staff_a")
        r = self.client.post("/admin/conversations/contact/add/", {
            "wa_phone": "+977 980-000 0001", "name": "Ram", "status": "new_enquiry",
            "attributes": "{}", "business": self.b.pk, **INLINE})  # trying to smuggle another business
        self.assertEqual(r.status_code, 302, r.context["adminform"].form.errors if r.status_code == 200 else "")
        c = Contact.objects.get(name="Ram")
        self.assertEqual(c.business, self.a)
        self.assertEqual(c.wa_phone, "9779800000001")

    def test_duplicate_and_bad_phone_rejected(self):
        Contact.objects.create(business=self.a, wa_phone="9779800000001")
        self.login("staff_a")
        base = {"name": "X", "status": "new_enquiry", "attributes": "{}", **INLINE}
        r = self.client.post("/admin/conversations/contact/add/", {**base, "wa_phone": "9779800000001"})
        self.assertEqual(r.status_code, 200)  # form re-shown with error
        self.assertIn("already have a contact", str(r.context["adminform"].form.non_field_errors()))
        r = self.client.post("/admin/conversations/contact/add/", {**base, "wa_phone": "abc"})
        self.assertEqual(r.status_code, 200)
        self.assertIn("country code", str(r.context["adminform"].form.errors))
        self.assertEqual(Contact.objects.filter(business=self.a).count(), 1)

    def test_staff_cannot_see_other_business_contacts(self):
        Contact.objects.create(business=self.b, wa_phone="9779800000009", name="Secret")
        self.login("staff_a")
        r = self.client.get("/admin/conversations/contact/")
        self.assertNotContains(r, "Secret")
        # business filter must not appear for staff
        self.assertNotContains(r, "By business")

    # ---- team management ------------------------------------------------
    def test_manager_adds_staff_for_own_business(self):
        self.login("mgr_a")
        r = self.client.post("/admin/businesses/teammember/add/", {
            "username": "new_staff", "email": "new@a.com",
            "password1": "Str0ng-pass-99", "password2": "Str0ng-pass-99"})
        self.assertEqual(r.status_code, 302)
        self.assertIn("new@a.com", self.a.get_staff_emails())  # gets handover alerts
        u = User.objects.get(username="new_staff")
        self.assertTrue(u.is_staff)
        self.assertFalse(u.is_superuser)
        self.assertEqual(u.staff_profile.business, self.a)
        self.assertFalse(u.staff_profile.is_manager)
        self.assertTrue(u.groups.filter(name=STAFF_GROUP).exists())
        # and the new user can actually log in and use the contacts page
        self.login("new_staff", "Str0ng-pass-99")
        self.assertEqual(self.client.get("/admin/conversations/contact/").status_code, 200)

    def test_manager_only_sees_own_plain_staff(self):
        self.login("mgr_a")
        r = self.client.get("/admin/businesses/teammember/")
        self.assertContains(r, "staff_a")
        self.assertNotContains(r, "staff_b")   # other business
        # (not a plain "root" match: the Unfold theme's inline CSS contains ":root")
        self.assertNotContains(r, f"/teammember/{self.su.pk}/change/")  # superuser
        self.assertNotContains(r, f"/teammember/{self.mgr_a.pk}/change/")  # managers/self not listed

    def test_manager_cannot_touch_other_users(self):
        self.login("mgr_a")
        for u in (self.staff_b, self.su, self.mgr_a):
            r = self.client.get(f"/admin/businesses/teammember/{u.pk}/change/")
            self.assertIn(r.status_code, (302, 404), u.username)
            r = self.client.post(f"/admin/businesses/teammember/{u.pk}/password/",
                                 {"password1": "Hack-1234-pass", "password2": "Hack-1234-pass"})
            self.assertIn(r.status_code, (302, 404), u.username)
            u.refresh_from_db()
            self.assertFalse(u.check_password("Hack-1234-pass"), u.username)

    def test_manager_cannot_escalate_own_staff(self):
        self.login("mgr_a")
        r = self.client.post(f"/admin/businesses/teammember/{self.staff_a.pk}/change/", {
            "username": "staff_a", "first_name": "S", "last_name": "A", "email": "s@a.com",
            "is_active": "on", "is_superuser": "on", "is_staff": "on", "groups": "1"})
        self.assertEqual(r.status_code, 302)
        self.staff_a.refresh_from_db()
        self.assertFalse(self.staff_a.is_superuser)
        self.assertEqual(self.staff_a.first_name, "S")

    def test_manager_can_reset_own_staff_password(self):
        self.login("mgr_a")
        r = self.client.post(f"/admin/businesses/teammember/{self.staff_a.pk}/password/",
                             {"password1": "Fresh-pass-4321", "password2": "Fresh-pass-4321"})
        self.assertEqual(r.status_code, 302)
        self.staff_a.refresh_from_db()
        self.assertTrue(self.staff_a.check_password("Fresh-pass-4321"))

    def test_plain_staff_cannot_manage_team_or_other_pages(self):
        self.login("staff_a")
        self.assertIn(self.client.get("/admin/businesses/teammember/").status_code, (302, 403))
        self.assertIn(self.client.get("/admin/businesses/teammember/add/").status_code, (302, 403))
        self.assertIn(self.client.get("/admin/auth/user/").status_code, (302, 403))
        self.assertIn(self.client.get("/admin/businesses/business/").status_code, (302, 403))
        self.assertIn(self.client.get("/admin/businesses/staffprofile/").status_code, (302, 403))

    def test_manager_has_no_user_or_business_pages(self):
        self.login("mgr_a")
        self.assertIn(self.client.get("/admin/auth/user/").status_code, (302, 403))
        self.assertIn(self.client.get("/admin/businesses/business/").status_code, (302, 403))
        self.assertIn(self.client.get("/admin/businesses/staffprofile/").status_code, (302, 403))
        self.assertIn(self.client.get("/admin/auth/group/").status_code, (302, 403))

    def test_alert_emails_follow_active_team_members(self):
        self.a.staff_email = "owner@a.com, NEW@a.com"
        self.a.save()
        User.objects.filter(pk=self.staff_a.pk).update(email="new@a.com")
        User.objects.filter(pk=self.mgr_a.pk).update(email="boss@a.com")
        self.assertEqual(self.a.get_staff_emails(), ["owner@a.com", "NEW@a.com", "boss@a.com"])  # no duplicate
        User.objects.filter(pk=self.mgr_a.pk).update(is_active=False)
        self.assertNotIn("boss@a.com", self.a.get_staff_emails())
        self.assertEqual(self.b.get_staff_emails(), [])  # other business unaffected

    def test_email_required_when_adding_team_member(self):
        self.login("mgr_a")
        r = self.client.post("/admin/businesses/teammember/add/", {
            "username": "no_mail", "password1": "Str0ng-pass-99", "password2": "Str0ng-pass-99"})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(User.objects.filter(username="no_mail").exists())

    def test_change_and_add_pages_render(self):
        """Regression: the change page crashed (format_html without args) and no test opened it."""
        self.login("mgr_a")
        r = self.client.get(f"/admin/businesses/teammember/{self.staff_a.pk}/change/")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Set a new password")
        self.assertNotContains(r, "is_superuser")
        self.assertEqual(self.client.get("/admin/businesses/teammember/add/").status_code, 200)
        self.assertEqual(self.client.get("/admin/conversations/contact/add/").status_code, 200)
        self.login("root")
        self.assertEqual(self.client.get(f"/admin/businesses/teammember/{self.staff_a.pk}/change/").status_code, 200)
