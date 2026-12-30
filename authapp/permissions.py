from rest_framework.permissions import BasePermission, SAFE_METHODS
from .services import PermissionService

class CustomRBACPermission(BasePermission):
    """
    Enforces Custom Role-Based Access Control on API Views.
    Views can specify:
    - `menu_code`
    - `action_code`
    If not specified, they are dynamically resolved:
    - Menu code: Inferred from the class name (e.g. MenuViewSet -> 'menu').
    - Action code: Mapped from request method (GET -> view, POST -> create, PUT/PATCH -> edit, DELETE -> delete).
    """
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False

        if request.user.is_superuser:
            return True

        # Resolve menu code
        menu_code = getattr(view, 'menu_code', None)
        if not menu_code:
            class_name = view.__class__.__name__.lower()
            if class_name.endswith('viewset'):
                menu_code = class_name[:-7]
            elif class_name.endswith('apiview'):
                menu_code = class_name[:-7]
            elif class_name.endswith('view'):
                menu_code = class_name[:-4]
            else:
                menu_code = class_name

        # Resolve action code
        action_code = getattr(view, 'action_code', None)
        if not action_code:
            method = request.method.upper()
            if method == 'GET':
                action_code = 'view'
            elif method == 'POST':
                action_code = 'create'
            elif method in ['PUT', 'PATCH']:
                action_code = 'edit'
            elif method == 'DELETE':
                action_code = 'delete'
            else:
                action_code = 'view'
        else:
            action_code = action_code.lower()

        permission_code = f"{menu_code}.{action_code}"
        return PermissionService.has_permission(request.user, permission_code)


def is_user_admin(user) -> bool:
    """Mirrors the full-access rule in PermissionService."""
    return bool(
        user.is_superuser
        or user.is_staff
        or (user.role and user.role.name.lower() in ['admin', 'useradmin'])
        or user.username.lower() == 'admin'
    )


class UserManagementPermission(BasePermission):
    """
    - Any logged-in user may read users (needed for dropdowns).
    - Only admins may create or delete users, or edit other users.
    - A non-admin may edit only their own profile and preference fields.
    - Only a superuser may grant superuser rights or change a superuser.
    """
    SELF_EDITABLE_FIELDS = {
        'id', 'username', 'first_name', 'last_name', 'email', 'designation',
        'user_phone', 'user_remarks', 'user_appmode', 'user_theme',
        'user_notification_tone',
    }

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if request.method in SAFE_METHODS or user.is_superuser:
            return True

        data = request.data
        target_id = str(request.query_params.get('id') if request.method == 'DELETE' else data.get('id'))

        if str(data.get('is_superuser', '')).lower() in ('true', '1'):
            return False
        if target_id.isdigit() and type(user).objects.filter(pk=target_id, is_superuser=True).exists():
            return False
        if is_user_admin(user):
            return True

        if request.method not in ('PUT', 'PATCH') or target_id != str(user.pk):
            return False
        if not set(data.keys()) <= self.SELF_EDITABLE_FIELDS:
            return False
        # The username "admin" carries full access, so it cannot be self-assigned.
        return str(data.get('username', '')).strip().lower() != 'admin'
