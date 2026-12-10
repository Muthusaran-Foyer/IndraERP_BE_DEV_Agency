from rest_framework.permissions import BasePermission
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
