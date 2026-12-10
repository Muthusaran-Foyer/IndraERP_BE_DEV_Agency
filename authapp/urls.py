from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    LoginView, LogoutView, UserCRUD, UserAdditional, UserSearch, UserFilter,
    RoleViewSet, MenuViewSet, RolePermissionViewSet, MenuTreeAPIView, RolePermissionsAPIView,
    UserPermissionsAPIView, AssignRolePermissionsAPIView, RolePermissionGetAPIView,
    ForgotPasswordRequestOTPView, ForgotPasswordVerifyOTPView, ForgotPasswordResetView,
    PublicKeyView
)
from rest_framework_simplejwt.views import TokenRefreshView

router = DefaultRouter()
router.register(r'roles', RoleViewSet, basename='roles')
router.register(r'menus', MenuViewSet, basename='menus')
router.register(r'role-permissions-crud', RolePermissionViewSet, basename='role-permissions-crud')

urlpatterns = [
    path('public-key/', PublicKeyView.as_view(), name='public_key'),
    path('login/', LoginView.as_view(), name='login'),
    path('logout/', LogoutView.as_view(), name='logout'),
    path('token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path('forgot-password/send-otp/', ForgotPasswordRequestOTPView.as_view(), name='forgot_password_send_otp'),
    path('forgot-password/generate-otp/', ForgotPasswordRequestOTPView.as_view(), name='forgot_password_generate_otp'),
    path('forgot-password/verify-otp/', ForgotPasswordVerifyOTPView.as_view(), name='forgot_password_verify_otp'),
    path('forgot-password/reset-password/', ForgotPasswordResetView.as_view(), name='forgot_password_reset'),
    path('user/', UserCRUD.as_view(), name='user_crud'),
    path('user/additional/', UserAdditional.as_view(), name='user_additional'),
    path('user/search/', UserSearch.as_view(), name='user_search'),
    path('user/filter/', UserFilter.as_view(), name='user_filter'),
    path('menu-tree/', MenuTreeAPIView.as_view(), name='menu_tree'),
    path('role-permissions/', RolePermissionsAPIView.as_view(), name='role_permissions'),
    path('user-permissions/', UserPermissionsAPIView.as_view(), name='user_permissions'),
    path('assign-role-permissions/', AssignRolePermissionsAPIView.as_view(), name='assign_role_permissions'),
    path('role-permission-get/', RolePermissionGetAPIView.as_view(), name='role_permission_get'),
    path('', include(router.urls)),
]