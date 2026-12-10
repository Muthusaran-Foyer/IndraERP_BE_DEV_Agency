import os
from django.db.models.signals import post_delete
from django.dispatch import receiver
from mediaapp.models import MediaAsset

@receiver(post_delete, sender=MediaAsset)
def auto_delete_file_on_delete(sender, instance, **kwargs):
    """
    Deletes physical file from filesystem
    when corresponding MediaAsset object is deleted permanently.
    """
    if instance.file:
        try:
            if os.path.isfile(instance.file.path):
                os.remove(instance.file.path)
        except Exception:
            pass
                
    if instance.thumbnail:
        try:
            if os.path.isfile(instance.thumbnail.path):
                os.remove(instance.thumbnail.path)
        except Exception:
            pass
