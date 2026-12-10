from django.db import models
from django.conf import settings

class Notification(models.Model):
    """
    Model representing real-time system notifications sent to users.
    """
    tenant_id = models.BigIntegerField(db_index=True, null=True, blank=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name='notifications')
    title = models.CharField(max_length=255)
    message = models.TextField()
    notification_type = models.CharField(max_length=50) # e.g. 'ENQUIRY_CREATED'
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'notifications'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.title} - {self.user.username}"
