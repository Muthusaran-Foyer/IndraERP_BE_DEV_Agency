from django.test import TestCase
from authapp.models import User
from ..models.notification import Notification
from ..models.email_log import EmailLog
from ..repositories.notification_repo import NotificationRepository
from ..repositories.email_log_repo import EmailLogRepository

class RepositoryTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='testuser',
            password='testpassword',
            email='testuser@example.com'
        )
        self.notification_repo = NotificationRepository()
        self.email_log_repo = EmailLogRepository()

    def test_notification_creation_and_retrieval(self):
        # Create a notification via repo
        notif = self.notification_repo.create(
            tenant_id=1,
            user=self.user,
            title='Test Title',
            message='Test Message',
            notification_type='TEST'
        )
        
        self.assertIsNotNone(notif.id)
        self.assertEqual(notif.title, 'Test Title')
        
        # Test get_by_user
        user_notifications = self.notification_repo.get_by_user(self.user.id)
        self.assertEqual(len(user_notifications), 1)
        self.assertEqual(user_notifications[0].id, notif.id)

        # Test get_by_id
        fetched = self.notification_repo.get_by_id(notif.id)
        self.assertEqual(fetched.id, notif.id)

        # Test mark_as_read
        success = self.notification_repo.mark_as_read(notif.id)
        self.assertTrue(success)
        fetched.refresh_from_db()
        self.assertTrue(fetched.is_read)

    def test_email_log_creation_and_update(self):
        # Create an email log
        log = self.email_log_repo.create(
            tenant_id=1,
            recipient='recipient@example.com',
            subject='Subject Line',
            body='Body Content',
            html_body='<p>Body Content</p>',
            status='PENDING',
            message_id='test-message-uuid'
        )

        self.assertIsNotNone(log.id)
        self.assertEqual(log.status, 'PENDING')

        # Test update_status
        updated_log = self.email_log_repo.update_status(
            log.id,
            status='SENT',
            error_message='None',
            retry_count=1
        )

        self.assertEqual(updated_log.status, 'SENT')
        self.assertEqual(updated_log.retry_count, 1)
