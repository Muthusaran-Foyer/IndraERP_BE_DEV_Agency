import logging
from django.db.models.signals import post_save, post_delete
from django.dispatch import receiver
from django.core.cache import cache
from .models import (
    TblCompanyNotes, TblCompanyActivities, TblCompanyMail, TblCompanyHistory, TblMasterCompanydetails,
    TblProductCategory, TblProductgroup, TblProductMaster, TblStoredetails, TblStoremaster
)

logger = logging.getLogger(__name__)

@receiver(post_save, sender=TblCompanyNotes)
def log_company_note_history(sender, instance, created, **kwargs):
    try:
        if created:
            TblCompanyHistory.objects.create(
                com=instance.com,
                event_type='Note Created',
                event_summary=f"Note created: '{instance.subject or 'Untitled Note'}' ({instance.note_type})",
                event_details={
                    "note_id": instance.id,
                    "subject": instance.subject,
                    "note_type": instance.note_type,
                    "is_pinned": instance.is_pinned
                },
                related_model_name='TblCompanyNotes',
                related_object_id=str(instance.id),
                created_by=instance.created_by
            )
        elif not instance.deleted:
            TblCompanyHistory.objects.create(
                com=instance.com,
                event_type='Note Updated',
                event_summary=f"Note updated: '{instance.subject or 'Untitled Note'}'",
                event_details={
                    "note_id": instance.id,
                    "subject": instance.subject,
                    "note_type": instance.note_type,
                    "is_pinned": instance.is_pinned
                },
                related_model_name='TblCompanyNotes',
                related_object_id=str(instance.id),
                created_by=instance.last_updated_by or instance.created_by
            )
    except Exception as e:
        logger.error(f"Error creating company note history signal: {str(e)}")


@receiver(post_save, sender=TblCompanyActivities)
def log_company_activity_history(sender, instance, created, **kwargs):
    try:
        if created:
            event_type = 'Activity Scheduled'
            summary = f"Activity scheduled: [{instance.activity_type}] '{instance.title}'"
        elif instance.status == 'Completed':
            event_type = 'Activity Completed'
            summary = f"Activity completed: [{instance.activity_type}] '{instance.title}'"
        else:
            event_type = 'Activity Updated'
            summary = f"Activity updated: [{instance.activity_type}] '{instance.title}' ({instance.status})"

        TblCompanyHistory.objects.create(
            com=instance.com,
            event_type=event_type,
            event_summary=summary,
            event_details={
                "activity_id": instance.id,
                "title": instance.title,
                "activity_type": instance.activity_type,
                "status": instance.status,
                "priority": instance.priority,
                "due_date": str(instance.due_date) if instance.due_date else None
            },
            related_model_name='TblCompanyActivities',
            related_object_id=str(instance.id),
            created_by=instance.last_updated_by if not created else instance.created_by
        )
    except Exception as e:
        logger.error(f"Error creating company activity history signal: {str(e)}")


@receiver(post_save, sender=TblCompanyMail)
def log_company_mail_history(sender, instance, created, **kwargs):
    try:
        if created:
            event_type = 'Mail Sent' if instance.direction == 'Outbound' else 'Mail Received'
            summary = f"Email ({instance.direction}): '{instance.subject}' to {instance.recipient_email}"
            TblCompanyHistory.objects.create(
                com=instance.com,
                event_type=event_type,
                event_summary=summary,
                event_details={
                    "mail_id": instance.id,
                    "recipient_email": instance.recipient_email,
                    "subject": instance.subject,
                    "direction": instance.direction,
                    "status": instance.status
                },
                related_model_name='TblCompanyMail',
                related_object_id=str(instance.id),
                created_by=instance.created_by
            )
    except Exception as e:
        logger.error(f"Error creating company mail history signal: {str(e)}")


# ==============================================================================
# Model Signals for Automatic Cache Invalidation
# ==============================================================================

def invalidate_cache_patterns(*patterns):
    """
    Safely invalidates Redis / Django cache keys matching given patterns.
    Strips leading '*:' or '*' so django-redis correctly matches keys.
    """
    try:
        if hasattr(cache, 'delete_pattern'):
            for pattern in patterns:
                clean = pattern.lstrip("*:").lstrip("*")
                cache.delete_pattern(f"*{clean}")
        else:
            cache.clear()
    except Exception as e:
        logger.error(f"Error in signal cache invalidation: {str(e)}")


@receiver([post_save, post_delete], sender=TblProductgroup)
def invalidate_productgroup_cache(sender, instance, **kwargs):
    invalidate_cache_patterns("*tblproductgroup*", "*tblproductmaster*")


@receiver([post_save, post_delete], sender=TblProductCategory)
def invalidate_productcategory_cache(sender, instance, **kwargs):
    invalidate_cache_patterns("*tblproductcategory*", "*tblproductgroup*", "*tblproductmaster*")


@receiver([post_save, post_delete], sender=TblProductMaster)
def invalidate_productmaster_cache(sender, instance, **kwargs):
    invalidate_cache_patterns("*tblproductmaster*", "*tblstoredetails*")


@receiver([post_save, post_delete], sender=TblStoredetails)
def invalidate_storedetails_cache(sender, instance, **kwargs):
    invalidate_cache_patterns("*tblstoredetails*")


@receiver([post_save, post_delete], sender=TblStoremaster)
def invalidate_storemaster_cache(sender, instance, **kwargs):
    invalidate_cache_patterns("*tblstoremaster*", "*tblstoredetails*")

