from django.db import models
from django.conf import settings
import datetime
from django.utils import timezone

class Task(models.Model):
    PRIORITY_CHOICES = (
        ('LOW', 'Low'),
        ('MEDIUM', 'Medium'),
        ('HIGH', 'High'),
        ('CRITICAL', 'Critical'),
    )

    STATUS_CHOICES = (
        ('TO_DO', 'To Do'),
        ('IN_PROGRESS', 'In Progress'),
        ('COMPLETED', 'Completed'),
        ('CANCELLED', 'Cancelled'),
    )

    task_number = models.CharField(max_length=50, unique=True, db_index=True)
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    priority = models.CharField(max_length=20, choices=PRIORITY_CHOICES, default='MEDIUM', db_index=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='TO_DO', db_index=True)
    
    start_date = models.DateField(null=True, blank=True, db_index=True)
    due_date = models.DateField(null=True, blank=True, db_index=True)
    completion_date = models.DateField(null=True, blank=True, db_index=True)
    
    estimated_hours = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    remarks = models.TextField(blank=True, null=True)
    is_active = models.BooleanField(default=True, db_index=True)

    # Combined Assignment fields (integrated from TaskAssignment into Task)
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='tasks_assigned',
        db_index=True
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='tasks_assigned_by_user',
        db_index=True
    )
    assigned_date = models.DateTimeField(null=True, blank=True, db_index=True)

    # Standard audit fields
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='tasks_created')
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='tasks_updated')

    class Meta:
        db_table = 'tasks'
        ordering = ['-id']
        permissions = [
            ("full_access", "Can access full work management"),
        ]

    def save(self, *args, **kwargs):
        if not self.task_number:
            from adminapp.services import DocumentNumberService
            DocumentNumberService.assign_document_number(self, field_name="task_number")

            if not self.task_number:
                # Auto generate format: TASK-YYYYMMDD-XXXX
                today_str = datetime.date.today().strftime('%Y%m%d')
                prefix = f"TASK-{today_str}-"
                # Get max ID or match of today to increment
                last_task = Task.objects.filter(task_number__startswith=prefix).order_by('-id').first()
                if last_task:
                    try:
                        last_num_str = last_task.task_number.split('-')[-1]
                        next_num = int(last_num_str) + 1
                    except (ValueError, IndexError):
                        next_num = 1
                else:
                    next_num = 1
                self.task_number = f"{prefix}{next_num:04d}"
        
        # Automatically set completion_date if status becomes COMPLETED
        if self.status == 'COMPLETED' and not self.completion_date:
            self.completion_date = datetime.date.today()
        elif self.status != 'COMPLETED':
            self.completion_date = None

        if self.assigned_to and not self.assigned_date:
            self.assigned_date = timezone.now()

        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.task_number} - {self.title}"


class TaskReminder(models.Model):
    REMINDER_TYPE_CHOICES = (
        ('IN_APP', 'In-App'),
        ('EMAIL', 'Email'),
    )

    STATUS_CHOICES = (
        ('PENDING', 'Pending'),
        ('SENT', 'Sent'),
    )

    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name='reminders')
    reminder_date_time = models.DateTimeField(db_index=True)
    reminder_type = models.CharField(max_length=20, choices=REMINDER_TYPE_CHOICES, default='IN_APP', db_index=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='PENDING', db_index=True)

    # Standard audit fields
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='reminders_created')
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='reminders_updated')

    class Meta:
        db_table = 'task_reminders'
        ordering = ['-reminder_date_time']

    def __str__(self):
        return f"Reminder for {self.task.task_number} at {self.reminder_date_time}"


class TaskComment(models.Model):
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name='comments')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='task_comments')
    comment = models.TextField()

    # Standard audit fields
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='comments_created')
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='comments_updated')

    class Meta:
        db_table = 'task_comments'
        ordering = ['created_at']

    def __str__(self):
        return f"Comment by {self.user.username} on {self.task.task_number}"


