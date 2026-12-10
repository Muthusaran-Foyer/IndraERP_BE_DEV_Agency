from celery import shared_task
import logging
from .models import EmailConfiguration
from .services.imap_service import sync_imap_emails

logger = logging.getLogger(__name__)

@shared_task
def sync_account_emails_task(config_id: int):
    try:
        config = EmailConfiguration.objects.get(pk=config_id, is_active=True)
        count, msg = sync_imap_emails(config)
        logger.info(f"Account {config.email_address} sync result: {count} new emails. {msg}")
        return {"success": True, "count": count, "message": msg}
    except EmailConfiguration.DoesNotExist:
        logger.error(f"EmailConfiguration with ID {config_id} does not exist or is inactive.")
        return {"success": False, "error": "Configuration not found or inactive."}
    except Exception as e:
        logger.exception(f"Error syncing account {config_id}: {str(e)}")
        return {"success": False, "error": str(e)}

@shared_task
def sync_all_accounts_task():
    configs = EmailConfiguration.objects.filter(is_active=True)
    results = []
    for config in configs:
        # Trigger individual task asynchronously so they can run in parallel
        task = sync_account_emails_task.delay(config.id)
        results.append(task.id)
    return {"triggered_tasks": results}
