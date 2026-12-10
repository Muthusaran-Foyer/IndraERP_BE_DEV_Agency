import uuid
from django.db import models
from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.contrib.contenttypes.fields import GenericForeignKey
from .workflow import NotificationWorkflow

class ApprovalRequest(models.Model):
    STATUS_CHOICES = [
        ('PENDING', 'PENDING'),
        ('APPROVED', 'APPROVED'),
        ('REJECTED', 'REJECTED'),
        ('CANCELLED', 'CANCELLED'),
    ]
    workflow = models.ForeignKey(NotificationWorkflow, on_delete=models.CASCADE, related_name="approval_requests")
    
    # Generic relation to match any of the target agencyapp models
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.PositiveIntegerField()
    content_object = GenericForeignKey('content_type', 'object_id')
    
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='PENDING')
    current_step = models.PositiveIntegerField(default=1)
    secure_token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'approval_requests'
        indexes = [
            models.Index(fields=['content_type', 'object_id', 'status']),
            models.Index(fields=['secure_token']),
        ]

    def __str__(self):
        return f"{self.workflow.workflow_name} - Request #{self.id} ({self.status})"

class ApprovalHistory(models.Model):
    request = models.ForeignKey(ApprovalRequest, on_delete=models.CASCADE, related_name="history")
    approver = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="approval_actions")
    step_number = models.PositiveIntegerField()
    action = models.CharField(max_length=20, choices=[('APPROVED', 'APPROVED'), ('REJECTED', 'REJECTED')])
    comments = models.TextField(blank=True, null=True)
    actioned_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'approval_history'
        ordering = ['-actioned_at']

    def __str__(self):
        return f"Request #{self.request.id} - Step {self.step_number} by {self.approver.email} ({self.action})"
