from django.core.management.base import BaseCommand
from businesses.groups import ensure_groups, STAFF_GROUP, MANAGER_GROUP


class Command(BaseCommand):
    help = "Create/refresh the 'Business staff' and 'Business manager' permission groups."

    def handle(self, *a, **o):
        staff, manager = ensure_groups()
        self.stdout.write(f"{STAFF_GROUP}: {staff.permissions.count()} permissions")
        self.stdout.write(f"{MANAGER_GROUP}: {manager.permissions.count()} permissions")
