import logging
from django.apps import AppConfig

logger = logging.getLogger(__name__)

class NotificationappConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'notificationapp'

    def ready(self):
        # Dynamic signal registration removed as per user request.
        # Events will be explicitly published from specific APIs/views.
        pass
