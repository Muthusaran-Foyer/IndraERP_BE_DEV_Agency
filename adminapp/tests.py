import datetime
from django.test import TestCase
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework import status
from adminapp import models as app_models

User = get_user_model()

class AdminAdditionalAPIListTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username="admin_test_user",
            password="testpassword123",
            email="admin_test_user@example.com"
        )
        self.client.force_authenticate(user=self.user)

        # 1. Bank Details
        self.bank_details = app_models.TblSystemsetupBankdetails.objects.create(
            b_name="Admin Test Bank",
            b_address="Admin Test Address",
            b_account_no="987654321",
            created_by=self.user,
            deleted=False
        )

        # 2. System Setup
        self.system_setup = app_models.TblSystemsetup.objects.create(
            company_name="Admin Test Company",
            company_country="USA",
            bankdetails=self.bank_details,
            created_by=self.user,
            deleted=False
        )

        # 2. Document Master
        self.document_master = app_models.TblDocumentMaster.objects.create(
            autogen_formname="Invoice",
            autogen_type="INV",
            workflow_status=1,
            com_key=1
        )

        # 3. Master Role
        self.master_role = app_models.TblMasterRole.objects.create(
            role_name="Administrator",
            role_code="ADMIN",
            created_by=self.user,
            deleted=False
        )

        # 4. Form Master
        self.form_master = app_models.TblFormMaster.objects.create(
            form_name="InvoiceForm",
            form_group="Finance",
            deleted=0
        )



    def test_all_additional_endpoints(self):
        endpoints = [
            ('tblsystemsetup_additional', 'created_by'),
            ('tbldocumentmaster_additional', None),
            ('tblmasterrole_additional', 'created_by'),
            ('tblformmaster_additional', None),
            ('tblsystemsetupbankdetails_additional', None),
        ]

        for name, fk_field in endpoints:
            url = reverse(name)
            response = self.client.get(url)
            self.assertEqual(response.status_code, status.HTTP_200_OK, f"Endpoint {name} returned status {response.status_code}")
            
            data = response.json()
            if isinstance(data, dict) and "results" in data:
                data = data["results"]
            self.assertGreater(len(data), 0, f"Endpoint {name} returned empty data list")
            
            if fk_field:
                # Verify depth=1 serialization (FK field should be serialized as an object/dict)
                self.assertIsInstance(data[0][fk_field], dict, f"Endpoint {name} field {fk_field} is not serialized as a dict")


class AdminSystemsetupBankdetailsTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username="admin_test_user_bank",
            password="testpassword123",
            email="admin_test_user_bank@example.com"
        )
        self.client.force_authenticate(user=self.user)

        self.bank = app_models.TblSystemsetupBankdetails.objects.create(
            b_name="Deutsche Bank",
            b_address="Frankfurt",
            b_account_no="DE1234567890",
            created_by=self.user,
            created_date=timezone.now(),
            deleted=False
        )

        self.system_setup = app_models.TblSystemsetup.objects.create(
            company_name="Bank Test Company",
            company_country="DE",
            bankdetails=self.bank,
            created_by=self.user,
            deleted=False
        )

    def test_crud_endpoints(self):
        # 1. GET list
        url = reverse('tblsystemsetupbankdetails_crud')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]['b_name'], "Deutsche Bank")

        # 2. GET detail
        url_detail = reverse('tblsystemsetupbankdetails_crud') + f"?id={self.bank.id}"
        response_detail = self.client.get(url_detail)
        self.assertEqual(response_detail.status_code, status.HTTP_200_OK)
        self.assertEqual(response_detail.data['b_name'], "Deutsche Bank")

        # 3. POST create
        url_post = reverse('tblsystemsetupbankdetails_crud')
        post_data = {
            "b_name": "Commerzbank",
            "address": "Berlin",
            "b_account_no": "DE0987654321",
            "deleted": False
        }
        response_post = self.client.post(url_post, post_data, format='json')
        self.assertEqual(response_post.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response_post.data['b_name'], "Commerzbank")

        # 4. PUT update
        url_put = reverse('tblsystemsetupbankdetails_crud')
        put_data = {
            "id": self.bank.id,
            "b_name": "Deutsche Bank Updated",
            "address": "Munich",
            "b_account_no": "DE1234567890",
            "deleted": False
        }
        response_put = self.client.put(url_put, put_data, format='json')
        self.assertEqual(response_put.status_code, status.HTTP_200_OK)
        self.assertEqual(response_put.data['b_name'], "Deutsche Bank Updated")

        # 5. PATCH partial update
        url_patch = reverse('tblsystemsetupbankdetails_crud')
        patch_data = {
            "id": self.bank.id,
            "address": "Hamburg"
        }
        response_patch = self.client.patch(url_patch, patch_data, format='json')
        self.assertEqual(response_patch.status_code, status.HTTP_200_OK)
        self.assertEqual(response_patch.data['address'], "Hamburg")

        # 6. DELETE
        url_delete = reverse('tblsystemsetupbankdetails_crud') + f"?id={self.bank.id}"
        response_delete = self.client.delete(url_delete)
        self.assertEqual(response_delete.status_code, status.HTTP_200_OK)
        self.assertFalse(app_models.TblSystemsetupBankdetails.objects.filter(pk=self.bank.id).exists())

    def test_search_endpoint(self):
        url = reverse('tblsystemsetupbankdetails_search') + "?search=Deutsche"
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        import json
        data = json.loads(response.content)
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]['b_name'], "Deutsche Bank")

    def test_filter_endpoint(self):
        url = reverse('tblsystemsetupbankdetails_filter') + f"?b_pid={self.system_setup.id}"
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        import json
        data = json.loads(response.content)
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]['b_name'], "Deutsche Bank")

    def test_systemsetup_get_bankdetails_depth(self):
        url = reverse('tblsystemsetup_crud') + f"?id={self.system_setup.id}"
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        payload = response.json()
        item = payload['data'] if isinstance(payload, dict) and 'data' in payload else payload
        self.assertIn('bankdetails', item)
        self.assertIsInstance(item['bankdetails'], dict)
        self.assertEqual(item['bankdetails']['b_name'], "Deutsche Bank")
        self.assertEqual(item['bankdetails']['b_account_no'], "DE1234567890")

    def test_system_setup_configuration_issues(self):
        # 1. Update system setup with test values for country code, logo, smtp, dateformat, and city
        self.system_setup.company_country = "101"
        self.system_setup.company_logo = "logos/company_logo.png"
        self.system_setup.smtphostname = "smtp.example.com"
        self.system_setup.dateformat = "%d/%m/%Y"
        self.system_setup.compant_city = "Munich"
        self.system_setup.save()

        # 2. Call GET endpoint without ID (pre-population payload test)
        url = reverse('tblsystemsetup_crud')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        payload = response.json()
        data = payload['data'] if isinstance(payload, dict) and 'data' in payload else payload

        # Verify 5 issue fixes
        self.assertEqual(data.get('country_name'), 'India')  # 1. Country resolved
        self.assertIn('/media/logos/company_logo.png', data.get('company_logo_url', ''))  # 2. Logo URL built
        self.assertTrue(data.get('is_smtp_configured'))  # 3. SMTP configured
        self.assertEqual(data.get('dateformat_display'), 'DD/MM/YYYY')  # 4. Date format readable
        self.assertEqual(data.get('company_city'), 'Munich')  # 5. City alias & pre-population object



