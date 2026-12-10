import io
import os
import shutil
from PIL import Image
from django.urls import reverse
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.conf import settings
from rest_framework import status
from rest_framework.test import APITestCase
from mediaapp.models import MediaAsset

User = get_user_model()

def get_test_image(name='test_img.png', width=10, height=10):
    file = io.BytesIO()
    image = Image.new('RGB', size=(width, height), color=(255, 0, 0))
    image.save(file, 'PNG')
    file.name = name
    file.seek(0)
    return SimpleUploadedFile(
        file.name,
        file.read(),
        content_type='image/png'
    )

class MediaAssetAPITests(APITestCase):

    def setUp(self):
        # Create test user
        self.user = User.objects.create_user(
            username='media_test_user',
            password='testpassword123',
            email='media_test@example.com'
        )
        self.client.force_authenticate(user=self.user)

        # Ensure media directories exist
        os.makedirs(os.path.join(settings.MEDIA_ROOT, 'uploads'), exist_ok=True)
        os.makedirs(os.path.join(settings.MEDIA_ROOT, 'thumbnails'), exist_ok=True)

        # Mock a document file
        self.doc_file = SimpleUploadedFile(
            "document.pdf",
            b"Dummy PDF content",
            content_type="application/pdf"
        )

        # Setup standard MediaAsset for retrieve/update/delete tests
        self.test_asset = MediaAsset.objects.create(
            media_type='DOCUMENT',
            category='invoice',
            file_type='application/pdf',
            original_name='document.pdf',
            stored_name='test_stored_document.pdf',
            file=SimpleUploadedFile('test_stored_document.pdf', b'PDF file', content_type='application/pdf'),
            mime_type='application/pdf',
            extension='pdf',
            size=8,
            uploaded_by=self.user,
            status='ACTIVE'
        )

    def tearDown(self):
        # Clean up files created during testing
        if os.path.exists(settings.MEDIA_ROOT):
            shutil.rmtree(settings.MEDIA_ROOT, ignore_errors=True)

    def test_upload_single_image(self):
        url = reverse('media_upload')
        img = get_test_image(name='upload_test.png')
        
        payload = {
            'file': img,
            'category': 'profile',
            'description': 'Profile image upload test'
        }
        
        response = self.client.post(url, payload, format='multipart')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        
        data = response.json()
        self.assertTrue(data['success'])
        self.assertEqual(data['message'], 'Media uploaded successfully.')
        
        # Verify custom response details
        asset_data = data['data']
        self.assertEqual(asset_data['media_type'], 'IMAGE')
        self.assertEqual(asset_data['width'], 10)
        self.assertEqual(asset_data['height'], 10)
        self.assertIsNotNone(asset_data['thumbnail'])
        
        # Check database
        asset = MediaAsset.objects.get(id=asset_data['id'])
        self.assertEqual(asset.category, 'profile')
        self.assertEqual(asset.description, 'Profile image upload test')
        self.assertTrue(os.path.exists(asset.file.path))
        self.assertTrue(os.path.exists(asset.thumbnail.path))

    def test_upload_large_image_resizing(self):
        url = reverse('media_upload')
        # Create a large image of 2000px width
        img = get_test_image(name='large_test.png', width=2000, height=1000)
        
        payload = {
            'file': img,
            'category': 'banners'
        }
        
        response = self.client.post(url, payload, format='multipart')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        
        data = response.json()
        asset_data = data['data']
        
        # Resized width should be capped at 1920
        self.assertEqual(asset_data['width'], 1920)
        # Height should scale proportionally: 1000 * (1920 / 2000) = 960
        self.assertEqual(asset_data['height'], 960)

    def test_upload_single_document(self):
        url = reverse('media_upload')
        payload = {
            'file': self.doc_file,
            'category': 'contracts'
        }
        
        response = self.client.post(url, payload, format='multipart')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        
        data = response.json()
        asset_data = data['data']
        self.assertEqual(asset_data['media_type'], 'DOCUMENT')
        self.assertIsNone(asset_data['thumbnail'])

    def test_bulk_upload_multiple_files(self):
        url = reverse('media_bulk_upload')
        img = get_test_image('bulk1.png')
        doc = SimpleUploadedFile("bulk2.txt", b"plain text content", content_type="text/plain")
        
        payload = {
            'file': [img, doc],
            'category': 'bulk-category'
        }
        
        response = self.client.post(url, payload, format='multipart')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        
        data = response.json()
        self.assertTrue(data['success'])
        self.assertEqual(len(data['data']), 2)

    def test_upload_size_validation_error(self):
        class MockFile:
            def __init__(self, size):
                self.size = size

        from mediaapp.validators import validate_file_size
        from django.core.exceptions import ValidationError

        with self.assertRaises(ValidationError) as ctx:
            validate_file_size(MockFile(101 * 1024 * 1024))
        
        self.assertIn("File size exceeds the limit of 100 MB", str(ctx.exception))

    def test_upload_extension_validation_error(self):
        url = reverse('media_upload')
        # Upload an unsupported file type
        unsupported_file = SimpleUploadedFile("script.py", b"print('hello')", content_type="text/x-python")
        
        payload = {
            'file': unsupported_file
        }
        
        response = self.client.post(url, payload, format='multipart')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        
        data = response.json()
        self.assertFalse(data['success'])
        self.assertIn("script.py - file: File extension '.py' is not supported.", data['errors'][0])

    def test_list_media_with_filters_and_pagination(self):
        url = reverse('media_list')
        
        # Add another asset to test listing and search
        MediaAsset.objects.create(
            media_type='IMAGE',
            category='avatar',
            file_type='image/png',
            original_name='avatar_pic.png',
            stored_name='stored_avatar.png',
            file=SimpleUploadedFile('stored_avatar.png', b'image data', content_type='image/png'),
            mime_type='image/png',
            extension='png',
            size=10,
            uploaded_by=self.user,
            status='ACTIVE'
        )

        # GET request to list
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        data = response.json()
        self.assertTrue(data['success'])
        
        # Checking pagination wrapper
        paginated_data = data['data']
        self.assertEqual(paginated_data['count'], 2)
        self.assertEqual(len(paginated_data['results']), 2)

        # Test filtering by category
        response = self.client.get(f"{url}?category=invoice")
        data = response.json()
        self.assertEqual(data['data']['count'], 1)
        self.assertEqual(data['data']['results'][0]['category'], 'invoice')

        # Test search
        response = self.client.get(f"{url}?search=avatar")
        data = response.json()
        self.assertEqual(data['data']['count'], 1)
        self.assertEqual(data['data']['results'][0]['original_name'], 'avatar_pic.png')

    def test_retrieve_media_detail(self):
        url = reverse('media_detail', kwargs={'pk': self.test_asset.id})
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        data = response.json()
        self.assertTrue(data['success'])
        self.assertEqual(data['data']['original_name'], 'document.pdf')

    def test_update_media_detail(self):
        url = reverse('media_detail', kwargs={'pk': self.test_asset.id})
        payload = {
            'category': 'updated_category',
            'description': 'Updated description',
            'status': 'INACTIVE'
        }
        
        response = self.client.patch(url, payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        data = response.json()
        self.assertTrue(data['success'])
        self.assertEqual(data['data']['category'], 'updated_category')
        self.assertEqual(data['data']['description'], 'Updated description')
        self.assertEqual(data['data']['status'], 'INACTIVE')

    def test_soft_delete_media(self):
        url = reverse('media_detail', kwargs={'pk': self.test_asset.id})
        
        # Soft delete
        response = self.client.delete(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        # Retrieve from db and verify is_deleted flag
        self.test_asset.refresh_from_db()
        self.assertTrue(self.test_asset.is_deleted)
        self.assertEqual(self.test_asset.status, 'INACTIVE')
        
        # Soft deleted files are excluded from active list view
        list_url = reverse('media_list')
        list_response = self.client.get(list_url)
        data = list_response.json()
        self.assertEqual(data['data']['count'], 0)

    def test_bulk_delete_media(self):
        # Create second asset to test bulk delete
        asset2 = MediaAsset.objects.create(
            media_type='DOCUMENT',
            category='general',
            file_type='text/plain',
            original_name='log.txt',
            stored_name='stored_log.txt',
            file=SimpleUploadedFile('stored_log.txt', b'log details', content_type='text/plain'),
            mime_type='text/plain',
            extension='txt',
            size=11,
            uploaded_by=self.user,
            status='ACTIVE'
        )

        url = reverse('media_bulk_delete')
        payload = {
            'ids': [str(self.test_asset.id), str(asset2.id)]
        }
        
        response = self.client.post(url, payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        data = response.json()
        self.assertEqual(data['data']['deleted_count'], 2)
        
        self.test_asset.refresh_from_db()
        asset2.refresh_from_db()
        
        self.assertTrue(self.test_asset.is_deleted)
        self.assertTrue(asset2.is_deleted)

    def test_physical_file_delete_on_hard_delete(self):
        file_path = self.test_asset.file.path
        self.assertTrue(os.path.exists(file_path))

        # Permanently delete the asset from db
        self.test_asset.delete()

        # Check that post_delete signal cleaned up the physical file
        self.assertFalse(os.path.exists(file_path))
