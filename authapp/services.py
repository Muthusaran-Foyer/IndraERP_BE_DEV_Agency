from django.db import transaction
from .models import Role, Menu, RolePermission

class PermissionService:
    @staticmethod
    def resolve_permission_codes(raw_permissions: list) -> list:
        """
        Resolves a list of permission codes or menu IDs into permission code strings.
        If an item is an integer or numeric string (e.g. 2 or '2'), looks up the corresponding Menu.code.
        If an item is already a string code (e.g. 'agency.enquiry'), keeps it as is.
        Returns a list of unique permission code strings.
        """
        if not raw_permissions:
            return []

        result_codes = []
        menu_ids = []

        for item in raw_permissions:
            if isinstance(item, int):
                menu_ids.append(item)
            elif isinstance(item, str) and item.isdigit():
                menu_ids.append(int(item))
            elif isinstance(item, str) and item.strip():
                result_codes.append(item.strip())

        if menu_ids:
            menu_codes = Menu.objects.filter(id__in=menu_ids).values_list('code', flat=True)
            result_codes.extend([c for c in menu_codes if c])

        seen = set()
        unique_codes = []
        for code in result_codes:
            if code not in seen:
                seen.add(code)
                unique_codes.append(code)

        return unique_codes

    @staticmethod
    def has_permission(user, permission_code: str) -> bool:
        """
        Checks if the user has permission for the specified permission code string.
        Superusers, staff, and Admin role users have absolute access.
        """
        if not user or not user.is_authenticated:
            return False
            
        if (
            user.is_superuser or 
            user.is_staff or 
            (user.role and user.role.name.lower() in ['admin', 'useradmin']) or 
            user.username.lower() == 'admin'
        ):
            return True
            
        if not user.role or not user.role.is_active:
            return False
            
        try:
            role_perm = RolePermission.objects.get(role=user.role)
            user_perms = PermissionService.resolve_permission_codes(role_perm.permission_codes)
            return permission_code in user_perms
        except RolePermission.DoesNotExist:
            return False

    @staticmethod
    def get_user_permissions(user) -> list:
        """
        Returns a flat list of permission code strings assigned to the user's role.
        """
        if not user or not user.is_authenticated:
            return []
            
        is_admin_user = (
            user.is_superuser or 
            user.is_staff or 
            (user.role and user.role.name.lower() in ['admin', 'useradmin']) or 
            user.username.lower() == 'admin'
        )
        if is_admin_user:
            # Check if role has role permissions first
            if user.role:
                try:
                    role_perm = RolePermission.objects.get(role=user.role)
                    perms = PermissionService.resolve_permission_codes(role_perm.permission_codes)
                    if perms:
                        return perms
                except RolePermission.DoesNotExist:
                    pass
            # Fallback to all menu codes + actions + modules
            all_codes = list(Menu.objects.exclude(code='').values_list('code', flat=True))
            extra_modules = [
                'marketing', 'agency', 'yep', 'mail',
                'dashboard', 'taskmanagement', 'taskstatus', 'complaints', 'calendars', 'admin', 'config',
                'reports', 'analytics', 'assignment', 'lead_management', 'leadmanagement',
                'customer_overview', 'supplier_overview', 'reports_analytics'
            ]
            actions = ['view', 'create', 'edit', 'delete', 'export', 'import', 'approve', 'quality', 'all']
            combined = set(all_codes)
            for m in extra_modules:
                combined.add(m)
                for a in actions:
                    combined.add(f"{m}.{a}")
            for code in all_codes:
                for a in actions:
                    combined.add(f"{code}.{a}")
            return sorted(list(combined))
            
        if not user.role or not user.role.is_active:
            return []
            
        try:
            role_perm = RolePermission.objects.get(role=user.role)
            return PermissionService.resolve_permission_codes(role_perm.permission_codes)
        except RolePermission.DoesNotExist:
            return []

    @staticmethod
    def get_role_permissions(role) -> list:
        """
        Returns a flat list of permission code strings assigned to the role.
        """
        try:
            role_perm = RolePermission.objects.get(role=role)
            return PermissionService.resolve_permission_codes(role_perm.permission_codes)
        except RolePermission.DoesNotExist:
            return []

    @staticmethod
    @transaction.atomic
    def update_permissions(role, permission_list: list) -> RolePermission:
        """
        Overwrites the permission_codes JSON list for a role in a single operation.
        Converts any menu IDs to permission code strings.
        """
        resolved_perms = PermissionService.resolve_permission_codes(permission_list)
        role_perm, _ = RolePermission.objects.update_or_create(
            role=role,
            defaults={'permission_codes': resolved_perms}
        )
        return role_perm



