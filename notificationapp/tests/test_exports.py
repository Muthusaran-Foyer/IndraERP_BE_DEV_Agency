import csv
from datetime import date, datetime
from decimal import Decimal
import io

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from agencyapp import models as agency_models
from configapp import models as config_models

User = get_user_model()


class ExportsVerificationTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="export_tester",
            first_name="Export",
            last_name="Tester",
            password="SecurePassword123!",
            is_staff=True,
            is_superuser=True,
        )
        self.client.force_authenticate(user=self.user)

        self.company = config_models.TblMasterCompanydetails.objects.create(
            com_name="Export Test Customer",
            com_displayname="Export Test Customer",
            com_code="CUST-EXP-1",
            deleted=False,
        )
        self.supplier = config_models.TblMasterCompanydetails.objects.create(
            com_name="Export Test Supplier",
            com_displayname="Export Test Supplier",
            com_code="SUP-EXP-1",
            deleted=False,
        )
        self.uom = config_models.TblMasterUom.objects.create(
            uom_name="KGS",
            deleted=False,
        )
        self.currency = config_models.TblCurrencyMaster.objects.create(
            currency_code="USD",
            currency_name="US Dollar",
            deleted=False,
        )
        self.payment_term = config_models.TblPaymentTerms.objects.create(
            pt_name="Net 30",
            deleted=False,
        )
        self.category = config_models.TblProductCategory.objects.create(
            pg_name="Fabrics",
            pg_type=1,
            cat_code=101,
            cat_name="Fabrics",
            deleted=False,
        )
        self.product_group = config_models.TblProductgroup.objects.create(
            pg_code="PG-EXP",
            pg_name="Cotton Fabrics",
            pg_type=1,
            pg_parent_id=self.category,
            deleted=False,
        )
        self.product = config_models.TblProductMaster.objects.create(
            p_code="PRD-EXP-001",
            p_name="Combed Cotton 30s",
            p_uom=self.uom,
            p_category_id=self.category,
            p_subcategory_id=self.product_group,
            p_packing_quantity=1,
            p_rol=5,
            p_msl=10,
            deleted=False,
        )
        self.store = config_models.TblStoremaster.objects.create(
            sm_name="Central Store",
            sm_code="SM-01",
            sm_store_user=self.user,
            sm_delete_status=False,
        )

    def _parse_csv(self, response):
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        raw = b"".join(response.streaming_content) if getattr(response, "streaming", False) else response.content
        text = raw.decode("utf-8-sig")
        rows = list(csv.reader(io.StringIO(text)))
        self.assertGreaterEqual(len(rows), 1, "Expected at least a header row")
        return rows[0], rows[1:], text

    def _assert_export_invariants(self, url, active_token, deleted_token, check_uom=True):
        res = self.client.get(url)
        headers, body_rows, full_text = self._parse_csv(res)
        # 1. No COM Key column anywhere
        lower_headers = [h.strip().lower() for h in headers]
        self.assertNotIn("com key", lower_headers, f"COM Key still present in {url}: {headers}")
        self.assertNotIn("com_key", lower_headers, f"com_key still present in {url}: {headers}")

        # 2. Active record exported, deleted=True record excluded
        self.assertIn(active_token, full_text, f"Active token {active_token} missing in {url}")
        self.assertNotIn(deleted_token, full_text, f"Deleted token {deleted_token} leaked in {url}")

        # 3. If UOM checked, verify UOM sits immediately next to a Quantity column and resolves to KGS
        if check_uom:
            uom_idx = next((i for i, h in enumerate(headers) if "uom" in h.lower()), None)
            self.assertIsNotNone(uom_idx, f"Missing UOM column in {url}: {headers}")
            prev_header = headers[uom_idx - 1].lower() if uom_idx > 0 else ""
            self.assertTrue(
                any(k in prev_header for k in ("qty", "quantity", "pieces")),
                f"Expected UOM immediately after quantity column in {url}, got prev={prev_header!r}, headers={headers}",
            )
            matching_rows = [r for r in body_rows if active_token in ",".join(r)]
            self.assertTrue(any("KGS" == (r[uom_idx] if uom_idx < len(r) else "") for r in matching_rows),
                            f"Expected UOM 'KGS' in {url} rows: {matching_rows}")
        return headers, body_rows, full_text

    def test_agency_exports_exclude_deleted_remove_com_key_and_include_uom(self):
        # Enquiry + Quotation + Order + Supplier Offer + Schedule + Shipment + Debit Note + Commission
        enq_active = agency_models.TblEnquiryheader.objects.create(
            e_code="AGY-ENQ-ACT", e_date=date(2026, 11, 12), e_type=1,
            e_customer_id=self.company, e_sales_person=self.user, com_key=99, deleted=False, approvalflow=False
        )
        enq_del = agency_models.TblEnquiryheader.objects.create(
            e_code="AGY-ENQ-DEL", e_date=date(2026, 11, 12), e_type=1,
            e_customer_id=self.company, e_sales_person=self.user, com_key=99, deleted=True
        )
        agency_models.TblEnquirydetails.objects.create(ed_pid=enq_active, ed_product_id=self.product, ed_quantity=10)
        agency_models.TblEnquirydetails.objects.create(ed_pid=enq_del, ed_product_id=self.product, ed_quantity=5)
        self._assert_export_invariants("/api/agencyapp/tblenquiryheader/export/", "AGY-ENQ-ACT", "AGY-ENQ-DEL", check_uom=True)

        # RFQ PDF on deleted enquiry -> 404
        res_rfq_del = self.client.get(f"/api/agencyapp/tblenquiryheader/{enq_del.id}/export_rfq/")
        self.assertEqual(res_rfq_del.status_code, status.HTTP_404_NOT_FOUND)
        res_rfq_act = self.client.get(f"/api/agencyapp/tblenquiryheader/{enq_active.id}/export_rfq/")
        self.assertEqual(res_rfq_act.status_code, status.HTTP_200_OK)

        # Quotation
        q_act = agency_models.TblQuotationheader.objects.create(
            q_code="AGY-QUO-ACT", q_type=1, q_date=date(2026, 11, 12), q_customer_id=self.company,
            q_currency_code=self.currency.pk, q_payment_terms=self.payment_term, q_delivery_terms="CIF",
            q_validity_days=30, q_freight_cost=Decimal("0"), q_sales_person=self.user,
            q_approved_status=1, q_approver=self.user.id, q_price_type=1, com_key=99, deleted=False, approvalflow=False
        )
        q_del = agency_models.TblQuotationheader.objects.create(
            q_code="AGY-QUO-DEL", q_type=1, q_date=date(2026, 11, 12), q_customer_id=self.company,
            q_currency_code=self.currency.pk, q_payment_terms=self.payment_term, q_delivery_terms="CIF",
            q_validity_days=30, q_freight_cost=Decimal("0"), q_sales_person=self.user,
            q_approved_status=1, q_approver=self.user.id, q_price_type=1, com_key=99, deleted=True
        )
        agency_models.TblQuotationdetails.objects.create(
            qd_pid=q_act, qd_product_id=self.product, qd_uom="KGS", qd_unit_price=Decimal("5"),
            qd_quantity=Decimal("20"), qd_amount=Decimal("100"), com_key=99
        )
        agency_models.TblQuotationdetails.objects.create(
            qd_pid=q_del, qd_product_id=self.product, qd_uom="KGS", qd_unit_price=Decimal("5"),
            qd_quantity=Decimal("20"), qd_amount=Decimal("100"), com_key=99
        )
        _, _, q_text = self._assert_export_invariants("/api/agencyapp/tblquotationheader/export/", "AGY-QUO-ACT", "AGY-QUO-DEL", check_uom=True)
        self.assertIn("USD", q_text)

        # Master Order
        ord_act = agency_models.TblMasterOrder.objects.create(
            so_code="AGY-ORD-ACT", so_order_date=date(2026, 11, 12), so_sales_person_id=self.user,
            so_order_type=1, so_approval=1, so_discount=Decimal("0"), so_price_type=1,
            so_product_type=1, com_key=99, deleted=False
        )
        ord_del = agency_models.TblMasterOrder.objects.create(
            so_code="AGY-ORD-DEL", so_order_date=date(2026, 11, 12), so_sales_person_id=self.user,
            so_order_type=1, so_approval=1, so_discount=Decimal("0"), so_price_type=1,
            so_product_type=1, com_key=99, deleted=True
        )
        od_act = agency_models.TblOrderDetails.objects.create(
            agen_trad_po_id=ord_act, agen_trad_po="PO-AGY-1", product_id=self.product, uom="KGS", quantity=Decimal("50"), com_key=99
        )
        agency_models.TblOrderDetails.objects.create(
            agen_trad_po_id=ord_del, agen_trad_po="PO-AGY-2", product_id=self.product, uom="KGS", quantity=Decimal("15"), com_key=99
        )
        self._assert_export_invariants("/api/agencyapp/tblmasterorder/export/", "AGY-ORD-ACT", "AGY-ORD-DEL", check_uom=True)

        # Supplier Offer
        now_dt = timezone.make_aware(datetime(2026, 11, 12))
        later_dt = timezone.make_aware(datetime(2026, 12, 12))
        off_act = agency_models.TblOffersMaster.objects.create(
            offer_code="AGY-OFF-ACT", offer_no="SO-1", offer_date=now_dt, validity_days=30, validity_date=later_dt,
            com_id=self.supplier, payment_terms=self.payment_term, created_by=self.user, deleted=False, approvalflow=False
        )
        off_del = agency_models.TblOffersMaster.objects.create(
            offer_code="AGY-OFF-DEL", offer_no="SO-2", offer_date=now_dt, validity_days=30, validity_date=later_dt,
            com_id=self.supplier, payment_terms=self.payment_term, created_by=self.user, deleted=True
        )
        agency_models.TblOfferDetails.objects.create(
            offer_id=off_act, product_id=self.product, quantity=Decimal("30"), price=Decimal("10"), currency_id=self.currency.pk, deleted=False
        )
        agency_models.TblOfferDetails.objects.create(
            offer_id=off_del, product_id=self.product, quantity=Decimal("30"), price=Decimal("10"), currency_id=self.currency.pk, deleted=False
        )
        self._assert_export_invariants("/api/agencyapp/tbloffersmaster/export/", "AGY-OFF-ACT", "AGY-OFF-DEL", check_uom=True)

        # Schedule
        sch_act = agency_models.TblSchedule.objects.create(
            sh_code="AGY-SCH-ACT", sh_type=1, sh_order_id=ord_act, sh_order_detail_id=od_act,
            sh_product_id=self.product, sh_date=datetime(2026, 11, 12), sup_sh_date=datetime(2026, 11, 15),
            sh_order_quantity=50, sh_sheduled_quantity=25, sh_status=True, com_key=99, deleted=False
        )
        agency_models.TblSchedule.objects.create(
            sh_code="AGY-SCH-DEL", sh_type=1, sh_order_id=ord_act, sh_order_detail_id=od_act,
            sh_product_id=self.product, sh_date=datetime(2026, 11, 12), sup_sh_date=datetime(2026, 11, 15),
            sh_order_quantity=50, sh_sheduled_quantity=25, sh_status=True, com_key=99, deleted=True
        )
        self._assert_export_invariants("/api/agencyapp/tblschedule/export/", "AGY-SCH-ACT", "AGY-SCH-DEL", check_uom=True)

        # Shipment + detail
        shp_act = agency_models.TblShipmentHeader.objects.create(
            s_code="AGY-SHP-ACT", s_type=1, s_schedule_id=sch_act.id, s_cust_sup=self.company,
            s_supplier_id=self.supplier, s_sales_person=self.user, s_status=1,
            is_sent_customer=False, com_key=99, deleted=False
        )
        agency_models.TblShipmentHeader.objects.create(
            s_code="AGY-SHP-DEL", s_type=1, s_schedule_id=sch_act.id, s_cust_sup=self.company,
            s_supplier_id=self.supplier, s_sales_person=self.user, s_status=1,
            is_sent_customer=False, com_key=99, deleted=True
        )
        agency_models.TblShipmentDetails.objects.create(
            sd_pid=Decimal(shp_act.id), sd_type=1, sd_schedule_id=sch_act, sd_order_detail_id=od_act,
            sd_product_id=self.product, sd_scheduled_quantity=Decimal("25"), sd_quantity=Decimal("25")
        )
        self._assert_export_invariants("/api/agencyapp/tblshipmentheader/export/", "AGY-SHP-ACT", "AGY-SHP-DEL", check_uom=True)

        # Debit Note & Commission
        agency_models.TblGeneratedebitnote.objects.create(
            dn_code="AGY-DN-ACT", dn_shipment_id=shp_act, dn_currency=Decimal(self.currency.pk),
            dn_status=1, dn_shipment_amount=Decimal("100"), dn_fob_status=0, com_key=99, deleted=False, approvalflow=False
        )
        agency_models.TblGeneratedebitnote.objects.create(
            dn_code="AGY-DN-DEL", dn_shipment_id=shp_act, dn_currency=Decimal(self.currency.pk),
            dn_status=1, dn_shipment_amount=Decimal("100"), dn_fob_status=0, com_key=99, deleted=True
        )
        self._assert_export_invariants("/api/agencyapp/tblgeneratedebitnote/export/", "AGY-DN-ACT", "AGY-DN-DEL", check_uom=False)

        agency_models.TblCommissionrecieve.objects.create(
            cr_code="AGY-CR-ACT", cr_shipment_id=shp_act, cr_shipment_amount=Decimal("100"),
            cr_fab_amount=Decimal("90"), cr_commission_amount=Decimal("5"), cr_commission_recieved=Decimal("5"),
            com_key=99, deleted=False
        )
        agency_models.TblCommissionrecieve.objects.create(
            cr_code="AGY-CR-DEL", cr_shipment_id=shp_act, cr_shipment_amount=Decimal("100"),
            cr_fab_amount=Decimal("90"), cr_commission_amount=Decimal("5"), cr_commission_recieved=Decimal("5"),
            com_key=99, deleted=True
        )
        self._assert_export_invariants("/api/agencyapp/tblcommissionrecieve/export/", "AGY-CR-ACT", "AGY-CR-DEL", check_uom=False)

