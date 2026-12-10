from django.db import models
from django.conf import settings

class NotificationEvent(models.Model):
    event_code = models.CharField(max_length=100,unique=True)
    event_name = models.CharField(max_length=200)
    app_name = models.CharField(max_length=100)
    model_name = models.CharField(max_length=100)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.event_name} ({self.event_code})"


class NotificationWorkflow(models.Model):
    event = models.ForeignKey(NotificationEvent,on_delete=models.CASCADE,related_name="workflows")
    workflow_name = models.CharField(max_length=200)
    workflow_type = models.CharField(
        max_length=20, 
        choices=[('NOTIFICATION', 'Notification Only'), ('APPROVAL', 'Approval Request')], 
        default='NOTIFICATION'
    )
    is_active = models.BooleanField(default=True)
    priority = models.PositiveIntegerField(default=1)
    stop_after_match = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.workflow_name


class NotificationCondition(models.Model):
    workflow = models.ForeignKey(NotificationWorkflow,on_delete=models.CASCADE,related_name="conditions")
    field_name = models.CharField(max_length=100)
    operator = models.CharField(max_length=20)
    value = models.CharField(max_length=200)
    logical_operator = models.CharField(max_length=5,default="AND")
    display_order = models.PositiveIntegerField(default=1)

    def __str__(self):
        return f"{self.field_name} {self.operator} {self.value}"


class NotificationRecipient(models.Model):
    workflow = models.ForeignKey(NotificationWorkflow,on_delete=models.CASCADE,related_name="recipients")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True)
    recipient_type = models.CharField(max_length=5,choices=(("TO", "TO"),("CC", "CC"),("BCC", "BCC"),),default="TO")
    step_number = models.PositiveIntegerField(default=1)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.recipient_type}: {self.user.email}"


class NotificationTemplate(models.Model):
    workflow = models.OneToOneField(NotificationWorkflow,on_delete=models.CASCADE,related_name="template")
    subject = models.CharField(max_length=300)
    template_file = models.TextField()
    html_enabled = models.BooleanField(default=True)

    def __str__(self):
        return f"Template for {self.workflow.workflow_name}"


class NotificationLog(models.Model):
    log_code = models.CharField(max_length=50, blank=True, null=True, db_index=True)
    workflow = models.ForeignKey(NotificationWorkflow, on_delete=models.SET_NULL, null=True)
    recipient = models.EmailField()
    subject = models.CharField(max_length=300)
    status = models.CharField(max_length=20)
    error_message = models.TextField(blank=True)
    sent_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if not self.log_code:
            try:
                from adminapp.document_numbering import DocumentNumberService
                DocumentNumberService.assign_document_number(self, field_name="log_code")
            except Exception as e:
                import logging
                logging.getLogger(__name__).warning("Failed to auto-generate log_code via DocumentNumberService: %s", e)

        super().save(*args, **kwargs)

        if not self.log_code and self.id:
            self.log_code = f"LOG-{self.id:04d}"
            NotificationLog.objects.filter(pk=self.pk).update(log_code=self.log_code)

    def __str__(self):
        return f"{self.log_code or self.id} - {self.recipient} - {self.subject} ({self.status})"


class WorkflowField(models.Model):
    event = models.ForeignKey(NotificationEvent, on_delete=models.CASCADE, related_name="fields")
    field_name = models.CharField(max_length=100)
    operator_choices = models.JSONField(default=list)
    display_name = models.CharField(max_length=200)
    field_type = models.CharField(max_length=50)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['event', 'field_name'], name='unique_event_field')
        ]
        indexes = [
            models.Index(fields=['event', 'is_active'], name='idx_event_active')
        ]

    def __str__(self):
        return f"{self.event.event_code} - {self.display_name} ({self.field_name})"
