from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from configapp.models import TblMasterCompanydetails
from agencyapp.models import (
    TblMasterOrder, TblSchedule,
    TblShipmentHeader, TblShipmentDetails
)
from .models import Complaint, ComplaintHistory
from mediaapp.models import MediaAsset

User = get_user_model()

class ComplaintAPITests(APITestCase):

    def setUp(self):
        # Create test user
        self.user = User.objects.create_user(
            username='testuser',
            password='testpassword',
            email='test@example.com'
        )
        
        # Authenticate test client
        self.client.force_authenticate(user=self.user)
        
        # Create Customer and Supplier companies
        self.customer = TblMasterCompanydetails.objects.create(
            com_name='Test Customer Company',
            com_key=1,
            cust_supp=1 # Customer
        )
        self.supplier = TblMasterCompanydetails.objects.create(
            com_name='Test Supplier Company',
            com_key=1,
            cust_supp=2 # Supplier
        )
        
        # Create Agency Order
        self.order = TblMasterOrder.objects.create(
            so_code='ORD-2026-000001',
            so_order_date=timezone.now().date(),
            so_sales_person_id=self.user,
            so_order_type=1,
            so_cutomer_id=self.customer,
            so_supplier_id=self.supplier,
            so_approval=1,
            so_discount=0.0,
            so_price_type=1,
            so_product_type=1,
            com_key=1
        )
        
        # Create Shipment Schedule
        self.schedule = TblSchedule.objects.create(
            sh_code='SCH-2026-000001',
            sh_type=1,
            sh_order_id=self.order,
            sh_date=timezone.now(),
            sup_sh_date=timezone.now()
        )
        
        # Create Shipment
        self.shipment = TblShipmentHeader.objects.create(
            s_code='SHP-2026-000001',
            s_type=1,
            s_schedule_id=str(self.schedule.id),
            s_order_code=self.order.so_code, # Ensure shipment belongs to order
            s_status=1,
            is_sent_customer=True,
            com_key=1
        )
        
        # Link schedule to shipment details to satisfy validators
        self.shipment_detail = TblShipmentDetails.objects.create(
            sd_pid=self.shipment.id,
            sd_type=1,
            sd_schedule_id=self.schedule
        )

        # Base payload for creating complaints
        self.complaint_payload = {
            "complaint_type": "Agency",
            "customer": self.customer.id,
            "supplier": self.supplier.id,
            "agency_order": self.order.id,
            "agency_shipment": self.shipment.id,
            "agency_schedule": self.schedule.id,
            "category": "Quality",
            "priority": "Medium",
            "status": "Open",
            "subject": "Faulty packaging",
            "description": "The materials arrived with damaged boxes.",
            "remarks": "Urgent review required."
        }

    def test_create_complaint_success(self):
        url = reverse('complaint-list')
        response = self.client.post(url, self.complaint_payload, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIn('complaint_no', response.data)
        self.assertTrue(
            response.data['complaint_no'].startswith(f"CMP-{timezone.now().year}-") or
            response.data['complaint_no'].startswith("CMP-")
        )
        self.assertEqual(response.data['subject'], "Faulty packaging")
        self.assertEqual(response.data['customer']['id'], self.customer.id)
        
        # Verify a ComplaintHistory record was automatically created
        complaint_id = response.data['id']
        history_count = ComplaintHistory.objects.filter(complaint_id=complaint_id).count()
        self.assertEqual(history_count, 1)
        history_record = ComplaintHistory.objects.filter(complaint_id=complaint_id).first()
        self.assertEqual(history_record.new_status, "Open")
        self.assertIsNone(history_record.old_status)

    def test_create_complaint_central_numbering_success(self):
        from adminapp.models import TblDocumentMaster
        # Create a document numbering sequence configuration for Complaint Management
        TblDocumentMaster.objects.create(
            autogen_formname="Complaint Management",
            autogen_prefix="CMP-TEST-",
            autogen_startno="0001",
            com_key=1,
            workflow_status=1
        )
        
        url = reverse('complaint-list')
        response = self.client.post(url, self.complaint_payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['complaint_no'], "CMP-TEST-0001")
        
        # Verify next one increments correctly
        response2 = self.client.post(url, self.complaint_payload, format='json')
        self.assertEqual(response2.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response2.data['complaint_no'], "CMP-TEST-0002")

    def test_create_complaint_validation_invalid_shipment(self):
        # Create an unrelated order and shipment
        unrelated_order = TblMasterOrder.objects.create(
            so_code='ORD-UNRELATED',
            so_order_date=timezone.now().date(),
            so_sales_person_id=self.user,
            so_order_type=1,
            so_cutomer_id=self.customer,
            so_supplier_id=self.supplier,
            so_approval=1,
            so_discount=0.0,
            so_price_type=1,
            so_product_type=1,
            com_key=1
        )
        unrelated_shipment = TblShipmentHeader.objects.create(
            s_code='SHP-UNRELATED',
            s_type=1,
            s_schedule_id="999",
            s_order_code=unrelated_order.so_code,
            s_status=1,
            is_sent_customer=True,
            com_key=1
        )
        
        payload = self.complaint_payload.copy()
        payload['agency_shipment'] = unrelated_shipment.id # Shipment does not belong to self.order
        
        url = reverse('complaint-list')
        response = self.client.post(url, payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(any('agency_shipment' in err for err in response.data['errors']))

    def test_create_complaint_validation_invalid_schedule(self):
        # Create an unrelated schedule
        unrelated_schedule = TblSchedule.objects.create(
            sh_type=1,
            sh_order_id=self.order,
            sh_date=timezone.now(),
            sup_sh_date=timezone.now()
        )
        
        payload = self.complaint_payload.copy()
        payload['agency_schedule'] = unrelated_schedule.id # Schedule does not belong to self.shipment
        
        url = reverse('complaint-list')
        response = self.client.post(url, payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(any('agency_schedule' in err for err in response.data['errors']))

    def test_update_complaint_status_logs_history(self):
        # Create complaint first
        complaint = Complaint.objects.create(
            customer=self.customer,
            supplier=self.supplier,
            agency_order=self.order,
            agency_shipment=self.shipment,
            agency_schedule=self.schedule,
            complaint_type='Agency',
            category='Quality',
            priority='Medium',
            status='Open',
            subject='Initial',
            description='Desc',
            created_by=self.user,
            updated_by=self.user
        )
        
        url = reverse('complaint-detail', kwargs={'pk': complaint.id})
        update_data = {
            "status": "Under Investigation",
            "comments": "Moving to investigation status"
        }
        
        response = self.client.patch(url, update_data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['status'], "Under Investigation")
        
        # Verify history reflects transition
        history_records = ComplaintHistory.objects.filter(complaint=complaint).order_by('id')
        # Expecting 2 history records: 1 for creation, 1 for status change
        self.assertEqual(history_records.count(), 2)
        
        change_record = history_records.last()
        self.assertEqual(change_record.old_status, "Open")
        self.assertEqual(change_record.new_status, "Under Investigation")
        self.assertEqual(change_record.comments, "Moving to investigation status")

    def test_soft_delete_complaint(self):
        complaint = Complaint.objects.create(
            customer=self.customer,
            supplier=self.supplier,
            agency_order=self.order,
            agency_shipment=self.shipment,
            agency_schedule=self.schedule,
            complaint_type='Agency',
            category='Quality',
            priority='Medium',
            status='Open',
            subject='To Delete',
            description='Desc'
        )
        
        self.assertTrue(complaint.is_active)
        
        url = reverse('complaint-detail', kwargs={'pk': complaint.id})
        response = self.client.delete(url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        # Refresh from database to check is_active
        complaint.refresh_from_db()
        self.assertFalse(complaint.is_active)
        
        # Default manager should hide it
        self.assertFalse(Complaint.objects.filter(id=complaint.id).exists())
        # All objects manager should still find it
        self.assertTrue(Complaint.all_objects.filter(id=complaint.id).exists())

    def test_statistics_api(self):
        # Create a few complaints with different statuses
        Complaint.objects.create(
            customer=self.customer, supplier=self.supplier, agency_order=self.order,
            agency_shipment=self.shipment, agency_schedule=self.schedule, complaint_type='Agency',
            category='Quality', priority='Medium', status='Open', subject='Sub1', description='Desc1'
        )
        Complaint.objects.create(
            customer=self.customer, supplier=self.supplier, agency_order=self.order,
            agency_shipment=self.shipment, agency_schedule=self.schedule, complaint_type='Agency',
            category='Packing', priority='High', status='Closed', subject='Sub2', description='Desc2',
            closed_date=timezone.now().date()
        )
        
        url = reverse('complaint-statistics')
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['total_complaints'], 2)
        self.assertEqual(response.data['open'], 1)
        self.assertEqual(response.data['closed'], 1)
        self.assertIn('average_resolution_time', response.data)

    def test_supplier_scorecard_api(self):
        # Create a complaint
        Complaint.objects.create(
            customer=self.customer, supplier=self.supplier, agency_order=self.order,
            agency_shipment=self.shipment, agency_schedule=self.schedule, complaint_type='Agency',
            category='Quality', priority='Medium', status='Open', subject='Sub1', description='Desc1'
        )
        
        url = reverse('complaint-supplier-scorecard')
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(len(response.data) > 0)
        self.assertEqual(response.data[0]['supplier_name'], self.supplier.com_name)
        self.assertEqual(response.data[0]['total_complaints'], 1)
        self.assertEqual(response.data[0]['quality_complaints'], 1)

    def test_complaint_media_attachment(self):
        # Create a MediaAsset
        media = MediaAsset.objects.create(
            media_type='DOCUMENT',
            category='general',
            file_type='application/pdf',
            original_name='test_doc.pdf',
            stored_name='test_doc_stored.pdf',
            file='uploads/test_doc.pdf',
            mime_type='application/pdf',
            extension='pdf',
            size=1024,
            uploaded_by=self.user
        )

        payload = self.complaint_payload.copy()
        payload['complaintattachment'] = [str(media.id)]

        url = reverse('complaint-list')
        response = self.client.post(url, payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(len(response.data['complaintattachment']), 1)
        self.assertEqual(response.data['complaintattachment'][0]['original_name'], 'test_doc.pdf')

    def test_create_complaint_optional_fields_success(self):
        url = reverse('complaint-list')
        payload = self.complaint_payload.copy()
        payload["complaint_type"] = "Agency"
        payload["agency_order"] = None
        payload["agency_shipment"] = None
        payload["agency_schedule"] = None
        
        response = self.client.post(url, payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIsNone(response.data['agency_order'])
        self.assertIsNone(response.data['agency_shipment'])
        self.assertIsNone(response.data['agency_schedule'])
        self.assertEqual(response.data['complaint_type'], "Agency")

    def test_create_complaint_agency_success(self):
        # 1. Create Agency Order, Schedule, Shipment
        agency_order = TblMasterOrder.objects.create(
            so_code='ORD-AGENCY-001',
            so_order_date=timezone.now().date(),
            so_sales_person_id=self.user,
            so_order_type=1,
            so_cutomer_id=self.customer,
            so_supplier_id=self.supplier,
            so_approval=1,
            so_discount=0.0,
            so_price_type=1,
            so_product_type=1,
            com_key=1
        )
        agency_schedule = TblSchedule.objects.create(
            sh_code='SCH-AGENCY-001',
            sh_type=1,
            sh_order_id=agency_order,
            sh_date=timezone.now(),
            sup_sh_date=timezone.now()
        )
        agency_shipment = TblShipmentHeader.objects.create(
            s_code='SHP-AGENCY-001',
            s_type=1,
            s_schedule_id=str(agency_schedule.id),
            s_order_code=agency_order.so_code,
            s_status=1,
            is_sent_customer=True,
            com_key=1
        )
        TblShipmentDetails.objects.create(
            sd_pid=agency_shipment.id,
            sd_type=1,
            sd_schedule_id=agency_schedule
        )

        # 2. Test Agency Complaint Creation
        url = reverse('complaint-list')
        payload_agency = {
            "complaint_type": "Agency",
            "customer": self.customer.id,
            "supplier": self.supplier.id,
            "agency_order": agency_order.id,
            "agency_shipment": agency_shipment.id,
            "agency_schedule": agency_schedule.id,
            "category": "Quality",
            "priority": "Medium",
            "status": "Open",
            "subject": "Agency complaint",
            "description": "Description"
        }
        response_agency = self.client.post(url, payload_agency, format='json')
        self.assertEqual(response_agency.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response_agency.data['agency_order']['id'], agency_order.id)
        self.assertEqual(response_agency.data['agency_shipment']['id'], agency_shipment.id)
        self.assertEqual(response_agency.data['agency_schedule']['id'], agency_schedule.id)

    def test_kpi_api(self):
        # Create complaints with different statuses
        Complaint.objects.create(
            customer=self.customer, supplier=self.supplier, agency_order=self.order,
            agency_shipment=self.shipment, agency_schedule=self.schedule, complaint_type='Agency',
            category='Quality', priority='Medium', status='Open', subject='Sub1', description='Desc1'
        )
        Complaint.objects.create(
            customer=self.customer, supplier=self.supplier, agency_order=self.order,
            agency_shipment=self.shipment, agency_schedule=self.schedule, complaint_type='Agency',
            category='Packing', priority='High', status='Under Investigation', subject='Sub2', description='Desc2'
        )
        Complaint.objects.create(
            customer=self.customer, supplier=self.supplier, agency_order=self.order,
            agency_shipment=self.shipment, agency_schedule=self.schedule, complaint_type='Agency',
            category='Packing', priority='High', status='Closed', subject='Sub3', description='Desc3'
        )
        
        # Test baseline KPI counts
        url = reverse('complaint-kpi')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['total_complaints'], 3)
        self.assertEqual(response.data['open'], 1)
        self.assertEqual(response.data['under_investigation'], 1)
        self.assertEqual(response.data['settled_closed'], 1)

        # Test filtered KPI counts (filtering by category=Packing)
        response_filtered = self.client.get(f"{url}?category=Packing")
        self.assertEqual(response_filtered.status_code, status.HTTP_200_OK)
        self.assertEqual(response_filtered.data['total_complaints'], 2)
        self.assertEqual(response_filtered.data['open'], 0)
        self.assertEqual(response_filtered.data['under_investigation'], 1)
        self.assertEqual(response_filtered.data['settled_closed'], 1)

    def test_reporting_manager_and_responsible_person_list_search_filter(self):
        manager = User.objects.create_user(
            username='mgr_alice',
            password='pw',
            email='alice.mgr@example.com',
            first_name='Alice',
            last_name='Manager',
            display_name='Alice Manager',
        )
        responsible = User.objects.create_user(
            username='resp_bob',
            password='pw',
            email='bob.resp@example.com',
            first_name='Bob',
            last_name='Responsible',
            display_name='Bob Responsible',
        )
        other = User.objects.create_user(
            username='other_charlie',
            password='pw',
            email='charlie@example.com',
            display_name='Charlie Other',
        )

        c1 = Complaint.objects.create(
            customer=self.customer, supplier=self.supplier, agency_order=self.order,
            agency_shipment=self.shipment, agency_schedule=self.schedule, complaint_type='Agency',
            category='Quality', priority='High', status='Open',
            subject='Broken seal on batch A', description='Seal defect',
            reporting_manager=manager, ticket_responsible_person=responsible, created_by=self.user,
        )
        c2 = Complaint.objects.create(
            customer=self.customer, supplier=self.supplier, agency_order=self.order,
            agency_shipment=self.shipment, agency_schedule=self.schedule, complaint_type='Agency',
            category='Logistics', priority='Low', status='Closed',
            subject='Late vessel arrival', description='Delayed at port',
            reporting_manager=manager, ticket_responsible_person=other, created_by=self.user,
        )
        c3 = Complaint.objects.create(
            customer=self.customer, supplier=self.supplier, agency_order=self.order,
            agency_shipment=self.shipment, agency_schedule=self.schedule, complaint_type='Agency',
            category='Packing', priority='Critical', status='Open',
            subject='Wet cartons', description='Moisture damage',
            reporting_manager=other, ticket_responsible_person=responsible, created_by=other,
        )

        # 1. Manager sees their tickets on /reporting-manager/
        self.client.force_authenticate(user=manager)
        res_mgr = self.client.get(reverse('complaint-reporting-manager-tickets'))
        self.assertEqual(res_mgr.status_code, status.HTTP_200_OK)
        mgr_rows = res_mgr.data['results'] if isinstance(res_mgr.data, dict) and 'results' in res_mgr.data else res_mgr.data
        self.assertEqual({r['id'] for r in mgr_rows}, {c1.id, c2.id})

        # Manager filters by status & searches by subject
        res_mgr_filtered = self.client.get(
            reverse('complaint-reporting-manager-tickets'),
            {'status': 'Open', 'search': 'Broken'}
        )
        self.assertEqual(res_mgr_filtered.status_code, status.HTTP_200_OK)
        mgr_f_rows = res_mgr_filtered.data['results'] if isinstance(res_mgr_filtered.data, dict) and 'results' in res_mgr_filtered.data else res_mgr_filtered.data
        self.assertEqual([r['id'] for r in mgr_f_rows], [c1.id])

        # 2. Responsible person sees their tickets on /responsible-person/
        self.client.force_authenticate(user=responsible)
        res_resp = self.client.get(reverse('complaint-responsible-person-tickets'))
        self.assertEqual(res_resp.status_code, status.HTTP_200_OK)
        resp_rows = res_resp.data['results'] if isinstance(res_resp.data, dict) and 'results' in res_resp.data else res_resp.data
        self.assertEqual({r['id'] for r in resp_rows}, {c1.id, c3.id})

        # Responsible person filters by priority=Critical
        res_resp_f = self.client.get(
            reverse('complaint-responsible-person-tickets'),
            {'priority': 'Critical'}
        )
        self.assertEqual(res_resp_f.status_code, status.HTTP_200_OK)
        resp_f_rows = res_resp_f.data['results'] if isinstance(res_resp_f.data, dict) and 'results' in res_resp_f.data else res_resp_f.data
        self.assertEqual([r['id'] for r in resp_f_rows], [c3.id])

        # 3. Combined /my-tickets/ endpoint with role scoping
        res_my_all = self.client.get(reverse('complaint-my-tickets'))
        self.assertEqual(res_my_all.status_code, status.HTTP_200_OK)
        my_rows = res_my_all.data['results'] if isinstance(res_my_all.data, dict) and 'results' in res_my_all.data else res_my_all.data
        self.assertEqual({r['id'] for r in my_rows}, {c1.id, c3.id})

        # 4. Main list supports filtering by ID, name, and search
        self.client.force_authenticate(user=self.user)
        list_url = reverse('complaint-list')
        res_by_id = self.client.get(list_url, {'reporting_manager_id': manager.id, 'ticket_responsible_person_id': responsible.id})
        self.assertEqual(res_by_id.status_code, status.HTTP_200_OK)
        id_rows = res_by_id.data['results'] if isinstance(res_by_id.data, dict) and 'results' in res_by_id.data else res_by_id.data
        self.assertEqual([r['id'] for r in id_rows], [c1.id])

        res_by_name = self.client.get(list_url, {'reporting_manager': 'Alice', 'search': 'Bob'})
        self.assertEqual(res_by_name.status_code, status.HTTP_200_OK)
        name_rows = res_by_name.data['results'] if isinstance(res_by_name.data, dict) and 'results' in res_by_name.data else res_by_name.data
        self.assertEqual([r['id'] for r in name_rows], [c1.id])


