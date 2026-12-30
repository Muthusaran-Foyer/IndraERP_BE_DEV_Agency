from django.contrib.auth import get_user_model
User = get_user_model()
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework.renderers import JSONRenderer
from rest_framework.generics import ListAPIView
from django.http import HttpResponse
from django.db.models import Q
from django.core.cache import cache
from django.shortcuts import get_object_or_404
from asgiref.sync import sync_to_async
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, viewsets, filters
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework_simplejwt.tokens import RefreshToken
from adminapp.pagination import StandardResultsSetPagination
import secrets
import logging
from datetime import timedelta
from django.utils import timezone

logger = logging.getLogger(__name__)

from .models import Role, Menu, RolePermission, PasswordResetOTP
from .permissions import UserManagementPermission
from .serializers import (
    LoginSerializer, UserSerializer, LogoutSerializer,
    RoleSerializer, MenuSerializer, RolePermissionSerializer,
    ForgotPasswordRequestOTPSerializer, ForgotPasswordVerifyOTPSerializer, ForgotPasswordResetSerializer
)



class LoginView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get_authenticate_header(self, request):
        return 'Bearer'

    @extend_schema(request=LoginSerializer,responses={200: OpenApiTypes.OBJECT})
    def post(self, request, *args, **kwargs):
        serializer = LoginSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data['user']
        
        # Generate JWT tokens
        refresh = RefreshToken.for_user(user)
        
        return Response({
            'refresh': str(refresh),
            'access': str(refresh.access_token),
            'user': UserSerializer(user, context={'include_permissions': True}).data
        }, status=status.HTTP_200_OK)


class LogoutView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get_authenticate_header(self, request):
        return 'Bearer'

    @extend_schema(request=LogoutSerializer,responses={200: OpenApiTypes.OBJECT})
    def post(self, request, *args, **kwargs):
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({'message': 'Successfully logged out.'}, status=status.HTTP_200_OK)


#===================User Model API's===============================#
class UserCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [UserManagementPermission]

    def _invalidate_cache(self):
        cache.clear()

    @extend_schema(request=UserSerializer, responses={201: UserSerializer})
    def post(self, request, *args, **kwargs):
        serializer = UserSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            self._invalidate_cache()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=False, description="ID of the item")],
        responses={200: UserSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            if id:
                module = get_object_or_404(User, pk=id)
                serializer = UserSerializer(module)
                return Response(serializer.data)
            else:
                modules = list(User.objects.all()[:1000])
                serializer = UserSerializer(modules, many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=UserSerializer, responses={200: UserSerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id')
            module = get_object_or_404(User, pk=id)
            serializer = UserSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                self._invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=UserSerializer, responses={200: UserSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            id = request.data.get('id')
            module = get_object_or_404(User, pk=id)
            serializer = UserSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                self._invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=417)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=True, description="ID of the item")],
        responses={200: OpenApiTypes.OBJECT}
    )
    def delete(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            module = get_object_or_404(User, pk=id)
            module.delete()
            self._invalidate_cache()
            return Response({"message": "Deleted successfully"}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class UserAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = User.objects.all().order_by('-id')
    serializer_class = UserSerializer
    pagination_class = StandardResultsSetPagination

    @extend_schema(
        parameters=[
            OpenApiParameter(name='page', type=OpenApiTypes.INT, required=False),
            OpenApiParameter(name='page_size', type=OpenApiTypes.INT, required=False)
        ],
        responses={200: UserSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            page = request.query_params.get('page', '1')
            page_size = request.query_params.get('page_size', '10')
            cache_key = f"user_additional_page_{page}_ps_{page_size}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = self.get_queryset()
            paginated_queryset = self.paginate_queryset(queryset)
            if paginated_queryset is not None:
                serialize = self.get_serializer(paginated_queryset, many=True)
                response = self.get_paginated_response(serialize.data)
                output = JSONRenderer().render(response.data)
                cache.set(cache_key, output, 60)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)

            serialize = self.get_serializer(queryset, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 60)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class UserSearch(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = User.objects.all().order_by('-id')
    serializer_class = UserSerializer

    @extend_schema(
        parameters=[OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False)],
        responses={200: UserSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = data.get('search', '')
            cache_key = f"user_search_{search}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            module = list(User.objects.filter(Q(username__icontains=search) | Q(first_name__icontains=search)).order_by('-id')[:1000])
            serialize = UserSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 60)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class UserFilter(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = User.objects.all().order_by('-id')
    serializer_class = UserSerializer
    
    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False)
        ],
        responses={200: UserSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            from_val = data.get('from', '')
            to_val = data.get('to', '')
            cache_key = f"user_filter_{from_val}_{to_val}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = User.objects.all().order_by('-id')
            if from_val and to_val: qs = qs.filter(Q(last_login__range=[from_val, to_val]))
            module = list(qs[:1000])
            serialize = UserSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 60)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)


class RoleViewSet(viewsets.ModelViewSet):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = Role.objects.all().order_by('-id')
    serializer_class = RoleSerializer
    pagination_class = StandardResultsSetPagination
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'code']
    ordering_fields = ['id', 'name', 'code', 'created_at']
    ordering = ['-id']


class MenuViewSet(viewsets.ModelViewSet):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = Menu.objects.all()
    serializer_class = MenuSerializer
    # Enable search by name and code, and filter by menu_type
    filter_backends = [filters.SearchFilter, DjangoFilterBackend]
    search_fields = ['name', 'code']
    filterset_fields = ['menu_type']

    def get_queryset(self):
        # Use select_related to reduce queries for parent relationship
        return Menu.objects.select_related('parent').all()


class RolePermissionViewSet(viewsets.ModelViewSet):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = RolePermission.objects.all()
    serializer_class = RolePermissionSerializer

    def get_queryset(self):
        return RolePermission.objects.select_related('role').all()

from . import services

class MenuTreeAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request, *args, **kwargs):        
        tree = services.get_menu_tree(user=None)
        return Response(tree, status=status.HTTP_200_OK)



class RolePermissionsAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request, *args, **kwargs):
        role_id = request.query_params.get('role')
        role = None
        if role_id:
            role = get_object_or_404(Role, id=role_id)
            
        from .serializers import MenuSerializer
        root_menus = Menu.objects.filter(is_active=True, parent=None).order_by('display_order', 'id')
        serializer = MenuSerializer(root_menus, many=True, context={'request': request, 'role': role})
        return Response(serializer.data, status=status.HTTP_200_OK)


class UserPermissionsAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request, *args, **kwargs):
        from .services import PermissionService
        perms = PermissionService.get_user_permissions(request.user)
        return Response(perms, status=status.HTTP_200_OK)


class RolePermissionGetAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[OpenApiParameter(name='role', type=OpenApiTypes.STR, required=True, description="ID of the role")],
        responses={200: RolePermissionSerializer}
    )
    def get(self, request, *args, **kwargs):
        role_id = request.query_params.get('role')
        if not role_id:
            return Response({"Error": "role parameter is required"}, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            role = Role.objects.get(id=role_id)
        except Role.DoesNotExist:
            return Response({"Error": "Role not found"}, status=status.HTTP_404_NOT_FOUND)
            
        role_permission, _ = RolePermission.objects.get_or_create(role=role)
        serializer = RolePermissionSerializer(role_permission)
        return Response(serializer.data, status=status.HTTP_200_OK)
        
class AssignRolePermissionsAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=OpenApiTypes.OBJECT,
        responses={200: OpenApiTypes.OBJECT}
    )
    def post(self, request, *args, **kwargs):
        from .services import PermissionService
        role_id = request.data.get('role')
        permission_list = request.data.get('permissions', [])
        if not role_id:
            return Response({"Error": "role is required"}, status=status.HTTP_400_BAD_REQUEST)
        try:
            role = Role.objects.get(id=role_id)
            PermissionService.update_permissions(role, permission_list)
            return Response({"message": "Permissions updated successfully"}, status=status.HTTP_200_OK)
        except Role.DoesNotExist:
            return Response({"Error": "Role not found"}, status=status.HTTP_404_NOT_FOUND)


