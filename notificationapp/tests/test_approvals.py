import uuid
from unittest.mock import MagicMock, patch
from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient
from authapp.models import User
from agencyapp.models import TblEnquiryheader
from notificationapp.models.workflow import (
    NotificationEvent,
    NotificationWorkflow,
    NotificationRecipient,
    NotificationTemplate
)
from notificationapp.models.approval import ApprovalRequest, ApprovalHistory
from notificationapp.services.notification_service import NotificationService

class ApprovalSystemTestCase(TestCase):
    def setUp(self):
        # Create users
        self.creator = User.objects.create_user(
            username='creator_user', password='password', email='creator@example.com'
        )
        self.approver_l1 = User.objects.create_user(
            username='approver_l1', password='password', email='l1@example.com'
        )
        self.approver_l2 = User.objects.create_user(
            username='approver_l2', password='password', email='l2@example.com'
        )
        self.unauthorized_user = User.objects.create_user(
            username='unauth_user', password='password', email='unauth@example.com'
        )

        from django.utils import timezone
        from configapp.models import TblMasterCompanydetails
        # Create Company Details
        self.customer = TblMasterCompanydetails.objects.create(
            com_name="Acme Customer",
            com_displayname="Acme Customer",
            deleted=False
        )
        # Create target record (TblEnquiryheader)
        self.enquiry = TblEnquiryheader.objects.create(
            e_code="ENQ-001",
            e_type=1,
            e_date=timezone.now(),
            e_customer_id=self.customer,
            e_sales_person=self.creator,
            com_key=1,
            approvalflow=False,
            approvalstatus=None
        )

        # Create NotificationEvent for AGENCY_ENQUIRY_CREATED
        self.event = NotificationEvent.objects.create(
            event_code="AGENCY_ENQUIRY_CREATED",
            event_name="Agency Enquiry Created",
            app_name="agencyapp",
            model_name="TblEnquiryheader"
        )

        # Create Workflow of type APPROVAL
        self.workflow = NotificationWorkflow.objects.create(
            event=self.event,
            workflow_name="Enquiry Approval Workflow",
            workflow_type="APPROVAL",
            priority=1,
            is_active=True
        )

        # Create Recipients (Approvers) for multi-step approval
        # Step 1: approver_l1
        NotificationRecipient.objects.create(
            workflow=self.workflow,
            user=self.approver_l1,
            recipient_type="TO",
            step_number=1
        )
        # Step 2: approver_l2
        NotificationRecipient.objects.create(
            workflow=self.workflow,
            user=self.approver_l2,
            recipient_type="TO",
            step_number=2
        )

        # Create Template
        NotificationTemplate.objects.create(
            workflow=self.workflow,
            subject="Approval Required for {{ e_code }}",
            template_file="Please review Enquiry {{ e_code }} at step {{ approval_step }}. Approve here: {{ approve_url }}"
        )

        self.client = APIClient()

    @patch('django.core.mail.send_mail')
    @patch('notificationapp.services.notification_service.async_to_sync', side_effect=lambda x: x)
    @patch('notificationapp.services.notification_service.get_channel_layer')
    def test_approval_workflow_trigger(self, mock_get_channel_layer, mock_async_to_sync, mock_send_mail):
        # Mock channels
        mock_channel_layer = MagicMock()
        mock_get_channel_layer.return_value = mock_channel_layer

        # Firing event via NotificationService
        payload = {
            "id": self.enquiry.id,
            "e_code": self.enquiry.e_code,
            "creator_id": self.creator.id
        }

        service = NotificationService()
        triggered = service.process_notification_event("AGENCY_ENQUIRY_CREATED", payload)

        self.assertTrue(triggered)

        # Verify target record was updated to PENDING
        self.enquiry.refresh_from_db()
        self.assertTrue(self.enquiry.approvalflow)
        self.assertEqual(self.enquiry.approvalstatus, 'PENDING')

        # Verify ApprovalRequest created
        app_req = ApprovalRequest.objects.filter(
            object_id=self.enquiry.id,
            status='PENDING'
        ).first()
        self.assertIsNotNone(app_req)
        self.assertEqual(app_req.current_step, 1)

        # Verify email template rendering and dispatches
        mock_send_mail.assert_called_once()
        args, kwargs = mock_send_mail.call_args
        self.assertIn("Approval Required for ENQ-001", kwargs['subject'])
        self.assertIn("at step 1", kwargs['message'])
        self.assertIn(str(app_req.secure_token), kwargs['message'])

    @patch('django.core.mail.send_mail')
    @patch('notificationapp.services.notification_service.async_to_sync', side_effect=lambda x: x)
    @patch('notificationapp.services.notification_service.get_channel_layer')
    def test_approval_progression_apis(self, mock_get_channel_layer, mock_async_to_sync, mock_send_mail):
        mock_channel_layer = MagicMock()
        mock_get_channel_layer.return_value = mock_channel_layer

        # 1. Trigger the workflow
        service = NotificationService()
        service.process_notification_event("AGENCY_ENQUIRY_CREATED", {
            "id": self.enquiry.id,
            "e_code": self.enquiry.e_code
        })
        
        app_req = ApprovalRequest.objects.get(object_id=self.enquiry.id, status='PENDING')

        # 2. Level 1 approver list api check
        self.client.force_authenticate(user=self.approver_l1)
        url_list = reverse('approval_request_list')
        response = self.client.get(url_list)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]['id'], app_req.id)
        self.assertTrue(response.data[0]['can_approve'])

        # Level 2 approver should NOT see this pending request while it is at step 1
        self.client.force_authenticate(user=self.approver_l2)
        response_l2_pending = self.client.get(url_list)
        self.assertEqual(response_l2_pending.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response_l2_pending.data), 0)

        # Level 2 approver cannot action step 1 (should return 403 Forbidden)
        url_action = reverse('approval_request_action')
        response_l2_forbidden = self.client.post(url_action, {
            "request_id": app_req.id,
            "action": "APPROVED",
            "comments": "Level 2 should not approve step 1"
        }, format='json')
        self.assertEqual(response_l2_forbidden.status_code, status.HTTP_403_FORBIDDEN)

        # Unauthorized user should NOT see this pending request
        self.client.force_authenticate(user=self.unauthorized_user)
        response_unauth = self.client.get(url_list)
        self.assertEqual(response_unauth.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response_unauth.data), 0)

        # 3. Level 1 approver actions the request (Approve)
        self.client.force_authenticate(user=self.approver_l1)
        
        # Approve Step 1
        action_data = {
            "request_id": app_req.id,
            "action": "APPROVED",
            "comments": "Looks good for level 1"
        }
        response_act1 = self.client.post(url_action, action_data, format='json')
        self.assertEqual(response_act1.status_code, status.HTTP_200_OK)

        # Refresh approval request
        app_req.refresh_from_db()
        self.assertEqual(app_req.current_step, 2)
        self.assertEqual(app_req.status, 'PENDING') # Still pending step 2

        # Verify history logged
        history1 = ApprovalHistory.objects.filter(request=app_req, step_number=1).first()
        self.assertIsNotNone(history1)
        self.assertEqual(history1.action, 'APPROVED')
        self.assertEqual(history1.comments, 'Looks good for level 1')

        # Now at Step 2: Level 1 approver should NOT see pending request anymore
        self.client.force_authenticate(user=self.approver_l1)
        response_l1_step2 = self.client.get(url_list)
        self.assertEqual(len(response_l1_step2.data), 0)

        # Level 1 approver cannot action step 2 (should return 403 Forbidden)
        response_l1_forbidden = self.client.post(url_action, {
            "request_id": app_req.id,
            "action": "APPROVED",
            "comments": "Level 1 cannot approve step 2"
        }, format='json')
        self.assertEqual(response_l1_forbidden.status_code, status.HTTP_403_FORBIDDEN)

        # Now at Step 2: Level 2 approver DOES see the pending request
        self.client.force_authenticate(user=self.approver_l2)
        response_l2_step2 = self.client.get(url_list)
        self.assertEqual(len(response_l2_step2.data), 1)
        self.assertTrue(response_l2_step2.data[0]['can_approve'])

        # 4. Level 2 approver approves final step
        action_data = {
            "request_id": app_req.id,
            "action": "APPROVED",
            "comments": "Final approval"
        }
        response_act2 = self.client.post(url_action, action_data, format='json')
        self.assertEqual(response_act2.status_code, status.HTTP_200_OK)

        # Request status should be APPROVED now, and target enquiry should be APPROVED
        app_req.refresh_from_db()
        self.assertEqual(app_req.status, 'APPROVED')

        self.enquiry.refresh_from_db()
        self.assertEqual(self.enquiry.approvalstatus, 'APPROVED')

    @patch('django.core.mail.send_mail')
    @patch('notificationapp.services.notification_service.async_to_sync', side_effect=lambda x: x)
    @patch('notificationapp.services.notification_service.get_channel_layer')
    def test_approval_rejection(self, mock_get_channel_layer, mock_async_to_sync, mock_send_mail):
        mock_channel_layer = MagicMock()
        mock_get_channel_layer.return_value = mock_channel_layer

        service = NotificationService()
        service.process_notification_event("AGENCY_ENQUIRY_CREATED", {
            "id": self.enquiry.id,
            "e_code": self.enquiry.e_code
        })
        
        app_req = ApprovalRequest.objects.get(object_id=self.enquiry.id, status='PENDING')

        # Reject Level 1
        self.client.force_authenticate(user=self.approver_l1)
        url_action = reverse('approval_request_action')
        action_data = {
            "request_id": app_req.id,
            "action": "REJECTED",
            "comments": "Wrong pricing"
        }
        response = self.client.post(url_action, action_data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        app_req.refresh_from_db()
        self.assertEqual(app_req.status, 'REJECTED')

        self.enquiry.refresh_from_db()
        self.assertEqual(self.enquiry.approvalstatus, 'REJECTED')

    @patch('django.core.mail.send_mail')
    @patch('notificationapp.services.notification_service.async_to_sync', side_effect=lambda x: x)
    @patch('notificationapp.services.notification_service.get_channel_layer')
    def test_approval_secure_links(self, mock_get_channel_layer, mock_async_to_sync, mock_send_mail):
        mock_channel_layer = MagicMock()
        mock_get_channel_layer.return_value = mock_channel_layer

        service = NotificationService()
        service.process_notification_event("AGENCY_ENQUIRY_CREATED", {
            "id": self.enquiry.id,
            "e_code": self.enquiry.e_code
        })
        
        app_req = ApprovalRequest.objects.get(object_id=self.enquiry.id, status='PENDING')
        token_str = str(app_req.secure_token)

        # GET request to secure action (no authentication required)
        url_secure = reverse('approval_request_secure_action')
        response = self.client.get(f"{url_secure}?token={token_str}&action=APPROVED&comments=SecureLinkApprove")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        app_req.refresh_from_db()
        self.assertEqual(app_req.current_step, 2) # Advanced to step 2

        # Verify history logged with step 1 actor
        history = ApprovalHistory.objects.filter(request=app_req, step_number=1).first()
        self.assertIsNotNone(history)
        self.assertEqual(history.approver, self.approver_l1)
        self.assertEqual(history.action, 'APPROVED')
        self.assertEqual(history.comments, 'SecureLinkApprove')
