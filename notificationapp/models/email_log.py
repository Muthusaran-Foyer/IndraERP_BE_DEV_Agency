from django.db import models

class EmailLog(models.Model):
    """
    Model representing logs of sent or attempted notification emails.
    """
    STATUS_CHOICES = [
        ('PENDING', 'Pending'),
        ('SENT', 'Sent'),
        ('FAILED', 'Failed'),
        ('DLQ', 'Dead Letter Queue'),
    ]

    tenant_id = models.BigIntegerField(db_index=True, null=True, blank=True)
    recipient = models.EmailField(max_length=255)
    subject = models.CharField(max_length=500)
    body = models.TextField()
    html_body = models.TextField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='PENDING')
    error_message = models.TextField(null=True, blank=True)
    retry_count = models.IntegerField(default=0)
    message_id = models.CharField(max_length=255, null=True, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'email_logs'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.recipient} - {self.subject} ({self.status})"