class ForgotPasswordRequestOTPView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get_authenticate_header(self, request):
        return 'Bearer'

    @extend_schema(request=ForgotPasswordRequestOTPSerializer, responses={200: OpenApiTypes.OBJECT})
    def post(self, request, *args, **kwargs):
        serializer = ForgotPasswordRequestOTPSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        identifier = str(serializer.validated_data.get('email', '')).strip()

        if not identifier:
            return Response({'success': False, 'message': 'Email address or username is required.'}, status=status.HTTP_400_BAD_REQUEST)

        # Lookup active user
        user = User.objects.filter(
            Q(email__iexact=identifier) | Q(username__iexact=identifier),
            is_active=True,
            deleted=False
        ).first()

        if not user:
            return Response({
                'success': False,
                'message': 'No active account found matching this email or username.'
            }, status=status.HTTP_404_NOT_FOUND)

        if not user.email or '@' not in user.email:
            return Response({
                'success': False,
                'message': 'No registered email address found on this account. Please contact your system administrator.'
            }, status=status.HTTP_400_BAD_REQUEST)

        # Rate limiting: 45 seconds cooldown
        recent_otp = PasswordResetOTP.objects.filter(
            user=user,
            is_used=False,
            created_at__gte=timezone.now() - timedelta(seconds=45)
        ).first()

        if recent_otp:
            return Response({
                'success': False,
                'message': 'An OTP was recently sent. Please check your inbox or wait a moment before requesting another.'
            }, status=status.HTTP_429_TOO_MANY_REQUESTS)

        # Invalidate previous active OTPs for this user
        PasswordResetOTP.objects.filter(user=user, is_used=False).update(is_used=True)

        # Generate secure 6-digit OTP code
        otp_code = f"{secrets.randbelow(900000) + 100000}"
        expires_at = timezone.now() + timedelta(minutes=15)

        PasswordResetOTP.objects.create(
            user=user,
            email=user.email,
            otp_code=otp_code,
            expires_at=expires_at
        )

        # Mask email for safe user feedback: e.g. j***e@domain.com
        user_email = user.email.strip()
        email_parts = user_email.split('@')
        name_part = email_parts[0]
        domain_part = email_parts[1] if len(email_parts) > 1 else ''
        if len(name_part) <= 2:
            masked_name = name_part[0] + '*'
        else:
            masked_name = name_part[0] + ('*' * (len(name_part) - 2)) + name_part[-1]
        masked_email = f"{masked_name}@{domain_part}"

        # Fetch sender & email details strictly from System Setup
        system_setup = None
        try:
            from services.system_email_service import get_system_setup, send_system_email
            system_setup = get_system_setup()
        except Exception as setup_err:
            logger.warning(f"Failed to query system setup: {setup_err}")

        from_email = (system_setup.emailid if system_setup and system_setup.emailid else '').strip()
        sender_name = (system_setup.sender_name or system_setup.company_name or 'Indra ERP') if system_setup else 'Indra ERP'
        company_name = (system_setup.company_name or 'INDRA ERP') if system_setup else 'INDRA ERP'
        prefix = system_setup.notification_prefix.strip() if (system_setup and system_setup.notification_prefix and system_setup.notification_prefix.strip()) else '[INDRA ERP]'

        user_display = user.first_name or user.display_name or user.username
        subject = f"{prefix} Your Password Reset OTP Code"
        support_contact = f" ({from_email})" if from_email else ""
        text_body = (
            f"Hello {user_display},\n\n"
            f"Your verification OTP code for resetting your Indra ERP password is: {otp_code}\n\n"
            f"This code will expire in 15 minutes.\n"
            f"If you did not request a password reset, please ignore this email or contact support{support_contact}.\n\n"
            f"Best regards,\n{sender_name}"
        )
        html_body = f"""
        <!DOCTYPE html>
        <html>
        <head>
          <meta charset="utf-8">
          <style>
            body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; background-color: #f1f5f9; margin: 0; padding: 28px 12px; color: #1e293b; }}
            .container {{ max-width: 500px; margin: 0 auto; background: #ffffff; border-radius: 16px; border: 1px solid #e2e8f0; overflow: hidden; box-shadow: 0 10px 15px -3px rgba(0, 0, 0, 0.05); }}
            .header {{ background: linear-gradient(135deg, #1e3a8a 0%, #2563eb 100%); padding: 32px 24px; text-align: center; color: #ffffff; }}
            .header h1 {{ margin: 0; font-size: 26px; font-weight: 800; letter-spacing: 1px; }}
            .header p {{ margin: 6px 0 0; font-size: 13px; opacity: 0.9; }}
            .content {{ padding: 32px 28px; }}
            .greeting {{ font-size: 16px; font-weight: 700; margin-bottom: 12px; color: #0f172a; }}
            .desc {{ font-size: 14px; line-height: 1.6; color: #475569; margin-bottom: 20px; }}
            .otp-box {{ background: #eff6ff; border: 2px dashed #93c5fd; border-radius: 14px; padding: 22px; text-align: center; margin: 24px 0; }}
            .otp-label {{ font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 1.5px; color: #3b82f6; margin-bottom: 8px; }}
            .otp-code {{ font-size: 38px; font-weight: 800; letter-spacing: 10px; color: #1d4ed8; font-family: 'Courier New', monospace; }}
            .otp-expiry {{ font-size: 12px; font-weight: 500; color: #64748b; margin-top: 8px; }}
            .notice {{ font-size: 12px; line-height: 1.5; color: #64748b; border-top: 1px solid #f1f5f9; padding-top: 20px; margin-top: 24px; }}
            .footer {{ text-align: center; font-size: 11px; color: #94a3b8; padding: 18px 24px; background: #f8fafc; border-top: 1px solid #e2e8f0; }}
          </style>
        </head>
        <body>
          <div class="container">
            <div class="header">
              <h1>{company_name}</h1>
              <p>Enterprise Management Portal</p>
            </div>
            <div class="content">
              <div class="greeting">Hello {user_display},</div>
              <div class="desc">
                We received a request to reset your password for {company_name}. Please use the verification code below to verify your identity:
              </div>
              <div class="otp-box">
                <div class="otp-label">Password Reset OTP</div>
                <div class="otp-code">{otp_code}</div>
                <div class="otp-expiry">This code is valid for 15 minutes</div>
              </div>
              <div class="notice">
                <strong>Important:</strong> Please do not share this code with anyone. If you didn't ask to reset your password, you can safely ignore this message or contact {sender_name}{support_contact}.
              </div>
            </div>
            <div class="footer">
              &copy; 2026 {company_name}. Powered by Foyer Technology.
            </div>
          </div>
        </body>
        </html>
        """

        try:
            from services.system_email_service import send_system_email
            email_sent, email_log = send_system_email(
                to_emails=[user_email],
                subject=subject,
                body=text_body,
                html_body=html_body,
                setup=system_setup,
                from_email=from_email
            )
            if not email_sent:
                logger.warning(f"send_system_email returned False: {email_log}")
            else:
                logger.info(f"OTP verification email successfully sent from {from_email} to {user_email}")
        except Exception as mail_err:
            logger.error(f"Error sending forgot password OTP email: {mail_err}", exc_info=True)

        return Response({
            'success': True,
            'message': f'A verification code has been sent to {user_email}',
            'email': user_email,
            'masked_email': masked_email,
            'username': user.username
        }, status=status.HTTP_200_OK)


