import logging
from celery import shared_task
from django.utils import timezone

logger = logging.getLogger(__name__)


@shared_task(name='notificationapp.tasks.trigger_reminder_task')
def trigger_reminder_task(reminder_id):
    """
    Celery ETA task that triggers dispatch for a specific scheduled reminder.
    """
    logger.info(f"Executing scheduled Celery task trigger_reminder_task for Reminder #{reminder_id}")
    from .services.reminder_service import ReminderService
    success = ReminderService.dispatch_reminder(reminder_id)
    return {"reminder_id": reminder_id, "success": success}


@shared_task(name='notificationapp.tasks.scan_due_reminders_task')
def scan_due_reminders_task():
    """
    Periodic backup Celery task (e.g. running every 1 minute via Celery Beat)
    to scan for pending reminders whose scheduled_at timestamp has passed.
    Guarantees no reminder is lost if Celery worker or beat was offline.
    """
    from .models import Reminder
    from .services.reminder_service import ReminderService

    now = timezone.now()
    due_reminders = Reminder.objects.filter(
        status='PENDING',
        scheduled_at__lte=now
    ).order_by('scheduled_at')

    count = due_reminders.count()
    if count == 0:
        return {"processed_count": 0}

    logger.info(f"Found {count} overdue/pending reminders to process in scan_due_reminders_task.")
    processed = 0
    for reminder in due_reminders:
        try:
            success = ReminderService.dispatch_reminder(reminder.id)
            if success:
                processed += 1
        except Exception as e:
            logger.error(f"Error processing due reminder #{reminder.id}: {str(e)}")

    return {"found": count, "processed": processed}
