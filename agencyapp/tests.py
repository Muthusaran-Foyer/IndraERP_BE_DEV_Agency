import datetime
from django.test import TestCase
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework import status
from agencyapp import models as app_models
from configapp import models as config_models

User = get_user_model()

class AgencyAdditionalAPIListTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username="agency_test_user",
            password="testpassword123",
            email="agency_test_user@example.com"
        )
        self.client.force_authenticate(user=self.user)

        # Create basic configapp models for FKs
        self.company = config_models.TblMasterCompanydetails.objects.create(
            com_name="Test Company",
            com_displayname="Test Company Disp",
            deleted=False
        )

        self.contact = config_models.TblMasterCompanycontacts.objects.create(
            first_name="Jane",
            last_name="Doe",
            com=self.company,
            com_key=1,
            deleted=False
        )

        self.payment_term = config_models.TblPaymentTerms.objects.create(
            pt_name="30 Days Net",
            deleted=False
        )

        self.uom = config_models.TblMasterUom.objects.create(
            uom_name="Pcs",
            deleted=False
        )

        self.category = config_models.TblProductCategory.objects.create(
            pg_name="Electronics",
            pg_type=1,
            cat_code=100,
            cat_name="Elec",
            deleted=False
        )

        self.product_group = config_models.TblProductgroup.objects.create(
            pg_code="PG-001",
            pg_name="Laptops",
            pg_type=1,
            pg_parent_id=self.category,
            deleted=False
        )

        self.product = config_models.TblProductMaster.objects.create(
            p_code="PRD-001",
            p_name="Laptop",
            p_uom=self.uom,
            p_category_id=self.category,
            p_subcategory_id=self.product_group,
            p_packing_quantity=1,
            p_rol=5,
            p_msl=10,
            deleted=False
        )

        self.store = config_models.TblStoremaster.objects.create(
            sm_name="Main Store",
            sm_store_user=self.user,
            sm_delete_status=False
        )

        # Create agencyapp instances
        self.enquiry = app_models.TblEnquiryheader.objects.create(
            e_code="ENQ-001",
            e_type=1,
            e_date=timezone.now(),
            e_customer_id=self.company,
            e_contact_id=self.contact,
            e_sales_person=self.user,
            com_key=1,
            deleted=False
        )

        self.enquiry_detail = app_models.TblEnquirydetails.objects.create(
            ed_pid=self.enquiry,
            ed_product_id=self.product,
            ed_quantity=10
        )

        self.quotation = app_models.TblQuotationheader.objects.create(
            q_code="QUO-001",
            q_type=1,
            q_date=datetime.date.today(),
            q_customer_id=self.company,
            q_enquiry_id=self.enquiry,
            q_payment_terms=self.payment_term,
            q_sales_person=self.user,
            q_approved_status=1,
            q_approver=1,
            q_price_type=1,
            q_currency_code="USD",
            q_delivery_terms="FOB",
            q_validity_days=30,
            q_freight_cost=0,
            com_key=1,
            deleted=False
        )

        self.quotation_detail = app_models.TblQuotationdetails.objects.create(
            qd_pid=self.quotation,
            qd_product_id=self.product,
            qd_quantity=10,
            qd_uom="Pcs",
            qd_catalog_price_type=1
        )

        self.order = app_models.TblMasterOrder.objects.create(
            so_code="SO-001",
            so_order_date=datetime.date.today(),
            so_sales_person_id=self.user,
            so_order_type=1,
            so_cutomer_id=self.company,
            so_supplier_id=self.company,
            so_cus_payment_term_id=self.payment_term,
            so_quotation_id=self.quotation,
            so_approval=1,
            so_discount=0.00,
            so_price_type=1,
            so_product_type=1,
            com_key=1,
            deleted=False
        )

        self.order_detail = app_models.TblOrderDetails.objects.create(
            agen_trad_po="PO-001",
            agen_trad_po_id=self.order,
            category_id=self.product_group,
            product_id=self.product,
            quantity=10,
            pending_quantity=10,
            ship_issued_quantity=0,
            return_quantity=0,
            close_quantity=0
        )

        self.offer = app_models.TblOffersMaster.objects.create(
            com_id=self.company,
            cust_id=self.company,
            offer_no="OFFER-001",
            offer_date=timezone.now(),
            payment_terms=self.payment_term,
            contact_person=self.contact,
            validity_days=30,
            validity_date=timezone.now(),
            deleted=False,
            com_key=1
        )

        self.offer_detail = app_models.TblOfferDetails.objects.create(
            offer_id=self.offer,
            category_id=self.category,
            product_id=self.product,
            com_key=1
        )

        self.schedule = app_models.TblSchedule.objects.create(
            sh_code="SCH-001",
            sh_type=1,
            sh_order_id=self.order,
            sh_order_detail_id=self.order_detail,
            sh_product_id=self.product,
            sh_sales_person=self.user,
            sh_store_code=self.store,
            sh_order_quantity=10,
            sh_sheduled_quantity=10,
            sh_date=timezone.now(),
            sup_sh_date=timezone.now(),
            com_key=1,
            deleted=False
        )

        self.shipment = app_models.TblShipmentHeader.objects.create(
            s_code="SHIP-001",
            s_type=1,
            s_cust_sup=self.company,
            s_supplier_id=self.company,
            s_sales_person=self.user,
            s_schedule_id="1",
            s_status=1,
            is_sent_customer=False,
            com_key=1,
            deleted=False
        )

        self.shipment_detail = app_models.TblShipmentDetails.objects.create(
            sd_pid=self.shipment.id,
            sd_type=1,
            sd_schedule_id=self.schedule,
            sd_order_detail_id=self.order_detail,
            sd_product_id=self.product,
            sd_scheduled_quantity=10,
            sd_quantity=10
        )

        self.debit_note = app_models.TblGeneratedebitnote.objects.create(
            dn_code="DN-001",
            dn_shipment_id=self.shipment,
            dn_shipment_amount=100.0,
            dn_status=1,
            dn_fob_status=1,
            com_key=1
        )

    def test_enquiry_additional_list(self):
        url = reverse('tblenquiryheader_additional')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        # Check that ForeignKeys are depth=1 serialized (nested dicts instead of IDs)
        data = response.json()
        if isinstance(data, dict) and "results" in data:
            data = data["results"]
        self.assertGreater(len(data), 0)
        self.assertEqual(data[0]['e_customer_id']['com_displayname'], "Test Company Disp")
        self.assertEqual(data[0]['e_sales_person']['display_name'], "agency_test_user")
        self.assertEqual(data[0]['TblEnquiryheaderindetails'][0]['ed_product_id']['p_name'], "Laptop")

    def test_quotation_additional_list(self):
        url = reverse('tblquotationheader_additional')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        if isinstance(data, dict) and "results" in data:
            data = data["results"]
        self.assertGreater(len(data), 0)
        self.assertEqual(data[0]['q_customer_id']['com_displayname'], "Test Company Disp")
        self.assertEqual(data[0]['q_enquiry_id']['e_code'], "ENQ-001")
        self.assertEqual(data[0]['q_payment_terms']['pt_name'], "30 Days Net")
        self.assertEqual(data[0]['TblQuotationheaderinQuotationdetails'][0]['qd_product_id']['p_name'], "Laptop")

    def test_master_order_additional_list(self):
        url = reverse('tblmasterorder_additional')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        if isinstance(data, dict) and "results" in data:
            data = data["results"]
        self.assertGreater(len(data), 0)
        self.assertEqual(data[0]['so_cutomer_id']['com_displayname'], "Test Company Disp")
        self.assertEqual(data[0]['so_supplier_id']['com_displayname'], "Test Company Disp")
        self.assertEqual(data[0]['so_sales_person_id']['display_name'], "agency_test_user")
        self.assertEqual(data[0]['agen_trad_po_idFROMTblMasterOrder'][0]['product_id']['p_name'], "Laptop")

    def test_offers_master_additional_list(self):
        url = reverse('tbloffersmaster_additional')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        if isinstance(data, dict) and "results" in data:
            data = data["results"]
        self.assertGreater(len(data), 0)
        self.assertEqual(data[0]['com_id']['com_displayname'], "Test Company Disp")
        self.assertEqual(data[0]['cust_id']['com_displayname'], "Test Company Disp")
        self.assertEqual(data[0]['payment_terms']['pt_name'], "30 Days Net")
        self.assertEqual(data[0]['OFFER_ID_inTblOffersMaster'][0]['product_id']['p_name'], "Laptop")

    def test_schedule_additional_list(self):
        url = reverse('tblschedule_additional')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        if isinstance(data, dict) and "results" in data:
            data = data["results"]
        self.assertGreater(len(data), 0)
        self.assertEqual(data[0]['sh_order_id']['so_code'], "SO-001")
        self.assertEqual(data[0]['sh_product_id']['p_name'], "Laptop")
        self.assertEqual(data[0]['sh_sales_person']['display_name'], "agency_test_user")
        self.assertEqual(data[0]['sh_store_code']['sm_name'], "Main Store")

    def test_shipment_header_additional_list(self):
        url = reverse('tblshipmentheader_additional')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        if isinstance(data, dict) and "results" in data:
            data = data["results"]
        self.assertGreater(len(data), 0)
        self.assertEqual(data[0]['s_cust_sup']['com_displayname'], "Test Company Disp")
        self.assertEqual(data[0]['s_supplier_id']['com_displayname'], "Test Company Disp")
        self.assertEqual(data[0]['s_sales_person']['display_name'], "agency_test_user")
        self.assertEqual(data[0]['TblShipmentDetails'][0]['sd_product_id']['p_name'], "Laptop")
        self.assertEqual(data[0]['TblShipmentDetails'][0]['sd_schedule_id']['sh_code'], "SCH-001")

    def test_debit_note_additional_list(self):
        # Associate schedule to shipment for ManyToMany depth check
        self.shipment.s_schedules.add(self.schedule)
        url = reverse('tblgeneratedebitnote_additional')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        if isinstance(data, dict) and "results" in data:
            data = data["results"]
        self.assertGreater(len(data), 0)
        shipment_data = data[0]['dn_shipment_id']
        self.assertEqual(shipment_data['s_code'], "SHIP-001")
        self.assertEqual(shipment_data['s_cust_sup']['com_displayname'], "Test Company Disp")
        self.assertEqual(shipment_data['s_supplier_id']['com_displayname'], "Test Company Disp")
        self.assertGreater(len(shipment_data['s_schedules']), 0)
        self.assertEqual(shipment_data['s_schedules'][0]['sh_code'], "SCH-001")
        order_data = shipment_data['s_schedules'][0]['sh_order_id']
        self.assertEqual(order_data['so_code'], "SO-001")
        self.assertIn('so_commision', order_data)
        self.assertIn('so_cus_delivery_terms', order_data)
        self.assertIn('so_cus_payment_term_id', order_data)
        self.assertIn('so_cus_currency', order_data)
        self.assertIn('so_sup_scno', order_data)
        self.assertIn('so_sup_sc_date', order_data)
        self.assertEqual(shipment_data['s_schedules'][0]['sh_order_id']['so_code'], "SO-001")

class AgencyDropdownAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username="dropdown_test_user",
            password="testpassword123",
            email="dropdown_test_user@example.com"
        )
        self.client.force_authenticate(user=self.user)

    def test_customer_and_supplier_dropdown_apis(self):
        # Create test companies with different cust_supp values
        cust_company = config_models.TblMasterCompanydetails.objects.create(
            com_name="Alpha Customer",
            cust_supp=0,
            deleted=False
        )
        supp_company = config_models.TblMasterCompanydetails.objects.create(
            com_name="Beta Supplier",
            cust_supp=1,
            deleted=False
        )
        both_company = config_models.TblMasterCompanydetails.objects.create(
            com_name="Gamma Both",
            cust_supp=2,
            deleted=False
        )
        deleted_company = config_models.TblMasterCompanydetails.objects.create(
            com_name="Deleted Customer",
            cust_supp=0,
            deleted=True
        )

        # Test Customer Dropdown API (/company/customer-dropdown/)
        cust_url = reverse('customer_company_dropdown')
        cust_resp = self.client.get(cust_url)
        self.assertEqual(cust_resp.status_code, status.HTTP_200_OK)
        res_json = cust_resp.json()
        cust_data = res_json['data'] if isinstance(res_json, dict) and 'data' in res_json else res_json

        cust_labels = [item['label'] for item in cust_data]
        self.assertIn("Alpha Customer", cust_labels)
        self.assertIn("Gamma Both", cust_labels)
        self.assertNotIn("Beta Supplier", cust_labels)
        self.assertNotIn("Deleted Customer", cust_labels)
        
        # Verify ordering and value/label structure
        alpha_item = next(item for item in cust_data if item['label'] == "Alpha Customer")
        self.assertEqual(alpha_item, {"value": cust_company.id, "label": "Alpha Customer"})

        # Test Supplier Dropdown API (/company/supplier-dropdown/)
        supp_url = reverse('supplier_company_dropdown')
        supp_resp = self.client.get(supp_url)
        self.assertEqual(supp_resp.status_code, status.HTTP_200_OK)
        res_json = supp_resp.json()
        supp_data = res_json['data'] if isinstance(res_json, dict) and 'data' in res_json else res_json

        supp_labels = [item['label'] for item in supp_data]
        self.assertIn("Beta Supplier", supp_labels)
        self.assertIn("Gamma Both", supp_labels)
        self.assertNotIn("Alpha Customer", supp_labels)
        self.assertNotIn("Deleted Customer", supp_labels)
        
        beta_item = next(item for item in supp_data if item['label'] == "Beta Supplier")
        self.assertEqual(beta_item, {"value": supp_company.id, "label": "Beta Supplier"})

        # Test alternative agency/ prefixed routes
        agency_cust_url = reverse('agency_customer_company_dropdown')
        agency_cust_resp = self.client.get(agency_cust_url)
        self.assertEqual(agency_cust_resp.status_code, status.HTTP_200_OK)

        agency_supp_url = reverse('agency_supplier_company_dropdown')
        agency_supp_resp = self.client.get(agency_supp_url)
        self.assertEqual(agency_supp_resp.status_code, status.HTTP_200_OK)

    def test_shipment_dropdown_api(self):
        # Create a company
        company = config_models.TblMasterCompanydetails.objects.create(
            com_name="Dropdown Ship Company",
            deleted=False
        )

        # Create an order
        order = app_models.TblMasterOrder.objects.create(
            so_code="SO-DRP-001",
            so_order_date=datetime.date.today(),
            so_sales_person_id=self.user,
            so_order_type=1,
            so_cutomer_id=company,
            so_supplier_id=company,
            so_approval=1,
            so_discount=0.00,
            so_price_type=1,
            so_product_type=1,
            com_key=1,
            deleted=False
        )

        order_detail = app_models.TblOrderDetails.objects.create(
            agen_trad_po="PO-DRP-001",
            agen_trad_po_id=order,
            quantity=10,
            pending_quantity=10,
            ship_issued_quantity=0,
            return_quantity=0,
            close_quantity=0
        )

        schedule = app_models.TblSchedule.objects.create(
            sh_code="SCH-DRP-001",
            sh_type=1,
            sh_order_id=order,
            sh_order_detail_id=order_detail,
            sh_order_quantity=10,
            sh_sheduled_quantity=10,
            sh_date=timezone.now(),
            sup_sh_date=timezone.now(),
            com_key=1,
            deleted=False
        )

        shipment = app_models.TblShipmentHeader.objects.create(
            s_code="SHIP-DRP-001",
            s_type=1,
            s_cust_sup=company,
            s_supplier_id=company,
            s_sales_person=self.user,
            s_schedule_id="1",
            s_status=1,
            is_sent_customer=False,
            com_key=1,
            deleted=False
        )

        shipment_detail = app_models.TblShipmentDetails.objects.create(
            sd_pid=shipment.id,
            sd_type=1,
            sd_schedule_id=schedule,
            sd_order_detail_id=order_detail,
            sd_scheduled_quantity=10,
            sd_quantity=10
        )

        # Call the shipment list endpoint
        url_list = reverse('shipment_dropdown')
        response_list = self.client.get(url_list, {'customer_id': company.id, 'module_type': 'Agency'})
        self.assertEqual(response_list.status_code, status.HTTP_200_OK)
        
        response_list_json = response_list.json()
        list_data = response_list_json.get('data', response_list_json)
        self.assertEqual(len(list_data), 1)
        self.assertEqual(list_data[0]['shipment_code'], "SHIP-DRP-001")
        self.assertEqual(list_data[0]['id'], shipment.id)

        # Call the shipment details endpoint using the returned ID
        url_detail = reverse('shipment_detail_dropdown')
        response_detail = self.client.get(url_detail, {'shipment_id': list_data[0]['id'], 'module_type': 'Agency'})
        self.assertEqual(response_detail.status_code, status.HTTP_200_OK)

        response_detail_json = response_detail.json()
        detail_data = response_detail_json.get('data', response_detail_json)
        self.assertEqual(len(detail_data), 1)
        self.assertEqual(detail_data[0]['order_code'], "SO-DRP-001")
        self.assertEqual(detail_data[0]['schedule_code'], "SCH-DRP-001")

        # Test string ID fallback on shipment header with s_order_code="4" and s_schedule_id="6"
        shipment_fallback = app_models.TblShipmentHeader.objects.create(
            s_code="SHIP-FLB-001",
            s_type=1,
            s_cust_sup=company,
            s_order_code="4",
            s_schedule_id="6",
            s_status=1,
            is_sent_customer=False,
            com_key=1,
            deleted=False
        )
        resp_flb = self.client.get(url_detail, {'shipment_id': shipment_fallback.id, 'module_type': 'Agency'})
        self.assertEqual(resp_flb.status_code, status.HTTP_200_OK)
        flb_data = resp_flb.json()
        flb_list = flb_data.get('data', flb_data)
        self.assertEqual(len(flb_list), 1)
        self.assertEqual(flb_list[0]['order_id'], 4)
        self.assertEqual(flb_list[0]['schedule_id'], 6)

    def test_customer_orders_dropdown_api(self):
        # Create a company
        company = config_models.TblMasterCompanydetails.objects.create(
            com_name="Order Dropdown Company",
            deleted=False
        )

        # Create an order
        order = app_models.TblMasterOrder.objects.create(
            so_code="SO-DRP-TEST",
            so_order_date=datetime.date.today(),
            so_sales_person_id=self.user,
            so_order_type=1,
            so_cutomer_id=company,
            so_supplier_id=company,
            so_approval=1,
            so_discount=0.00,
            so_price_type=1,
            so_product_type=1,
            com_key=1,
            deleted=False
        )

        url = reverse('customer_orders_dropdown') + f"?customer_id={company.id}"
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        data = response.json()
        results = data.get('results', data)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]['so_code'], "SO-DRP-TEST")

    def test_invoice_dropdown_agency_success(self):
        company = config_models.TblMasterCompanydetails.objects.create(
            com_name="Debit Note Dropdown Company",
            deleted=False
        )

        shipment = app_models.TblShipmentHeader.objects.create(
            s_code="SHIP-DN-001",
            s_type=1,
            s_cust_sup=company,
            s_supplier_id=company,
            s_sales_person=self.user,
            s_schedule_id="1",
            s_status=1,
            is_sent_customer=False,
            com_key=1,
            deleted=False
        )

        debit_note = app_models.TblGeneratedebitnote.objects.create(
            dn_code="DN-DRP-001",
            dn_shipment_id=shipment,
            dn_shipment_amount=100.0,
            dn_status=1,
            dn_fob_status=1,
            com_key=1,
            deleted=False
        )

        url = reverse('invoice_dropdown') + f"?customer_id={company.id}&module_type=Agency"
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.json()
        data = results.get('data', results)
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]['invoice_code'], "DN-DRP-001")

    def test_enquiry_dropdown_multi_module(self):
        company = config_models.TblMasterCompanydetails.objects.create(
            com_name="Enquiry Dropdown Company",
            deleted=False
        )

        enquiry_agency = app_models.TblEnquiryheader.objects.create(
            e_code="ENQ-AGENCY-001",
            e_type=1,
            e_date=timezone.now(),
            e_customer_id=company,
            e_sales_person=self.user,
            com_key=1,
            deleted=False
        )

        url_agency = reverse('enquiryheader_by_company_dropdown') + f"?company_id={company.id}&module_type=Agency"
        resp_agency = self.client.get(url_agency)
        self.assertEqual(resp_agency.status_code, status.HTTP_200_OK)
        data_agency = resp_agency.json()
        self.assertEqual(len(data_agency), 1)
        self.assertEqual(data_agency[0]['e_code'], "ENQ-AGENCY-001")

    def test_customer_offer_dropdown_api(self):
        company = config_models.TblMasterCompanydetails.objects.create(
            com_name="Offer Dropdown Company",
            deleted=False
        )

        payment_term = config_models.TblPaymentTerms.objects.create(
            pt_name="30 Days Net",
            deleted=False
        )

        # Create agency quotation
        quotation_agency = app_models.TblQuotationheader.objects.create(
            q_code="QUO-AG-001",
            q_type=1,
            q_date=datetime.date.today(),
            q_customer_id=company,
            q_payment_terms=payment_term,
            q_sales_person=self.user,
            q_approved_status=1,
            q_approver=1,
            q_price_type=1,
            q_currency_code="USD",
            q_delivery_terms="FOB",
            q_validity_days=30,
            q_freight_cost=0,
            q_total_value=5000.0,
            com_key=1,
            deleted=False
        )

        # 1. Missing customer_id -> 400
        url_missing = reverse('customer_offer_dropdown')
        resp_missing = self.client.get(url_missing)
        self.assertEqual(resp_missing.status_code, status.HTTP_400_BAD_REQUEST)

        # 2. Invalid module_type -> 400
        url_invalid = f"{reverse('customer_offer_dropdown')}?customer_id={company.id}&module_type=Invalid"
        resp_invalid = self.client.get(url_invalid)
        self.assertEqual(resp_invalid.status_code, status.HTTP_400_BAD_REQUEST)

        # 3. Agency Customer Offer Dropdown -> 200
        url_agency = f"{reverse('customer_offer_dropdown')}?customer_id={company.id}&module_type=Agency"
        resp_agency = self.client.get(url_agency)
        self.assertEqual(resp_agency.status_code, status.HTTP_200_OK)
        data_agency = resp_agency.json()
        self.assertEqual(len(data_agency), 1)
        self.assertEqual(data_agency[0]['q_code'], "QUO-AG-001")
        self.assertEqual(data_agency[0]['offer_code'], "QUO-AG-001")


class QualitySpecificationAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username="qs_test_user",
            password="testpassword123",
            email="qs_test_user@example.com"
        )
        self.client.force_authenticate(user=self.user)

        self.company = config_models.TblMasterCompanydetails.objects.create(
            com_name="QS Customer",
            deleted=False
        )

        self.order = app_models.TblMasterOrder.objects.create(
            so_code="SO-QS-001",
            so_order_date=datetime.date.today(),
            so_sales_person_id=self.user,
            so_order_type=1,
            so_cutomer_id=self.company,
            so_supplier_id=self.company,
            so_approval=1,
            so_discount=0.00,
            so_price_type=1,
            so_product_type=1,
            com_key=1,
            deleted=False
        )

        self.shipment = app_models.TblShipmentHeader.objects.create(
            s_code="SHIP-QS-001",
            s_type=1,
            s_cust_sup=self.company,
            s_supplier_id=self.company,
            s_sales_person=self.user,
            s_schedule_id="1",
            s_status=1,
            is_sent_customer=False,
            com_key=1,
            deleted=False
        )

        self.qs_supplier = app_models.QualitySpecification.objects.create(
            qs_standard={"specs": "Supplier Quality standard"},
            customer_id=self.company,
            order_id=self.order,
            shipment_id=self.shipment,
            standard_type="Supplier"
        )

        self.qs_customer = app_models.QualitySpecification.objects.create(
            qs_standard={"specs": "Customer Quality standard"},
            customer_id=self.company,
            order_id=self.order,
            shipment_id=self.shipment,
            standard_type="Customer"
        )

    def test_create_quality_specification(self):
        url = reverse('qualityspecification_crud')
        payload = {
            "qs_standard": {"custom_spec": "New Standard Info"},
            "customer_id": self.company.id,
            "order_id": self.order.id,
            "shipment_id": self.shipment.id,
            "standard_type": "Customer"
        }
        response = self.client.post(url, payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['standard_type'], "Customer")

    def test_get_single_quality_specification(self):
        url = f"{reverse('qualityspecification_crud')}?id={self.qs_supplier.id}"
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['standard_type'], "Supplier")
        # Shipment ID should include nested details since type == supplier
        self.assertEqual(response.data['shipment_id']['s_code'], "SHIP-QS-001")

    def test_update_quality_specification(self):
        url = reverse('qualityspecification_crud')
        payload = {
            "id": self.qs_customer.id,
            "standard_type": "Supplier"
        }
        response = self.client.put(url, payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.qs_customer.refresh_from_db()
        self.assertEqual(self.qs_customer.standard_type, "Supplier")

    def test_delete_quality_specification(self):
        url = f"{reverse('qualityspecification_crud')}?id={self.qs_customer.id}"
        response = self.client.delete(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        with self.assertRaises(app_models.QualitySpecification.DoesNotExist):
            self.qs_customer.refresh_from_db()

    def test_list_by_order_id(self):
        url = f"{reverse('qualityspecification_list')}?order_id={self.order.id}"
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        if isinstance(data, dict) and "results" in data:
            data = data["results"]
        # Should return both records
        self.assertEqual(len(data), 2)
        
        # Verify supplier type has nested shipment details, customer type has s_code only
        supplier_item = next(item for item in data if item['standard_type'] == "Supplier")
        customer_item = next(item for item in data if item['standard_type'] == "Customer")
        
        self.assertIn("s_inv_amt", supplier_item['shipment_id'])
        self.assertNotIn("s_inv_amt", customer_item['shipment_id'])
        self.assertEqual(supplier_item['shipment_id']['s_code'], "SHIP-QS-001")
        self.assertEqual(customer_item['shipment_id']['s_code'], "SHIP-QS-001")

    def test_search_quality_specifications(self):
        url = f"{reverse('qualityspecification_search')}?search=Supplier"
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        if isinstance(data, dict) and "results" in data:
            data = data["results"]
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]['standard_type'], "Supplier")

    def test_nested_create_order_with_quality_specification(self):
        url = reverse('tblmasterorder_crud')
        payload = {
            "so_order_date": "2026-08-07",
            "so_order_type": 1,
            "so_cutomer_id": self.company.id,
            "so_supplier_id": self.company.id,
            "so_approval": 1,
            "so_discount": "0.00",
            "so_price_type": 1,
            "so_product_type": 1,
            "com_key": 1,
            "agen_trad_po_idFROMTblMasterOrder": [
                {
                    "agen_trad_po": "PO-ITEM-999",
                    "quantity": "500.00",
                    "pending_quantity": "500.00",
                    "ship_issued_quantity": "0.00",
                    "return_quantity": "0.00",
                    "close_quantity": "0.00",
                    "price": "10.0000",
                    "discount_per": "0.00",
                    "qs_standard": {
                        "qs_standard": {"level": "high"},
                        "standard_type": "Customer"
                    }
                }
            ]
        }
        response = self.client.post(url, payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIsNotNone(response.data['agen_trad_po_idFROMTblMasterOrder'][0]['qs_standard'])
        self.assertEqual(response.data['agen_trad_po_idFROMTblMasterOrder'][0]['qs_standard']['qs_standard'], {"level": "high"})
        self.assertEqual(response.data['agen_trad_po_idFROMTblMasterOrder'][0]['qs_standard']['standard_type'], "Customer")

    def test_nested_create_shipment_with_quality_specification(self):
        url = reverse('tblshipmentheader_crud')
        payload = {
            "s_code": "SHIP-NEST-001",
            "s_type": 1,
            "s_cust_sup": self.company.id,
            "s_supplier_id": self.company.id,
            "s_sales_person": self.user.id,
            "s_schedule_id": "1",
            "s_status": 1,
            "is_sent_customer": False,
            "com_key": 1,
            "TblShipmentDetails": [
                {
                    "sd_price": "2.5000",
                    "sd_type": 1,
                    "sd_fab_qty": "100.000",
                    "sd_shipment_qty": "100.000",
                    "qs_standard": {
                        "qs_standard": {"thickness": "0.5mm"},
                        "standard_type": "Supplier"
                    }
                }
            ]
        }
        response = self.client.post(url, payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        # Note: tblshipmentheader GET returns the items details
        self.assertIsNotNone(response.data['TblShipmentDetails'][0]['qs_standard'])
        self.assertEqual(response.data['TblShipmentDetails'][0]['qs_standard']['qs_standard'], {"thickness": "0.5mm"})
        self.assertEqual(response.data['TblShipmentDetails'][0]['qs_standard']['standard_type'], "Supplier")


class ShipmentManyToManyFieldsTests(TestCase):
    def setUp(self):
        from rest_framework.test import APIClient
        self.client = APIClient()
        self.user = User.objects.create_user(
            username="ship_m2m_user",
            password="testpassword123",
            email="ship_m2m_user@example.com"
        )
        self.client.force_authenticate(user=self.user)

        self.company = config_models.TblMasterCompanydetails.objects.create(
            com_name="Test M2M Company",
            deleted=False
        )

        from mediaapp.models import MediaAsset
        from django.core.files.uploadedfile import SimpleUploadedFile
        self.file1 = MediaAsset.objects.create(
            media_type='DOCUMENT',
            category="Test Report Category",
            file_type="application/pdf",
            original_name="test_report.pdf",
            stored_name="test_report.pdf",
            file=SimpleUploadedFile("test_report.pdf", b"pdf content", content_type="application/pdf"),
            mime_type="application/pdf",
            extension="pdf",
            size=11,
            uploaded_by=self.user,
            status='ACTIVE'
        )

        self.file2 = MediaAsset.objects.create(
            media_type='DOCUMENT',
            category="Shipment Doc Category",
            file_type="application/pdf",
            original_name="shipment_doc.pdf",
            stored_name="shipment_doc.pdf",
            file=SimpleUploadedFile("shipment_doc.pdf", b"pdf content", content_type="application/pdf"),
            mime_type="application/pdf",
            extension="pdf",
            size=11,
            uploaded_by=self.user,
            status='ACTIVE'
        )

        self.shipment = app_models.TblShipmentHeader.objects.create(
            s_code="SHIP-M2M-001",
            s_type=1,
            s_cust_sup=self.company,
            s_supplier_id=self.company,
            s_sales_person=self.user,
            s_schedule_id="1",
            s_status=1,
            is_sent_customer=False,
            com_key=1,
            deleted=False
        )

    def test_shipment_get_returns_manytomany_data(self):
        # Associate files
        self.shipment.testreport.add(self.file1)
        self.shipment.shipment_document.add(self.file2)

        url = f"{reverse('tblshipmentheader_crud')}?id={self.shipment.id}"
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        
        # Access nested data key under CustomRenderer structure
        payload_data = data.get('data', data)
        self.assertEqual(len(payload_data['testreport']), 1)
        self.assertEqual(payload_data['testreport'][0]['original_name'], "test_report.pdf")
        
        self.assertEqual(len(payload_data['shipment_document']), 1)
        self.assertEqual(payload_data['shipment_document'][0]['original_name'], "shipment_doc.pdf")

    def test_shipment_create_with_manytomany_data(self):
        url = reverse('tblshipmentheader_crud')
        payload = {
            "s_code": "SHIP-NEW-M2M",
            "s_type": 1,
            "s_cust_sup": self.company.id,
            "s_supplier_id": self.company.id,
            "s_sales_person": self.user.id,
            "s_schedule_id": "1",
            "s_status": 1,
            "is_sent_customer": False,
            "com_key": 1,
            "testreport": [self.file1.id],
            "shipment_document": [self.file2.id]
        }
        response = self.client.post(url, payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        
        # Verify created record
        new_shipment = app_models.TblShipmentHeader.objects.get(s_code="SHIP-NEW-M2M")
        self.assertEqual(new_shipment.testreport.count(), 1)
        self.assertEqual(new_shipment.shipment_document.count(), 1)

    def test_shipment_update_with_manytomany_data(self):
        url = reverse('tblshipmentheader_crud')
        payload = {
            "id": self.shipment.id,
            "testreport": [self.file1.id],
            "shipment_document": [self.file2.id]
        }
        response = self.client.put(url, payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        self.shipment.refresh_from_db()
        self.assertEqual(self.shipment.testreport.count(), 1)
        self.assertEqual(self.shipment.shipment_document.count(), 1)


class TransactionWorkflowAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username="workflow_test_user",
            password="testpassword123",
            email="workflow_test_user@example.com"
        )
        self.client.force_authenticate(user=self.user)

        self.company = config_models.TblMasterCompanydetails.objects.create(
            com_name="Test Company",
            com_displayname="Test Company Disp",
            deleted=False
        )

        self.uom = config_models.TblMasterUom.objects.create(
            uom_name="Pcs",
            deleted=False
        )

        self.payment_term = config_models.TblPaymentTerms.objects.create(
            pt_name="30 Days Net",
            deleted=False
        )

        self.category = config_models.TblProductCategory.objects.create(
            pg_name="Electronics",
            pg_type=1,
            cat_code=100,
            cat_name="Elec",
            deleted=False
        )

        self.product_group = config_models.TblProductgroup.objects.create(
            pg_code="PG-001",
            pg_name="Laptops",
            pg_type=1,
            pg_parent_id=self.category,
            deleted=False
        )

        self.product = config_models.TblProductMaster.objects.create(
            p_code="PRD-001",
            p_name="Laptop",
            p_short_name="LPT",
            p_description="Laptop Description",
            p_uom=self.uom,
            p_category_id=self.category,
            p_subcategory_id=self.product_group,
            p_packing_quantity=1,
            p_rol=5,
            p_msl=10,
            deleted=False
        )

        self.enquiry = app_models.TblEnquiryheader.objects.create(
            e_code="ENQ-999",
            e_type=1,
            e_date=timezone.now(),
            e_customer_id=self.company,
            e_sales_person=self.user,
            com_key=1,
            deleted=False
        )

        self.enquiry_detail = app_models.TblEnquirydetails.objects.create(
            ed_pid=self.enquiry,
            ed_product_id=self.product,
            ed_quantity=10
        )

    def test_workflow_api_not_found(self):
        url = reverse('transaction_workflow_api', kwargs={'transaction_id': 99999})
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertFalse(response.data['success'])

    def test_workflow_api_success(self):
        # 1. Enquiry Stage (Current)
        url = reverse('transaction_workflow_api', kwargs={'transaction_id': self.enquiry.id})
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.data
        self.assertTrue(data['success'])
        self.assertEqual(data['current_stage']['code'], 'ENQUIRY')
        self.assertEqual(len(data['workflow']), 8)
        self.assertEqual(data['workflow'][0]['records'][0]['enquiry_number'], 'ENQ-999')
        self.assertEqual(data['workflow'][0]['records'][0]['details'][0]['product_name'], 'Laptop')

    def test_workflow_api_linked_order_success(self):
        # Create linked Quotation and Order
        quotation = app_models.TblQuotationheader.objects.create(
            q_code="CO-999",
            q_type=1,
            q_date=timezone.now().date(),
            q_customer_id=self.company,
            q_enquiry_id=self.enquiry,
            q_payment_terms=self.payment_term,
            q_sales_person=self.user,
            q_approved_status=1,
            q_approver=1,
            q_price_type=1,
            q_currency_code="USD",
            q_delivery_terms="FOB",
            q_validity_days=30,
            q_freight_cost=0,
            approvalstatus="APPROVED",
            com_key=1,
            deleted=False
        )
        order = app_models.TblMasterOrder.objects.create(
            so_code="SO-999",
            so_order_date=timezone.now().date(),
            so_cutomer_id=self.company,
            so_supplier_id=self.company,
            so_sales_person_id=self.user,
            so_order_type=1,
            so_cus_payment_term_id=self.payment_term,
            so_quotation_id=quotation,
            so_approval=1,
            so_discount=0.00,
            so_price_type=1,
            so_product_type=1,
            approvalstatus="APPROVED",
            com_key=1,
            deleted=False
        )

        url = reverse('transaction_workflow_api', kwargs={'transaction_id': order.id})
        response = self.client.get(f"{url}?type=order")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.data
        self.assertTrue(data['success'])
        
        # Verify the root Enquiry number in the resolved workflow is ENQ-999
        self.assertEqual(data['workflow'][0]['records'][0]['enquiry_number'], 'ENQ-999')

    def test_workflow_api_order_only_success(self):
        # Create an Order with NO quotation/enquiry link
        order = app_models.TblMasterOrder.objects.create(
            so_code="SO-DIRECT-999",
            so_order_date=timezone.now().date(),
            so_cutomer_id=self.company,
            so_supplier_id=self.company,
            so_sales_person_id=self.user,
            so_order_type=1,
            so_cus_payment_term_id=self.payment_term,
            so_quotation_id=None,
            so_approval=1,
            so_discount=0.00,
            so_price_type=1,
            so_product_type=1,
            approvalstatus="APPROVED",
            com_key=1,
            deleted=False
        )

        url = reverse('transaction_workflow_api', kwargs={'transaction_id': order.id})
        response = self.client.get(f"{url}?type=order")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.data
        self.assertTrue(data['success'])
        
        # Verify order stage has records and ENQUIRY stage is empty
        self.assertFalse(data['workflow'][0]['record_exists'])
        self.assertTrue(data['workflow'][3]['record_exists'])
        self.assertEqual(data['workflow'][3]['records'][0]['order_number'], 'SO-DIRECT-999')

    def test_workflow_api_debit_note_only_success(self):
        # Create a Debit Note with NO shipment/order link
        dn = app_models.TblGeneratedebitnote.objects.create(
            dn_code="DN-DIRECT-999",
            dn_shipment_amount=150.0,
            dn_status=1,
            dn_fob_status=1,
            com_key=1,
            dn_shipment_id=None,
            deleted=False
        )

        url = reverse('transaction_workflow_api', kwargs={'transaction_id': dn.id})
        response = self.client.get(f"{url}?type=debit_note")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.data
        self.assertTrue(data['success'])
        
        # Verify debit note stage has records and ENQUIRY/order stages are empty
        self.assertFalse(data['workflow'][0]['record_exists'])
        self.assertFalse(data['workflow'][3]['record_exists'])
        self.assertTrue(data['workflow'][6]['record_exists'])
        self.assertEqual(data['workflow'][6]['records'][0]['debit_note_number'], 'DN-DIRECT-999')

    def test_workflow_api_schedule_only_success(self):
        # Create a Schedule with NO order link
        sch = app_models.TblSchedule.objects.create(
            sh_code="SCH-DIRECT-999",
            sh_type=1,
            sh_order_quantity=10,
            sh_sheduled_quantity=10,
            sh_date=timezone.now(),
            sup_sh_date=timezone.now(),
            com_key=1,
            deleted=False,
            sh_order_id=None,
            sh_order_detail_id=None,
            sh_product_id=self.product,
            sh_sales_person=self.user,
            sh_store_code=None
        )

        url = reverse('transaction_workflow_api', kwargs={'transaction_id': sch.id})
        response = self.client.get(f"{url}?type=schedule")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.data
        self.assertTrue(data['success'])
        
        # Verify schedule stage has records and ENQUIRY/order stages are empty
        self.assertFalse(data['workflow'][0]['record_exists'])
        self.assertFalse(data['workflow'][3]['record_exists'])
        self.assertTrue(data['workflow'][4]['record_exists'])
        self.assertEqual(data['workflow'][4]['records'][0]['schedule_number'], 'SCH-DIRECT-999')

    def test_transaction_workflow_lookup_by_autogen_code(self):
        order = app_models.TblMasterOrder.objects.create(
            so_code="SO-WF-CODE-1",
            so_order_date=datetime.date.today(),
            so_order_type=1,
            so_price_type=1,
            so_product_type=1,
            so_approval=1,
            so_discount=0,
            com_key=1,
            deleted=False
        )
        sch = app_models.TblSchedule.objects.create(
            sh_code="SCH-WF-CODE-1",
            sh_type=1,
            sh_order_id=order,
            sh_date=timezone.now(),
            sup_sh_date=timezone.now(),
            com_key=1,
            deleted=False
        )

        # Lookup order by autogen code
        order_url = f"{reverse('transaction_workflow_api', kwargs={'transaction_id': 'SO-WF-CODE-1'})}?type=order"
        order_res = self.client.get(order_url)
        self.assertEqual(order_res.status_code, status.HTTP_200_OK)
        order_data = order_res.data
        self.assertEqual(order_data['transaction_id'], order.id)
        self.assertEqual(order_data['current_stage']['code'], 'SCHEDULE')
        self.assertTrue(order_data['workflow'][3]['record_exists'])
        self.assertEqual(order_data['workflow'][3]['records'][0]['order_number'], 'SO-WF-CODE-1')
        self.assertTrue(order_data['workflow'][4]['record_exists'])
        self.assertEqual(order_data['workflow'][4]['records'][0]['schedule_number'], 'SCH-WF-CODE-1')

        # Lookup schedule by autogen code
        sch_url = f"{reverse('transaction_workflow_api', kwargs={'transaction_id': 'SCH-WF-CODE-1'})}?type=schedule"
        sch_res = self.client.get(sch_url)
        self.assertEqual(sch_res.status_code, status.HTTP_200_OK)
        sch_data = sch_res.data
        self.assertEqual(sch_data['transaction_id'], sch.id)
        self.assertEqual(sch_data['current_stage']['code'], 'SCHEDULE')
        self.assertTrue(sch_data['workflow'][3]['record_exists'])
        self.assertTrue(sch_data['workflow'][4]['record_exists'])

        # Unknown autogen code cleanly returns 404 (not ValueError)
        missing_url = f"{reverse('transaction_workflow_api', kwargs={'transaction_id': 'ENQ-MISSING-999'})}?type=enquiry"
        missing_res = self.client.get(missing_url)
        self.assertEqual(missing_res.status_code, status.HTTP_404_NOT_FOUND)

    def test_schedule_by_order_id_endpoints(self):
        order = app_models.TblMasterOrder.objects.create(
            so_order_date=datetime.date.today(),
            so_order_type=1,
            so_price_type=1,
            so_product_type=1,
            so_approval=1,
            so_discount=0,
            com_key=1,
            deleted=False
        )
        sch = app_models.TblSchedule.objects.create(
            sh_code="SCH-ORD-100",
            sh_type=1,
            sh_order_id=order,
            sh_date=timezone.now(),
            sup_sh_date=timezone.now(),
            com_key=1,
            deleted=False
        )

        url1 = reverse('tblschedule_by_order_id', kwargs={'order_id': order.id})
        res1 = self.client.get(url1)
        self.assertEqual(res1.status_code, status.HTTP_200_OK)

        url2 = f"{reverse('tblschedule_additional')}?order_id={order.id}"
        res2 = self.client.get(url2)
        self.assertEqual(res2.status_code, status.HTTP_200_OK)

    def test_master_order_amend_history_api(self):
        order = app_models.TblMasterOrder.objects.create(
            so_order_date=datetime.date.today(),
            so_order_type=1,
            so_price_type=1,
            so_product_type=1,
            so_approval=1,
            so_discount=0,
            com_key=1,
            deleted=False
        )
        order.create_history_snapshot(reason="Price update", user=self.user)

        url1 = reverse('tblmasterorder_amend_history_id', kwargs={'order_id': order.id})
        res1 = self.client.get(url1)
        self.assertEqual(res1.status_code, status.HTTP_200_OK)
        self.assertEqual(len(res1.data), 1)
        self.assertEqual(res1.data[0]['amendment_reason'], "Price update")

        url2 = f"{reverse('tblmasterorder_amend_history_param')}?order_id={order.id}"
        res2 = self.client.get(url2)
        self.assertEqual(res2.status_code, status.HTTP_200_OK)
        self.assertEqual(len(res2.data), 1)


class AgencyKPIAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username="agency_kpi_user",
            password="testpassword123",
            email="agency_kpi_user@example.com"
        )
        self.client.force_authenticate(user=self.user)

        self.company = config_models.TblMasterCompanydetails.objects.create(
            com_name="Ertex Limited",
            com_displayname="Ertex",
            deleted=False
        )

        self.supplier = config_models.TblMasterCompanydetails.objects.create(
            com_name="Global Steel Inc",
            com_displayname="Global Steel",
            deleted=False
        )

        self.payment_term = config_models.TblPaymentTerms.objects.create(
            pt_name="30 Days Net",
            deleted=False
        )

        self.uom = config_models.TblMasterUom.objects.create(
            uom_name="Pcs",
            deleted=False
        )

        self.category = config_models.TblProductCategory.objects.create(
            pg_name="Steel",
            pg_type=1,
            cat_code=101,
            cat_name="STL",
            deleted=False
        )

        self.product = config_models.TblProductMaster.objects.create(
            p_code="PRD-KPI-01",
            p_name="Steel Rods",
            p_uom=self.uom,
            p_category_id=self.category,
            p_packing_quantity=1,
            p_rol=5,
            p_msl=10,
            deleted=False
        )

        # 1. Enquiry
        self.enquiry = app_models.TblEnquiryheader.objects.create(
            e_code="ENQ-KPI-01",
            e_type=1,
            e_date=timezone.now(),
            e_customer_id=self.company,
            e_sales_person=self.user,
            com_key=1,
            deleted=False
        )

        # 2. Quotation / Customer Offer
        self.quotation = app_models.TblQuotationheader.objects.create(
            q_code="QUO-KPI-01",
            q_type=1,
            q_date=datetime.date.today(),
            q_customer_id=self.company,
            q_enquiry_id=self.enquiry,
            q_payment_terms=self.payment_term,
            q_delivery_terms="CIF",
            q_validity_days=5,
            q_freight_cost=0,
            q_sales_person=self.user,
            q_approved_status=1,
            q_approver=1,
            q_price_type=1,
            com_key=1,
            deleted=False
        )

        # 3. Customer Order
        self.order = app_models.TblMasterOrder.objects.create(
            so_code="ORD-KPI-01",
            so_order_date=datetime.date.today(),
            so_sales_person_id=self.user,
            so_order_type=1,
            so_cutomer_id=self.company,
            so_supplier_id=self.supplier,
            so_quotation_id=self.quotation,
            so_approval=1,
            so_discount=0,
            so_price_type=1,
            so_product_type=1,
            com_key=1,
            deleted=False
        )

        self.order_detail = app_models.TblOrderDetails.objects.create(
            agen_trad_po="PO-LINE-01",
            agen_trad_po_id=self.order,
            product_id=self.product,
            quantity=10,
            price=2200,
            selling_price=2200
        )

        # 4. Supplier Offer
        self.supplier_offer = app_models.TblOffersMaster.objects.create(
            offer_no="SUP-OFF-01",
            offer_date=timezone.now(),
            com_id=self.supplier,
            cust_id=self.company,
            payment_terms=self.payment_term,
            validity_days=7,
            validity_date=timezone.now() + datetime.timedelta(days=3),
            is_order=False,
            com_key=1,
            deleted=False
        )

        self.supplier_offer_detail = app_models.TblOfferDetails.objects.create(
            offer_id=self.supplier_offer,
            category_id=self.category,
            category_name="Steel",
            product_id=self.product,
            quantity=50,
            price=1500,
            com_key=1,
            deleted=False
        )

        # 5. Schedule
        self.schedule = app_models.TblSchedule.objects.create(
            sh_code="SCH-KPI-01",
            sh_type=1,
            sh_order_id=self.order,
            sh_order_detail_id=self.order_detail,
            sh_product_id=self.product,
            sh_sales_person=self.user,
            sh_date=timezone.now(),
            sup_sh_date=timezone.now(),
            sh_status=False,
            com_key=1,
            deleted=False
        )

        # 6. Shipment
        self.shipment = app_models.TblShipmentHeader.objects.create(
            s_code="SHP-KPI-01",
            s_type=1,
            s_cust_sup=self.company,
            s_supplier_id=self.company,
            s_sales_person=self.user,
            s_schedule_id=str(self.schedule.id),
            s_status=1,
            s_eta=timezone.now() + datetime.timedelta(days=5),
            s_inv_amt=10000,
            s_bal_amt=0,
            s_gross_weight=500,
            s_debit_note_status=False,
            s_commission_recieved_status=False,
            s_debit_note_approval_status=1,
            doc_status=True,
            is_sent_customer=True,
            com_key=1,
            deleted=False
        )
        self.shipment.s_schedules.add(self.schedule)

        # 7. Debit Note
        self.debit_note = app_models.TblGeneratedebitnote.objects.create(
            dn_code="DN-KPI-01",
            dn_shipment_id=self.shipment,
            dn_shipment_amount=500,
            dn_status=0,
            dn_fob_status=0,
            com_key=1,
            deleted=False
        )

    def test_enquiry_kpi(self):
        url = reverse('tblenquiryheader_agency_kpi')
        res = self.client.get(url)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        data = res.json().get('data', res.json())
        self.assertIn('total_enquiries', data)
        self.assertEqual(data['total_enquiries'], 1)

    def test_quotation_kpi(self):
        url = reverse('tblquotationheader_agency_kpi')
        res = self.client.get(url)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        data = res.json().get('data', res.json())
        self.assertIn('total_quotations', data)
        self.assertEqual(data['total_quotations'], 1)

    def test_master_order_kpi(self):
        url = reverse('tblmasterorder_agency_kpi')
        res = self.client.get(url)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        data = res.json().get('data', res.json())
        self.assertIn('total_orders', data)
        self.assertEqual(data['total_orders'], 1)

    def test_offers_master_kpi(self):
        url = reverse('tbloffersmaster_agency_kpi')
        res = self.client.get(url)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        data = res.json().get('data', res.json())
        self.assertIn('total_supplier_offers', data)
        self.assertEqual(data['total_supplier_offers'], 1)

    def test_shipment_header_kpi(self):
        url = reverse('tblshipmentheader_agency_kpi')
        res = self.client.get(url)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        data = res.json().get('data', res.json())
        self.assertIn('total_shipments', data)
        self.assertEqual(data['total_shipments'], 1)

    def test_commissionrecieve_kpi(self):
        app_models.TblCommissionrecieve.objects.create(
            cr_code="CR-KPI-01",
            cr_shipment_id=self.shipment,
            cr_shipment_amount=10000,
            cr_fab_amount=8000,
            cr_commission_amount=2000,
            cr_commission_recieved=1500,
            com_key=1,
            cr_date=timezone.now(),
            deleted=False
        )
        url = reverse('tblcommissionrecieve_agency_kpi')
        res = self.client.get(url)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        data = res.json().get('data', res.json())
        self.assertEqual(data['total_commission_records'], 1)
        self.assertEqual(data['total_commission_received'], "$1.5k")
        self.assertEqual(data['total_commission_due'], "$2.0k")
        self.assertEqual(data['total_shipment_value'], "$10.0k")
        self.assertEqual(data['total_commission_received_raw'], 1500.0)
        self.assertEqual(data['total_commission_due_raw'], 2000.0)
        self.assertEqual(data['total_shipment_value_raw'], 10000.0)

    def test_generatedebitnote_kpi(self):
        url = reverse('tblgeneratedebitnote_agency_kpi')
        res = self.client.get(url)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        data = res.json().get('data', res.json())
        self.assertIn('total_debit_notes', data)
        self.assertEqual(data['total_debit_notes'], 1)


class AgencyExportSuiteTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username="export_agency_user",
            password="testpassword123",
            email="export_agency@example.com"
        )
        self.client.force_authenticate(user=self.user)

        self.company = config_models.TblMasterCompanydetails.objects.create(
            com_name="Export Company",
            deleted=False
        )

        self.payment_term = config_models.TblPaymentTerms.objects.create(
            pt_name="Export Payment Term",
            deleted=False
        )

        self.enquiry = app_models.TblEnquiryheader.objects.create(
            e_code="ENQ-EXP-01",
            e_type=1,
            e_date=timezone.now(),
            e_customer_id=self.company,
            e_sales_person=self.user,
            com_key=1,
            approvalstatus="APPROVED",
            deleted=False
        )

        self.quotation = app_models.TblQuotationheader.objects.create(
            q_code="QUO-EXP-01",
            q_type=1,
            q_date=datetime.date.today(),
            q_customer_id=self.company,
            q_enquiry_id=self.enquiry,
            q_payment_terms=self.payment_term,
            q_sales_person=self.user,
            q_approver=1,
            q_price_type=1,
            q_currency_code="USD",
            q_delivery_terms="FOB",
            q_validity_days=30,
            q_freight_cost=0,
            q_approved_status=1,
            q_total_value=15000.0,
            approvalstatus="APPROVED",
            com_key=1,
            deleted=False
        )

        self.order = app_models.TblMasterOrder.objects.create(
            so_code="SO-EXP-01",
            so_order_date=datetime.date.today(),
            so_sales_person_id=self.user,
            so_order_type=1,
            so_cutomer_id=self.company,
            so_supplier_id=self.company,
            so_cus_payment_term_id=self.payment_term,
            so_approval=1,
            so_discount=0.00,
            so_price_type=1,
            so_product_type=1,
            approvalstatus="APPROVED",
            com_key=1,
            deleted=False
        )

        self.contact = config_models.TblMasterCompanycontacts.objects.create(
            first_name="Jane",
            last_name="Doe",
            com=self.company,
            com_key=1,
            deleted=False
        )

        self.offer = app_models.TblOffersMaster.objects.create(
            com_id=self.company,
            cust_id=self.company,
            offer_no="OFF-EXP-01",
            offer_date=timezone.now(),
            payment_terms=self.payment_term,
            contact_person=self.contact,
            validity_days=30,
            validity_date=timezone.now(),
            enquiry=self.enquiry,
            com_key=1,
            deleted=False
        )

        self.shipment = app_models.TblShipmentHeader.objects.create(
            s_code="SHIP-EXP-01",
            s_type=1,
            s_cust_sup=self.company,
            s_supplier_id=self.company,
            s_sales_person=self.user,
            s_schedule_id="1",
            s_status=1,
            is_sent_customer=False,
            com_key=1,
            deleted=False
        )

    def test_enquiry_kpi_api(self):
        url = reverse('tblenquiryheader_kpi')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.data
        self.assertEqual(data['total_enquiries'], 1)
        self.assertEqual(data['ordered'], 1)
        self.assertEqual(data['pending'], 0)
        self.assertEqual(data['top_client'], "Ertex")
        self.assertEqual(len(data['cards']), 4)

        # Test filter with com_key
        res_filtered = self.client.get(f"{url}?com_key=1")
        self.assertEqual(res_filtered.status_code, status.HTTP_200_OK)
        self.assertEqual(res_filtered.data['total_enquiries'], 1)

    def test_quotation_kpi_api(self):
        url = reverse('tblquotationheader_kpi')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.data
        self.assertEqual(data['total_offers'], 1)
        self.assertEqual(data['converted'], 1)
        self.assertEqual(data['expiring_soon'], 0)
        self.assertEqual(data['top_customer'], "Ertex")
        self.assertEqual(len(data['cards']), 4)

    def test_master_order_kpi_api(self):
        url = reverse('tblmasterorder_kpi')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.data
        self.assertEqual(data['total_orders'], 1)
        self.assertEqual(data['unique_customers'], 1)
        self.assertEqual(data['total_order_value'], "₹22,000")
        self.assertEqual(data['total_order_value_raw'], 22000.0)
        self.assertEqual(data['this_month_orders'], 1)
        self.assertIn('this_month_label', data)
        self.assertEqual(len(data['cards']), 4)

    def test_supplier_offers_master_kpi_api(self):
        url = reverse('tbloffersmaster_kpi')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.data
        self.assertEqual(data['total_offers'], 1)
        self.assertEqual(data['converted'], 0)
        self.assertEqual(data['expiring_soon'], 1)
        self.assertEqual(data['top_supplier'], "Global Steel")
        self.assertEqual(len(data['cards']), 4)

    def test_schedule_kpi_api(self):
        url = reverse('tblschedule_kpi')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.data
        self.assertEqual(data['total_schedules'], 1)
        self.assertEqual(data['dispatched'], 1) # linked to self.shipment
        self.assertEqual(data['pending_dispatch'], 0)
        self.assertEqual(data['top_agency'], "Global Steel")
        self.assertEqual(len(data['cards']), 4)

    def test_shipment_kpi_api(self):
        url = reverse('tblshipmentheader_kpi')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.data
        self.assertEqual(data['total_shipments'], 1)
        self.assertEqual(data['arrived'], 0)
        self.assertEqual(data['in_transit'], 1)
        self.assertEqual(data['top_supplier'], "Ertex")
        self.assertEqual(len(data['cards']), 4)

    def test_debit_note_kpi_api(self):
        url = reverse('tblgeneratedebitnote_kpi')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.data
        self.assertEqual(data['total_debit_notes'], 1)
        self.assertEqual(data['received'], 0)
        self.assertEqual(data['pending'], 1)
        self.assertEqual(data['customers'], 1)
        self.assertEqual(len(data['cards']), 4)

    def test_offers_master_export_api(self):
        url = reverse('tbloffersmaster_export')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response['Content-Type'], 'text/csv')
        self.assertIn('attachment; filename="supplier_offers_export.csv"', response['Content-Disposition'])

        content = b"".join(response.streaming_content).decode('utf-8')
        lines = [line for line in content.splitlines() if line.strip()]
        self.assertGreaterEqual(len(lines), 2)
        self.assertIn("Offer Code", lines[0])
        self.assertIn("Supplier Name", lines[0])
        self.assertIn("Global Steel", content)
        self.assertIn("Steel Rods", content)

        # Test filter params
        res_filtered = self.client.get(f"{url}?com_key=1&search=Global")
        self.assertEqual(res_filtered.status_code, status.HTTP_200_OK)
        filtered_content = b"".join(res_filtered.streaming_content).decode('utf-8')
        self.assertIn("Global Steel", filtered_content)

    def test_offers_master_search_api_by_supplier(self):
        import json
        url = reverse('tbloffersmaster_search')
        # Search by partial supplier name "Global"
        response = self.client.get(f"{url}?search=Global&page=1")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        payload = json.loads(response.content.decode('utf-8'))
        results = payload.get('results', payload) if isinstance(payload, dict) else payload
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]['com_id']['com_name'], "Global Steel Inc")

    def test_quotation_filter_by_status(self):
        import json
        url = reverse('tblquotationheader_filter')
        response = self.client.get(f"{url}?page=1&status=PENDING")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        payload = json.loads(response.content.decode('utf-8'))
        self.assertIn('results', payload)

    def test_quotation_additional_search_filter(self):
        import json
        add_res = self.client.get(f"{reverse('tblquotationheader_additional')}?page=1")
        self.assertEqual(add_res.status_code, status.HTTP_200_OK)
        add_data = json.loads(add_res.content.decode('utf-8'))
        add_results = add_data.get('results', add_data) if isinstance(add_data, dict) else add_data
        self.assertEqual(len(add_results), 1)
        self.assertIsInstance(add_results[0]['q_payment_terms'], dict)
        self.assertEqual(add_results[0]['q_payment_terms']['id'], self.payment_term.id)
        self.assertEqual(add_results[0]['q_payment_terms']['pt_code'], self.payment_term.pt_code)
        self.assertEqual(add_results[0]['q_payment_terms']['pt_name'], "Export Payment Term")

        search_res = self.client.get(f"{reverse('tblquotationheader_search')}?search=QUO-EXP-01&page=1")
        self.assertEqual(search_res.status_code, status.HTTP_200_OK)
        search_data = json.loads(search_res.content.decode('utf-8'))
        search_results = search_data.get('results', search_data) if isinstance(search_data, dict) else search_data
        self.assertEqual(len(search_results), 1)
        self.assertEqual(search_results[0]['q_payment_terms']['pt_name'], "Export Payment Term")

        filter_res = self.client.get(f"{reverse('tblquotationheader_filter')}?customer_id={self.company.id}&paginate=false")
        self.assertEqual(filter_res.status_code, status.HTTP_200_OK)
        filter_results = json.loads(filter_res.content.decode('utf-8'))
        self.assertIsInstance(filter_results, list)
        self.assertEqual(len(filter_results), 1)
        self.assertEqual(filter_results[0]['q_payment_terms']['pt_name'], "Export Payment Term")

    def test_master_order_filter_by_status(self):
        import json
        url = reverse('tblmasterorder_filter')
        response = self.client.get(f"{url}?page=1&status=PENDING")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        payload = json.loads(response.content.decode('utf-8'))
        self.assertIn('results', payload)

    def test_quotation_export_api(self):
        url = reverse('tblquotationheader_export')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response['Content-Type'], 'text/csv')
        self.assertIn('attachment; filename="customer_offers_export.csv"', response['Content-Disposition'])

        content = b"".join(response.streaming_content).decode('utf-8')
        lines = [line for line in content.splitlines() if line.strip()]
        self.assertGreaterEqual(len(lines), 1)
        self.assertIn("Quotation Code", lines[0])
        self.assertIn("Customer Name", lines[0])

    def test_master_order_export_api(self):
        url = reverse('tblmasterorder_export')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response['Content-Type'], 'text/csv')
        self.assertIn('attachment; filename="customer_orders_export.csv"', response['Content-Disposition'])

        content = b"".join(response.streaming_content).decode('utf-8')
        lines = [line for line in content.splitlines() if line.strip()]
        self.assertGreaterEqual(len(lines), 1)
        self.assertIn("Order Code", lines[0])
        self.assertIn("Customer Name", lines[0])

    def test_shipment_export_api(self):
        url = reverse('tblshipmentheader_export')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response['Content-Type'], 'text/csv')
        self.assertIn('attachment; filename="shipments_export.csv"', response['Content-Disposition'])

        content = b"".join(response.streaming_content).decode('utf-8')
        lines = [line for line in content.splitlines() if line.strip()]
        self.assertGreaterEqual(len(lines), 1)
        self.assertIn("Shipment Code", lines[0])
        self.assertIn("Customer Name", lines[0])

    def test_enquiry_export_api(self):
        url = reverse('tblenquiryheader_export')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response['Content-Type'], 'text/csv')
        self.assertIn('attachment; filename="enquiries_export.csv"', response['Content-Disposition'])

    def test_schedule_export_api(self):
        url = reverse('tblschedule_export')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response['Content-Type'], 'text/csv')
        self.assertIn('attachment; filename="schedules_export.csv"', response['Content-Disposition'])

    def test_debitnote_export_api(self):
        url = reverse('tblgeneratedebitnote_export')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response['Content-Type'], 'text/csv')
        self.assertIn('attachment; filename="debitnotes_export.csv"', response['Content-Disposition'])

    def test_commission_export_api(self):
        url = reverse('tblcommissionrecieve_export')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response['Content-Type'], 'text/csv')
        self.assertIn('attachment; filename="commission_recieved_export.csv"', response['Content-Disposition'])

    def test_agency_enquiry_unpaginated_list_api(self):
        import json
        url = reverse('tblenquiryheader_list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        payload = json.loads(response.content.decode('utf-8'))
        self.assertIsInstance(payload, list)

    def test_agency_enquiry_additional_paginate_false(self):
        import json
        url = reverse('tblenquiryheader_additional')
        response = self.client.get(f"{url}?paginate=false")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        payload = json.loads(response.content.decode('utf-8'))
        self.assertIsInstance(payload, list)

    def test_available_balance_all_products(self):
        import json
        url = reverse('tblmasterorder_available_balance_param')
        response = self.client.get(f"{url}?order_id={self.order.id}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        payload = json.loads(response.content.decode('utf-8'))
        self.assertEqual(payload['order_id'], self.order.id)
        self.assertEqual(payload['order_code'], self.order.so_code)
        self.assertIn('customer', payload)
        self.assertIn('supplier', payload)
        self.assertIn('products', payload)
        self.assertEqual(len(payload['products']), 1)
        p_info = payload['products'][0]
        self.assertEqual(p_info['product_id'], self.product.id)
        self.assertEqual(p_info['order_quantity'], 10.0)
        self.assertEqual(p_info['total_scheduled_quantity'], 0.0)
        self.assertEqual(p_info['available_schedule_quantity'], 10.0)
        self.assertEqual(p_info['total_shipped_quantity'], 0.0)
        self.assertEqual(p_info['unshipped_scheduled_quantity'], 0.0)
        self.assertEqual(p_info['available_shipment_quantity'], 10.0)
        self.assertFalse(p_info['is_fully_scheduled'])
        self.assertFalse(p_info['is_fully_shipped'])

    def test_available_balance_single_product(self):
        import json
        url = reverse('tblmasterorder_available_balance_id', kwargs={'order_id': self.order.id})
        response = self.client.get(f"{url}?product_id={self.product.id}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        payload = json.loads(response.content.decode('utf-8'))
        self.assertEqual(len(payload['products']), 1)
        self.assertEqual(payload['products'][0]['product_id'], self.product.id)

    def test_available_balance_via_schedule_route(self):
        import json
        url = reverse('tblschedule_available_balance_id', kwargs={'order_id': self.order.id})
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        payload = json.loads(response.content.decode('utf-8'))
        self.assertEqual(payload['order_id'], self.order.id)
        self.assertEqual(len(payload['products']), 1)

    def test_available_balance_missing_order_id(self):
        url = reverse('tblmasterorder_available_balance_param')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_available_balance_non_existent_order(self):
        url = reverse('tblmasterorder_available_balance_id', kwargs={'order_id': 999999})
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_available_balance_multi_product_schedule_and_shipment_math(self):
        import json
        # 1. Create second product
        product2 = config_models.TblProductMaster.objects.create(
            p_code="PRD-002",
            p_name="Mouse",
            p_uom=self.uom,
            p_category_id=self.category,
            p_subcategory_id=self.product_group,
            deleted=False
        )

        # 2. Add second line item to order (quantity=20)
        order_detail2 = app_models.TblOrderDetails.objects.create(
            agen_trad_po="PO-002",
            agen_trad_po_id=self.order,
            category_id=self.product_group,
            product_id=product2,
            quantity=20,
            pending_quantity=20
        )

        # 3. Create schedule for product 1 (6 out of 10)
        sched1 = app_models.TblSchedule.objects.create(
            sh_code="SCH-001",
            sh_type=1,
            sh_order_id=self.order,
            sh_order_detail_id=self.order_detail,
            sh_product_id=self.product,
            sh_order_quantity=10,
            sh_sheduled_quantity=6,
            sh_date=timezone.now(),
            sup_sh_date=timezone.now(),
            deleted=False
        )

        # 4. Create schedule for product 2 (15 out of 20)
        sched2 = app_models.TblSchedule.objects.create(
            sh_code="SCH-002",
            sh_type=1,
            sh_order_id=self.order,
            sh_order_detail_id=order_detail2,
            sh_product_id=product2,
            sh_order_quantity=20,
            sh_sheduled_quantity=15,
            sh_date=timezone.now(),
            sup_sh_date=timezone.now(),
            deleted=False
        )

        # 5. Create shipment for product 1 (4 out of 6 scheduled)
        shipment_header = app_models.TblShipmentHeader.objects.create(
            s_code="SHP-001",
            s_type=1,
            s_cust_sup=self.company,
            s_supplier_id=self.company,
            s_sales_person=self.user,
            s_schedule_id=str(sched1.id),
            s_status=1,
            com_key=1,
            is_sent_customer=False,
            deleted=False
        )
        app_models.TblShipmentDetails.objects.create(
            sd_pid=shipment_header.id,
            sd_type=1,
            sd_schedule_id=sched1,
            sd_order_detail_id=self.order_detail,
            sd_product_id=self.product,
            sd_scheduled_quantity=6,
            sd_quantity=4
        )

        # 6. Test GET all products for this order
        url = reverse('tblmasterorder_available_balance_id', kwargs={'order_id': self.order.id})
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        payload = json.loads(response.content.decode('utf-8'))
        self.assertEqual(len(payload['products']), 2)

        p1_data = next(p for p in payload['products'] if p['product_id'] == self.product.id)
        self.assertEqual(p1_data['order_quantity'], 10.0)
        self.assertEqual(p1_data['total_scheduled_quantity'], 6.0)
        self.assertEqual(p1_data['available_schedule_quantity'], 4.0)   # 10 - 6 = 4
        self.assertEqual(p1_data['total_shipped_quantity'], 4.0)
        self.assertEqual(p1_data['unshipped_scheduled_quantity'], 2.0) # 6 - 4 = 2
        self.assertEqual(p1_data['available_shipment_quantity'], 6.0)  # 10 - 4 = 6
        self.assertFalse(p1_data['is_fully_scheduled'])
        self.assertFalse(p1_data['is_fully_shipped'])

        p2_data = next(p for p in payload['products'] if p['product_id'] == product2.id)
        self.assertEqual(p2_data['order_quantity'], 20.0)
        self.assertEqual(p2_data['total_scheduled_quantity'], 15.0)
        self.assertEqual(p2_data['available_schedule_quantity'], 5.0)   # 20 - 15 = 5
        self.assertEqual(p2_data['total_shipped_quantity'], 0.0)
        self.assertEqual(p2_data['unshipped_scheduled_quantity'], 15.0)# 15 - 0 = 15
        self.assertEqual(p2_data['available_shipment_quantity'], 20.0) # 20 - 0 = 20
        self.assertFalse(p2_data['is_fully_scheduled'])
        self.assertFalse(p2_data['is_fully_shipped'])

        # 7. Test GET single product filter (product2)
        res_single = self.client.get(f"{url}?product_id={product2.id}")
        self.assertEqual(res_single.status_code, status.HTTP_200_OK)
        payload_single = json.loads(res_single.content.decode('utf-8'))
        self.assertEqual(len(payload_single['products']), 1)
        self.assertEqual(payload_single['products'][0]['product_id'], product2.id)
        self.assertEqual(payload_single['products'][0]['available_schedule_quantity'], 5.0)


class AgencyApprovalStatusAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.creator = User.objects.create_user(
            username="agency_creator",
            password="testpassword123",
            email="creator@agency.test",
            first_name="Alice",
            last_name="Creator",
        )
        self.approver_l1 = User.objects.create_user(
            username="agency_l1",
            password="testpassword123",
            email="l1@agency.test",
            first_name="Bob",
            last_name="Reviewer",
        )
        self.approver_l2 = User.objects.create_user(
            username="agency_l2",
            password="testpassword123",
            email="l2@agency.test",
            first_name="Carol",
            last_name="Director",
        )
        self.company = config_models.TblMasterCompanydetails.objects.create(
            com_name="Approval Customer Ltd",
            com_displayname="Approval Customer Ltd",
            deleted=False,
        )
        self.payment_term = config_models.TblPaymentTerms.objects.create(
            pt_name="Net 30",
            deleted=False,
        )
        self.enquiry = app_models.TblEnquiryheader.objects.create(
            e_code="ENQ-APP-001",
            e_type=1,
            e_date=timezone.now(),
            e_customer_id=self.company,
            e_sales_person=self.creator,
            com_key=1,
            approvalflow=False,
            approvalstatus=None,
            deleted=False,
        )

    def _setup_enquiry_workflows(self):
        from notificationapp.models.workflow import (
            NotificationEvent,
            NotificationWorkflow,
            NotificationRecipient,
        )

        ev_create, _ = NotificationEvent.objects.get_or_create(
            event_code="AGENCY_ENQUIRY_CREATED",
            defaults={
                "event_name": "Agency Enquiry Created",
                "app_name": "agencyapp",
                "model_name": "TblEnquiryheader",
            },
        )
        ev_update, _ = NotificationEvent.objects.get_or_create(
            event_code="AGENCY_ENQUIRY_UPDATED",
            defaults={
                "event_name": "Agency Enquiry Updated",
                "app_name": "agencyapp",
                "model_name": "TblEnquiryheader",
            },
        )
        ev_delete, _ = NotificationEvent.objects.get_or_create(
            event_code="AGENCY_ENQUIRY_DELETED",
            defaults={
                "event_name": "Agency Enquiry Deleted",
                "app_name": "agencyapp",
                "model_name": "TblEnquiryheader",
            },
        )

        wf_create = NotificationWorkflow.objects.create(
            event=ev_create,
            workflow_name="Enquiry Creation Approval",
            workflow_type="APPROVAL",
            priority=1,
            is_active=True,
        )
        NotificationRecipient.objects.create(
            workflow=wf_create, user=self.approver_l1, recipient_type="TO", step_number=1
        )
        NotificationRecipient.objects.create(
            workflow=wf_create, user=self.approver_l2, recipient_type="TO", step_number=2
        )

        wf_update = NotificationWorkflow.objects.create(
            event=ev_update,
            workflow_name="Enquiry Edition Approval",
            workflow_type="APPROVAL",
            priority=1,
            is_active=True,
        )
        NotificationRecipient.objects.create(
            workflow=wf_update, user=self.approver_l1, recipient_type="TO", step_number=1
        )

        wf_delete = NotificationWorkflow.objects.create(
            event=ev_delete,
            workflow_name="Enquiry Deletion Approval",
            workflow_type="APPROVAL",
            priority=1,
            is_active=True,
        )
        NotificationRecipient.objects.create(
            workflow=wf_delete, user=self.approver_l2, recipient_type="TO", step_number=1
        )

    def test_auto_approved_record_has_no_approval_tab(self):
        self.client.force_authenticate(user=self.creator)
        url = reverse('agency_approval_status_api', kwargs={'transaction_id': self.enquiry.e_code})
        res = self.client.get(f"{url}?type=enquiry")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertFalse(res.data['has_approval'])
        self.assertEqual(res.data['current_status'], 'AUTO_APPROVED')
        self.assertEqual(res.data['rounds'], [])

    def test_full_create_edit_reapproval_and_delete_approval_lifecycle(self):
        from unittest.mock import patch, MagicMock
        from django.test import override_settings
        from notificationapp.services.notification_service import NotificationService

        self._setup_enquiry_workflows()

        with override_settings(KAFKA_ENABLED=False), \
             patch('django.core.mail.send_mail'), \
             patch('notificationapp.services.notification_service.async_to_sync', side_effect=lambda fn: fn), \
             patch('notificationapp.services.notification_service.get_channel_layer', return_value=MagicMock()), \
             patch('asgiref.sync.async_to_sync', side_effect=lambda fn: fn), \
             patch('channels.layers.get_channel_layer', return_value=MagicMock()):

            NotificationService().process_notification_event(
                "AGENCY_ENQUIRY_CREATED",
                {"id": self.enquiry.id, "e_code": self.enquiry.e_code, "creator_id": self.creator.id},
            )

            status_url = reverse('agency_approval_status_api', kwargs={'transaction_id': self.enquiry.e_code})
            action_url = reverse('approval_request_action')

            self.client.force_authenticate(user=self.approver_l1)
            res = self.client.get(f"{status_url}?type=enquiry")
            self.assertEqual(res.status_code, status.HTTP_200_OK)
            self.assertTrue(res.data['has_approval'])
            self.assertEqual(res.data['current_status'], 'PENDING')
            self.assertTrue(res.data['can_approve'])
            self.assertEqual(len(res.data['rounds']), 1)
            create_req_id = res.data['rounds'][0]['id']
            self.assertEqual(res.data['rounds'][0]['approval_category'], 'CREATE')

            self.assertEqual(
                self.client.post(
                    action_url,
                    {"request_id": create_req_id, "action": "APPROVED", "comments": "L1 verified pricing"},
                    format='json',
                ).status_code,
                status.HTTP_200_OK,
            )

            self.client.force_authenticate(user=self.approver_l2)
            self.assertEqual(
                self.client.post(
                    action_url,
                    {"request_id": create_req_id, "action": "APPROVED", "comments": "Director signed off"},
                    format='json',
                ).status_code,
                status.HTTP_200_OK,
            )

            NotificationService().process_notification_event(
                "AGENCY_ENQUIRY_UPDATED",
                {"id": self.enquiry.id, "e_code": self.enquiry.e_code, "creator_id": self.creator.id},
            )
            self.client.force_authenticate(user=self.approver_l1)
            res_after_edit = self.client.get(f"{status_url}?type=enquiry")
            edit_req_id = res_after_edit.data['rounds'][0]['id']
            self.assertEqual(res_after_edit.data['rounds'][0]['approval_category'], 'EDIT')

            self.assertEqual(
                self.client.post(
                    action_url,
                    {"request_id": edit_req_id, "action": "REJECTED", "comments": "Quantity mismatch"},
                    format='json',
                ).status_code,
                status.HTTP_200_OK,
            )

            self.client.force_authenticate(user=self.creator)
            reapproval_url = reverse('agency_approval_reapproval_api', kwargs={'transaction_id': self.enquiry.e_code})
            reapproval_res = self.client.post(
                f"{reapproval_url}?type=enquiry",
                {"action": "reapproval", "comments": "Corrected quantity per buyer"},
                format='json',
            )
            self.assertEqual(reapproval_res.status_code, status.HTTP_200_OK)
            self.assertEqual(reapproval_res.data['current_status'], 'PENDING')
            self.assertEqual(reapproval_res.data['rounds'][0]['approval_category'], 'REAPPROVAL')
            self.assertTrue(reapproval_res.data['rounds'][0]['is_reapproval'])
            reapp_req_id = reapproval_res.data['rounds'][0]['id']

            self.client.force_authenticate(user=self.approver_l1)
            self.client.post(
                action_url,
                {"request_id": reapp_req_id, "action": "APPROVED", "comments": "Reapproval confirmed"},
                format='json',
            )

            self.client.force_authenticate(user=self.creator)
            crud_url = reverse('tblenquiryheader_crud')
            del_res = self.client.delete(f"{crud_url}?id={self.enquiry.id}")
            self.assertEqual(del_res.status_code, status.HTTP_200_OK)
            self.assertTrue(del_res.data.get('approval_required'))
            self.enquiry.refresh_from_db()
            self.assertFalse(bool(self.enquiry.deleted))

            res_del_pending = self.client.get(f"{status_url}?type=enquiry")
            self.assertEqual(res_del_pending.data['rounds'][0]['trigger_type'], 'DELETE')
            self.assertEqual(res_del_pending.data['summary']['total_rounds'], 4)
            self.assertGreaterEqual(res_del_pending.data['summary']['total_comments'], 4)
            del_req_id = res_del_pending.data['rounds'][0]['id']

            self.client.force_authenticate(user=self.approver_l2)
            self.assertEqual(
                self.client.post(
                    action_url,
                    {"request_id": del_req_id, "action": "APPROVED", "comments": "Approved for deletion"},
                    format='json',
                ).status_code,
                status.HTTP_200_OK,
            )
            self.enquiry.refresh_from_db()
            self.assertTrue(bool(self.enquiry.deleted))

            res_final = self.client.get(f"{status_url}?type=enquiry")
            self.assertEqual(res_final.status_code, status.HTTP_200_OK)
            self.assertEqual(res_final.data['current_status'], 'DELETED')
            self.assertEqual(res_final.data['summary']['delete_rounds'], 1)
            self.assertEqual(res_final.data['comments_feed'][0]['comments'], "Approved for deletion")

    def test_customer_offer_event_publishing_and_schedule_sh_code_lookup(self):
        from unittest.mock import patch, MagicMock
        from django.test import override_settings
        from notificationapp.models.workflow import (
            NotificationEvent,
            NotificationWorkflow,
            NotificationRecipient,
        )
        from notificationapp.services.notification_service import NotificationService

        ev_co_create, _ = NotificationEvent.objects.get_or_create(
            event_code="AGENCY_CUSTOMER_OFFER_CREATED",
            defaults={
                "event_name": "Agency Customer Offer Created",
                "app_name": "agencyapp",
                "model_name": "TblQuotationheader",
            },
        )
        wf_co = NotificationWorkflow.objects.create(
            event=ev_co_create,
            workflow_name="Customer Offer Creation Approval",
            workflow_type="APPROVAL",
            priority=1,
            is_active=True,
        )
        NotificationRecipient.objects.create(
            workflow=wf_co, user=self.approver_l1, recipient_type="TO", step_number=1
        )

        ev_sch_create, _ = NotificationEvent.objects.get_or_create(
            event_code="AGENCY_SCHEDULE_CREATED",
            defaults={
                "event_name": "Agency Schedule Created",
                "app_name": "agencyapp",
                "model_name": "TblSchedule",
            },
        )
        wf_sch = NotificationWorkflow.objects.create(
            event=ev_sch_create,
            workflow_name="Schedule Creation Approval",
            workflow_type="APPROVAL",
            priority=1,
            is_active=True,
        )
        NotificationRecipient.objects.create(
            workflow=wf_sch, user=self.approver_l1, recipient_type="TO", step_number=1
        )

        with override_settings(KAFKA_ENABLED=False), \
             patch('django.core.mail.send_mail'), \
             patch('notificationapp.services.notification_service.async_to_sync', side_effect=lambda fn: fn), \
             patch('notificationapp.services.notification_service.get_channel_layer', return_value=MagicMock()), \
             patch('asgiref.sync.async_to_sync', side_effect=lambda fn: fn), \
             patch('channels.layers.get_channel_layer', return_value=MagicMock()):

            self.client.force_authenticate(user=self.creator)
            co_payload = {
                "q_code": "QTN-APP-01",
                "q_type": 1,
                "q_date": timezone.now().date().isoformat(),
                "q_customer_id": self.company.id,
                "q_enquiry_id": self.enquiry.id,
                "q_currency_code": "USD",
                "q_payment_terms": self.payment_term.id,
                "q_delivery_terms": "FOB",
                "q_validity_days": 30,
                "q_freight_cost": 0,
                "q_total_value": "1500.000",
                "q_sales_person": self.creator.id,
                "q_approved_status": 0,
                "q_approver": 0,
                "q_price_type": 1,
            }
            with self.captureOnCommitCallbacks(execute=True):
                create_res = self.client.post(reverse('tblquotationheader_crud'), co_payload, format='json')
            self.assertEqual(create_res.status_code, status.HTTP_201_CREATED)
            q_code = create_res.data['q_code'] or str(create_res.data['id'])

            co_status_res = self.client.get(
                f"{reverse('agency_approval_status_api', kwargs={'transaction_id': q_code})}?type=customer_offer"
            )
            self.assertEqual(co_status_res.status_code, status.HTTP_200_OK)
            self.assertTrue(co_status_res.data['has_approval'])
            self.assertEqual(co_status_res.data['current_status'], 'PENDING')
            self.assertEqual(co_status_res.data['rounds'][0]['approval_category'], 'CREATE')

            co_pk_res = self.client.get(
                f"{reverse('agency_approval_status_api', kwargs={'transaction_id': create_res.data['id']})}?type=customer_offer"
            )
            self.assertEqual(co_pk_res.status_code, status.HTTP_200_OK)
            self.assertEqual(co_pk_res.data['document_code'], q_code)

            sch1 = app_models.TblSchedule.objects.create(
                sh_code="SH-APP-001",
                sh_type=1,
                sh_date=timezone.now(),
                sup_sh_date=timezone.now(),
                sh_sales_person=self.creator,
                deleted=False,
            )
            sch2 = app_models.TblSchedule.objects.create(
                sh_code="SH-APP-001",
                sh_type=1,
                sh_date=timezone.now(),
                sup_sh_date=timezone.now(),
                sh_sales_person=self.creator,
                deleted=False,
            )
            NotificationService().process_notification_event(
                "AGENCY_SCHEDULE_CREATED",
                {"id": sch2.id, "sh_code": sch2.sh_code, "creator_id": self.creator.id},
            )
            sch1.refresh_from_db()
            self.assertEqual(sch1.approvalstatus, 'PENDING')

            sch_status_res = self.client.get(
                f"{reverse('agency_approval_status_api', kwargs={'transaction_id': 'SH-APP-001'})}?type=schedule"
            )
            self.assertEqual(sch_status_res.status_code, status.HTTP_200_OK)
            self.assertTrue(sch_status_res.data['has_approval'])
            self.assertEqual(len(sch_status_res.data['rounds']), 1)

            sch_req_id = sch_status_res.data['rounds'][0]['id']
            self.client.force_authenticate(user=self.approver_l1)
            self.assertEqual(
                self.client.post(
                    reverse('approval_request_action'),
                    {"request_id": sch_req_id, "action": "APPROVED", "comments": "Schedule OK"},
                    format='json',
                ).status_code,
                status.HTTP_200_OK,
            )
            sch1.refresh_from_db()
            sch2.refresh_from_db()
            self.assertEqual(sch1.approvalstatus, 'APPROVED')
            self.assertEqual(sch2.approvalstatus, 'APPROVED')











