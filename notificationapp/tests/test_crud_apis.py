import json
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APITestCase

from notificationapp.models.workflow import (
    NotificationEvent,
    NotificationWorkflow,
    NotificationCondition,
    NotificationRecipient,
    NotificationTemplate,
    NotificationLog,
    WorkflowField,
)

User = get_user_model()

class NotificationCRUDTestCase(APITestCase):
    def setUp(self):
        # Create standard user and authenticate
        self.user = User.objects.create_user(
            username="crud_test_user",
            password="SecurePassword123!",
            email="crud_test_user@example.com",
            is_staff=True
        )
        self.client.force_authenticate(user=self.user)

        # Create basic instances for testing
        self.event = NotificationEvent.objects.create(
            event_code="ENQUIRY_CREATED",
            event_name="Enquiry Created",
            app_name="agencyapp",
            model_name="TblEnquiryheader",
            is_active=True
        )

        self.workflow = NotificationWorkflow.objects.create(
            event=self.event,
            workflow_name="Test Workflow",
            is_active=True,
            priority=1,
            stop_after_match=False
        )

        self.condition = NotificationCondition.objects.create(
            workflow=self.workflow,
            field_name="estimated_amount",
            operator=">",
            value="1000",
            logical_operator="AND",
            display_order=1
        )

        self.recipient = NotificationRecipient.objects.create(
            workflow=self.workflow,
            user=self.user,
            recipient_type="TO",
            is_active=True
        )

        self.log = NotificationLog.objects.create(
            workflow=self.workflow,
            recipient="test@example.com",
            subject="Test Notification",
            status="SENT",
            error_message=""
        )

        self.field = WorkflowField.objects.create(
            event=self.event,
            field_name="estimated_amount",
            operator_choices=[">", "<", "="],
            display_name="Estimated Amount",
            field_type="DecimalField",
            is_active=True
        )

        self.template = NotificationTemplate.objects.create(
            workflow=self.workflow,
            subject="Test Subject",
            template_file="Test template body content",
            html_enabled=True
        )

    # ========================== NotificationEvent API Tests ==========================
    def test_notification_event_crud(self):
        # GET all
        url = reverse('notification_event_crud')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)

        # GET by ID
        response = self.client.get(f"{url}?id={self.event.id}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['event_code'], "ENQUIRY_CREATED")

        # POST (Create new)
        post_data = {
            "event_code": "NEW_EVENT",
            "event_name": "New Event",
            "app_name": "agencyapp",
            "model_name": "TblMasterOrder",
            "is_active": True
        }
        response = self.client.post(url, post_data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(NotificationEvent.objects.filter(event_code="NEW_EVENT").count(), 1)

        # PUT (Update)
        put_data = {
            "id": self.event.id,
            "event_name": "Updated Enquiry Created"
        }
        response = self.client.put(url, put_data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.event.refresh_from_db()
        self.assertEqual(self.event.event_name, "Updated Enquiry Created")

        # DELETE
        response = self.client.delete(f"{url}?id={self.event.id}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(NotificationEvent.objects.filter(id=self.event.id).exists())

    def test_notification_event_additional_and_search(self):
        # Additional list
        url_additional = reverse('notification_event_additional')
        response = self.client.get(url_additional)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # Search list
        url_search = reverse('notification_event_search')
        response = self.client.get(f"{url_search}?search=Enquiry")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        response_json = response.json()
        self.assertEqual(response_json['count'], 1)
        self.assertEqual(response_json['results'][0]['event_code'], "ENQUIRY_CREATED")


    # ========================== NotificationWorkflow API Tests ==========================
    def test_notification_workflow_crud(self):
        url = reverse('notification_workflow_crud')
        # GET all
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)

        # GET by ID
        response = self.client.get(f"{url}?id={self.workflow.id}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['workflow_name'], "Test Workflow")

        # POST (Create new)
        post_data = {
            "event": self.event.id,
            "workflow_name": "New Workflow",
            "is_active": True,
            "priority": 2
        }
        response = self.client.post(url, post_data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(NotificationWorkflow.objects.filter(workflow_name="New Workflow").count(), 1)

        # PUT
        put_data = {
            "id": self.workflow.id,
            "workflow_name": "Updated Workflow Name"
        }
        response = self.client.put(url, put_data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.workflow.refresh_from_db()
        self.assertEqual(self.workflow.workflow_name, "Updated Workflow Name")

        # DELETE
        response = self.client.delete(f"{url}?id={self.workflow.id}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(NotificationWorkflow.objects.filter(id=self.workflow.id).exists())

    def test_notification_workflow_additional_and_search(self):
        # Create approval workflow
        NotificationWorkflow.objects.create(
            event=self.event,
            workflow_name="Approval Workflow",
            workflow_type="APPROVAL",
            is_active=True
        )

        url_additional = reverse('notification_workflow_additional')
        response = self.client.get(url_additional)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # Test filtering by workflow_type=APPROVAL
        resp_approval = self.client.get(f"{url_additional}?workflow_type=APPROVAL")
        self.assertEqual(resp_approval.status_code, status.HTTP_200_OK)
        data_app = resp_approval.json()
        results_app = data_app.get('results', data_app)
        self.assertEqual(len(results_app), 1)
        self.assertEqual(results_app[0]['workflow_type'], 'APPROVAL')

        # Test filtering by workflow_type=NOTIFICATION
        resp_notif = self.client.get(f"{url_additional}?workflow_type=NOTIFICATION")
        self.assertEqual(resp_notif.status_code, status.HTTP_200_OK)
        data_notif = resp_notif.json()
        results_notif = data_notif.get('results', data_notif)
        self.assertEqual(len(results_notif), 1)
        self.assertEqual(results_notif[0]['workflow_type'], 'NOTIFICATION')

        url_search = reverse('notification_workflow_search')
        response = self.client.get(f"{url_search}?search=Test")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        response_json = response.json()
        self.assertEqual(response_json['count'], 1)


    # ========================== NotificationCondition API Tests ==========================
    def test_notification_condition_crud(self):
        url = reverse('notification_condition_crud')
        # GET all
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)

        # GET by ID
        response = self.client.get(f"{url}?id={self.condition.id}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # POST
        post_data = {
            "workflow": self.workflow.id,
            "field_name": "priority",
            "operator": "=",
            "value": "High",
            "logical_operator": "AND"
        }
        response = self.client.post(url, post_data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        # PUT
        put_data = {
            "id": self.condition.id,
            "value": "2000"
        }
        response = self.client.put(url, put_data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.condition.refresh_from_db()
        self.assertEqual(self.condition.value, "2000")

        # DELETE
        response = self.client.delete(f"{url}?id={self.condition.id}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_notification_condition_additional_and_search(self):
        url_additional = reverse('notification_condition_additional')
        response = self.client.get(url_additional)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        url_search = reverse('notification_condition_search')
        response = self.client.get(f"{url_search}?search=estimated")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        response_json = response.json()
        self.assertEqual(response_json['count'], 1)


    # ========================== NotificationRecipient API Tests ==========================
    def test_notification_recipient_crud(self):
        url = reverse('notification_recipient_crud')
        # GET all
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)

        # GET by ID
        response = self.client.get(f"{url}?id={self.recipient.id}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # POST
        post_data = {
            "workflow": self.workflow.id,
            "user": self.user.id,
            "recipient_type": "CC"
        }
        response = self.client.post(url, post_data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        # PUT
        put_data = {
            "id": self.recipient.id,
            "recipient_type": "BCC"
        }
        response = self.client.put(url, put_data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.recipient.refresh_from_db()
        self.assertEqual(self.recipient.recipient_type, "BCC")

        # DELETE
        response = self.client.delete(f"{url}?id={self.recipient.id}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_notification_recipient_additional_and_search(self):
        url_additional = reverse('notification_recipient_additional')
        response = self.client.get(url_additional)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        url_search = reverse('notification_recipient_search')
        response = self.client.get(f"{url_search}?search=crud_test")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        response_json = response.json()
        self.assertEqual(response_json['count'], 1)

    def test_notification_recipient_bulk_create(self):
        user2 = User.objects.create_user(
            username="user2",
            password="SecurePassword123!",
            email="user2@example.com"
        )
        url_bulk = reverse('notification_recipient_bulk')

        # 1. Test bulk create using to_recipients, cc_recipients, bcc_recipients
        bulk_data = {
            "workflow": self.workflow.id,
            "to_recipients": [self.user.id, "user2@example.com"],
            "cc_recipients": [user2.id],
            "bcc_recipients": ["crud_test_user@example.com"],
            "replace_existing": True
        }
        response = self.client.post(url_bulk, bulk_data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIn("Successfully created", response.data['message'])

        # Verify recipients count in database (4 new records created after replacing old 1)
        recipients = NotificationRecipient.objects.filter(workflow=self.workflow)
        self.assertEqual(recipients.count(), 4)
        self.assertEqual(recipients.filter(recipient_type="TO").count(), 2)
        self.assertEqual(recipients.filter(recipient_type="CC").count(), 1)
        self.assertEqual(recipients.filter(recipient_type="BCC").count(), 1)

        # 2. Test bulk create using direct array payload
        array_data = [
            {"workflow": self.workflow.id, "user": self.user.id, "recipient_type": "TO"},
            {"workflow": self.workflow.id, "user": user2.id, "recipient_type": "CC"}
        ]
        response_array = self.client.post(url_bulk, array_data, format='json')
        self.assertEqual(response_array.status_code, status.HTTP_201_CREATED)
        self.assertEqual(len(response_array.data), 2)


    # ========================== NotificationLog API Tests ==========================
    def test_notification_log_crud(self):
        url = reverse('notification_log_crud')
        # GET all
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)

        # GET by ID
        response = self.client.get(f"{url}?id={self.log.id}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # POST
        post_data = {
            "workflow": self.workflow.id,
            "recipient": "new_log@example.com",
            "subject": "New Log Subject",
            "status": "FAILED",
            "error_message": "Timeout"
        }
        response = self.client.post(url, post_data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        # PUT
        put_data = {
            "id": self.log.id,
            "status": "FAILED",
            "error_message": "SMTP connection lost"
        }
        response = self.client.put(url, put_data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.log.refresh_from_db()
        self.assertEqual(self.log.status, "FAILED")

        # DELETE
        response = self.client.delete(f"{url}?id={self.log.id}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_notification_log_additional_and_search(self):
        url_additional = reverse('notification_log_additional')
        response = self.client.get(url_additional)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        url_search = reverse('notification_log_search')
        response = self.client.get(f"{url_search}?search=test@example.com")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        response_json = response.json()
        self.assertEqual(response_json['count'], 1)


    # ========================== WorkflowField API Tests ==========================
    def test_workflow_field_crud(self):
        url = reverse('workflow_field_crud')
        # GET all
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)

        # GET by ID
        response = self.client.get(f"{url}?id={self.field.id}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # POST
        post_data = {
            "event": self.event.id,
            "field_name": "new_field",
            "operator_choices": ["="],
            "display_name": "New Field",
            "field_type": "CharField",
            "is_active": True
        }
        response = self.client.post(url, post_data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        # PUT
        put_data = {
            "id": self.field.id,
            "display_name": "Updated Estimated Amount"
        }
        response = self.client.put(url, put_data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.field.refresh_from_db()
        self.assertEqual(self.field.display_name, "Updated Estimated Amount")

        # DELETE
        response = self.client.delete(f"{url}?id={self.field.id}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_workflow_field_additional_and_search(self):
        url_additional = reverse('workflow_field_additional')
        response = self.client.get(url_additional)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        url_search = reverse('workflow_field_search')
        response = self.client.get(f"{url_search}?search=Decimal")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        response_json = response.json()
        self.assertEqual(response_json['count'], 1)

    # ========================== NotificationTemplate API Tests ==========================
    def test_notification_template_crud(self):
        url = reverse('notification_template_crud')
        # GET all
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)

        # GET by ID
        response = self.client.get(f"{url}?id={self.template.id}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['subject'], "Test Subject")

        # POST (we delete template first because it's a OneToOne relation)
        self.template.delete()
        post_data = {
            "workflow": self.workflow.id,
            "subject": "New Subject",
            "template_file": "New body content",
            "html_enabled": True
        }
        response = self.client.post(url, post_data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        # PUT
        template_instance = NotificationTemplate.objects.get(workflow=self.workflow)
        put_data = {
            "id": template_instance.id,
            "subject": "Updated Subject"
        }
        response = self.client.put(url, put_data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        template_instance.refresh_from_db()
        self.assertEqual(template_instance.subject, "Updated Subject")

        # DELETE
        response = self.client.delete(f"{url}?id={template_instance.id}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_notification_template_additional_and_search(self):
        url_additional = reverse('notification_template_additional')
        response = self.client.get(url_additional)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        url_search = reverse('notification_template_search')
        response = self.client.get(f"{url_search}?search=Subject")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        response_json = response.json()
        self.assertEqual(response_json['count'], 1)

