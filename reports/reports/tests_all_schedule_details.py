import datetime
from django.test import TestCase
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from rest_framework import status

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
    TblSchedule
)

User = get_user_model()

class AllScheduleDetailsReportTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username='reportuser_sched',
            password='testpassword123',
            email='reportuser_sched@example.com'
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
        self.category = TblProductCategory.objects.create(pc_name="Category A")
        self.group = TblProductgroup.objects.create(
            pg_name="Group A",
            pg_pcategoryid=self.category,
            pg_status=True
        )
        self.product = TblProductMaster.objects.create(
            p_name="Product A",
            p_categoryid=self.category,
            p_groupid=self.group,
            p_uomid=self.uom,
            p_status=True
        )
        self.company_cust = TblMasterCompanydetails.objects.create(
            com_name="Customer Corp",
            com_displayname="Cust Corp",
            com_status=True,
            com_type=1, # Customer
            com_key=1
        )
        self.company_supp = TblMasterCompanydetails.objects.create(
            com_name="Supplier Corp",
            com_displayname="Supp Corp",
            com_status=True,
            com_type=2, # Supplier
            com_key=1
        )

    def test_agency_schedules_deleted_filter(self):
        # Create active order
        order_active = TblMasterOrder.objects.create(
            so_code="SO-ACT-01",
            so_order_date=datetime.date.today(),
            so_sales_person_id=self.user,
            so_order_type=1,
            so_cutomer_id=self.company_cust,
            so_supplier_id=self.company_supp,
            so_cus_currency=self.currency.id,
            so_commision=10.0,
            so_approval=1,
            so_discount=0.0,
            so_price_type=1,
            so_product_type=1,
            com_key=1,
            deleted=False
        )
        order_detail_active = TblOrderDetails.objects.create(
            agen_trad_po="PO-ACT-01",
            agen_trad_po_id=order_active,
            category_id=self.group,
            product_id=self.product,
            quantity=100.0,
            price=10.0,
            selling_price=5.0
        )

        # 1. Schedule with deleted=False (should be returned)
        TblSchedule.objects.create(
            sh_code="SCH-OK-01",
            sh_date=datetime.datetime(2026, 1, 15, 10, 0, 0),
            sh_sales_person=self.user,
            sh_order_detail_id=order_detail_active,
            sh_product_id=self.product,
            sh_order_quantity=50.0,
            sh_sheduled_quantity=50.0,
            sh_type=1,
            sup_sh_date=datetime.datetime(2026, 1, 15, 10, 0, 0),
            deleted=False,
            sh_status=False
        )

        # 2. Schedule with deleted=None (should be returned)
        TblSchedule.objects.create(
            sh_code="SCH-OK-02",
            sh_date=datetime.datetime(2026, 1, 16, 10, 0, 0),
            sh_sales_person=self.user,
            sh_order_detail_id=order_detail_active,
            sh_product_id=self.product,
            sh_order_quantity=20.0,
            sh_sheduled_quantity=20.0,
            sh_type=1,
            sup_sh_date=datetime.datetime(2026, 1, 16, 10, 0, 0),
            deleted=None,
            sh_status=False
        )

        # 3. Schedule with deleted=True (should NOT be returned)
        TblSchedule.objects.create(
            sh_code="SCH-DEL-01",
            sh_date=datetime.datetime(2026, 1, 17, 10, 0, 0),
            sh_sales_person=self.user,
            sh_order_detail_id=order_detail_active,
            sh_product_id=self.product,
            sh_order_quantity=20.0,
            sh_sheduled_quantity=20.0,
            sh_type=1,
            sup_sh_date=datetime.datetime(2026, 1, 17, 10, 0, 0),
            deleted=True,
            sh_status=False
        )

        # Create deleted order
        order_deleted = TblMasterOrder.objects.create(
            so_code="SO-DEL-01",
            so_order_date=datetime.date.today(),
            so_sales_person_id=self.user,
            so_order_type=1,
            so_cutomer_id=self.company_cust,
            so_supplier_id=self.company_supp,
            so_cus_currency=self.currency.id,
            so_commision=10.0,
            so_approval=1,
            so_discount=0.0,
            so_price_type=1,
            so_product_type=1,
            com_key=1,
            deleted=True
        )
        order_detail_deleted = TblOrderDetails.objects.create(
            agen_trad_po="PO-DEL-01",
            agen_trad_po_id=order_deleted,
            category_id=self.group,
            product_id=self.product,
            quantity=100.0,
            price=10.0
        )

        # 4. Schedule under deleted order (should NOT be returned)
        TblSchedule.objects.create(
            sh_code="SCH-DEL-ORD-01",
            sh_date=datetime.datetime(2026, 1, 18, 10, 0, 0),
            sh_sales_person=self.user,
            sh_order_detail_id=order_detail_deleted,
            sh_product_id=self.product,
            sh_order_quantity=30.0,
            sh_sheduled_quantity=30.0,
            sh_type=1,
            sup_sh_date=datetime.datetime(2026, 1, 18, 10, 0, 0),
            deleted=False,
            sh_status=False
        )

        # 5. Schedule outside sup_sh_date range (should NOT be returned)
        TblSchedule.objects.create(
            sh_code="SCH-OUT-01",
            sh_date=datetime.datetime(2026, 1, 20, 10, 0, 0),
            sh_sales_person=self.user,
            sh_order_detail_id=order_detail_active,
            sh_product_id=self.product,
            sh_order_quantity=40.0,
            sh_sheduled_quantity=40.0,
            sh_type=1,
            sup_sh_date=datetime.datetime(2026, 2, 15, 10, 0, 0),  # Feb (out of range)
            deleted=False,
            sh_status=False
        )

        # Query API for Agency (order_type=1) and date range 2026-01-01 to 2026-01-31
        params = {
            "order_type": 1,
            "duration": "custom",
            "start_date": "2026-01-01",
            "end_date": "2026-01-31"
        }
        response = self.client.get("/api/reports/all-schedule-details/", params)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["success"])

        # Validate structure: only active customer should exist with 2 active schedules
        data = response.data["data"]
        self.assertEqual(len(data), 1)  # Only 1 customer: Cust Corp
        customer_node = data[0]
        self.assertEqual(customer_node["Customer"], "Cust Corp")
        
        # SchedQty should be sum of 50.0 and 20.0 = 70.0
        self.assertEqual(customer_node["scheduleQty"], 70.0)
        # SchedQtyAmount should be sum of amounts calculated using unit price 10.0: 70.0 * 10.0 = 700.0 (not 5.0)
        self.assertEqual(customer_node["scheduleQtyAmount"], 700.0)

        schedules = customer_node["schedules"]
        self.assertEqual(len(schedules), 2)  # SCH-OK-01 and SCH-OK-02

        codes = [s["ScheduleNoScheduleQtySCDate"] for s in schedules]
        # Codes are concatenated as schedule_code & schedule_qty & sc_date
        # Check that SCH-DEL-01 and SCH-DEL-ORD-01 are not in codes
        self.assertTrue(any("SCH-OK-01" in code for code in codes))
        self.assertTrue(any("SCH-OK-02" in code for code in codes))
        self.assertFalse(any("SCH-DEL-01" in code for code in codes))
        self.assertFalse(any("SCH-DEL-ORD-01" in code for code in codes))
        self.assertFalse(any("SCH-OUT-01" in code for code in codes))