class TaskAttachment(models.Model):
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name='attachments')
    file = models.FileField(upload_to='task_attachments/')
    file_name = models.CharField(max_length=255)
    file_size = models.IntegerField(null=True, blank=True)
    content_type = models.CharField(max_length=100, blank=True, null=True)

    # Standard audit fields
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='attachments_created')
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='attachments_updated')

    class Meta:
        db_table = 'task_attachments'
        ordering = ['-id']

    def __str__(self):
        return self.file_name


class AuditLog(models.Model):
    ACTION_CHOICES = (
        ('CREATE', 'Create'),
        ('UPDATE', 'Update'),
        ('DELETE', 'Delete'),
        ('SOFT_DELETE', 'Soft Delete'),
    )

    action = models.CharField(max_length=20, choices=ACTION_CHOICES, db_index=True)
    module_name = models.CharField(max_length=100, db_index=True)
    model_name = models.CharField(max_length=100, db_index=True)
    object_id = models.CharField(max_length=100, db_index=True)
    object_repr = models.CharField(max_length=255, blank=True, null=True)
    changes = models.JSONField(blank=True, null=True, help_text="Stores field-level changes: {field: {old: val, new: val}}")
    description = models.TextField(blank=True, null=True)

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='audit_logs', db_index=True)
    user_ip = models.CharField(max_length=50, blank=True, null=True)
    timestamp = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = 'audit_logs'
        ordering = ['-timestamp']

    def __str__(self):
        user_str = self.user.username if self.user else 'System/Anonymous'
        return f"[{self.action}] {self.model_name}#{self.object_id} by {user_str} at {self.timestamp}"


class LookupGroup(models.Model):
    code = models.CharField(max_length=100, unique=True, db_index=True, help_text="Unique uppercase system group code (e.g., TASK_STATUS)")
    name = models.CharField(max_length=255, help_text="Friendly display name of the lookup group")
    description = models.TextField(blank=True, null=True, help_text="Detailed description of what this lookup group configures")
    is_system = models.BooleanField(default=False, help_text="Flag indicating if this group is system-defined and protected from user deletion")
    is_active = models.BooleanField(default=True, db_index=True, help_text="Flag indicating if this lookup group is available for system use")

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='lookup_groups_created')
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='lookup_groups_updated')

    class Meta:
        db_table = 'lookup_groups'
        ordering = ['code']

    def __str__(self):
        return f"{self.code} - {self.name}"

    def save(self, *args, **kwargs):
        if not self.code:
            from adminapp.services import DocumentNumberService
            DocumentNumberService.assign_document_number(self, field_name="code")
            if not self.code:
                last_group = LookupGroup.objects.all().order_by('-id').first()
                next_id = (last_group.id + 1) if last_group else 1
                self.code = f"LGP{next_id:04d}"
        super().save(*args, **kwargs)

class LookupValue(models.Model):
    group = models.ForeignKey(LookupGroup, on_delete=models.CASCADE, related_name='values', help_text="The parent lookup group this value belongs to")
    code = models.CharField(max_length=100, db_index=True, help_text="Unique lookup value code within the group (e.g., IN_PROGRESS)")
    value_display = models.CharField(max_length=255, help_text="The localized/readable display string of the lookup value")
    value_extra = models.JSONField(blank=True, null=True, help_text="Flexible field for adding metadata, styling properties, or extra configuration attributes")
    sort_order = models.IntegerField(default=0, help_text="Custom sorting index for rendering in UI components")
    is_active = models.BooleanField(default=True, db_index=True, help_text="Flag indicating if this specific lookup option is selectable")

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='lookup_values_created')
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='lookup_values_updated')

    class Meta:
        db_table = 'lookup_values'
        unique_together = ('group', 'code')
        ordering = ['group', 'sort_order', 'value_display']

    def __str__(self):
        return f"[{self.group.code}] {self.code} -> {self.value_display}"

    def save(self, *args, **kwargs):
        if not self.code:
            from adminapp.services import DocumentNumberService
            DocumentNumberService.assign_document_number(self, field_name="code")
            if not self.code:
                last_val = LookupValue.objects.filter(group=self.group).order_by('-id').first()
                next_id = (last_val.id + 1) if last_val else 1
                self.code = f"LVAL{next_id:04d}"
        super().save(*args, **kwargs)
