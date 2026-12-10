import json
import tempfile
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from .models import EmailConfiguration, MailFolder, EmailMessage, EmailAttachment
from .services.crypto import encrypt_password, decrypt_password

User = get_user_model()


class CryptoServiceTestCase(TestCase):
    def test_encrypt_decrypt_password(self):
        plain_pw = "SuperSecretPassword123!"
        enc_pw = encrypt_password(plain_pw)
        self.assertNotEqual(plain_pw, enc_pw)
        self.assertEqual(decrypt_password(enc_pw), plain_pw)

    def test_encrypt_decrypt_empty(self):
        self.assertEqual(encrypt_password(""), "")
        self.assertEqual(decrypt_password(""), "")
        self.assertEqual(decrypt_password("invalid_cipher_text"), "")


@override_settings(MEDIA_ROOT=tempfile.gettempdir())
class MailAppAPITestCase(APITestCase):
    def setUp(self):
        # Create users for two different tenants to verify tenant isolation
        self.tenant1_key = 101
        self.tenant2_key = 102

        self.user1 = User.objects.create_user(
            username="tenant1_user",
            email="user1@tenant1.com",
            password="Password123!",
            com_key=self.tenant1_key
        )
        self.user2 = User.objects.create_user(
            username="tenant2_user",
            email="user2@tenant2.com",
            password="Password123!",
            com_key=self.tenant2_key
        )

        # Setup Client Auth for Tenant 1
        self.client.force_authenticate(user=self.user1)

        # Create a configuration for Tenant 1
        self.config1 = EmailConfiguration.objects.create(
            user=self.user1,
            email_address="user1@example.com",
            display_name="User One",
            incoming_server="imap.example.com",
            incoming_port=993,
            outgoing_server="smtp.example.com",
            outgoing_port=465,
            username="user1@example.com",
            encrypted_password=encrypt_password("pass123"),
            use_ssl=True,
            use_tls=False,
            is_active=True,
            created_by=self.user1
        )

        # Create a configuration for Tenant 2
        self.config2 = EmailConfiguration.objects.create(
            user=self.user2,
            email_address="user2@example.com",
            display_name="User Two",
            incoming_server="imap.tenant2.com",
            incoming_port=993,
            outgoing_server="smtp.tenant2.com",
            outgoing_port=465,
            username="user2@example.com",
            encrypted_password=encrypt_password("pass456"),
            use_ssl=True,
            use_tls=False,
            is_active=True,
            created_by=self.user2
        )

    def test_email_configuration_list_and_isolation(self):
        # Tenant 1 lists config - should only see config1
        url = reverse('email-configuration-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        # Parse output wrapper of CustomRenderer
        data = response.json()
        results = data.get('data', {}).get('results', data.get('data', []))
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]['email_address'], "user1@example.com")
        self.assertNotIn('password', results[0])
        self.assertNotIn('encrypted_password', results[0])

        # Tenant 2 lists config - should only see config2
        self.client.force_authenticate(user=self.user2)
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        results = data.get('data', {}).get('results', data.get('data', []))
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]['email_address'], "user2@example.com")

    def test_email_configuration_create(self):
        url = reverse('email-configuration-list')
        post_data = {
            "email_address": "newconfig@example.com",
            "display_name": "New Config",
            "incoming_server": "imap.new.com",
            "incoming_port": 993,
            "outgoing_server": "smtp.new.com",
            "outgoing_port": 465,
            "username": "newconfig@example.com",
            "password": "newpassword123",
            "use_ssl": True,
            "use_tls": False,
            "is_active": True
        }
        response = self.client.post(url, post_data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        
        data = response.json()
        config_data = data.get('data', data)
        self.assertEqual(config_data['email_address'], "newconfig@example.com")
        
        # Verify db representation has encrypted password and tenant set properly
        new_config = EmailConfiguration.objects.get(pk=config_data['id'])
        self.assertEqual(new_config.user, self.user1)
        self.assertEqual(new_config.created_by, self.user1)
        self.assertEqual(decrypt_password(new_config.encrypted_password), "newpassword123")

    @patch('mailapp.services.imap_service.test_imap_connection')
    @patch('mailapp.services.smtp_service.test_smtp_connection')
    def test_connection_endpoint(self, mock_smtp, mock_imap):
        mock_imap.return_value = (True, "IMAP Success")
        mock_smtp.return_value = (True, "SMTP Success")

        url = reverse('email-configuration-test-connection')
        post_data = {
            "incoming_server": "imap.test.com",
            "incoming_port": 993,
            "outgoing_server": "smtp.test.com",
            "outgoing_port": 465,
            "username": "testuser",
            "password": "testpassword",
            "use_ssl": True,
            "use_tls": False
        }
        response = self.client.post(url, post_data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        data = response.json()
        res_data = data.get('data', data)
        self.assertEqual(res_data['imap']['status'], 'success')
        self.assertEqual(res_data['smtp']['status'], 'success')

    def test_mail_folders_and_auto_creation(self):
        # Prior to call, there should be no folders for tenant 1
        self.assertFalse(MailFolder.objects.filter(tenant_id=self.tenant1_key).exists())

        # List folders - triggers auto-creation
        url = reverse('mail-folder-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # Check in DB that system folders were created
        self.assertTrue(MailFolder.objects.filter(tenant_id=self.tenant1_key, folder_type='Inbox').exists())
        self.assertTrue(MailFolder.objects.filter(tenant_id=self.tenant1_key, folder_type='Sent').exists())
        
        data = response.json()
        results = data.get('data', {}).get('results', data.get('data', []))
        self.assertEqual(len(results), 5) # Inbox, Sent, Draft, Spam, Trash

        # Test convenience endpoints
        inbox_url = reverse('mail-folder-inbox')
        inbox_response = self.client.get(inbox_url)
        self.assertEqual(inbox_response.status_code, status.HTTP_200_OK)
        inbox_data = inbox_response.json().get('data', inbox_response.json())
        self.assertEqual(inbox_data['folder_type'], 'Inbox')

    @patch('mailapp.services.imap_service.sync_imap_emails')
    def test_manual_sync_emails(self, mock_sync):
        mock_sync.return_value = (3, "Success")
        
        url = reverse('email-message-sync')
        response = self.client.post(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        data = response.json()
        res_data = data.get('data', data)
        self.assertIn("3 new emails downloaded", res_data['message'])

    @patch('mailapp.services.smtp_service.send_smtp_email')
    def test_send_email_and_local_save(self, mock_send):
        mock_send.return_value = "<mocked-message-id@example.com>"
        
        # Ensure Sent folder exists
        from .services.imap_service import get_or_create_system_folders
        get_or_create_system_folders(self.tenant1_key)

        url = reverse('email-message-send-email')
        attachment_file = SimpleUploadedFile("test_file.txt", b"Hello testing world", content_type="text/plain")
        
        post_data = {
            "email_configuration_id": self.config1.id,
            "to_email": ["recipient@example.com"],
            "cc_email": ["cc1@example.com"],
            "bcc_email": ["bcc1@example.com"],
            "subject": "Test Mail Subject",
            "body": "Test body content",
            "html_body": "<p>Test html body</p>",
            "attachments": [attachment_file]
        }
        
        response = self.client.post(url, post_data, format='multipart')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        
        # Verify saved message in DB
        sent_msg = EmailMessage.objects.get(subject="Test Mail Subject")
        self.assertEqual(sent_msg.tenant_id, self.tenant1_key)
        self.assertEqual(sent_msg.message_id, "<mocked-message-id@example.com>")
        self.assertEqual(sent_msg.folder.folder_type, 'Sent')
        self.assertEqual(sent_msg.from_email, self.config1.email_address)
        self.assertEqual(sent_msg.to_email, "recipient@example.com")
        self.assertEqual(sent_msg.cc_email, "cc1@example.com")
        self.assertEqual(sent_msg.bcc_email, "bcc1@example.com")
        
        # Verify attachment saved
        attachments = sent_msg.attachments.all()
        self.assertEqual(len(attachments), 1)
        self.assertEqual(attachments[0].file_name, "test_file.txt")
        self.assertEqual(attachments[0].file_size, len(b"Hello testing world"))

    def test_message_actions_read_unread_star(self):
        from .services.imap_service import get_or_create_system_folders
        folders = get_or_create_system_folders(self.tenant1_key)
        
        msg = EmailMessage.objects.create(
            tenant_id=self.tenant1_key,
            email_configuration=self.config1,
            message_id="msg_101",
            folder=folders['Inbox'],
            from_email="sender@example.com",
            to_email="user1@example.com",
            subject="Test Actions",
            body="Content",
            is_read=False,
            is_starred=False
        )

        # Mark read
        read_url = reverse('email-message-mark-read', kwargs={'pk': msg.pk})
        response = self.client.post(read_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        msg.refresh_from_db()
        self.assertTrue(msg.is_read)

        # Mark unread
        unread_url = reverse('email-message-mark-unread', kwargs={'pk': msg.pk})
        response = self.client.post(unread_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        msg.refresh_from_db()
        self.assertFalse(msg.is_read)

        # Star
        star_url = reverse('email-message-star', kwargs={'pk': msg.pk})
        response = self.client.post(star_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        msg.refresh_from_db()
        self.assertTrue(msg.is_starred)

        # Unstar
        unstar_url = reverse('email-message-unstar', kwargs={'pk': msg.pk})
        response = self.client.post(unstar_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        msg.refresh_from_db()
        self.assertFalse(msg.is_starred)

    def test_message_move_and_trash_restore_lifecycle(self):
        from .services.imap_service import get_or_create_system_folders
        folders = get_or_create_system_folders(self.tenant1_key)
        
        msg = EmailMessage.objects.create(
            tenant_id=self.tenant1_key,
            email_configuration=self.config1,
            message_id="msg_102",
            folder=folders['Inbox'],
            from_email="sender@example.com",
            to_email="user1@example.com",
            subject="Test lifecycle",
            body="Content",
            is_deleted=False
        )

        custom_folder = MailFolder.objects.create(
            tenant_id=self.tenant1_key,
            folder_name="Work",
            folder_type="Custom"
        )

        # Move to custom folder
        move_url = reverse('email-message-move-to-folder', kwargs={'pk': msg.pk})
        response = self.client.post(move_url, {"folder_id": custom_folder.id}, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        msg.refresh_from_db()
        self.assertEqual(msg.folder, custom_folder)

        # Soft Delete (moves to Trash)
        delete_url = reverse('email-message-detail', kwargs={'pk': msg.pk})
        response = self.client.delete(delete_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        msg.refresh_from_db()
        self.assertEqual(msg.folder.folder_type, 'Trash')
        self.assertTrue(msg.is_deleted)

        # Restore (moves back to Inbox)
        restore_url = reverse('email-message-restore', kwargs={'pk': msg.pk})
        response = self.client.post(restore_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        msg.refresh_from_db()
        self.assertEqual(msg.folder.folder_type, 'Inbox')
        self.assertFalse(msg.is_deleted)

        # Move to trash and permanently delete
        self.client.delete(delete_url) # moves to trash
        response = self.client.delete(delete_url) # deletes permanently
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(EmailMessage.objects.filter(pk=msg.pk).exists())