def get_menu_tree(user=None) -> list:
    """
    Builds the recursive menu tree.
    - If user is provided and not a superuser, it filters the tree (prunes modules/forms where user has no permission).
    - Every form node includes a 'permissions' dict representing allowed status of view, create, edit, delete, export.
    - If user is not provided, returns the complete tree with permissions mapping.
    """
    # 1. Fetch all active menus
    all_menus = list(
        Menu.objects.filter(is_active=True)
        .select_related('parent')
        .order_by('display_order', 'id')
    )
    
    # Define standard actions
    actions = ['view', 'create', 'edit', 'delete', 'export']

    # 2. Get user's permissions list
    user_perms = set()
    is_superuser = False
    
    if user and user.is_authenticated:
        is_superuser = user.is_superuser
        if is_superuser:
            # Superusers have access to everything
            user_perms = {f"{m.code}.{a}" for m in all_menus for a in actions} | {m.code for m in all_menus}
        else:
            user_perms = set(PermissionService.get_user_permissions(user))

    # 3. Filter form accessibility & map permissions dictionary
    accessible_menu_ids = set()
    menu_permissions_map = {}

    for menu in all_menus:
        if menu.menu_type == 'form':
            permissions_dict = {}
            has_access = False
            
            for act in actions:
                perm_code = f"{menu.code}.{act}"
                if not user:
                    is_allowed = False
                elif is_superuser:
                    is_allowed = True
                else:
                    is_allowed = (perm_code in user_perms) or (menu.code in user_perms)
                    
                permissions_dict[act] = is_allowed
                if is_allowed:
                    has_access = True

            # Check if user has menu.code or any action code or starts with code
            if not user or has_access or (menu.code in user_perms) or any(p.startswith(f"{menu.code}.") for p in user_perms):
                accessible_menu_ids.add(menu.id)
                if not is_superuser and user:
                    permissions_dict['view'] = permissions_dict.get('view', False) or (menu.code in user_perms) or has_access
                menu_permissions_map[menu.id] = permissions_dict

    # 4. Prune modules/submodules that have no visible children (only if filtering by user)
    if user and not is_superuser:
        final_menu_ids = set(accessible_menu_ids)
        for menu_id in accessible_menu_ids:
            curr = next((m for m in all_menus if m.id == menu_id), None)
            while curr and curr.parent:
                final_menu_ids.add(curr.parent.id)
                curr = curr.parent
        filtered_menus = [m for m in all_menus if m.id in final_menu_ids]
    else:
        filtered_menus = all_menus

    # 5. Build recursive nested tree nodes
    menu_nodes = {menu.id: {
        'id': menu.id,
        'name': menu.name,
        'code': menu.code,
        'menu_type': menu.menu_type,
        'icon': menu.icon,
        'route': menu.route,
        'display_order': menu.display_order,
        'description': menu.description,
        'children': []
    } for menu in filtered_menus}
            
    # For module/submodule nodes, keep 'children' representation
    root_nodes = []

    for menu in filtered_menus:
        node = menu_nodes[menu.id]
        if menu.parent_id and menu.parent_id in menu_nodes:
            parent_node = menu_nodes[menu.parent_id]
            parent_node['children'].append(node)
        else:
            root_nodes.append(node)

    # Sort children recursively
    def sort_tree(nodes):
        nodes.sort(key=lambda x: (x['display_order'], x['id']))
        for node in nodes:
            if node['children']:
                sort_tree(node['children'])

    sort_tree(root_nodes)
    return root_nodes

