from datetime import date
from decimal import Decimal
import json
from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase

from agencyapp import models as agency_models
from configapp import models as config_models
from notificationapp.services.approval_status_service import (
    apply_approval_status_filter,
    extract_approval_filter_params,
    is_approval_filter_keyword,
)

User = get_user_model()


class ApprovalStatusFilterHelperTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="helper_filter_user",
            password="SecurePassword123!",
            is_staff=True,
            is_superuser=True,
        )
        self.company = config_models.TblMasterCompanydetails.objects.create(
            com_name="Helper Test Co",
            com_displayname="Helper Test Co",
            deleted=False,
        )

    def test_keyword_detection_and_param_extraction(self):
        self.assertTrue(is_approval_filter_keyword("Auto Approved"))
        self.assertTrue(is_approval_filter_keyword("auto_approved"))
        self.assertTrue(is_approval_filter_keyword("PENDING"))
        self.assertTrue(is_approval_filter_keyword("approved"))
        self.assertFalse(is_approval_filter_keyword("Draft"))
        self.assertFalse(is_approval_filter_keyword("Validated"))

        self.assertEqual(
            extract_approval_filter_params({"approvalstatus": "Auto Approved"}),
            ("Auto Approved", "", None),
        )
        self.assertEqual(
            extract_approval_filter_params({"status": "PENDING"}),
            ("PENDING", "PENDING", None),
        )
        # Non-approval domain status should NOT be extracted into approval_filter_val
        self.assertIsNone(
            extract_approval_filter_params({"status": "Draft"})[0]
        )

    def test_queryset_helper_auto_approved_uses_approvalflow_false_or_null(self):
        auto_false = agency_models.TblEnquiryheader.objects.create(
            e_code="ENQ-AUTO-F",
            e_date=date(2026, 11, 12),
            e_type=1,
            e_customer_id=self.company,
            e_sales_person=self.user,
            com_key=1,
            deleted=False,
            approvalflow=False,
            approvalstatus="PENDING",  # Even if legacy text exists, Auto Approved relies on approvalflow=False
        )
        auto_null = agency_models.TblEnquiryheader.objects.create(
            e_code="ENQ-AUTO-N",
            e_date=date(2026, 11, 12),
            e_type=1,
            e_customer_id=self.company,
            e_sales_person=self.user,
            com_key=1,
            deleted=False,
            approvalflow=None,
            approvalstatus=None,
        )
        flow_pending = agency_models.TblEnquiryheader.objects.create(
            e_code="ENQ-PEND",
            e_date=date(2026, 11, 12),
            e_type=1,
            e_customer_id=self.company,
            e_sales_person=self.user,
            com_key=1,
            deleted=False,
            approvalflow=True,
            approvalstatus="PENDING",
        )
        flow_approved = agency_models.TblEnquiryheader.objects.create(
            e_code="ENQ-APPR",
            e_date=date(2026, 11, 12),
            e_type=1,
            e_customer_id=self.company,
            e_sales_person=self.user,
            com_key=1,
            deleted=False,
            approvalflow=True,
            approvalstatus="APPROVED",
        )

        qs = agency_models.TblEnquiryheader.objects.filter(deleted=False)
        auto_ids = set(
            apply_approval_status_filter(qs, agency_models.TblEnquiryheader, "Auto Approved").values_list("id", flat=True)
        )
        self.assertEqual(auto_ids, {auto_false.id, auto_null.id})

        pend_ids = set(
            apply_approval_status_filter(qs, agency_models.TblEnquiryheader, "PENDING").values_list("id", flat=True)
        )
        self.assertIn(flow_pending.id, pend_ids)
        self.assertNotIn(flow_approved.id, pend_ids)

        appr_ids = set(
            apply_approval_status_filter(qs, agency_models.TblEnquiryheader, "APPROVED").values_list("id", flat=True)
        )
        self.assertEqual(appr_ids, {flow_approved.id})


class ApprovalStatusFilterEndpointsTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="filter_api_user",
            password="SecurePassword123!",
            is_staff=True,
            is_superuser=True,
        )
        self.client.force_authenticate(user=self.user)

        self.company = config_models.TblMasterCompanydetails.objects.create(
            com_name="Filter Test Customer",
            com_displayname="Filter Test Customer",
            deleted=False,
        )
        self.payment_term = config_models.TblPaymentTerms.objects.create(
            pt_name="Net 30",
            deleted=False,
        )

    def _extract_codes(self, response, code_field):
        payload = response.json()
        if isinstance(payload, dict):
            rows = payload.get("results") or payload.get("data") or []
            if isinstance(rows, dict):
                rows = rows.get("results") or rows.get("items") or []
        else:
            rows = payload
        return {row.get(code_field) for row in rows if isinstance(row, dict)}

    def _seed_states(self, factory_fn):
        return {
            "auto": factory_fn("AUTO", False, None),
            "pending": factory_fn("PEND", True, "PENDING"),
            "cancelled": factory_fn("CANC", True, "CANCELLED"),
            "rejected": factory_fn("REJ", True, "REJECTED"),
            "approved": factory_fn("APPR", True, "APPROVED"),
        }

    def _assert_all_5_filter_modes(self, url, code_field, expected_codes):
        cases = [
            ("Auto Approved", {expected_codes["auto"]}),
            ("PENDING", {expected_codes["pending"]}),
            ("CANCELLED", {expected_codes["cancelled"]}),
            ("REJECTED", {expected_codes["rejected"]}),
            ("APPROVED", {expected_codes["approved"]}),
        ]
        for filter_val, expected in cases:
            res = self.client.get(url, {"approvalstatus": filter_val})
            self.assertEqual(
                res.status_code,
                status.HTTP_200_OK,
                f"GET {url}?approvalstatus={filter_val} failed: {res.content[:300]}",
            )
            got = self._extract_codes(res, code_field)
            self.assertEqual(
                got,
                expected,
                f"Mismatch for {url} approvalstatus={filter_val}: got {got}, expected {expected}",
            )

    def test_agency_filter_endpoints(self):
        # 1. Agency Enquiry
        enq_records = self._seed_states(
            lambda tag, flow, st: agency_models.TblEnquiryheader.objects.create(
                e_code=f"AGY-ENQ-{tag}",
                e_date=date(2026, 11, 12),
                e_type=1,
                e_customer_id=self.company,
                e_sales_person=self.user,
                com_key=1,
                deleted=False,
                approvalflow=flow,
                approvalstatus=st,
            )
        )
        self._assert_all_5_filter_modes(
            "/api/agencyapp/tblenquiryheader/filter/",
            "e_code",
            {k: v.e_code for k, v in enq_records.items()},
        )

        # 2. Agency Quotation (Customer Offer)
        quot_records = self._seed_states(
            lambda tag, flow, st: agency_models.TblQuotationheader.objects.create(
                q_code=f"AGY-Q-{tag}",
                q_type=1,
                q_date=date(2026, 11, 12),
                q_customer_id=self.company,
                q_currency_code=1,
                q_payment_terms=self.payment_term,
                q_delivery_terms="CIF",
                q_validity_days=30,
                q_freight_cost=Decimal("0.00"),
                q_sales_person=self.user,
                q_approved_status=True,
                q_approver=self.user.id,
                q_price_type=1,
                com_key=1,
                deleted=False,
                approvalflow=flow,
                approvalstatus=st,
            )
        )
        self._assert_all_5_filter_modes(
            "/api/agencyapp/tblquotationheader/filter/",
            "q_code",
            {k: v.q_code for k, v in quot_records.items()},
        )

        # 3. Agency Schedule
        sch_records = self._seed_states(
            lambda tag, flow, st: agency_models.TblSchedule.objects.create(
                sh_code=f"AGY-SH-{tag}",
                sh_type=1,
                sh_date=date(2026, 11, 12),
                sup_sh_date=date(2026, 11, 15),
                com_key=1,
                deleted=False,
                approvalflow=flow,
                approvalstatus=st,
            )
        )
        self._assert_all_5_filter_modes(
            "/api/agencyapp/tblschedule/filter/",
            "sh_code",
            {k: v.sh_code for k, v in sch_records.items()},
        )

        # 4. Agency Debit Note
        dn_records = self._seed_states(
            lambda tag, flow, st: agency_models.TblGeneratedebitnote.objects.create(
                dn_code=f"AGY-DN-{tag}",
                dn_status=True,
                dn_shipment_amount=Decimal("100.00"),
                dn_fob_status=False,
                com_key=1,
                deleted=False,
                approvalflow=flow,
                approvalstatus=st,
            )
        )
        self._assert_all_5_filter_modes(
            "/api/agencyapp/tblgeneratedebitnote/filter/",
            "dn_code",
            {k: v.dn_code for k, v in dn_records.items()},
        )

