from django.db import models
from django.contrib.auth.models import AbstractUser
import datetime


class User(AbstractUser):
    """
    Extends Django's AbstractUser.

    Existing fields inherited from AbstractUser:
    - id
    - username
    - password
    - first_name
    - last_name
    - email
    - is_staff
    - is_active
    - is_superuser
    - last_login
    - date_joined
    """

    display_name = models.CharField(max_length=50, blank=True, null=True)
    organization_id = models.IntegerField(default=1)
    user_code = models.CharField(max_length=100, blank=True, null=True)
    designation = models.CharField(max_length=50,blank=True,default="")
    password_update_date = models.DateField(default=datetime.date.today)
    user_street = models.TextField(blank=True,null=True)
    user_city = models.CharField(max_length=50,blank=True,null=True)
    user_state = models.CharField(max_length=50,blank=True,null=True)
    user_zip = models.CharField(max_length=20,blank=True,null=True)
    user_country = models.CharField(max_length=50,blank=True,null=True)
    user_phone = models.CharField(max_length=20,blank=True,null=True)
    user_mobile = models.CharField(max_length=20,blank=True,null=True)
    user_fax = models.CharField(max_length=20,blank=True,null=True)
    user_remarks = models.CharField(max_length=500,blank=True,null=True)
    mac_address = models.CharField(max_length=300,blank=True,null=True)
    mac_authentication = models.BooleanField(default=False)
    machine_name = models.CharField(max_length=300,blank=True,null=True)
    ipaddress = models.CharField(max_length=50,blank=True,null=True)
    salesperson = models.TextField(blank=True,null=True)
    com_key = models.BigIntegerField(blank=True,null=True)
    user_module = models.CharField(max_length=100,blank=True,null=True)
    user_appmode = models.CharField(max_length=100,blank=True,null=True)
    user_theme = models.CharField(max_length=100,blank=True,null=True)
    user_notification_tone = models.CharField(max_length=50, default="chime", blank=True, null=True)
    created_by = models.BigIntegerField(blank=True,null=True)
    created_date = models.DateTimeField(blank=True,null=True)
    last_updated_by = models.BigIntegerField(blank=True,null=True)
    last_updated_date = models.DateTimeField(blank=True,null=True)
    deleted_by = models.BigIntegerField(blank=True,null=True)
    deleted_date = models.DateTimeField(blank=True,null=True)
    deleted = models.BooleanField(default=False)
    role = models.ForeignKey('Role', on_delete=models.SET_NULL, null=True, blank=True, related_name='users')

    class Meta:
        db_table = "auth_user"

    def __str__(self):
        return self.username

    def save(self, *args, **kwargs):
        if not self.user_code:
            from adminapp.services import DocumentNumberService
            DocumentNumberService.assign_document_number(self, field_name="user_code")
        super().save(*args, **kwargs)


class Role(models.Model):
    name = models.CharField(max_length=100)
    code = models.CharField(max_length=100, unique=True, db_index=True, blank=True)
    description = models.TextField(blank=True, null=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "roles"
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.code})"

    def save(self, *args, **kwargs):
        if not self.code:
            from adminapp.services import DocumentNumberService
            DocumentNumberService.assign_document_number(self, field_name="code")
        super().save(*args, **kwargs)


class Menu(models.Model):
    MENU_TYPE_CHOICES = (
        ("module", "Module"),
        ("submodule", "Sub Module"),
        ("form", "Form"),
    )

    name = models.CharField(max_length=100)
    code = models.CharField(max_length=100, unique=True, db_index=True, blank=True)
    parent = models.ForeignKey("self",null=True,blank=True,on_delete=models.CASCADE,related_name="children")
    menu_type = models.CharField(max_length=50, choices=MENU_TYPE_CHOICES)
    
    icon = models.CharField(max_length=100, blank=True, null=True)
    route = models.CharField(max_length=255, blank=True, null=True)
    display_order = models.PositiveIntegerField(default=0)
    description = models.TextField(blank=True, null=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "menus"
        ordering = ["display_order", "id"]

    def __str__(self):
        return f"{self.name} ({self.code})"

    def save(self, *args, **kwargs):
        if not self.code:
            from adminapp.services import DocumentNumberService
            DocumentNumberService.assign_document_number(self, field_name="code")
        super().save(*args, **kwargs)


class RolePermission(models.Model):
    role = models.OneToOneField(Role, on_delete=models.CASCADE, related_name="permissions")
    permission_codes = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "role_permissions"

    def __str__(self):
        return f"Role: {self.role.code} ({len(self.permission_codes)} permissions)"


class PasswordResetOTP(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='password_reset_otps')
    email = models.EmailField()
    otp_code = models.CharField(max_length=6)
    reset_token = models.CharField(max_length=128, blank=True, null=True, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    is_used = models.BooleanField(default=False)
    attempts = models.IntegerField(default=0)

    class Meta:
        db_table = "password_reset_otps"
        ordering = ["-created_at"]

    def __str__(self):
        return f"OTP for {self.email} ({self.otp_code}) - Used: {self.is_used}"

    def is_expired(self):
        from django.utils import timezone
        return timezone.now() > self.expires_at