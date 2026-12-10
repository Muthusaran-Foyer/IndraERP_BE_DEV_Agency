#=================================Notes=================================================================#
# Industry Comparison
# Feature	                                 multipart/form-data	                    Base64
# File size overhead	                        ✅ None	                           ❌ ~33% larger
# Network bandwidth	                            ✅ Efficient	                       ❌ Higher
# RAM usage	                                    ✅ Low (streaming)                  ❌ High
# CPU usage	                                    ✅ Low	                           ❌ Higher (encode/decode)
# Supports 100 MB+ uploads	                    ✅ Yes	                           ⚠️ Risky
# Video uploads	                                ✅ Excellent	                       ❌ Poor
# Image uploads	                                ✅ Excellent	                       ⚠️ Only for small images
# Browser support	                            ✅ Native	                       ⚠️ Manual encoding
# Django DRF support	                        ✅ Native (request.FILES)	       ⚠️ Manual decoding
# AWS S3 / Azure / GCS compatibility	        ✅ Direct	                       ❌ Decode first
# Enterprise ERP suitability	                ⭐⭐⭐⭐⭐	                     ⭐⭐☆☆☆
#=========================================================================================================#

import uuid
from django.db import models
from django.conf import settings

class MediaAsset(models.Model):
    MEDIA_TYPES = [
        ('IMAGE', 'IMAGE'),
        ('VIDEO', 'VIDEO'),
        ('DOCUMENT', 'DOCUMENT'),
        ('AUDIO', 'AUDIO'),
    ]

    STATUS_CHOICES = [
        ('ACTIVE', 'ACTIVE'),
        ('INACTIVE', 'INACTIVE'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    media_type = models.CharField(max_length=20, choices=MEDIA_TYPES)
    category = models.CharField(max_length=100)
    file_type = models.CharField(max_length=100)
    original_name = models.CharField(max_length=255)
    stored_name = models.CharField(max_length=255)
    file = models.FileField(upload_to="uploads/%Y/%m/%d/")
    thumbnail = models.ImageField(upload_to="thumbnails/", blank=True, null=True)
    mime_type = models.CharField(max_length=100)
    extension = models.CharField(max_length=30)
    size = models.BigIntegerField()
    width = models.IntegerField(null=True, blank=True)
    height = models.IntegerField(null=True, blank=True)
    duration = models.FloatField(null=True, blank=True)
    url = models.TextField(blank=True)
    description = models.TextField(blank=True)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='uploaded_assets')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_deleted = models.BooleanField(default=False)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='ACTIVE')

    class Meta:
        db_table = 'media_assets'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['media_type']),
            models.Index(fields=['category']),
            models.Index(fields=['status']),
            models.Index(fields=['is_deleted']),
        ]

    def __str__(self):
        return f"{self.original_name} ({self.media_type})"

    def save(self, *args, **kwargs):
        # Automatically populate url if it's empty and we have a file saved
        if self.file and not self.url:
            self.url = self.file.url
        super().save(*args, **kwargs)
