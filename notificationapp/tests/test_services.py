from unittest.mock import MagicMock, patch
from django.test import TestCase
from authapp.models import User
from ..services.notification_service import NotificationService
from ..apps import NotificationappConfig

class NotificationServiceTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='serviceuser',
            password='servicepassword',
            email='serviceuser@example.com'
        )

    @patch('notificationapp.kafka.producer.KafkaNotificationProducer.publish_event')
    def test_publish_notification_event(self, mock_publish_event):
        mock_publish_event.return_value = True
        
        event_data = {
            "lead_id": 123,
            "lead_name": "Acme Corp",
            "total_amount": 1000
        }

        service = NotificationService()
        result = service.publish_notification_event("lead.created", event_data)

        self.assertTrue(result)
        mock_publish_event.assert_called_once()
        args, kwargs = mock_publish_event.call_args
        self.assertEqual(kwargs['event_type'], 'lead.created')
        self.assertEqual(kwargs['data']['lead_name'], 'Acme Corp')
        self.assertEqual(kwargs['data']['total_amount'], 1000)



    @patch('django.core.mail.send_mail')
    @patch('notificationapp.services.notification_service.async_to_sync', side_effect=lambda x: x)
    @patch('notificationapp.services.notification_service.get_channel_layer')
    def test_process_notification_event_multi_channel(self, mock_get_channel_layer, mock_async_to_sync, mock_send_mail):
        from ..models.workflow import (
            NotificationEvent,
            NotificationWorkflow,
            NotificationCondition,
            NotificationRecipient,
            NotificationTemplate,
            NotificationLog,
        )
        from ..models.notification import Notification
        
        # Setup channel layer mock
        mock_channel_layer = MagicMock()
        mock_get_channel_layer.return_value = mock_channel_layer

        # Create event
        event = NotificationEvent.objects.create(
            event_code="lead.created",
            event_name="Lead Created",
            app_name="crmapp",
            model_name="TblLead"
        )
        
        # Create workflow
        workflow = NotificationWorkflow.objects.create(
            event=event,
            workflow_name="High Value Lead Workflow",
            priority=1,
            stop_after_match=True
        )
        
        # Create condition: total_amount > 500
        NotificationCondition.objects.create(
            workflow=workflow,
            field_name="total_amount",
            operator=">",
            value="500",
            display_order=1
        )
        
        # Create recipient linked to the test user account directly
        NotificationRecipient.objects.create(
            workflow=workflow,
            user=self.user,
            recipient_type="TO"
        )
        
        # Create template
        NotificationTemplate.objects.create(
            workflow=workflow,
            subject="New High Value Lead: {{ lead_name }}",
            template_file="Please follow up with {{ lead_name }} worth {{ total_amount }}."
        )

        service = NotificationService()

        # Matches condition (total_amount = 600 > 500)
        event_data_matching = {
            "event_type": "lead.created",
            "lead_name": "Acme Corp",
            "total_amount": 600,
            "tenant_id": 101
        }
        
        result = service.process_notification_event("lead.created", event_data_matching)
        self.assertTrue(result)

        # 1. Assert template rendered and email sent
        mock_send_mail.assert_called_once()
        args, kwargs = mock_send_mail.call_args
        self.assertEqual(kwargs['recipient_list'], ["serviceuser@example.com"])
        self.assertEqual(kwargs['subject'], "New High Value Lead: Acme Corp")
        
        # 2. Assert NotificationLog entry created
        logs = NotificationLog.objects.filter(workflow=workflow)
        self.assertEqual(logs.count(), 1)
        self.assertEqual(logs.first().status, "SENT")

        # 3. Assert database Notification entry created for the mapped User
        db_notifications = Notification.objects.filter(user=self.user)
        self.assertEqual(db_notifications.count(), 1)
        self.assertEqual(db_notifications.first().title, "New High Value Lead: Acme Corp")
        self.assertEqual(db_notifications.first().tenant_id, 101)

        # 4. Assert WebSocket group broadcast dispatched to user_id group
        mock_channel_layer.group_send.assert_called_once()
        group_name, payload = mock_channel_layer.group_send.call_args[0]
        self.assertEqual(group_name, f"user_{self.user.id}")
        self.assertEqual(payload['type'], 'send_notification')
        self.assertEqual(payload['title'], "New High Value Lead: Acme Corp")
        self.assertEqual(payload['notification_type'], 'lead.created')

    @patch('notificationapp.kafka.producer.KafkaNotificationProducer.publish_event')
    def test_event_publisher_publish(self, mock_publish_event):
        mock_publish_event.return_value = True
        
        from ..publishers import EventPublisher, EventTypes
        
        # Creating a user instance as our model instance to publish
        with self.captureOnCommitCallbacks(execute=True):
            EventPublisher.publish(
                event_type=EventTypes.ENQUIRY_CREATED,
                instance=self.user
            )
            
        # Verify event was serialized and published via the generic producer
        mock_publish_event.assert_called_once()
        args, kwargs = mock_publish_event.call_args
        self.assertEqual(kwargs['event_type'], EventTypes.ENQUIRY_CREATED)
        self.assertEqual(kwargs['data']['username'], 'serviceuser')
        self.assertEqual(kwargs['data']['email'], 'serviceuser@example.com')

    @patch('services.system_email_service.send_system_email', return_value=(True, "OK"))
    @patch('notificationapp.services.notification_service.async_to_sync', side_effect=lambda x: x)
    @patch('notificationapp.services.notification_service.get_channel_layer')
    def test_process_notification_email_configuration_fallback(self, mock_get_channel_layer, mock_async_to_sync, mock_send_system_email):
        from ..models.workflow import (
            NotificationEvent,
            NotificationWorkflow,
            NotificationRecipient,
            NotificationTemplate,
        )
        
        # Create event
        event = NotificationEvent.objects.create(
            event_code="lead.created",
            event_name="Lead Created",
            app_name="crmapp",
            model_name="TblLead"
        )
        
        # Create workflow
        workflow = NotificationWorkflow.objects.create(
            event=event,
            workflow_name="High Value Lead Workflow",
            priority=1,
            stop_after_match=True
        )
        
        # Create recipient
        NotificationRecipient.objects.create(
            workflow=workflow,
            user=self.user,
            recipient_type="TO"
        )
        
        # Create template
        NotificationTemplate.objects.create(
            workflow=workflow,
            subject="New Lead: {{ lead_name }}",
            template_file="Please follow up."
        )

        service = NotificationService()

        # Try processing event
        event_data_common = {
            "event_type": "lead.created",
            "lead_name": "Common Lead",
            "tenant_id": 101
        }
        
        result = service.process_notification_event("lead.created", event_data_common)
        self.assertTrue(result)
        
        # Check that send_system_email was called
        mock_send_system_email.assert_called_once()
        args, kwargs = mock_send_system_email.call_args
        self.assertIn("serviceuser@example.com", kwargs['to_emails'])

