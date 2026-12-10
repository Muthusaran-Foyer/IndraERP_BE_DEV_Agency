import json
import logging
import time
from django.conf import settings
from django.core.cache import cache
from confluent_kafka import Consumer, KafkaError, KafkaException
from .dlq import KafkaDLQPublisher

logger = logging.getLogger(__name__)

class KafkaNotificationConsumer:
    """
    Kafka Consumer to process incoming notification events.
    Guarantees at-least-once delivery using manual commits,
    ensures idempotency using Redis, and routes errors to a Dead Letter Queue (DLQ)
    after retrying with exponential backoff.
    """
    def __init__(self):
        self.config = {
            'bootstrap.servers': getattr(settings, 'KAFKA_BOOTSTRAP_SERVERS', 'localhost:9092'),
            'group.id': getattr(settings, 'KAFKA_CONSUMER_GROUP', 'notification-group'),
            'auto.offset.reset': 'earliest',
            'enable.auto.commit': False,
        }
        self.topic = getattr(settings, 'KAFKA_NOTIFICATION_TOPIC', 'notifications')
        self.kafka_enabled = getattr(settings, 'KAFKA_ENABLED', True)
        self.consumer = None
        self.dlq_publisher = None
        if self.kafka_enabled:
            self.consumer = Consumer(self.config)
            self.dlq_publisher = KafkaDLQPublisher()
        self.max_retries = 3

    def start_consuming(self):
        logger.info(f"Subscribing to Kafka topic: {self.topic}")
        self.consumer.subscribe([self.topic])

        try:
            while True:
                msg = self.consumer.poll(timeout=1.0)
                if msg is None:
                    continue

                if msg.error():
                    if msg.error().code() == KafkaError._PARTITION_EOF:
                        continue
                    else:
                        logger.error(f"Kafka error: {msg.error()}")
                        raise KafkaException(msg.error())

                # Process the message
                self._process_message_with_retries(msg)
        except KeyboardInterrupt:
            logger.info("Kafka consumer stopped by user.")
        finally:
            self.consumer.close()

    def _process_message_with_retries(self, msg):
        try:
            val = msg.value().decode('utf-8')
            event = json.loads(val)
        except Exception as e:
            logger.error(f"Failed to parse Kafka message JSON: {str(e)}")
            # Skip and commit offset to not block the partition
            self.consumer.commit(asynchronous=False)
            return

        event_id = event.get('event_id')
        event_type = event.get('event_type')
        data = event.get('data', {})

        if not event_id or not event_type:
            logger.error(f"Invalid Kafka event format (missing ID or type): {event}")
            self.consumer.commit(asynchronous=False)
            return

        # Idempotency Check
        cache_key = f"processed_event:{event_id}"
        if cache.get(cache_key):
            logger.info(f"Duplicate Kafka event detected: {event_id}. Skipping processing.")
            self.consumer.commit(asynchronous=False)
            return

        # Attempt to process message with retries
        success = False
        last_error = ""
        for attempt in range(1, self.max_retries + 1):
            try:
                self._handle_event(event_type, data)
                success = True
                break
            except Exception as e:
                last_error = str(e)
                logger.warning(f"Attempt {attempt}/{self.max_retries} failed to process event {event_id}: {last_error}")
                if attempt < self.max_retries:
                    time.sleep(2 ** attempt) # Exponential backoff

        if success:
            # Set idempotency token in Redis
            cache.set(cache_key, "PROCESSED", timeout=86400) # 24 hours
            self.consumer.commit(asynchronous=False)
            logger.info(f"Successfully processed event {event_id}")
        else:
            # Publish to DLQ
            logger.error(f"Event {event_id} failed after {self.max_retries} retries. Directing to DLQ. Error: {last_error}")
            try:
                self.dlq_publisher.publish_to_dlq(event_id, event_type, data, last_error)
            except Exception as dlq_err:
                logger.critical(f"Failed to publish to DLQ for event {event_id}: {str(dlq_err)}")

            # Update email logs if applicable
            try:
                from notificationapp.repositories.email_log_repo import EmailLogRepository
                from notificationapp.models.email_log import EmailLog
                log_repo = EmailLogRepository()
                logs = EmailLog.objects.filter(message_id=event_id)
                for log in logs:
                    log_repo.update_status(log.id, 'DLQ', error_message=f"Failed after {self.max_retries} retries: {last_error}")
            except Exception as log_err:
                logger.error(f"Failed to update email log status: {str(log_err)}")

            # Commit offset to proceed past the failing message
            self.consumer.commit(asynchronous=False)

    def _handle_event(self, event_type: str, data: dict):
        """
        Delegates handling to NotificationService.
        """
        from notificationapp.services.notification_service import NotificationService
        service = NotificationService()
        
        # Process event generically via workflows
        handled = service.process_notification_event(event_type, data)
        if not handled:
            logger.warning(f"Event type '{event_type}' was not handled by any workflow.")
