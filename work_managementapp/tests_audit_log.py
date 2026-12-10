import datetime
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APITestCase, APIClient
from rest_framework import status

from agencyapp import models as agency_models
from configapp import models as config_models
from work_managementapp.models import AuditLog

User = get_user_model()


class AuditLogTestCase(APITestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username="audituser",
            password="Password123"
        )
        self.client.force_authenticate(user=self.user)

        self.customer = config_models.TblMasterCompanydetails.objects.create(
            com_name="Audit Customer Corp",
            com_displayname="Audit Customer",
            deleted=False
        )

        self.product = config_models.TblProductMaster.objects.create(
            p_name="Audit Product",
            p_code="PROD-001",
            p_short_name="PROD",
            p_description="Audit Product Description",
            p_packing_quantity=1.0,
            p_rol=0.0,
            p_msl=0.0,
            deleted=False
        )

        self.now = datetime.datetime.now()
        self.list_url = reverse('audit-log-list')

    def test_enquiry_header_create_audit_log(self):
        """Creating an Enquiry Header creates a CREATE audit log record."""
        initial_count = AuditLog.objects.filter(model_name='TblEnquiryheader').count()

        enquiry = agency_models.TblEnquiryheader.objects.create(
            e_code="ENQ-AUDIT-001",
            e_date=self.now,
            e_type=1,
            e_customer_id=self.customer,
            e_sales_person=self.user,
            com_key=1,
            deleted=False
        )

        self.assertEqual(
            AuditLog.objects.filter(model_name='TblEnquiryheader').count(),
            initial_count + 1
        )

        audit = AuditLog.objects.filter(model_name='TblEnquiryheader', object_id=str(enquiry.id)).first()
        self.assertIsNotNone(audit)
        self.assertEqual(audit.action, 'CREATE')
        self.assertEqual(audit.module_name, 'agencyapp')
        self.assertIn('e_code', audit.changes)
        self.assertEqual(audit.changes['e_code']['new'], 'ENQ-AUDIT-001')

    def test_enquiry_header_update_audit_log(self):
        """Updating fields on Enquiry Header creates an UPDATE audit log with old/new diff."""
        enquiry = agency_models.TblEnquiryheader.objects.create(
            e_code="ENQ-AUDIT-002",
            e_date=self.now,
            e_type=1,
            e_customer_id=self.customer,
            e_sales_person=self.user,
            com_key=1,
            deleted=False
        )

        AuditLog.objects.all().delete()

        enquiry.e_type = 2
        enquiry.save()

        audit = AuditLog.objects.filter(model_name='TblEnquiryheader', object_id=str(enquiry.id)).first()
        self.assertIsNotNone(audit)
        self.assertEqual(audit.action, 'UPDATE')
        self.assertIn('e_type', audit.changes)
        self.assertEqual(audit.changes['e_type']['old'], 1)
        self.assertEqual(audit.changes['e_type']['new'], 2)

    def test_enquiry_detail_create_and_delete_audit_log(self):
        """Creating and deleting Enquiry Details creates CREATE and DELETE audit logs."""
        enquiry = agency_models.TblEnquiryheader.objects.create(
            e_code="ENQ-AUDIT-003",
            e_date=self.now,
            e_type=1,
            e_customer_id=self.customer,
            e_sales_person=self.user,
            com_key=1,
            deleted=False
        )

        detail = agency_models.TblEnquirydetails.objects.create(
            ed_pid=enquiry,
            ed_product_id=self.product,
            ed_quantity=100.0,
            ed_description="Detail Description 1"
        )

        audit_create = AuditLog.objects.filter(
            model_name='TblEnquirydetails',
            object_id=str(detail.id),
            action='CREATE'
        ).first()
        self.assertIsNotNone(audit_create)
        self.assertEqual(audit_create.changes['ed_description']['new'], 'Detail Description 1')

        detail_id = detail.id
        detail.delete()

        audit_delete = AuditLog.objects.filter(
            model_name='TblEnquirydetails',
            object_id=str(detail_id),
            action='DELETE'
        ).first()
        self.assertIsNotNone(audit_delete)
        self.assertEqual(audit_delete.action, 'DELETE')

    def test_audit_logs_api_view(self):
        """Querying audit-logs endpoint returns filtered log entries."""
        agency_models.TblEnquiryheader.objects.create(
            e_code="ENQ-AUDIT-004",
            e_date=self.now,
            e_type=1,
            e_customer_id=self.customer,
            e_sales_person=self.user,
            com_key=1,
            deleted=False
        )

        response = self.client.get(self.list_url, {'model_name': 'TblEnquiryheader', 'action': 'CREATE'})
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        results = response.data.get('results', response.data)
        self.assertTrue(len(results) >= 1)
        item = results[0]
        self.assertEqual(item['model_name'], 'TblEnquiryheader')
        self.assertEqual(item['action'], 'CREATE')

    def test_audit_logs_api_date_filtering(self):
        """Querying audit-logs endpoint with from_date and end_date filters correctly."""
        AuditLog.objects.all().delete()

        # Create three audit logs
        log1 = AuditLog.objects.create(
            action="CREATE",
            module_name="test",
            model_name="TestModel",
            object_id="1",
            description="Log 1"
        )
        log2 = AuditLog.objects.create(
            action="UPDATE",
            module_name="test",
            model_name="TestModel",
            object_id="2",
            description="Log 2"
        )
        log3 = AuditLog.objects.create(
            action="DELETE",
            module_name="test",
            model_name="TestModel",
            object_id="3",
            description="Log 3"
        )

        # Update timestamps to be on different dates using .update()
        from django.utils import timezone
        now = timezone.now()
        day_before = now - datetime.timedelta(days=1)
        two_days_before = now - datetime.timedelta(days=2)

        AuditLog.objects.filter(id=log1.id).update(timestamp=two_days_before)
        AuditLog.objects.filter(id=log2.id).update(timestamp=day_before)
        AuditLog.objects.filter(id=log3.id).update(timestamp=now)

        # Test 1: filter with from_date (day_before - 1 hour)
        from_dt = (day_before - datetime.timedelta(hours=1)).isoformat()
        response = self.client.get(self.list_url, {'from_date': from_dt})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data.get('results', response.data)
        # Should return log2 and log3
        self.assertEqual(len(results), 2)
        descriptions = [item['description'] for item in results]
        self.assertIn("Log 2", descriptions)
        self.assertIn("Log 3", descriptions)

        # Test 2: filter with end_date (day_before + 1 hour)
        end_dt = (day_before + datetime.timedelta(hours=1)).isoformat()
        response = self.client.get(self.list_url, {'end_date': end_dt})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data.get('results', response.data)
        # Should return log1 and log2
        self.assertEqual(len(results), 2)
        descriptions = [item['description'] for item in results]
        self.assertIn("Log 1", descriptions)
        self.assertIn("Log 2", descriptions)

        # Test 3: filter with both from_date and end_date
        response = self.client.get(self.list_url, {
            'from_date': (day_before - datetime.timedelta(hours=1)).isoformat(),
            'end_date': (day_before + datetime.timedelta(hours=1)).isoformat()
        })
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data.get('results', response.data)
        # Should only return log2
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]['description'], "Log 2")

    def test_boolean_and_approvalflow_fields_hidden(self):
        """approvalflow, deleted, and all BooleanFields are excluded from audit logs across modules."""
        enquiry = agency_models.TblEnquiryheader.objects.create(
            e_code="ENQ-BOOL-001",
            e_date=self.now,
            e_type=1,
            e_customer_id=self.customer,
            e_sales_person=self.user,
            approvalflow=True,
            approvalstatus="PENDING",
            com_key=1,
            deleted=False,
        )

        create_audit = AuditLog.objects.filter(
            model_name='TblEnquiryheader',
            object_id=str(enquiry.id),
            action='CREATE',
        ).first()
        self.assertIsNotNone(create_audit)
        self.assertNotIn('approvalflow', create_audit.changes)
        self.assertNotIn('deleted', create_audit.changes)
        self.assertIn('e_code', create_audit.changes)

        AuditLog.objects.all().delete()
        enquiry.approvalflow = False
        enquiry.approvalstatus = "CANCELLED"
        enquiry.save()

        update_audit = AuditLog.objects.filter(
            model_name='TblEnquiryheader',
            object_id=str(enquiry.id),
            action='UPDATE',
        ).first()
        self.assertIsNotNone(update_audit)
        self.assertNotIn('approvalflow', update_audit.changes)
        self.assertIn('approvalstatus', update_audit.changes)

        # Updating only a boolean field should not produce a bogus field entry
        pt = config_models.TblPaymentTerms.objects.create(pt_name="Net 30", deleted=False)
        quotation = agency_models.TblQuotationheader.objects.create(
            q_code="QTN-BOOL-001",
            q_type=1,
            q_date=self.now.date(),
            q_customer_id=self.customer,
            q_enquiry_id=enquiry,
            q_currency_code="USD",
            q_payment_terms=pt,
            q_delivery_terms="FOB",
            q_validity_days=30,
            q_freight_cost=0,
            q_sales_person=self.user,
            q_approved_status=0,
            q_approver=1,
            q_price_type=1,
            q_status=False,
            is_rfq_generated=False,
            approvalflow=True,
            approvalstatus="PENDING",
            deleted=False,
        )
        q_create = AuditLog.objects.filter(
            model_name='TblQuotationheader',
            object_id=str(quotation.id),
            action='CREATE',
        ).first()
        self.assertIsNotNone(q_create)
        self.assertNotIn('q_status', q_create.changes)
        self.assertNotIn('is_rfq_generated', q_create.changes)
        self.assertNotIn('approvalflow', q_create.changes)

        AuditLog.objects.all().delete()
        quotation.q_status = True
        quotation.is_rfq_generated = True
        quotation.approvalflow = False
        quotation.approvalstatus = "CANCELLED"
        quotation.save()
        q_update = AuditLog.objects.filter(
            model_name='TblQuotationheader',
            object_id=str(quotation.id),
            action='UPDATE',
        ).first()
        self.assertIsNotNone(q_update)
        self.assertNotIn('q_status', q_update.changes)
        self.assertNotIn('is_rfq_generated', q_update.changes)
        self.assertNotIn('approvalflow', q_update.changes)
        self.assertIn('approvalstatus', q_update.changes)

    def test_soft_delete_preserves_action_without_boolean_diff(self):
        """Setting deleted=True logs SOFT_DELETE without exposing boolean 'deleted' in changes."""
        enquiry = agency_models.TblEnquiryheader.objects.create(
            e_code="ENQ-SDEL-001",
            e_date=self.now,
            e_type=1,
            e_customer_id=self.customer,
            e_sales_person=self.user,
            com_key=1,
            deleted=False,
        )
        AuditLog.objects.all().delete()

        enquiry.deleted = True
        enquiry.save()

        soft_del_audit = AuditLog.objects.filter(
            model_name='TblEnquiryheader',
            object_id=str(enquiry.id),
            action='SOFT_DELETE',
        ).first()
        self.assertIsNotNone(soft_del_audit)
        self.assertNotIn('deleted', soft_del_audit.changes)

