from django.core.management.base import BaseCommand
from django.db import transaction
from authapp.models import Role, Menu, RolePermission

class Command(BaseCommand):
    help = "Seeds initial roles, menu tree, and string-based permissions for Custom RBAC system"

    @transaction.atomic
    def handle(self, *args, **kwargs):
        # Clean existing
        RolePermission.objects.all().delete()
        Menu.objects.all().delete()
        Role.objects.all().delete()

        self.stdout.write("Seeding default Roles...")
        roles_data = [
            {"name": "Administrator", "code": "ADMIN"},
            {"name": "Sales Manager", "code": "SALES_MGR"},
            {"name": "Sales Executive", "code": "SALES_EXEC"},
            {"name": "HR", "code": "HR"},
            {"name": "Finance", "code": "FINANCE"},
        ]
        roles_map = {}
        for r in roles_data:
            role, _ = Role.objects.get_or_create(
                code=r["code"],
                defaults={"name": r["name"], "is_active": True}
            )
            roles_map[role.code] = role

        self.stdout.write("Seeding recursive Menu Tree with dotted codes...")
        # 1. Lead Management Hierarchy
        lead_mgmt = Menu.objects.create(
            name="Lead Management",
            code="lead_management",
            menu_type="module",
            display_order=1
        )
        qualified_lead = Menu.objects.create(
            name="Qualified Lead",
            code="lead_management.qualified_lead",
            menu_type="submodule",
            parent=lead_mgmt,
            display_order=1
        )
        todays_lead = Menu.objects.create(
            name="Today's Lead",
            code="lead_management.qualified_lead.today",
            menu_type="form",
            parent=qualified_lead,
            display_order=1
        )
        missed_lead = Menu.objects.create(
            name="Missed Lead",
            code="lead_management.qualified_lead.missed",
            menu_type="form",
            parent=qualified_lead,
            display_order=2
        )

        unqualified_lead = Menu.objects.create(
            name="Unqualified Lead",
            code="lead_management.unqualified_lead",
            menu_type="submodule",
            parent=lead_mgmt,
            display_order=2
        )
        rejected_lead = Menu.objects.create(
            name="Rejected Lead",
            code="lead_management.unqualified_lead.rejected",
            menu_type="form",
            parent=unqualified_lead,
            display_order=1
        )

        # 2. Inventory Hierarchy
        inventory = Menu.objects.create(
            name="Inventory",
            code="inventory",
            menu_type="module",
            display_order=2
        )
        product = Menu.objects.create(
            name="Product",
            code="inventory.product",
            menu_type="submodule",
            parent=inventory,
            display_order=1
        )
        product_master = Menu.objects.create(
            name="Product Master",
            code="inventory.product.master",
            menu_type="form",
            parent=product,
            display_order=1
        )

        self.stdout.write("Configuring initial permissions...")
        all_forms = [todays_lead, missed_lead, rejected_lead, product_master]
        actions = ['view', 'create', 'edit', 'delete', 'export']

        # 1. ADMIN has all permissions on all forms
        admin_perms = []
        for form in all_forms:
            for act in actions:
                admin_perms.append(f"{form.code}.{act}")
        RolePermission.objects.create(
            role=roles_map["ADMIN"],
            permission_codes=admin_perms
        )

        # 2. SALES_EXEC has view & create on Today's Lead and Missed Lead
        exec_perms = []
        exec_forms = [todays_lead, missed_lead]
        for form in exec_forms:
            for act in ["view", "create"]:
                exec_perms.append(f"{form.code}.{act}")
        RolePermission.objects.create(
            role=roles_map["SALES_EXEC"],
            permission_codes=exec_perms
        )

        self.stdout.write(self.style.SUCCESS("RBAC Database seeded successfully!"))
