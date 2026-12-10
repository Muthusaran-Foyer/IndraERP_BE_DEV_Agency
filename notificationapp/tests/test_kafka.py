from unittest.mock import MagicMock, patch
from django.test import TestCase
from django.core.cache import cache
from ..kafka.producer import KafkaNotificationProducer
from ..kafka.consumer import KafkaNotificationConsumer

class KafkaIntegrationTestCase(TestCase):
    def setUp(self):
        cache.clear()

    @patch('notificationapp.kafka.producer.Producer')
    def test_producer_publish(self, mock_producer_class):
        mock_confluent_producer = MagicMock()
        mock_producer_class.return_value = mock_confluent_producer

        producer = KafkaNotificationProducer()
        success = producer.publish_event(
            topic='test-topic',
            event_id='uuid-test-producer-1',
            event_type='TEST_PRODUCER',
            data={'foo': 'bar'}
        )

        self.assertTrue(success)
        mock_confluent_producer.produce.assert_called_once()
        mock_confluent_producer.flush.assert_called_once()

    @patch('notificationapp.kafka.consumer.Consumer')
    @patch('notificationapp.services.notification_service.NotificationService.process_notification_event')
    def test_consumer_idempotency(self, mock_process_event, mock_consumer_class):
        mock_confluent_consumer = MagicMock()
        mock_consumer_class.return_value = mock_confluent_consumer
        
        consumer = KafkaNotificationConsumer()
        
        # Mock message
        mock_msg = MagicMock()
        mock_msg.error.return_value = None
        mock_msg.value.return_value = b'{"event_id": "duplicate-id", "event_type": "ENQUIRY_CREATED", "data": {"foo": "bar"}}'

        # Call process message
        consumer._process_message_with_retries(mock_msg)
        self.assertEqual(mock_process_event.call_count, 1)

        # Call again with duplicate event_id to test idempotency
        consumer._process_message_with_retries(mock_msg)
        # Should NOT process again
        self.assertEqual(mock_process_event.call_count, 1)
        mock_confluent_consumer.commit.assert_called()

    @patch('notificationapp.kafka.consumer.Consumer')
    @patch('notificationapp.services.notification_service.NotificationService.process_notification_event')
    @patch('notificationapp.kafka.dlq.KafkaDLQPublisher.publish_to_dlq')
    def test_consumer_retry_and_dlq(self, mock_publish_dlq, mock_process_event, mock_consumer_class):
        mock_confluent_consumer = MagicMock()
        mock_consumer_class.return_value = mock_confluent_consumer
        
        # Simulate processing failures (raising exceptions)
        mock_process_event.side_effect = Exception("SMTP server down")

        consumer = KafkaNotificationConsumer()
        # Fast retry config override for testing
        consumer.max_retries = 2
        
        mock_msg = MagicMock()
        mock_msg.error.return_value = None
        mock_msg.value.return_value = b'{"event_id": "failing-event-id", "event_type": "ENQUIRY_CREATED", "data": {"foo": "bar"}}'

        with patch('time.sleep') as mock_sleep: # Mock sleep to speed up test execution
            consumer._process_message_with_retries(mock_msg)

        # Assert process was retried
        self.assertEqual(mock_process_event.call_count, 2)
        # Assert DLQ was published to
        mock_publish_dlq.assert_called_once()
        mock_confluent_consumer.commit.assert_called()
