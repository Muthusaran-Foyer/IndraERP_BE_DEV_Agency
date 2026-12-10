import json
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.core.management import call_command
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APITestCase
from notificationapp.models.workflow import NotificationEvent, WorkflowField

User = get_user_model()

class WorkflowFieldTestCase(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="workflow_test_user",
            password="SecurePassword123!",
            is_staff=True
        )
        self.client.force_authenticate(user=self.user)
        
        self.event = NotificationEvent.objects.create(
            event_code="TEST_EVENT_CODE",
            event_name="Test Event",
            app_name="agencyapp",
            model_name="TblEnquiryheader",
            is_active=True
        )

        self.field1 = WorkflowField.objects.create(
            event=self.event,
            field_name="e_code",
            display_name="Enquiry Code",
            field_type="CharField",
            operator_choices=["=", "contains"],
            is_active=True
        )

        self.field2 = WorkflowField.objects.create(
            event=self.event,
            field_name="e_type",
            display_name="Enquiry Type",
            field_type="IntegerField",
            operator_choices=["=", "!="],
            is_active=True
        )

        # Inactive field (should be filtered out)
        self.field3 = WorkflowField.objects.create(
            event=self.event,
            field_name="deleted",
            display_name="Deleted",
            field_type="BooleanField",
            is_active=False
        )

    def test_workflow_field_api_list(self):
        url = reverse('workflow_fields_list', kwargs={'event_id': self.event.id})
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        response_data = response.json()
        self.assertTrue(response_data['success'])
        results = response_data['data']
        
        # Should return active fields: field1 and field2, but not field3 (is_active=False)
        self.assertEqual(len(results), 2)
        
        # Sorted by id: field1 first, then field2
        self.assertEqual(results[0]['field_name'], "e_code")
        self.assertEqual(results[1]['field_name'], "e_type")
        
        self.assertEqual(results[0]['operator_choices'], ["=", "contains"])
        self.assertEqual(results[1]['operator_choices'], ["=", "!="])

    def test_sync_workflow_fields_command(self):
        # Call management command
        call_command('sync_workflow_fields', '--sync')
        
        # Check that we populated standard fields for the event
        # (e_customer_id, created_date, etc. should have been synced)
        synced_fields = WorkflowField.objects.filter(event=self.event)
        self.assertTrue(synced_fields.filter(field_name="e_customer_id").exists())
        self.assertTrue(synced_fields.filter(field_name="created_date").exists())
