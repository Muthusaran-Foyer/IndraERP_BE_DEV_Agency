import logging
from .producer import KafkaNotificationProducer
from django.conf import settings

logger = logging.getLogger(__name__)

class KafkaDLQPublisher:
    """
    Publishes failed messages/events to the Dead Letter Queue (DLQ) topic.
    """
    def __init__(self):
        self.producer = KafkaNotificationProducer()
        self.dlq_topic = getattr(settings, 'KAFKA_DLQ_TOPIC', 'notifications-dlq')

    def publish_to_dlq(self, event_id: str, event_type: str, data: dict, error_message: str) -> bool:
        payload = {
            "original_data": data,
            "dlq_reason": error_message
        }
        logger.warning(f"Publishing event {event_id} ({event_type}) to DLQ due to: {error_message}")
        return self.producer.publish_event(
            topic=self.dlq_topic,
            event_id=event_id,
            event_type=f"{event_type}_DLQ",
            data=payload
        )
