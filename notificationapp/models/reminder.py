from django.db import models
from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.contrib.contenttypes.fields import GenericForeignKey


class Reminder(models.Model):
    """
    Model representing scheduled reminders across all ERP modules.
    Supports generic object references to attach reminders to any entity (Task, Store, Purchase, Complaint, etc.).
    """
    STATUS_CHOICES = [
        ('PENDING', 'Pending'),
        ('DISPATCHED', 'Dispatched'),
        ('COMPLETED', 'Completed'),
        ('CANCELLED', 'Cancelled'),
        ('FAILED', 'Failed'),
    ]

    DELIVERY_CHANNEL_CHOICES = [
        ('IN_APP', 'In-App Notification'),
        ('EMAIL', 'Email'),
        ('WEBSOCKET', 'WebSocket'),
        ('ALL', 'All Channels'),
    ]

    tenant_id = models.BigIntegerField(db_index=True, null=True, blank=True)
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    scheduled_at = models.DateTimeField(db_index=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='PENDING', db_index=True)
    delivery_channel = models.CharField(max_length=20, choices=DELIVERY_CHANNEL_CHOICES, default='ALL')
    
    target_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notification_reminders_received'
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='notification_reminders_created'
    )
    
    module_name = models.CharField(max_length=100, db_index=True, default='general')
    
    # Generic foreign key to support linking to any module entity
    content_type = models.ForeignKey(ContentType, on_delete=models.SET_NULL, null=True, blank=True)
    object_id = models.PositiveIntegerField(null=True, blank=True)
    content_object = GenericForeignKey('content_type', 'object_id')
    
    extra_data = models.JSONField(default=dict, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'reminders'
        ordering = ['-scheduled_at']

    def __str__(self):
        return f"Reminder '{self.title}' for User {self.target_user_id} at {self.scheduled_at} [{self.status}]"