class ForgotPasswordVerifyOTPView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get_authenticate_header(self, request):
        return 'Bearer'

    @extend_schema(request=ForgotPasswordVerifyOTPSerializer, responses={200: OpenApiTypes.OBJECT})
    def post(self, request, *args, **kwargs):
        serializer = ForgotPasswordVerifyOTPSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        identifier = str(serializer.validated_data.get('email', '')).strip()
        otp = str(serializer.validated_data.get('otp', '')).strip()

        user = User.objects.filter(
            Q(email__iexact=identifier) | Q(username__iexact=identifier),
            is_active=True,
            deleted=False
        ).first()

        if not user:
            return Response({'success': False, 'message': 'Account not found.'}, status=status.HTTP_404_NOT_FOUND)

        otp_record = PasswordResetOTP.objects.filter(
            user=user,
            is_used=False
        ).order_by('-created_at').first()

        if not otp_record:
            return Response({
                'success': False,
                'message': 'No active OTP request found. Please click "Send OTP" first.'
            }, status=status.HTTP_400_BAD_REQUEST)

        if otp_record.is_expired():
            otp_record.is_used = True
            otp_record.save()
            return Response({
                'success': False,
                'message': 'This OTP code has expired. Please request a new OTP.'
            }, status=status.HTTP_400_BAD_REQUEST)

        if otp_record.attempts >= 5:
            otp_record.is_used = True
            otp_record.save()
            return Response({
                'success': False,
                'message': 'Too many incorrect attempts. Please request a new OTP.'
            }, status=status.HTTP_400_BAD_REQUEST)

        if otp_record.otp_code != otp:
            otp_record.attempts += 1
            otp_record.save()
            remaining = 5 - otp_record.attempts
            return Response({
                'success': False,
                'message': f'Incorrect OTP code. {remaining} attempt(s) remaining.' if remaining > 0 else 'Invalid OTP. Maximum attempts reached.'
            }, status=status.HTTP_400_BAD_REQUEST)

        # OTP valid! Issue secure reset token
        reset_token = secrets.token_urlsafe(48)
        otp_record.reset_token = reset_token
        otp_record.save()

        return Response({
            'success': True,
            'message': 'OTP code verified successfully!',
            'reset_token': reset_token
        }, status=status.HTTP_200_OK)


