from datetime import timedelta
from unittest.mock import patch, MagicMock, AsyncMock
from django.test import TestCase
from django.utils import timezone
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from rest_framework import status

from notificationapp.models import Reminder, ReminderAuditLog, Notification
from notificationapp.services.reminder_service import ReminderService
from notificationapp.tasks import trigger_reminder_task, scan_due_reminders_task

User = get_user_model()


class ReminderServiceTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="reminderuser", password="password123", user_code="USR001")
        self.admin = User.objects.create_superuser(username="adminuser", password="password123", user_code="USR002")
        self.future_time = timezone.now() + timedelta(hours=2)

    @patch('notificationapp.tasks.trigger_reminder_task.apply_async')
    def test_create_reminder(self, mock_apply_async):
        mock_apply_async.return_value.id = "mock-task-id-123"

        reminder = ReminderService.create_reminder(
            title="Test Meeting Reminder",
            description="Prepare presentation slides",
            scheduled_at=self.future_time,
            target_user=self.user,
            created_by=self.admin,
            module_name="work_management",
            delivery_channel="ALL",
            extra_data={"meeting_id": 42}
        )

        self.assertEqual(reminder.title, "Test Meeting Reminder")
        self.assertEqual(reminder.status, "PENDING")
        self.assertEqual(reminder.target_user, self.user)
        self.assertEqual(reminder.created_by, self.admin)
        self.assertEqual(reminder.module_name, "work_management")
        self.assertEqual(reminder.extra_data.get("celery_task_id"), "mock-task-id-123")

        # Verify Audit Log
        audit_log = ReminderAuditLog.objects.filter(reminder=reminder, action="CREATED").first()
        self.assertIsNotNone(audit_log)
        self.assertEqual(audit_log.performed_by, self.admin)

    def test_cancel_reminder(self):
        reminder = ReminderService.create_reminder(
            title="Task to Cancel",
            scheduled_at=self.future_time,
            target_user=self.user,
            created_by=self.user
        )

        success = ReminderService.cancel_reminder(reminder.id, user=self.user, reason="Meeting postponed")
        self.assertTrue(success)

        reminder.refresh_from_db()
        self.assertEqual(reminder.status, "CANCELLED")

        audit_log = ReminderAuditLog.objects.filter(reminder=reminder, action="CANCELLED").first()
        self.assertIsNotNone(audit_log)
        self.assertEqual(audit_log.details.get("reason"), "Meeting postponed")

    def test_update_reminder(self):
        reminder = ReminderService.create_reminder(
            title="Initial Title",
            scheduled_at=self.future_time,
            target_user=self.user
        )

        new_time = self.future_time + timedelta(hours=1)
        updated = ReminderService.update_reminder(
            reminder.id,
            new_scheduled_at=new_time,
            new_title="Updated Title",
            user=self.user
        )

        self.assertEqual(updated.title, "Updated Title")
        self.assertEqual(updated.scheduled_at, new_time)

        audit_log = ReminderAuditLog.objects.filter(reminder=reminder, action="UPDATED").first()
        self.assertIsNotNone(audit_log)

    @patch('notificationapp.services.reminder_service.get_channel_layer')
    def test_dispatch_reminder(self, mock_get_channel_layer):
        mock_layer = MagicMock()
        mock_layer.group_send = AsyncMock()
        mock_get_channel_layer.return_value = mock_layer

        reminder = ReminderService.create_reminder(
            title="Urgent Reminder",
            description="Submit daily status report",
            scheduled_at=timezone.now(),
            target_user=self.user,
            module_name="store"
        )

        success = ReminderService.dispatch_reminder(reminder.id)
        self.assertTrue(success)

        reminder.refresh_from_db()
        self.assertEqual(reminder.status, "COMPLETED")

        # Verify DB Notification created
        notification = Notification.objects.filter(user=self.user, notification_type="REMINDER").first()
        self.assertIsNotNone(notification)
        self.assertIn("Urgent Reminder", notification.title)

        # Verify Audit Logs
        actions = list(ReminderAuditLog.objects.filter(reminder=reminder).values_list('action', flat=True))
        self.assertIn("DISPATCHED", actions)
        self.assertIn("COMPLETED", actions)


class ReminderTasksTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="taskuser", password="password123", user_code="USR003")

    @patch('notificationapp.services.reminder_service.ReminderService.dispatch_reminder')
    def test_trigger_reminder_task(self, mock_dispatch):
        mock_dispatch.return_value = True
        res = trigger_reminder_task(99)
        self.assertTrue(res["success"])
        mock_dispatch.assert_called_once_with(99)

    @patch('notificationapp.services.reminder_service.ReminderService.dispatch_reminder')
    def test_scan_due_reminders_task(self, mock_dispatch):
        mock_dispatch.return_value = True

        past_time = timezone.now() - timedelta(minutes=5)
        r1 = Reminder.objects.create(
            title="Overdue 1", scheduled_at=past_time, target_user=self.user, status="PENDING"
        )
        r2 = Reminder.objects.create(
            title="Overdue 2", scheduled_at=past_time, target_user=self.user, status="PENDING"
        )

        res = scan_due_reminders_task()
        self.assertEqual(res["found"], 2)
        self.assertEqual(res["processed"], 2)


class ReminderAPITestCase(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(username="apiuser", password="password123", user_code="USR004")
        self.client.force_authenticate(user=self.user)
        self.future_time = (timezone.now() + timedelta(days=1)).isoformat()

    def test_create_and_list_reminder_api(self):
        payload = {
            "title": "API Scheduled Meeting",
            "description": "Discuss project timeline",
            "scheduled_at": self.future_time,
            "target_user_id": self.user.id,
            "module_name": "trading",
            "delivery_channel": "ALL",
            "extra_data": {"trade_id": 100}
        }

        # Create
        response = self.client.post("/api/reminder/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        reminder_id = response.data["id"]

        # List
        list_response = self.client.get("/api/reminder/")
        self.assertEqual(list_response.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(len(list_response.data), 1)

        # Retrieve Detail
        detail_response = self.client.get(f"/api/reminder/{reminder_id}/")
        self.assertEqual(detail_response.status_code, status.HTTP_200_OK)
        self.assertEqual(detail_response.data["title"], "API Scheduled Meeting")

        # Cancel
        cancel_response = self.client.post(f"/api/reminder/{reminder_id}/cancel/", {"reason": "Cancelled by test"}, format="json")
        self.assertEqual(cancel_response.status_code, status.HTTP_200_OK)

        # Audit Logs
        audit_response = self.client.get(f"/api/reminder/{reminder_id}/audit-logs/")
        self.assertEqual(audit_response.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(len(audit_response.data), 2)
