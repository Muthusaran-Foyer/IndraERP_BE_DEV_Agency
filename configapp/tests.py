import datetime
from django.test import TestCase
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework import status
from configapp import models as app_models

User = get_user_model()

class ConfigAdditionalAPIListTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username="config_test_user",
            password="testpassword123",
            email="config_test_user@example.com"
        )
        self.client.force_authenticate(user=self.user)

        # 1. Master Uom
        self.uom = app_models.TblMasterUom.objects.create(
            uom_name="Pcs",
            created_by=self.user,
            deleted=False
        )

        # 2. Sales Org
        self.sales_org = app_models.TblSalesOrganization.objects.create(
            org_code="SO-001",
            org_name="North Region",
            org_head_id=1,
            org_type=1,
            org_employee_ids="1,2,3",
            created_by=self.user,
            deleted=False
        )

        # 3. Sales Target
        self.sales_target = app_models.TblSalesTarget.objects.create(
            financial_year="2026-2027",
            created_by=self.user,
            deleted=False
        )

        # 4. Company Details
        self.company = app_models.TblMasterCompanydetails.objects.create(
            com_name="Test Company",
            com_displayname="Test Company Disp",
            created_by=self.user,
            deleted=False
        )

        # 5. Company Contacts
        self.contact = app_models.TblMasterCompanycontacts.objects.create(
            first_name="Jane",
            last_name="Doe",
            com=self.company,
            com_key=1,
            created_by=self.user,
            deleted=False
        )

        # 6. Company Bank
        self.bank = app_models.TblMasterCompanybank.objects.create(
            b_pid=self.company,
            b_name="Test Bank",
            address="Test Address",
            b_account_no="12345",
            com_key=1,
            created_by=self.user,
            deleted=False
        )

        # 7. Comm (Communication details)
        self.comm = app_models.TblMasterComm.objects.create(
            com=self.company,
            communication="Test communication",
            created_by=self.user,
            deleted=False
        )

        # 8. ProductCategory
        self.category = app_models.TblProductCategory.objects.create(
            pg_name="Electronics",
            pg_type=1,
            cat_code=100,
            cat_name="Elec",
            created_by=self.user,
            deleted=False
        )

        # 9. Product Group
        self.product_group = app_models.TblProductgroup.objects.create(
            pg_code="PG-001",
            pg_name="Laptops",
            pg_type=1,
            pg_parent_id=self.category,
            created_by=self.user,
            deleted=False
        )

        # 10. Product Master
        self.product = app_models.TblProductMaster.objects.create(
            p_code="PRD-001",
            p_name="Laptop",
            p_uom=self.uom,
            p_category_id=self.category,
            p_subcategory_id=self.product_group,
            p_packing_quantity=1,
            p_rol=5,
            p_msl=10,
            created_by=self.user,
            deleted=False
        )

        # 11. Payment Terms
        self.payment_term = app_models.TblPaymentTerms.objects.create(
            pt_name="30 Days Net",
            created_by=self.user,
            deleted=False
        )

        # 12. Store Master
        self.store = app_models.TblStoremaster.objects.create(
            sm_name="Main Store",
            sm_store_user=self.user,
            sm_entered_by=self.user,
            sm_delete_status=False
        )

        # 13. Store Details
        self.store_detail = app_models.TblStoredetails.objects.create(
            sd_sm_id=self.store,
            sd_itemcode=self.product,
            sd_opening_stock=10.0,
            sd_opening_rate=5.0
        )

        # 14. Catalog Master
        self.catalog_master = app_models.TblProductcatalogMaster.objects.create(
            pc_name="Summer Catalog",
            pc_code="SUM-2026",
            pc_product_category=1,
            created_by=self.user,
            deleted=False
        )

        # 15. Product Catalog
        self.catalog = app_models.TblProductcatalog.objects.create(
            ProductCatalog_Master_id=self.catalog_master,
            product_id=self.product,
            product_uom=self.uom,
            product_category_code=self.category,
            product_subcategory_code=self.product_group,
            unit_price1=10.0,
            unit_price2=12.0,
            unit_price3=14.0,
            unit_price4=16.0,
            last_price_rewise_date=timezone.now(),
            created_by=self.user,
            deleted=False
        )

    def test_all_additional_endpoints(self):
        endpoints = [
            ('tblmasteruom_additional', 'created_by'),
            ('tblsalesorganization_additional', 'created_by'),
            ('tblsalestarget_additional', 'created_by'),
            ('tblmastercompanydetails_additional', 'created_by'),
            ('tblmastercompanycontacts_additional', 'com'),
            ('tblmastercompanybank_additional', 'b_pid'),
            ('tblmastercomm_additional', 'com'),
            ('tblproductcategory_additional', 'created_by'),
            ('tblproductgroup_additional', 'pg_parent_id'),
            ('tblproductmaster_additional', 'p_uom'),
            ('tblpaymentterms_additional', 'created_by'),
            ('tblstoremaster_additional', 'sm_store_user'),
            ('tblstoredetails_additional', 'sd_sm_id'),
            ('tblproductcatalogmaster_additional', 'created_by'),
            ('tblproductcatalog_additional', 'product_id'),
        ]

        for name, fk_field in endpoints:
            url = reverse(name)
            response = self.client.get(url)
            self.assertEqual(response.status_code, status.HTTP_200_OK, f"Endpoint {name} returned status {response.status_code}")
            
            data = response.json()
            if isinstance(data, dict) and "results" in data:
                data = data["results"]
            self.assertGreater(len(data), 0, f"Endpoint {name} returned empty data list")
            
            # Verify depth=1 serialization (FK field should be serialized as an object/dict)
            self.assertIsInstance(data[0][fk_field], dict, f"Endpoint {name} field {fk_field} is not serialized as a dict")

    def test_filter_by_parent_fields_and_by_bpid_endpoints(self):
        # Helper to extract list from wrapped response
        def get_list(response):
            res_json = response.json()
            if isinstance(res_json, dict):
                if 'data' in res_json:
                    return res_json['data']
                if 'results' in res_json:
                    return res_json['results']
            return res_json

        # 1. Test filtering existing CRUD endpoints via query params
        url_contacts = reverse('tblmastercompanycontacts_crud') + f"?com={self.company.id}"
        response_contacts = self.client.get(url_contacts)
        self.assertEqual(response_contacts.status_code, status.HTTP_200_OK)
        contacts_list = get_list(response_contacts)
        self.assertEqual(len(contacts_list), 1)
        self.assertEqual(contacts_list[0]['first_name'], "Jane")

        url_bank = reverse('tblmastercompanybank_crud') + f"?b_pid={self.company.id}"
        response_bank = self.client.get(url_bank)
        self.assertEqual(response_bank.status_code, status.HTTP_200_OK)
        bank_list = get_list(response_bank)
        self.assertEqual(len(bank_list), 1)
        self.assertEqual(bank_list[0]['b_name'], "Test Bank")

        url_comm = reverse('tblmastercomm_crud') + f"?com={self.company.id}"
        response_comm = self.client.get(url_comm)
        self.assertEqual(response_comm.status_code, status.HTTP_200_OK)
        comm_list = get_list(response_comm)
        self.assertEqual(len(comm_list), 1)
        self.assertEqual(comm_list[0]['communication'], "Test communication")

        # 2. Test dedicated GET by ID endpoints
        url_by_com_contacts = reverse('tblmastercompanycontacts_by_com') + f"?com={self.company.id}"
        resp_by_com_contacts = self.client.get(url_by_com_contacts)
        self.assertEqual(resp_by_com_contacts.status_code, status.HTTP_200_OK)
        self.assertEqual(len(get_list(resp_by_com_contacts)), 1)

        url_by_bpid_bank = reverse('tblmastercompanybank_by_bpid') + f"?b_pid={self.company.id}"
        resp_by_bpid_bank = self.client.get(url_by_bpid_bank)
        self.assertEqual(resp_by_bpid_bank.status_code, status.HTTP_200_OK)
        self.assertEqual(len(get_list(resp_by_bpid_bank)), 1)

        url_by_com_comm = reverse('tblmastercomm_by_com') + f"?com={self.company.id}"
        resp_by_com_comm = self.client.get(url_by_com_comm)
        self.assertEqual(resp_by_com_comm.status_code, status.HTTP_200_OK)
        self.assertEqual(len(get_list(resp_by_com_comm)), 1)

    def test_storemaster_dropdown(self):
        url = reverse('tblstoremaster_dropdown')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        if isinstance(data, dict):
            if 'data' in data:
                data = data['data']
            elif 'results' in data:
                data = data['results']
        self.assertGreater(len(data), 0)
        
        store_entry = data[0]
        required_fields = [
            'id', 'sm_code', 'sm_name', 'sm_store_user', 'sm_country',
            'sm_state', 'sm_city', 'sm_zipcode', 'sm_addressline1', 'sm_addressline2'
        ]
        for field in required_fields:
            self.assertIn(field, store_entry)

    def test_print_template_menu_type_filtering(self):
        # Helper to extract list from wrapped response
        def get_list(response):
            res_json = response.json()
            if isinstance(res_json, dict):
                if 'data' in res_json:
                    return res_json['data']
                if 'results' in res_json:
                    return res_json['results']
            return res_json

        # Create print templates with different menu types
        app_models.TblPrintTemplate.objects.create(
            template_code="TEMP-01",
            template_name="Template A",
            menu_type="enquiry",
            created_by=self.user,
            deleted=False
        )
        app_models.TblPrintTemplate.objects.create(
            template_code="TEMP-02",
            template_name="Template B",
            menu_type="order",
            created_by=self.user,
            deleted=False
        )

        # 1. Test TblPrintTemplateCRUD GET filtering by menu_type
        url_crud = reverse('tblprinttemplate_crud') + "?menu_type=enquiry"
        response = self.client.get(url_crud)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = get_list(response)
        self.assertTrue(any(item['template_name'] == "Template A" for item in data))
        self.assertTrue(all(item['menu_type'] == "enquiry" for item in data))

        # 2. Test TblPrintTemplateFilter GET filtering by menu_type
        url_filter = reverse('tblprinttemplate_filter') + "?menu_type=order"
        response_filter = self.client.get(url_filter)
        self.assertEqual(response_filter.status_code, status.HTTP_200_OK)
        import json
        data_filter = json.loads(response_filter.content)
        self.assertTrue(any(item['template_name'] == "Template B" for item in data_filter))
        self.assertTrue(all(item['menu_type'] == "order" for item in data_filter))

    def test_master_companycontacts_advanced_filtering(self):
        # Create contacts with different properties
        company2 = app_models.TblMasterCompanydetails.objects.create(
            com_name="Another Company",
            com_displayname="Another Company Disp",
            created_by=self.user,
            deleted=False
        )

        contact1 = app_models.TblMasterCompanycontacts.objects.create(
            com=self.company,
            title="Mr.",
            first_name="Alice",
            last_name="Smith",
            job_title="Engineer",
            phone="111-222",
            email="alice@example.com",
            com_key=10,
            created_by=self.user,
            deleted=False
        )
        contact2 = app_models.TblMasterCompanycontacts.objects.create(
            com=company2,
            title="Ms.",
            first_name="Bob",
            last_name="Johnson",
            job_title="Manager",
            phone="333-444",
            email="bob@example.com",
            com_key=20,
            created_by=self.user,
            deleted=False
        )

        # 1. Filter by com_id
        url = reverse('tblmastercompanycontacts_filter') + f"?com_id={company2.id}"
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        import json
        data = json.loads(response.content)
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]['first_name'], "Bob")

        # 2. Filter by first_name
        url = reverse('tblmastercompanycontacts_filter') + "?first_name=Alice"
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = json.loads(response.content)
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]['first_name'], "Alice")

        # 3. Filter by job_title
        url = reverse('tblmastercompanycontacts_filter') + "?job_title=Manager"
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = json.loads(response.content)
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]['first_name'], "Bob")

        # 4. Filter by email
        url = reverse('tblmastercompanycontacts_filter') + "?email=alice@example.com"
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = json.loads(response.content)
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]['first_name'], "Alice")

        # 5. Filter by com_key
        url = reverse('tblmastercompanycontacts_filter') + "?com_key=20"
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = json.loads(response.content)
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]['first_name'], "Bob")

    def test_sales_organization_org_code_autogen(self):
        new_org = app_models.TblSalesOrganization.objects.create(
            org_name="South Region",
            org_head_id=1,
            org_type=1,
            org_employee_ids="4,5,6",
            created_by=self.user,
            deleted=False
        )
        self.assertIsNotNone(new_org.org_code)
        self.assertTrue(new_org.org_code.startswith("ORG-"))


class CompanyCRMAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username="crm_test_user",
            password="testpassword123",
            email="crm_test_user@example.com"
        )
        self.client.force_authenticate(user=self.user)

        self.company = app_models.TblMasterCompanydetails.objects.create(
            com_name="Acme Trading Corp",
            created_by=self.user,
            deleted=False
        )

        self.contact = app_models.TblMasterCompanycontacts.objects.create(
            first_name="John",
            last_name="Doe",
            com=self.company,
            created_by=self.user,
            deleted=False
        )

    def test_company_notes_crud_and_pin(self):
        # 1. Create note
        url = reverse('company_notes_list_create')
        payload = {
            "company_id": self.company.id,
            "contact": self.contact.id,
            "subject": "Q4 Strategic Meeting",
            "note_text": "Agreed on contract terms for 2026 Q4 delivery.",
            "note_type": "Meeting Note",
            "is_pinned": True
        }
        res = self.client.post(url, data=payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        note_id = res.data['data']['id']

        # 2. List notes
        res = self.client.get(f"{url}?company_id={self.company.id}")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(res.data['data']), 1)

        # 3. Toggle pin
        pin_url = reverse('company_notes_toggle_pin', kwargs={'pk': note_id})
        res = self.client.post(pin_url)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertFalse(res.data['is_pinned'])

        # 4. Delete note
        detail_url = reverse('company_notes_detail', kwargs={'pk': note_id})
        res = self.client.delete(detail_url)
        self.assertEqual(res.status_code, status.HTTP_200_OK)

    def test_company_activities_crud_and_complete(self):
        # 1. Create activity
        url = reverse('company_activities_list_create')
        payload = {
            "company_id": self.company.id,
            "contact": self.contact.id,
            "title": "Follow up call with client",
            "description": "Discuss product pricing and shipment schedule.",
            "activity_type": "Call",
            "priority": "High",
            "due_date": "2026-10-10",
            "assigned_to": self.user.id
        }
        res = self.client.post(url, data=payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        act_id = res.data['data']['id']

        # 2. Complete activity
        comp_url = reverse('company_activities_complete', kwargs={'pk': act_id})
        res = self.client.post(comp_url)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['data']['status'], 'Completed')

    def test_company_history_and_signals(self):
        # 1. Create note to trigger history signal
        app_models.TblCompanyNotes.objects.create(
            com=self.company,
            subject="Signal Test Note",
            note_text="Testing automated signal logger.",
            created_by=self.user
        )

        # 2. Verify history endpoint
        url = reverse('company_history_list') + f"?company_id={self.company.id}"
        res = self.client.get(url)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertTrue(len(res.data['data']) >= 1)

    def test_company_mail_send_and_list(self):
        url = reverse('company_mails_send')
        payload = {
            "company_id": self.company.id,
            "contact_id": self.contact.id,
            "recipient_email": "john.doe@example.com",
            "subject": "Order Confirmation #ORD-2026-99",
            "body_html": "<p>Hello John, your order has been confirmed.</p>"
        }
        res = self.client.post(url, data=payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)

        list_url = reverse('company_mails_list') + f"?company_id={self.company.id}"
        res = self.client.get(list_url)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(res.data['data']), 1)




