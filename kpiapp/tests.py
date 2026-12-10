from django.test import TestCase
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework import status

User = get_user_model()


class EnquiryKPITests(TestCase):
    def setUp(self):
        from configapp import models as config_models
        from agencyapp import models as agency_models

        self.client = APIClient()
        self.user = User.objects.create_user(username='kpi_test_user', password='password123')
        self.client.force_authenticate(user=self.user)

        self.company = config_models.TblMasterCompanydetails.objects.create(
            com_name='Test Company',
            com_displayname='Test Company Corp',
            com_company_type='Customer'
        )

        now = timezone.now()

        # 1. Agency Enquiries
        self.agency_enq1 = agency_models.TblEnquiryheader.objects.create(
            e_code='ENQ-AG-01',
            e_date=now,
            e_type=1,
            e_customer_id=self.company,
            e_sales_person=self.user,
            com_key=1,
            deleted=False
        )
        self.agency_enq2 = agency_models.TblEnquiryheader.objects.create(
            e_code='ENQ-AG-02',
            e_date=now,
            e_type=1,
            e_customer_id=self.company,
            e_sales_person=self.user,
            com_key=1,
            deleted=False
        )
        # Convert agency_enq1 to quotation / offer
        agency_models.TblQuotationheader.objects.create(
            q_code='QUO-AG-01',
            q_type=1,
            q_date=now.date(),
            q_customer_id=self.company,
            q_enquiry_id=self.agency_enq1,
            q_currency_code='USD',
            q_delivery_terms='FOB',
            q_validity_days=30,
            q_freight_cost=0,
            q_sales_person=self.user,
            q_approved_status=1,
            q_approver=1,
            q_price_type=1,
            deleted=False,
            com_key=1
        )

    def test_agency_enquiry_kpi_get(self):
        response = self.client.get('/api/kpi/enquiry/', {'business_type': 'agency'})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.data
        self.assertEqual(data['business_type'], 'agency')
        self.assertEqual(data['total_enquiries'], 2)
        self.assertEqual(data['converted_to_offer'], 1)
        self.assertEqual(data['pending_enquiries'], 1)
        self.assertEqual(data['success_rate'], 50.0)
        self.assertEqual(data['this_month_enquiries'], 2)
        self.assertEqual(len(data['cards']), 4)

    def test_agency_enquiry_kpi_post(self):
        response = self.client.post('/api/kpi/enquiry/', {'business_type': 'agency'}, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.data
        self.assertEqual(data['business_type'], 'agency')
        self.assertEqual(data['total_enquiries'], 2)
        self.assertEqual(data['converted_to_offer'], 1)
        self.assertEqual(data['pending_enquiries'], 1)
        self.assertEqual(data['success_rate'], 50.0)

    def test_missing_business_type(self):
        response = self.client.get('/api/kpi/enquiry/')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('Missing required field', response.data.get('error', ''))

    def test_invalid_business_type(self):
        response = self.client.get('/api/kpi/enquiry/', {'business_type': 'invalid_type'})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('Invalid business_type', response.data.get('error', ''))
