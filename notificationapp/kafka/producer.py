import json
import logging
from django.conf import settings
from confluent_kafka import Producer

logger = logging.getLogger(__name__)

class KafkaNotificationProducer:
    """
    Idempotent and resilient Kafka Event Producer.
    """
    def __init__(self):
        self.config = {
            'bootstrap.servers': getattr(settings, 'KAFKA_BOOTSTRAP_SERVERS', 'localhost:9092'),
            'client.id': 'notification-producer',
            'acks': 'all',
            'retries': 5,
            'retry.backoff.ms': 100,
        }
        self.kafka_enabled = getattr(settings, 'KAFKA_ENABLED', True)
        self.producer = None
        if self.kafka_enabled:
            try:
                self.producer = Producer(self.config)
            except Exception as e:
                logger.error(f"Failed to initialize Kafka Producer: {str(e)}")

    def publish_event(self, topic: str, event_id: str, event_type: str, data: dict) -> bool:
        if not self.producer:
            logger.error("Kafka Producer is not initialized. Cannot publish event.")
            return False

        payload = {
            "event_id": event_id,
            "event_type": event_type,
            "data": data,
        }
        
        try:
            self.producer.produce(
                topic,
                key=event_id,
                value=json.dumps(payload),
                callback=self._delivery_report
            )
            # Wait for message deliveries (blocking, but fast)
            self.producer.flush(timeout=2.0)
            return True
        except Exception as e:
            logger.error(f"Failed to publish event to topic {topic}: {str(e)}", exc_info=True)
            return False

    def _delivery_report(self, err, msg):
        if err is not None:
            logger.error(f"Message delivery failed: {err}")
        else:
            logger.info(f"Message delivered to {msg.topic()} [{msg.partition()}]")
