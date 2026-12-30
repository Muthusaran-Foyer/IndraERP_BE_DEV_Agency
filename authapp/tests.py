import json
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from work_managementapp.models import Task
from .models import Role, Menu, RolePermission
from .services import PermissionService, get_menu_tree

User = get_user_model()


class AuthAPITests(APITestCase):
    def setUp(self):
        self.username = "testuser"
        self.email = "test@example.com"
        self.password = "SecurePassword123"
        self.user = User.objects.create_user(
            username=self.username,
            email=self.email,
            password=self.password,
            display_name="Test User"
        )
        self.login_url = reverse('login')
        self.logout_url = reverse('logout')

        # Create a Custom Role and assign to user
        self.role = Role.objects.create(name="SalesManager", code="SALES_MGR")
        self.user.role = self.role
        self.user.save()

        # Create menu and actions for custom permissions mapping
        self.menu_task = Menu.objects.create(name="Task Management", code="work_management", menu_type="form")
        self.menu_trading = Menu.objects.create(name="Trading Management", code="trading", menu_type="form")

        RolePermission.objects.create(
            role=self.role,
            permission_codes=["work_management.full_access", "trading.view_reports"]
        )

    def test_login_success(self):
        data = {
            "username": self.username,
            "password": self.password
        }
        response = self.client.post(self.login_url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        # Check CustomRenderer output format using response.content
        response_data = json.loads(response.content)
        self.assertTrue(response_data['success'])
        self.assertIn('access', response_data['data'])
        self.assertIn('refresh', response_data['data'])
        self.assertEqual(response_data['data']['user']['username'], self.username)
        
        # Verify user role_detail is returned
        role_detail = response_data['data']['user']['role_detail']
        self.assertEqual(role_detail['code'], 'SALES_MGR')

        # Verify custom permission codes mapped to 'menu_code.action_code' format
        permissions = response_data['data']['user']['permissions']
        self.assertIn('work_management.full_access', permissions)
        self.assertIn('trading.view_reports', permissions)

    def test_login_invalid_credentials(self):
        data = {
            "username": self.username,
            "password": "wrongpassword"
        }
        response = self.client.post(self.login_url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        
        response_data = json.loads(response.content)
        self.assertFalse(response_data['success'])
        self.assertIn('errors', response_data)

    def test_logout_success_blacklists_token(self):
        # 1. Login to get tokens
        login_data = {
            "username": self.username,
            "password": self.password
        }
        login_response = self.client.post(self.login_url, login_data, format='json')
        self.assertEqual(login_response.status_code, status.HTTP_200_OK)
        
        login_data = json.loads(login_response.content)
        access_token = login_data['data']['access']
        refresh_token = login_data['data']['refresh']

        # 2. Authenticate the logout request with the access token
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {access_token}')

        # 3. Post to logout
        logout_data = {
            "refresh": refresh_token
        }
        logout_response = self.client.post(self.logout_url, logout_data, format='json')
        self.assertEqual(logout_response.status_code, status.HTTP_200_OK)
        
        logout_data = json.loads(logout_response.content)
        self.assertTrue(logout_data['success'])
        
        # 4. Check if token is blacklisted in database
        self.assertTrue(OutstandingToken.objects.filter(token=refresh_token).exists())
        outstanding_token = OutstandingToken.objects.get(token=refresh_token)
        self.assertTrue(BlacklistedToken.objects.filter(token=outstanding_token).exists())

    def test_logout_unauthenticated(self):
        # 1. Login to get tokens
        login_data = {
            "username": self.username,
            "password": self.password
        }
        login_response = self.client.post(self.login_url, login_data, format='json')
        self.assertEqual(login_response.status_code, status.HTTP_200_OK)
        
        login_data = json.loads(login_response.content)
        refresh_token = login_data['data']['refresh']

        # 2. Post to logout without credentials
        logout_data = {
            "refresh": refresh_token
        }
        response = self.client.post(self.logout_url, logout_data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        response_data = json.loads(response.content)
        self.assertTrue(response_data['success'])

    def test_logout_invalid_refresh_token(self):
        # Login to get access token
        login_data = {
            "username": self.username,
            "password": self.password
        }
        login_response = self.client.post(self.login_url, login_data, format='json')
        login_data = json.loads(login_response.content)
        access_token = login_data['data']['access']

        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {access_token}')
        
        # Logout with invalid refresh token
        logout_data = {
            "refresh": "invalid_refresh_token"
        }
        response = self.client.post(self.logout_url, logout_data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        
        # Check CustomRenderer output format using response.content
        response_data = json.loads(response.content)
        self.assertFalse(response_data['success'])

    def test_roles_crud(self):
        self.client.force_authenticate(user=self.user)
        # 1. List roles
        url_roles = reverse('roles-list')
        response = self.client.get(url_roles)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        res_data = json.loads(response.content)
        # We created self.role in setUp, so length should be 1
        self.assertEqual(len(res_data['data']['results']), 1)
        
        # 2. Create custom role
        data = {
            "name": "SuperManager",
            "code": "SUPER_MGR",
            "description": "Super Manager access"
        }
        response = self.client.post(url_roles, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        res_data = json.loads(response.content)
        self.assertEqual(res_data['data']['code'], "SUPER_MGR")

    def test_roles_and_user_additional_pagination(self):
        self.client.force_authenticate(user=self.user)

        # 1. Test roles pagination with page_size parameter
        url_roles = reverse('roles-list') + "?page=1&page_size=5"
        response = self.client.get(url_roles)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        res_data = json.loads(response.content)
        self.assertIn('results', res_data['data'])

        # 2. Create a new user and test user/additional endpoint
        new_user = User.objects.create_user(
            username="newest_user_test",
            password="testpassword123",
            email="newest@example.com"
        )
        url_additional = reverse('user_additional') + "?page=1&page_size=5"
        response_user = self.client.get(url_additional)
        self.assertEqual(response_user.status_code, status.HTTP_200_OK)
        res_user_data = json.loads(response_user.content)

        # Verify newest user appears first in results
        results = res_user_data['results'] if 'results' in res_user_data else res_user_data['data']['results']
        self.assertEqual(results[0]['username'], "newest_user_test")

    def test_user_role_menu_central_numbering_success(self):
        from adminapp.models import TblDocumentMaster
        
        # Clear any auto-started document configurations for clean test sequence
        TblDocumentMaster.objects.filter(
            autogen_formname__in=["User Master", "Role Management", "Menu"]
        ).delete()
        
        # Setup Document numbering configurations
        TblDocumentMaster.objects.create(
            autogen_formname="User Master",
            autogen_prefix="USR-",
            autogen_startno="0001",
            com_key=1,
            workflow_status=1
        )
        TblDocumentMaster.objects.create(
            autogen_formname="Role Management",
            autogen_prefix="ROL-",
            autogen_startno="0001",
            com_key=1,
            workflow_status=1
        )
        TblDocumentMaster.objects.create(
            autogen_formname="Menu",
            autogen_prefix="MNU-",
            autogen_startno="0001",
            com_key=1,
            workflow_status=1
        )

        # Create User without user_code
        user = User.objects.create_user(
            username="test_numbered_user",
            email="numbered@example.com",
            password="SecurePassword123"
        )
        self.assertEqual(user.user_code, "USR-0001")

        # Create Role without code
        role = Role.objects.create(name="GuestRole")
        self.assertEqual(role.code, "ROL-0001")

        # Create Menu without code
        menu = Menu.objects.create(name="GuestMenu", menu_type="form")
        self.assertEqual(menu.code, "MNU-0001")

    def test_user_long_user_code_validation(self):
        self.user.is_staff = True
        self.user.save()
        self.client.force_authenticate(user=self.user)
        url_user = reverse('user_crud')
        data = {
            "username": "longcodeuser",
            "password": "SecurePassword123",
            "user_code": "LONG_USER_CODE_EXCEEDING_10_CHARS"
        }
        response = self.client.post(url_user, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        res_data = json.loads(response.content)
        self.assertEqual(res_data['data']['user_code'], "LONG_USER_CODE_EXCEEDING_10_CHARS")


class CustomRBACSystemTests(APITestCase):
    def setUp(self):
        self.username = "testrbacuser"
        self.email = "rbac@example.com"
        self.password = "SecurePassword123"
        
        # 1. Create a test Role
        self.role = Role.objects.create(name="Sales Executive", code="SALES_EXEC")
        
        # 2. Create User associated with Role
        self.user = User.objects.create_user(
            username=self.username,
            email=self.email,
            password=self.password,
            display_name="Test RBAC User",
            role=self.role
        )
        
        # 3. Create recursive Menu structures
        self.module = Menu.objects.create(name="Sales", code="sales", menu_type="module", display_order=1)
        self.form1 = Menu.objects.create(name="Deals", code="sales.deals", menu_type="form", parent=self.module, display_order=1)
        self.form2 = Menu.objects.create(name="Targets", code="sales.targets", menu_type="form", parent=self.module, display_order=2)
        
        # 4. Assign permissions
        RolePermission.objects.create(
            role=self.role,
            permission_codes=["sales.deals.view", "sales.deals.create"]
        )
        
        self.client.force_authenticate(user=self.user)

    def test_permission_service_checks(self):
        # 1. Verify positive permission check
        self.assertTrue(PermissionService.has_permission(self.user, "sales.deals.view"))
        self.assertTrue(PermissionService.has_permission(self.user, "sales.deals.create"))

        # 2. Verify negative permission check
        self.assertFalse(PermissionService.has_permission(self.user, "sales.targets.view"))

        # 3. Verify get_user_permissions output list
        user_perms = PermissionService.get_user_permissions(self.user)
        self.assertEqual(len(user_perms), 2)
        self.assertIn("sales.deals.view", user_perms)
        self.assertIn("sales.deals.create", user_perms)

    def test_get_menu_tree_filtering(self):
        # The user has View access to Deals, so the Sales module and Deals form should show, but Targets form should be hidden
        tree = get_menu_tree(user=self.user)
        self.assertEqual(len(tree), 1)
        self.assertEqual(tree[0]['code'], "sales")
        self.assertEqual(len(tree[0]['children']), 1)
        self.assertEqual(tree[0]['children'][0]['code'], "sales.deals")
        self.assertNotIn('permissions', tree[0]['children'][0])


    def test_update_permissions(self):
        # Update permissions
        permission_list = ["sales.targets.view"]
        PermissionService.update_permissions(self.role, permission_list)
        self.assertTrue(PermissionService.has_permission(self.user, "sales.targets.view"))
        self.assertFalse(PermissionService.has_permission(self.user, "sales.deals.view"))

    def test_custom_rbac_views(self):
        # Test tree view endpoint
        url_tree = reverse('menu_tree')
        response = self.client.get(url_tree)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        # Test assign permissions endpoint
        url_assign = reverse('assign_role_permissions')
        data = {
            "role": self.role.id,
            "permissions": ["sales.targets.view"]
        }
        response = self.client.post(url_assign, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(PermissionService.has_permission(self.user, "sales.targets.view"))


class UserApiAccessTests(APITestCase):
    def setUp(self):
        self.url = reverse('user_crud')
        self.user = User.objects.create_user(username='plain', password='x-Pass-123')
        self.other = User.objects.create_user(username='other', password='x-Pass-123')
        self.staff = User.objects.create_user(username='staffer', password='x-Pass-123', is_staff=True)
        self.root = User.objects.create_superuser(username='root', password='x-Pass-123', email='r@example.com')

    def patch_as(self, actor, **data):
        self.client.force_authenticate(user=actor)
        return self.client.patch(self.url, data, format='json').status_code

    def test_anonymous_is_refused(self):
        for name in ('user_crud', 'user_additional', 'user_search', 'user_filter'):
            self.assertEqual(self.client.get(reverse(name)).status_code, 401, name)
        self.assertEqual(self.client.post(self.url, {'username': 'a', 'password': 'b'}).status_code, 401)
        self.assertEqual(self.client.delete(f'{self.url}?id={self.other.pk}').status_code, 401)

    def test_plain_user_limits(self):
        self.assertEqual(self.patch_as(self.user, id=self.user.pk, user_theme='blue'), 200)
        self.assertEqual(self.patch_as(self.user, id=self.other.pk, user_theme='blue'), 403)
        self.assertEqual(self.patch_as(self.user, id=self.user.pk, is_staff=True), 403)
        self.assertEqual(self.patch_as(self.user, id=self.user.pk, username='Admin'), 403)
        self.assertEqual(self.client.delete(f'{self.url}?id={self.other.pk}').status_code, 403)
        self.assertEqual(self.client.get(self.url).status_code, 200)

    def test_admin_limits(self):
        self.assertEqual(self.patch_as(self.staff, id=self.other.pk, designation='Lead'), 200)
        self.assertEqual(self.patch_as(self.staff, id=self.staff.pk, is_superuser=True), 403)
        self.assertEqual(self.patch_as(self.staff, id=self.root.pk, password='new-Pass-123'), 403)
        self.assertEqual(self.patch_as(self.root, id=self.other.pk, is_superuser=True), 200)