class ForgotPasswordResetView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get_authenticate_header(self, request):
        return 'Bearer'

    @extend_schema(request=ForgotPasswordResetSerializer, responses={200: OpenApiTypes.OBJECT})
    def post(self, request, *args, **kwargs):
        serializer = ForgotPasswordResetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        identifier = str(serializer.validated_data.get('email', '')).strip()
        otp = str(serializer.validated_data.get('otp', '')).strip()
        reset_token = str(serializer.validated_data.get('reset_token', '')).strip()
        new_password = serializer.validated_data.get('new_password', '')
        confirm_password = serializer.validated_data.get('confirm_password', '')

        if not new_password:
            return Response({'success': False, 'message': 'New password is required.'}, status=status.HTTP_400_BAD_REQUEST)

        if len(new_password) < 6:
            return Response({'success': False, 'message': 'Password must be at least 6 characters long.'}, status=status.HTTP_400_BAD_REQUEST)

        if confirm_password and new_password != confirm_password:
            return Response({'success': False, 'message': 'New password and confirm password do not match.'}, status=status.HTTP_400_BAD_REQUEST)

        otp_record = None

        if reset_token:
            otp_record = PasswordResetOTP.objects.filter(
                reset_token=reset_token,
                is_used=False
            ).first()
            if not otp_record or otp_record.is_expired():
                return Response({
                    'success': False,
                    'message': 'Verification session expired or invalid. Please generate a new OTP.'
                }, status=status.HTTP_400_BAD_REQUEST)
        elif identifier and otp:
            user = User.objects.filter(
                Q(email__iexact=identifier) | Q(username__iexact=identifier),
                is_active=True,
                deleted=False
            ).first()
            if not user:
                return Response({'success': False, 'message': 'Account not found.'}, status=status.HTTP_404_NOT_FOUND)

            otp_record = PasswordResetOTP.objects.filter(
                user=user,
                is_used=False
            ).order_by('-created_at').first()

            if not otp_record or otp_record.is_expired() or otp_record.otp_code != otp:
                return Response({
                    'success': False,
                    'message': 'Invalid or expired OTP code. Please verify again.'
                }, status=status.HTTP_400_BAD_REQUEST)
        else:
            return Response({
                'success': False,
                'message': 'Verification session token or OTP is required to reset password.'
            }, status=status.HTTP_400_BAD_REQUEST)

        # Update user password
        user = otp_record.user
        user.set_password(new_password)
        user.password_update_date = timezone.now().date()
        user.save()

        # Mark OTP as used
        otp_record.is_used = True
        otp_record.save()
        PasswordResetOTP.objects.filter(user=user, is_used=False).update(is_used=True)

        return Response({
            'success': True,
            'message': 'Your password has been successfully updated. You can now login with your new password.',
            'username': user.username
        }, status=status.HTTP_200_OK)


class PublicKeyView(APIView):
    """
    Returns the server's RSA public key (PEM format) for client-side password encryption.
    """
    permission_classes = [AllowAny]
    authentication_classes = []

    def get_authenticate_header(self, request):
        return 'Bearer'

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request, *args, **kwargs):
        from services.rsa_crypto_service import get_public_key_pem
        public_key_pem = get_public_key_pem()
        return Response({
            'success': True,
            'public_key': public_key_pem
        }, status=status.HTTP_200_OK)


