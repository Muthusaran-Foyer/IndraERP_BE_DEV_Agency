import datetime
from django.test import TestCase
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from rest_framework import status

from reports.filters.shipment_filter import ShipmentFilter
from reports.utils.tree_builder import TreeBuilder

User = get_user_model()

class ShipmentDetailsReportTests(TestCase):
    def setUp(self):
        from configapp.models import (
            TblMasterUom,
            TblCurrencyMaster,
            TblProductCategory,
            TblProductgroup,
            TblProductMaster,
            TblMasterCompanydetails
        )
        from agencyapp.models import (
            TblMasterOrder,
            TblOrderDetails,
            TblShipmentHeader,
            TblShipmentDetails
        )

        self.client = APIClient()
        self.user = User.objects.create_user(
            username='reportuser',
            password='testpassword123',
            email='reportuser@example.com'
        )
        self.client.force_authenticate(user=self.user)

        # Config setup
        self.uom = TblMasterUom.objects.create(uom_name="PCS")
        self.currency = TblCurrencyMaster.objects.create(
            currency_code="USD",
            currency_name="US Dollar",
            conversion_factor=1.0,
            currency_value=True
        )
        self.category = TblProductCategory.objects.create(
            pg_code="CAT01",
            pg_name="Category 1",
            pg_type=1,
            pg_initial="C1",
            cat_code=1,
            cat_name="Category 1"
        )
        self.group = TblProductgroup.objects.create(
            pg_code="GRP01",
            pg_name="Group 1",
            pg_type=1,
            pg_parent_id=self.category,
            pg_initial="G1",
            com_key=1
        )
        self.product = TblProductMaster.objects.create(
            p_code="PROD01",
            p_article_no="ART01",
            p_category_id=self.category,
            p_subcategory_id=self.group,
            p_name="Product 1",
            p_short_name="P1",
            p_description="Product 1 description",
            p_uom=self.uom,
            p_packing_quantity=10,
            p_rol=5,
            p_msl=20,
            com_key=1
        )
        self.company_cust = TblMasterCompanydetails.objects.create(
            com_name="Customer Ltd",
            cust_supp=1,
            com_key=1
        )
        self.company_supp = TblMasterCompanydetails.objects.create(
            com_name="Supplier Corp",
            cust_supp=2,
            com_key=1
        )

        # Create Agency Order & Shipment
        self.order_agency = TblMasterOrder.objects.create(
            so_code="SO-AGN-001",
            so_order_date=datetime.date.today(),
            so_sales_person_id=self.user,
            so_order_type=1,
            so_cutomer_id=self.company_cust,
            so_supplier_id=self.company_supp,
            so_cus_currency=self.currency.id,
            so_commision=150.00,
            so_approval=1,
            so_discount=0.0,
            so_price_type=1,
            so_product_type=1,
            com_key=1
        )
        self.order_detail_agency = TblOrderDetails.objects.create(
            agen_trad_po="PO-AGN-001",
            agen_trad_po_id=self.order_agency,
            category_id=self.category,
            product_id=self.product,
            quantity=100.0,
            pending_quantity=100.0,
            ship_issued_quantity=0.0,
            price=12.50,
            selling_price=15.00
        )
        self.shipment_header = TblShipmentHeader.objects.create(
            s_code="SH-AGN-001",
            s_type=1,
            s_cust_sup=self.company_cust,
            s_supplier_id=self.company_supp,
            s_sales_person=self.user,
            s_schedule_id="SCH-001",
            s_inv_no="INV-AGN-001",
            s_inv_date=datetime.datetime.now(),
            s_inv_amt=1250.00,
            s_bal_amt=0.00,
            s_gross_weight=50.0,
            s_container_no="CONT-001",
            s_status=1,
            is_sent_customer=True,
            com_key=1
        )
        self.shipment_detail = TblShipmentDetails.objects.create(
            sd_pid=self.shipment_header.id,
            sd_type=1,
            sd_order_detail_id=self.order_detail_agency,
            sd_product_id=self.product,
            sd_scheduled_quantity=100.0,
            sd_quantity=100.0
        )

    def test_duration_filter_this_month(self):
        start, end = ShipmentFilter.get_date_range(1)
        today = datetime.date.today()
        self.assertEqual(start, today.replace(day=1))
        self.assertEqual(end, today)

    def test_duration_filter_custom(self):
        start, end = ShipmentFilter.get_date_range(7, "2026-01-01", "2026-01-15")
        self.assertEqual(start, datetime.date(2026, 1, 1))
        self.assertEqual(end, datetime.date(2026, 1, 15))

    def test_tree_builder_agency(self):
        records = [
            {
                "salesperson": "sp1",
                "customer": "cust1",
                "supplier": "supp1",
                "shipment_code": "SH001",
                "invoice_number": "INV001",
                "invoice_amount": 1000.0,
                "commission": 100.0,
            }
        ]
        tree = TreeBuilder.build_tree(records, is_store=False)
        self.assertEqual(len(tree), 1)
        self.assertEqual(tree[0]["type"], "salesperson")
        self.assertEqual(tree[0]["displayName"], "sp1")
        self.assertEqual(tree[0]["totals"]["total_invoice_amount"], 1000.0)

        cust_children = tree[0]["children"]
        self.assertEqual(len(cust_children), 1)
        self.assertEqual(cust_children[0]["type"], "customer")
        self.assertEqual(cust_children[0]["displayName"], "cust1")

        supp_children = cust_children[0]["children"]
        self.assertEqual(len(supp_children), 1)
        self.assertEqual(supp_children[0]["type"], "supplier")
        self.assertEqual(supp_children[0]["displayName"], "supp1")

        leaf_children = supp_children[0]["children"]
        self.assertEqual(len(leaf_children), 1)
        self.assertEqual(leaf_children[0]["type"], "shipment")

    def test_api_agency_report(self):
        payload = {
            "order_type": 1,
            "duration": 1,
            "page": 1,
            "page_size": 10
        }
        response = self.client.post("/api/reports/shipment-details/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["success"])
        self.assertGreater(len(response.data["data"]), 0)

    def test_api_no_data_found(self):
        payload = {
            "order_type": 1,
            "duration": 7,
            "from_date": "2020-01-01",
            "to_date": "2020-01-10",
            "page": 1,
            "page_size": 10
        }
        response = self.client.post("/api/reports/shipment-details/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


from unittest.mock import patch

class ArticleReportTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username='reportuser_article',
            password='testpassword123',
            email='reportuser_article@example.com'
        )
        self.client.force_authenticate(user=self.user)

    @patch('reports.views.article_report.TblStoremaster.objects.filter')
    @patch('reports.views.article_report.ArticleReportAPIView.generate_report')
    def test_api_article_report_success(self, mock_generate_report, mock_store_filter):
        mock_store_filter.return_value.exists.return_value = True
        mock_generate_report.return_value = {
            "summary": {"total_products": 1},
            "data": [{"article_no": "A1"}]
        }
        
        payload = {
            "store_id": 1,
            "from_date": "2026-01-01",
            "to_date": "2026-01-10"
        }
        response = self.client.post("/api/reports/article-report/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["success"])
        self.assertEqual(response.data["summary"]["total_products"], 1)

    def test_api_article_report_validation_missing_fields(self):
        payload = {
            "store_id": 1
        }
        response = self.client.post("/api/reports/article-report/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(response.data["success"])
        errors_str = "".join(response.data["errors"])
        self.assertIn("from_date", errors_str)
        self.assertIn("to_date", errors_str)

    def test_api_article_report_validation_invalid_date(self):
        payload = {
            "store_id": 1,
            "from_date": "invalid-date",
            "to_date": "2026-01-10"
        }
        response = self.client.post("/api/reports/article-report/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(response.data["success"])
        errors_str = "".join(response.data["errors"])
        self.assertIn("from_date", errors_str)


class CheckStockQtyOfItemReportTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username='reportuser_stockqty',
            password='testpassword123',
            email='reportuser_stockqty@example.com'
        )
        self.client.force_authenticate(user=self.user)

    @patch('reports.views.article_report_details.TblStoremaster.objects.filter')
    @patch('reports.views.article_report_details.ArticleReportDetailsAPIView.generate_report')
    def test_api_article_report_details_success(self, mock_generate_report, mock_store_filter):
        mock_store_filter.return_value.exists.return_value = True
        mock_generate_report.return_value = {
            "order_list": [],
            "customer_summary": [],
            "stock_ledger": [],
            "supplier_list": [],
            "reservation_list": []
        }
        
        payload = {
            "product_id": 125,
            "store_id": 2,
            "from_date": "2026-01-01",
            "to_date": "2026-07-13"
        }
        response = self.client.post("/api/reports/article-report-details/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["success"])
        self.assertEqual(response.data["order_list"], [])

    def test_api_article_report_details_validation_missing_fields(self):
        payload = {
            "product_id": 125
        }
        response = self.client.post("/api/reports/article-report-details/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(response.data["success"])


class PendingShipmentDetailsReportTests(TestCase):
    def setUp(self):
        from configapp.models import (
            TblMasterUom,
            TblCurrencyMaster,
            TblProductCategory,
            TblProductgroup,
            TblProductMaster,
            TblMasterCompanydetails
        )
        from agencyapp.models import (
            TblMasterOrder,
            TblOrderDetails,
            TblSchedule,
            TblShipmentHeader,
            TblShipmentDetails
        )
        self.client = APIClient()
        self.user = User.objects.create_user(
            username='reportuser_pending',
            password='testpassword123',
            email='reportuser_pending@example.com'
        )
        self.client.force_authenticate(user=self.user)

        self.uom = TblMasterUom.objects.create(uom_name="PCS")
        self.currency = TblCurrencyMaster.objects.create(
            currency_code="USD",
            currency_name="US Dollar",
            conversion_factor=1.0,
            currency_value=True
        )
        self.category = TblProductCategory.objects.create(
            pg_code="CAT01_P",
            pg_name="Category 1_P",
            pg_type=1,
            pg_initial="C1_P",
            cat_code=2,
            cat_name="Category 1_P"
        )
        self.group = TblProductgroup.objects.create(
            pg_code="GRP01_P",
            pg_name="Group 1_P",
            pg_type=1,
            pg_parent_id=self.category,
            pg_initial="G1_P",
            com_key=1
        )
        self.product = TblProductMaster.objects.create(
            p_code="PROD01_P",
            p_article_no="ART01_P",
            p_category_id=self.category,
            p_subcategory_id=self.group,
            p_name="Product 1_P",
            p_short_name="P1_P",
            p_description="Product 1 description",
            p_uom=self.uom,
            p_packing_quantity=10,
            p_rol=5,
            p_msl=20,
            com_key=1
        )
        self.company_cust = TblMasterCompanydetails.objects.create(
            com_name="Customer Ltd_P",
            cust_supp=1,
            com_key=1
        )
        self.company_supp = TblMasterCompanydetails.objects.create(
            com_name="Supplier Corp_P",
            cust_supp=2,
            com_key=1
        )

        # 1. Agency Setup
        self.order_agency = TblMasterOrder.objects.create(
            so_code="SO-AGN-101",
            so_order_date=datetime.date.today(),
            so_sales_person_id=self.user,
            so_order_type=1,
            so_cutomer_id=self.company_cust,
            so_supplier_id=self.company_supp,
            so_cus_currency=self.currency.id,
            so_commision=150.00,
            so_approval=1,
            so_discount=0.0,
            so_price_type=1,
            so_product_type=1,
            com_key=1
        )
        self.order_detail_agency = TblOrderDetails.objects.create(
            agen_trad_po="PO-AGN-101",
            agen_trad_po_id=self.order_agency,
            category_id=self.category,
            product_id=self.product,
            quantity=100.0,
            price=10.00
        )
        # Schedule with remaining pending quantity: 10 scheduled, 5 shipped
        self.schedule_agency = TblSchedule.objects.create(
            sh_code="SCH-AGN-01",
            sh_date=datetime.date.today(),
            sh_sales_person=self.user,
            sh_order_detail_id=self.order_detail_agency,
            sh_product_id=self.product,
            sh_order_quantity=10.0,
            sh_sheduled_quantity=10.0,
            sh_type=1,
            sup_sh_date=datetime.date.today(),
            deleted=False,
            sh_status=False
        )
        self.shipment_header_agency = TblShipmentHeader.objects.create(
            s_code="SH-AGN-101",
            s_type=1,
            s_cust_sup=self.company_cust,
            s_supplier_id=self.company_supp,
            s_sales_person=self.user,
            s_status=1,
            deleted=False,
            com_key=1
        )
        self.shipment_detail_agency = TblShipmentDetails.objects.create(
            sd_pid=self.shipment_header_agency.id,
            sd_type=1,
            sd_order_detail_id=self.order_detail_agency,
            sd_product_id=self.product,
            sd_schedule_id=self.schedule_agency.id,
            sd_quantity=5.0
        )

    def test_pending_shipment_report_agency(self):
        payload = {
            "order_type": 1
        }
        response = self.client.post("/api/reports/pending-shipment-details/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["success"])
        summary = response.data["summary"]
        self.assertEqual(summary["schedule_count"], 1)
        self.assertEqual(summary["total_quantity"], 5.0)

    def test_pending_shipment_report_combined(self):
        payload = {
            "order_type": None
        }
        response = self.client.post("/api/reports/pending-shipment-details/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["success"])
        summary = response.data["summary"]
        self.assertEqual(summary["schedule_count"], 1)
        self.assertEqual(summary["total_quantity"], 5.0)


