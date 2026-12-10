import logging
from datetime import datetime
from django.utils import timezone
from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

from ..models import Reminder, ReminderAuditLog, Notification

logger = logging.getLogger(__name__)


class ReminderService:
    """
    Centralized service for managing scheduled reminders across all ERP modules.
    Integrates with Celery for scheduled execution, Django Channels/Redis for real-time WebSocket delivery,
    and maintains audit logs for compliance.
    """

    @classmethod
    def create_reminder(
        cls,
        title: str,
        scheduled_at: datetime,
        target_user,
        created_by=None,
        description: str = "",
        module_name: str = "general",
        related_object=None,
        delivery_channel: str = "ALL",
        extra_data: dict = None,
        tenant_id: int = None
    ) -> Reminder:
        """
        Creates a scheduled reminder, records an audit log, and queues a Celery task with ETA.
        """
        if extra_data is None:
            extra_data = {}

        if timezone.is_naive(scheduled_at):
            scheduled_at = timezone.make_aware(scheduled_at, timezone.get_current_timezone())

        content_type = None
        object_id = None
        if related_object is not None:
            content_type = ContentType.objects.get_for_model(related_object)
            object_id = getattr(related_object, 'pk', None) or getattr(related_object, 'id', None)

        with transaction.atomic():
            reminder = Reminder.objects.create(
                tenant_id=tenant_id,
                title=title,
                description=description,
                scheduled_at=scheduled_at,
                status='PENDING',
                delivery_channel=delivery_channel,
                target_user=target_user,
                created_by=created_by,
                module_name=module_name,
                content_type=content_type,
                object_id=object_id,
                extra_data=extra_data
            )

            ReminderAuditLog.objects.create(
                reminder=reminder,
                action='CREATED',
                performed_by=created_by,
                details={
                    'title': title,
                    'scheduled_at': scheduled_at.isoformat(),
                    'module_name': module_name,
                    'delivery_channel': delivery_channel
                }
            )

        # Schedule Celery task asynchronously with ETA
        try:
            from ..tasks import trigger_reminder_task
            task_res = trigger_reminder_task.apply_async(
                args=[reminder.id],
                eta=scheduled_at
            )
            if task_res and task_res.id:
                reminder.extra_data['celery_task_id'] = task_res.id
                reminder.save(update_fields=['extra_data'])
        except Exception as e:
            logger.warning(f"Could not queue Celery task for reminder #{reminder.id}: {str(e)}")

        logger.info(f"Scheduled reminder #{reminder.id} '{reminder.title}' for user {target_user.id} at {scheduled_at}")
        return reminder

    @classmethod
    def cancel_reminder(cls, reminder_id: int, user=None, reason: str = "") -> bool:
        """
        Cancels a pending reminder, revokes its Celery task if present, and logs audit.
        """
        try:
            reminder = Reminder.objects.get(id=reminder_id)
        except Reminder.DoesNotExist:
            logger.error(f"Reminder #{reminder_id} not found for cancellation.")
            return False

        if reminder.status in ['COMPLETED', 'CANCELLED']:
            logger.warning(f"Reminder #{reminder_id} is already {reminder.status}.")
            return False

        with transaction.atomic():
            reminder.status = 'CANCELLED'
            reminder.save(update_fields=['status', 'updated_at'])

            ReminderAuditLog.objects.create(
                reminder=reminder,
                action='CANCELLED',
                performed_by=user,
                details={'reason': reason}
            )

        # Revoke Celery task if task ID was recorded
        task_id = reminder.extra_data.get('celery_task_id')
        if task_id:
            try:
                from core.celery import app as celery_app
                celery_app.control.revoke(task_id, terminate=True)
            except Exception as e:
                logger.warning(f"Failed to revoke Celery task {task_id} for reminder #{reminder_id}: {str(e)}")

        logger.info(f"Cancelled reminder #{reminder_id}")
        return True

    @classmethod
    def update_reminder(
        cls,
        reminder_id: int,
        new_scheduled_at: datetime = None,
        new_title: str = None,
        new_description: str = None,
        user=None
    ) -> Reminder:
        """
        Updates scheduled time, title, or description of a pending reminder and reschedules Celery task.
        """
        reminder = Reminder.objects.get(id=reminder_id)
        if reminder.status != 'PENDING':
            raise ValueError(f"Cannot update reminder #{reminder_id} with status '{reminder.status}'.")

        changes = {}
        if new_title and new_title != reminder.title:
            changes['title'] = {'old': reminder.title, 'new': new_title}
            reminder.title = new_title

        if new_description is not None and new_description != reminder.description:
            changes['description'] = {'old': reminder.description, 'new': new_description}
            reminder.description = new_description

        reschedule_task = False
        if new_scheduled_at:
            if timezone.is_naive(new_scheduled_at):
                new_scheduled_at = timezone.make_aware(new_scheduled_at, timezone.get_current_timezone())
            if new_scheduled_at != reminder.scheduled_at:
                changes['scheduled_at'] = {'old': reminder.scheduled_at.isoformat(), 'new': new_scheduled_at.isoformat()}
                reminder.scheduled_at = new_scheduled_at
                reschedule_task = True

        with transaction.atomic():
            reminder.save()
            ReminderAuditLog.objects.create(
                reminder=reminder,
                action='UPDATED',
                performed_by=user,
                details=changes
            )

        if reschedule_task:
            # Revoke old task
            old_task_id = reminder.extra_data.get('celery_task_id')
            if old_task_id:
                try:
                    from core.celery import app as celery_app
                    celery_app.control.revoke(old_task_id, terminate=True)
                except Exception as e:
                    logger.warning(f"Error revoking old task {old_task_id}: {str(e)}")

            # Queue new task
            try:
                from ..tasks import trigger_reminder_task
                task_res = trigger_reminder_task.apply_async(
                    args=[reminder.id],
                    eta=reminder.scheduled_at
                )
                if task_res and task_res.id:
                    reminder.extra_data['celery_task_id'] = task_res.id
                    reminder.save(update_fields=['extra_data'])
            except Exception as e:
                logger.warning(f"Error queuing rescheduled Celery task for reminder #{reminder.id}: {str(e)}")

        return reminder

    @classmethod
    def dispatch_reminder(cls, reminder_id: int) -> bool:
        """
        Dispatches due reminder: creates Notification DB record, broadcasts via Redis & WebSockets,
        and logs audit.
        """
        try:
            reminder = Reminder.objects.select_related('target_user').get(id=reminder_id)
        except Reminder.DoesNotExist:
            logger.error(f"Reminder #{reminder_id} not found for dispatch.")
            return False

        if reminder.status in ['COMPLETED', 'CANCELLED']:
            logger.info(f"Reminder #{reminder_id} already marked as {reminder.status}. Skipping dispatch.")
            return True

        try:
            with transaction.atomic():
                reminder.status = 'DISPATCHED'
                reminder.save(update_fields=['status', 'updated_at'])

                # 1. Create DB Notification record
                notification = Notification.objects.create(
                    tenant_id=reminder.tenant_id,
                    user=reminder.target_user,
                    title=f"Reminder: {reminder.title}",
                    message=reminder.description or reminder.title,
                    notification_type='REMINDER'
                )

                # 2. Log DISPATCHED audit
                ReminderAuditLog.objects.create(
                    reminder=reminder,
                    action='DISPATCHED',
                    details={
                        'notification_id': notification.id,
                        'dispatched_at': timezone.now().isoformat()
                    }
                )

                # 3. Broadcast WebSocket notification to recipient's channel group
                if reminder.delivery_channel in ['WEBSOCKET', 'ALL', 'IN_APP']:
                    channel_layer = get_channel_layer()
                    if channel_layer:
                        group_name = f"user_{reminder.target_user_id}"
                        async_to_sync(channel_layer.group_send)(
                            group_name,
                            {
                                "type": "send_notification",
                                "notification_id": notification.id,
                                "title": notification.title,
                                "message": notification.message,
                                "notification_type": notification.notification_type,
                                "created_at": notification.created_at.isoformat(),
                                "data": {
                                    "reminder_id": reminder.id,
                                    "module_name": reminder.module_name,
                                    "extra_data": reminder.extra_data
                                }
                            }
                        )
                        logger.info(f"Broadcasted WebSocket reminder #{reminder.id} to group {group_name}")

                # 4. Dispatch Email notification if channel is EMAIL or ALL
                if reminder.delivery_channel in ['EMAIL', 'ALL']:
                    if reminder.target_user and reminder.target_user.email:
                        try:
                            from services.system_email_service import send_system_email
                            from ..models import EmailLog

                            subject = f"Reminder: {reminder.title}"
                            body = reminder.description or reminder.title

                            success, err = send_system_email(
                                to_emails=[reminder.target_user.email],
                                subject=subject,
                                body=body
                            )

                            EmailLog.objects.create(
                                user=reminder.target_user,
                                email_type='REMINDER',
                                to_email=reminder.target_user.email,
                                subject=subject,
                                body=body,
                                status='SENT' if success else 'FAILED',
                                error_message=err if not success else None
                            )
                            logger.info(f"Dispatched email via System Setup for reminder #{reminder.id} to {reminder.target_user.email}")
                        except Exception as mail_e:
                            logger.error(f"Failed to dispatch email for reminder #{reminder.id}: {str(mail_e)}")

                reminder.status = 'COMPLETED'
                reminder.save(update_fields=['status', 'updated_at'])

                # 4. Log COMPLETED audit
                ReminderAuditLog.objects.create(
                    reminder=reminder,
                    action='COMPLETED',
                    details={'completed_at': timezone.now().isoformat()}
                )

            return True

        except Exception as e:
            logger.error(f"Failed to dispatch reminder #{reminder_id}: {str(e)}", exc_info=True)
            reminder.status = 'FAILED'
            reminder.save(update_fields=['status', 'updated_at'])

            ReminderAuditLog.objects.create(
                reminder=reminder,
                action='FAILED',
                details={'error': str(e)}
            )
            return False
