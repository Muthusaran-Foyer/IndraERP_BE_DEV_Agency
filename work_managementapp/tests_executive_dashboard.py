import datetime
from decimal import Decimal
from django.test import TestCase
from django.urls import reverse
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework import status

from agencyapp.models import (
    TblCommissionrecieve,
    TblGeneratedebitnote,
    TblMasterOrder,
    TblOrderDetails,
    TblSchedule,
    TblShipmentDetails,
    TblShipmentHeader,
)
from configapp.models import (
    TblCurrencyMaster,
    TblMasterCompanydetails,
    TblMasterUom,
    TblProductCategory,
    TblProductMaster,
)

User = get_user_model()


class ExecutiveDashboardAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username="testuser_dash",
            first_name="Alice",
            last_name="Agent",
            password="TestPassword123!"
        )
        self.client.force_authenticate(user=self.user)

        self.usd = TblCurrencyMaster.objects.create(
            currency_code="USD",
            currency_name="US Dollar",
            conversion_factor=Decimal("1.000"),
            deleted=False,
        )
        self.eur = TblCurrencyMaster.objects.create(
            currency_code="EUR",
            currency_name="Euro",
            conversion_factor=Decimal("1.100"),
            deleted=False,
        )

        self.customer = TblMasterCompanydetails.objects.create(
            com_name="Dynamic Agency Customer",
            com_displayname="Dynamic Agency Customer",
            com_country="Germany",
            deleted=False,
        )
        self.supplier = TblMasterCompanydetails.objects.create(
            com_name="Dynamic Agency Supplier",
            com_displayname="Dynamic Agency Supplier",
            com_country="India",
            deleted=False,
        )
        self.uom = TblMasterUom.objects.create(uom_name="PCS")
        self.category = TblProductCategory.objects.create(
            pg_code="CAT-DYN",
            pg_name="Industrial",
            pg_type=1,
            pg_initial="IND",
            cat_code=1,
            cat_name="Industrial",
            deleted=False,
        )
        self.product = TblProductMaster.objects.create(
            p_code="PRD-DYN-1",
            p_name="Dynamic Widget",
            p_uom=self.uom,
            p_packing_quantity=1,
            p_rol=10,
            p_msl=100,
            deleted=False,
        )

        self.order = TblMasterOrder.objects.create(
            so_code="ORD-DYN-001",
            so_order_date=datetime.date(2026, 6, 1),
            so_sales_person_id=self.user,
            so_order_type=1,
            so_cutomer_id=self.customer,
            so_supplier_id=self.supplier,
            so_cus_currency=self.usd.id,
            so_commision=Decimal("10.00"),
            so_approval=1,
            so_discount=Decimal("0.00"),
            so_price_type=1,
            so_product_type=1,
            com_key=1,
            deleted=False,
        )
        self.order_detail = TblOrderDetails.objects.create(
            agen_trad_po="PO-DYN-001",
            agen_trad_po_id=self.order,
            category_id=self.category,
            product_id=self.product,
            quantity=Decimal("100.00"),
            price=Decimal("50.00"),
        )
        self.schedule = TblSchedule.objects.create(
            sh_code="SCH-DYN-001",
            sh_date=timezone.make_aware(datetime.datetime(2026, 6, 10)),
            sh_sales_person=self.user,
            sh_order_id=self.order,
            sh_order_detail_id=self.order_detail,
            sh_product_id=self.product,
            sh_order_quantity=Decimal("100.00"),
            sh_sheduled_quantity=Decimal("100.00"),
            sh_type=1,
            sup_sh_date=timezone.make_aware(datetime.datetime(2026, 6, 10)),
            deleted=False,
        )
        self.shipment = TblShipmentHeader.objects.create(
            s_code="SHP-DYN-001",
            s_type=1,
            s_cust_sup=self.customer,
            s_supplier_id=self.supplier,
            s_sales_person=self.user,
            s_schedule_id=str(self.schedule.id),
            s_inv_no="INV-DYN-001",
            s_inv_date=timezone.make_aware(datetime.datetime(2026, 6, 15)),
            s_inv_amt=Decimal("5000.00"),
            s_bal_amt=Decimal("1000.00"),
            s_status=1,
            is_sent_customer=False,
            s_commission_recieved_status=False,
            com_key=1,
            deleted=False,
        )
        self.shipment.s_schedules.add(self.schedule)
        TblShipmentDetails.objects.create(
            sd_pid=self.shipment.id,
            sd_type=1,
            sd_schedule_id=self.schedule,
            sd_order_detail_id=self.order_detail,
            sd_product_id=self.product,
            sd_scheduled_quantity=Decimal("100.00"),
            sd_quantity=Decimal("80.00"),
        )
        TblGeneratedebitnote.objects.create(
            dn_code="DN-DYN-001",
            dn_shipment_id=self.shipment,
            dn_currency=self.usd.id,
            dn_status=0,
            dn_shipment_amount=Decimal("500.00"),
            dn_fob_status=0,
            com_key=1,
            deleted=False,
        )
        TblCommissionrecieve.objects.create(
            cr_code="CR-DYN-001",
            cr_shipment_id=self.shipment,
            cr_shipment_amount=Decimal("5000.00"),
            cr_fab_amount=Decimal("0.00"),
            cr_commission_amount=Decimal("500.00"),
            cr_commission_recieved=Decimal("1100.00"),
            cr_date=timezone.make_aware(datetime.datetime(2026, 6, 20)),
            com_key=1,
            deleted=False,
        )

    def test_summary_cards_api_get(self):
        url = reverse('executive-dashboard-summary-cards')
        response = self.client.get(url, {'currency': 'USD'})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['status'], 'success')
        data = response.data['data']
        self.assertEqual(data['business_type'], 'agency')
        self.assertEqual(data['total_revenue']['raw_value'], 1100.0)
        self.assertEqual(data['total_revenue']['currency'], 'USD')
        self.assertEqual(data['top_customer']['customer_name'], 'Dynamic Agency Customer')
        self.assertEqual(data['top_salesman']['salesman_name'], 'Alice Agent')

    def test_summary_cards_dynamic_currency_conversion(self):
        url = reverse('executive-dashboard-summary-cards')
        response = self.client.post(url, {"business_type": "agency", "currency": "EUR"}, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.data['data']
        # 1100 USD * 1.0 / 1.1 = 1000.0 EUR
        self.assertEqual(data['total_revenue']['raw_value'], 1000.0)
        self.assertEqual(data['total_revenue']['currency'], 'EUR')

    def test_revenue_trend_api(self):
        url = reverse('executive-dashboard-revenue-trend')
        response = self.client.get(url, {'currency': 'USD'})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.data['data']
        self.assertIn('revenue_trend_monthly', data)
        self.assertEqual(data['revenue_by_currency']['total_converted_raw'], 1100.0)
        self.assertEqual(data['revenue_by_currency']['breakdown'][0]['currency'], 'USD')

    def test_department_performance_api(self):
        url = reverse('executive-dashboard-department-performance')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('Industrial', response.data['data']['categories'])
        self.assertEqual(response.data['data']['series'][1]['data'][0], 80.0)

    def test_top_performers_api(self):
        url = reverse('executive-dashboard-top-performers')
        response = self.client.get(url, {'currency': 'USD'})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.data['data']
        self.assertEqual(data['top_5_salesman'][0]['salesman_name'], 'Alice Agent')
        self.assertEqual(data['top_5_customers'][0]['customer_name'], 'Dynamic Agency Customer')

    def test_product_country_analytics_api(self):
        url = reverse('executive-dashboard-product-country-analytics')
        response = self.client.get(url, {'currency': 'USD'})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.data['data']
        self.assertEqual(data['product_revenue_trend_monthly']['products'][0]['product_name'], 'Dynamic Widget')
        self.assertEqual(data['revenue_by_country'][0]['country'], 'Germany')
        self.assertEqual(data['revenue_by_country'][0]['country_code'], 'DE')

    def test_quick_insights_api(self):
        url = reverse('executive-dashboard-quick-insights')
        response = self.client.get(url, {'currency': 'EUR'})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(isinstance(response.data['data'], list))
        self.assertIn('€', response.data['data'][1]['text'])

    def test_consolidated_overview_api(self):
        url = reverse('executive-dashboard-consolidated-overview')
        response = self.client.post(url, {"business_type": "agency", "currency": "USD"}, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('top_kpi_cards', response.data['data'])
        self.assertNotIn('exception_monitoring', response.data['data'])

    def test_multi_currency_breakdown_across_endpoints(self):
        # Seed a second EUR shipment + commission (220 EUR * 1.1 / 1.0 = 242 USD)
        eur_shipment = TblShipmentHeader.objects.create(
            s_code="SHP-DYN-EUR-002",
            s_type=1,
            s_cust_sup=self.customer,
            s_supplier_id=self.supplier,
            s_sales_person=self.user,
            s_schedule_id=str(self.schedule.id),
            s_inv_no="INV-DYN-EUR-002",
            s_inv_date=timezone.make_aware(datetime.datetime(2026, 7, 15)),
            s_inv_amt=Decimal("2000.00"),
            s_bal_amt=Decimal("500.00"),
            s_status=1,
            is_sent_customer=False,
            s_commission_recieved_status=False,
            com_key=1,
            deleted=False,
        )
        eur_shipment.s_schedules.add(self.schedule)
        TblShipmentDetails.objects.create(
            sd_pid=eur_shipment.id,
            sd_type=1,
            sd_schedule_id=self.schedule,
            sd_order_detail_id=self.order_detail,
            sd_product_id=self.product,
            sd_scheduled_quantity=Decimal("20.00"),
            sd_quantity=Decimal("20.00"),
        )
        TblGeneratedebitnote.objects.create(
            dn_code="DN-DYN-EUR-002",
            dn_shipment_id=eur_shipment,
            dn_currency=self.eur.id,
            dn_status=0,
            dn_shipment_amount=Decimal("200.00"),
            dn_fob_status=0,
            com_key=1,
            deleted=False,
        )
        TblCommissionrecieve.objects.create(
            cr_code="CR-DYN-EUR-002",
            cr_shipment_id=eur_shipment,
            cr_shipment_amount=Decimal("2000.00"),
            cr_fab_amount=Decimal("0.00"),
            cr_commission_amount=Decimal("200.00"),
            cr_commission_recieved=Decimal("220.00"),
            cr_date=timezone.make_aware(datetime.datetime(2026, 7, 20)),
            com_key=1,
            deleted=False,
        )

        # 1. summary-cards
        res_cards = self.client.get(reverse('executive-dashboard-summary-cards'), {'currency': 'USD'})
        self.assertEqual(res_cards.status_code, status.HTTP_200_OK)
        d_cards = res_cards.data['data']
        self.assertEqual(d_cards['total_revenue']['raw_value'], 1342.0)
        cb_map = {item['currency']: item for item in d_cards['currency_breakdown']}
        self.assertEqual(cb_map['USD']['native_raw'], 1100.0)
        self.assertEqual(cb_map['EUR']['native_raw'], 220.0)
        self.assertEqual(cb_map['EUR']['converted_raw'], 242.0)

        # 2. revenue-trend
        res_trend = self.client.get(reverse('executive-dashboard-revenue-trend'), {'currency': 'USD'})
        self.assertEqual(res_trend.status_code, status.HTTP_200_OK)
        d_trend = res_trend.data['data']
        self.assertEqual({item['currency'] for item in d_trend['currency_breakdown']}, {'USD', 'EUR'})
        self.assertEqual(d_trend['revenue_by_currency']['total_converted_raw'], 1342.0)

        # 3. department-performance
        res_dept = self.client.get(reverse('executive-dashboard-department-performance'), {'currency': 'USD'})
        self.assertEqual(res_dept.status_code, status.HTTP_200_OK)
        d_dept = res_dept.data['data']
        self.assertEqual(d_dept['currency'], 'USD')
        self.assertTrue(len(d_dept['currency_breakdown']) >= 1)

        # 4. top-performers
        res_top = self.client.get(reverse('executive-dashboard-top-performers'), {'currency': 'USD'})
        self.assertEqual(res_top.status_code, status.HTTP_200_OK)
        d_top = res_top.data['data']
        self.assertEqual({item['currency'] for item in d_top['currency_breakdown']}, {'USD', 'EUR'})
        self.assertEqual({item['currency'] for item in d_top['top_5_salesman'][0]['currency_breakdown']}, {'USD', 'EUR'})

        # 5. customer-overview/cards-summary/
        res_cust = self.client.post(
            '/api/customer-overview/cards-summary/',
            {
                'customer_id': self.customer.id,
                'currency': 'USD',
                'from_date': '2026-01-01',
                'to_date': '2026-12-31',
            },
            format='json',
        )
        self.assertEqual(res_cust.status_code, status.HTTP_200_OK)
        self.assertEqual(res_cust.data['currency'], 'USD')
        self.assertTrue(len(res_cust.data['currency_breakdown']) >= 1)
        ship_card = next(c for c in res_cust.data['cards'] if c['id'] == 'shipments')
        self.assertEqual({b['currency'] for b in ship_card['currency_breakdown']}, {'USD', 'EUR'})

        # 6. customer-overview/tree-flow/ and supplier-overview/tree-flow/
        res_ctree = self.client.post('/api/customer-overview/tree-flow/', {'customer_id': self.customer.id}, format='json')
        self.assertEqual(res_ctree.status_code, status.HTTP_200_OK)
        ord_node = res_ctree.data['data'][0]
        self.assertIn('currency', ord_node)
        self.assertIn('currency_symbol', ord_node)
        self.assertEqual(ord_node['shipments'][0]['currency'], 'EUR')
        self.assertEqual(ord_node['shipments'][0]['currency_symbol'], '€')

        res_stree = self.client.post('/api/supplier-overview/tree-flow/', {'supplier_id': self.supplier.id}, format='json')
        self.assertEqual(res_stree.status_code, status.HTTP_200_OK)
        po_node = res_stree.data['data'][0]
        self.assertIn('currency', po_node)
        self.assertIn('currency_symbol', po_node)
        self.assertEqual(po_node['shipments'][0]['currency'], 'EUR')
        self.assertEqual(po_node['shipments'][0]['currency_symbol'], '€')
