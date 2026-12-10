import logging
from django.core.management.base import BaseCommand
from notificationapp.kafka.consumer import KafkaNotificationConsumer

logger = logging.getLogger(__name__)

class Command(BaseCommand):
    help = "Starts the Kafka consumer daemon for processing notification events."

    def handle(self, *args, **options):
        from django.conf import settings
        if not getattr(settings, 'KAFKA_ENABLED', True):
            self.stdout.write(self.style.WARNING("Kafka is disabled in configurations. Exiting consumer daemon."))
            logger.info("Kafka is disabled. run_kafka_consumer exited cleanly.")
            return

        self.stdout.write(self.style.SUCCESS("Starting Kafka Notification Consumer daemon..."))
        logger.info("Initializing Kafka Consumer from Management Command...")
        
        try:
            consumer = KafkaNotificationConsumer()
            self.stdout.write(self.style.SUCCESS("Kafka consumer initialized. Start polling..."))
            consumer.start_consuming()
        except Exception as e:
            self.stderr.write(self.style.ERROR(f"Fatal error in Kafka Consumer: {str(e)}"))
            logger.critical(f"Kafka Consumer command exited with error: {str(e)}", exc_info=True)
            raise e
