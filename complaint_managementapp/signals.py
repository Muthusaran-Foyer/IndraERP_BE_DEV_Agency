from django.db.models.signals import pre_save, post_save
from django.dispatch import receiver
from .models import Complaint, ComplaintHistory

@receiver(pre_save, sender=Complaint)
def complaint_pre_save(sender, instance, **kwargs):
    if instance.pk:
        try:
            old_instance = Complaint.all_objects.get(pk=instance.pk)
            instance._old_status = old_instance.status
        except Complaint.DoesNotExist:
            instance._old_status = None
    else:
        instance._old_status = None

@receiver(post_save, sender=Complaint)
def complaint_post_save(sender, instance, created, **kwargs):
    old_status = getattr(instance, '_old_status', None)
    new_status = instance.status
    
    if created:
        ComplaintHistory.objects.create(
            complaint=instance,
            old_status=None,
            new_status=new_status,
            comments=getattr(instance, '_comments', "Complaint registered"),
            updated_by=getattr(instance, '_updated_by', instance.created_by)
        )
    elif old_status != new_status:
        ComplaintHistory.objects.create(
            complaint=instance,
            old_status=old_status,
            new_status=new_status,
            comments=getattr(instance, '_comments', f"Status changed from {old_status} to {new_status}"),
            updated_by=getattr(instance, '_updated_by', instance.updated_by)
        )
