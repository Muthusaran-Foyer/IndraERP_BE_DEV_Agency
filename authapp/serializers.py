from django.contrib.auth import authenticate, get_user_model
from rest_framework import serializers
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from drf_spectacular.utils import extend_schema_field
from drf_spectacular.types import OpenApiTypes

from .models import Role, Menu, RolePermission

User = get_user_model()


class RoleMiniSerializer(serializers.ModelSerializer):
    class Meta:
        model = Role
        fields = ('id', 'name', 'code')


class UserSerializer(serializers.ModelSerializer):
    permissions = serializers.SerializerMethodField()
    permission_tree = serializers.SerializerMethodField()
    role_detail = RoleMiniSerializer(source='role', read_only=True)

    class Meta:
        model = User
        fields = [
            'id', 'username', 'password', 'email', 'display_name', 'first_name',
            'last_name', 'designation', 'user_phone', 'is_active', 'is_staff', 'is_superuser', 'role', 'role_detail', 
            'permissions', 'permission_tree', 'user_code', 'organization_id', 'password_update_date',
            'user_street', 'user_city', 'user_state', 'user_zip', 'user_country', 'user_mobile',
            'user_fax', 'user_remarks', 'mac_address', 'mac_authentication', 'machine_name',
            'ipaddress', 'salesperson', 'com_key', 'user_module', 'user_appmode', 'user_theme', 'user_notification_tone', 'created_by', 'created_date',
            'last_updated_by', 'last_updated_date', 'deleted_by', 'deleted_date', 'deleted'
        ]
        extra_kwargs = {
            'password': {'write_only': True},
            'role': {'required': False},
            'user_code': {'required': False, 'allow_blank': True, 'allow_null': True}
        }

    @extend_schema_field(serializers.ListField(child=serializers.CharField()))
    def get_permissions(self, obj):
        from .services import PermissionService
        return PermissionService.get_user_permissions(obj)

    @extend_schema_field(OpenApiTypes.OBJECT)
    def get_permission_tree(self, obj):
        request = self.context.get('request')
        if self.context.get('include_permission_tree') or (request and request.query_params.get('include_permission_tree') == 'true'):
            from .services import get_menu_tree
            return get_menu_tree(user=obj)
        return None

    def create(self, validated_data):
        password = validated_data.pop('password', None)
        user = User(**validated_data)
        if password:
            user.set_password(password)
        user.save()
        return user

    def update(self, instance, validated_data):
        password = validated_data.pop('password', None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        if password:
            instance.set_password(password)
        instance.save()
        return instance



class LoginSerializer(serializers.Serializer):
    username = serializers.CharField(write_only=True)
    password = serializers.CharField(write_only=True, required=False, allow_blank=True, default='', style={'input_type': 'password'})
    encrypted_password = serializers.CharField(write_only=True, required=False, allow_blank=True, default='')

    def validate(self, attrs):
        username = attrs.get('username')
        encrypted_password = attrs.get('encrypted_password')
        password = attrs.get('password')

        if encrypted_password:
            from services.rsa_crypto_service import decrypt_password
            decrypted = decrypt_password(encrypted_password)
            if not decrypted:
                raise AuthenticationFailed('Could not decrypt password payload. Please retry.')
            password = decrypted

        if username and password:
            user = authenticate(request=self.context.get('request'), username=username, password=password)
            if not user:
                raise AuthenticationFailed('Invalid username or password.')
            if not user.is_active:
                raise AuthenticationFailed('User account is disabled.')
        else:
            raise serializers.ValidationError('Must include "username" and "password".')

        attrs['user'] = user
        return attrs


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField()

    def validate(self, attrs):
        return attrs

    def save(self, **kwargs):
        refresh_token = self.validated_data.get('refresh')
        try:
            token = RefreshToken(refresh_token)
            token.blacklist()
        except TokenError as e:
            raise serializers.ValidationError({'refresh': 'Invalid or expired refresh token'})





class RoleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Role
        fields = ('id', 'name', 'code', 'description', 'is_active', 'created_at', 'updated_at')
        read_only_fields = ('created_at', 'updated_at')
        extra_kwargs = {'code': {'required': False, 'allow_blank': True}}


class MenuSerializer(serializers.ModelSerializer):
    children = serializers.SerializerMethodField()
    permissions = serializers.SerializerMethodField()

    class Meta:
        model = Menu
        fields = (
            'id', 'name', 'code', 'parent', 'menu_type', 'icon', 'route',
            'display_order', 'description', 'is_active', 'created_at', 'updated_at', 'children', 'permissions'
        )
        read_only_fields = ('created_at', 'updated_at')
        extra_kwargs = {'code': {'required': False, 'allow_blank': True}}

    @extend_schema_field(serializers.ListField(child=serializers.DictField()))
    def get_children(self, obj):
        active_children = obj.children.filter(is_active=True).order_by('display_order', 'id')
        return MenuSerializer(active_children, many=True, context=self.context).data

    @extend_schema_field(OpenApiTypes.OBJECT)
    def get_permissions(self, obj):
        if obj.menu_type != 'form':
            return None
        
        user = self.context.get('request').user if self.context.get('request') else None
        role = self.context.get('role')
        
        from .services import PermissionService
        user_perms = set()
        if user and user.is_authenticated:
            if user.is_superuser:
                user_perms = {f"{obj.code}.{a}" for a in ['view', 'create', 'edit', 'delete', 'export']}
            else:
                user_perms = set(PermissionService.get_user_permissions(user))
        elif role:
            user_perms = set(PermissionService.get_role_permissions(role))

        return {
            'view': f"{obj.code}.view" in user_perms,
            'create': f"{obj.code}.create" in user_perms,
            'edit': f"{obj.code}.edit" in user_perms,
            'delete': f"{obj.code}.delete" in user_perms,
            'export': f"{obj.code}.export" in user_perms,
        }


class RolePermissionSerializer(serializers.ModelSerializer):
    role_code = serializers.CharField(source='role.code', read_only=True)

    class Meta:
        model = RolePermission
        fields = ('id', 'role', 'role_code', 'permission_codes', 'created_at', 'updated_at')
        read_only_fields = ('created_at', 'updated_at')


class ForgotPasswordRequestOTPSerializer(serializers.Serializer):
    email = serializers.CharField(required=True, help_text="Email address or username of the registered user")


class ForgotPasswordVerifyOTPSerializer(serializers.Serializer):
    email = serializers.CharField(required=True, help_text="Email address or username")
    otp = serializers.CharField(required=True, max_length=6, min_length=4, help_text="6-digit OTP code")


class ForgotPasswordResetSerializer(serializers.Serializer):
    email = serializers.CharField(required=False, allow_blank=True, default='')
    otp = serializers.CharField(required=False, allow_blank=True, default='')
    reset_token = serializers.CharField(required=False, allow_blank=True, default='')
    new_password = serializers.CharField(required=False, allow_blank=True, default='', write_only=True)
    confirm_password = serializers.CharField(required=False, allow_blank=True, default='', write_only=True)
    encrypted_new_password = serializers.CharField(required=False, allow_blank=True, default='', write_only=True)
    encrypted_confirm_password = serializers.CharField(required=False, allow_blank=True, default='', write_only=True)

    def validate(self, attrs):
        enc_new = attrs.get('encrypted_new_password')
        enc_conf = attrs.get('encrypted_confirm_password')

        if enc_new:
            from services.rsa_crypto_service import decrypt_password
            dec = decrypt_password(enc_new)
            if not dec:
                raise serializers.ValidationError({'encrypted_new_password': 'Could not decrypt new password payload.'})
            attrs['new_password'] = dec

        if enc_conf:
            from services.rsa_crypto_service import decrypt_password
            dec_conf = decrypt_password(enc_conf)
            if not dec_conf:
                raise serializers.ValidationError({'encrypted_confirm_password': 'Could not decrypt confirm password payload.'})
            attrs['confirm_password'] = dec_conf

        if not attrs.get('new_password'):
            raise serializers.ValidationError({'new_password': 'New password is required.'})

        return attrs


