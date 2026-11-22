"""Permission groups for client-side users (kept in code so they are the same everywhere)."""
from django.contrib.auth.models import Group, Permission

STAFF_GROUP = "Business staff"
MANAGER_GROUP = "Business manager"

STAFF_PERMS = [
    ("conversations", "view_contact"), ("conversations", "add_contact"), ("conversations", "change_contact"),
    ("conversations", "view_handover"), ("conversations", "change_handover"),
    ("conversations", "view_message"),
]
# A manager is also staff, plus can manage team members (own business only: enforced in admin.py)
MANAGER_PERMS = STAFF_PERMS + [
    ("businesses", "view_teammember"), ("businesses", "add_teammember"), ("businesses", "change_teammember"),
]


def _group(name, perms):
    group, _ = Group.objects.get_or_create(name=name)
    found = []
    for app_label, codename in perms:
        p = Permission.objects.filter(content_type__app_label=app_label, codename=codename).first()
        if p:
            found.append(p)
    group.permissions.set(found)
    return group


def ensure_groups():
    """Create/refresh both groups. Safe to call repeatedly. Returns (staff_group, manager_group)."""
    return _group(STAFF_GROUP, STAFF_PERMS), _group(MANAGER_GROUP, MANAGER_PERMS)
