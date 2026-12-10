from decimal import Decimal
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from configapp.models import TblProductMaster, TblProductCategory, TblProductgroup, TblMasterUom
from rest_framework_simplejwt.tokens import RefreshToken

User = get_user_model()

class ProductQualityStandardTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='quality_tester',
            email='quality@example.com',
            password='testpassword123'
        )
        refresh = RefreshToken.for_user(self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')

        self.uom = TblMasterUom.objects.create(
            uom_name='Meters',
            created_by=self.user
        )
        self.category = TblProductCategory.objects.create(
            cat_code=9901,
            pg_name='FABRIC',
            cat_name='FABRIC',
            pg_type=1,
            created_by=self.user
        )
        self.subcategory = TblProductgroup.objects.create(
            pg_code='PG9901-01',
            pg_name='COTTON FABRIC',
            pg_type=1,
            pg_parent_id=self.category,
            created_by=self.user
        )

    def test_create_product_with_quality_standards(self):
        url = '/api/configapp/tblproductmaster/'
        payload = {
            'p_code': 'PRD-TEST-001',
            'p_article_no': 'ART-001',
            'p_name': '100% Organic Cotton Twill',
            'p_short_name': 'ORG-TWILL',
            'p_description': 'GOTS certified organic cotton fabric',
            'p_packing_quantity': 50,
            'p_packing_quantity_uom': 'Meters',
            'p_is_stock': True,
            'p_rol': 10,
            'p_msl': 5,
            'p_category_id': self.category.id,
            'p_subcategory_id': self.subcategory.id,
            'p_uom': self.uom.id,
            'p_quality_standard': [
                'ISO 9001:2015',
                'OEKO-TEX Standard 100',
                'GOTS Certified (Organic)'
            ]
        }
        response = self.client.post(url, payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        
        product_id = response.data['id']
        product = TblProductMaster.objects.get(id=product_id)
        self.assertIsNotNone(product.p_quality_standard)
        self.assertIn('ISO 9001:2015', product.p_quality_standard)
        self.assertIn('OEKO-TEX Standard 100', product.p_quality_standard)
        self.assertIn('GOTS Certified (Organic)', product.p_quality_standard)

    def test_update_product_quality_standards(self):
        product = TblProductMaster.objects.create(
            p_code='PRD-TEST-002',
            p_article_no='ART-002',
            p_name='Combed Yarn 40s',
            p_short_name='CY-40s',
            p_description='High quality combed yarn',
            p_packing_quantity=100,
            p_rol=0,
            p_msl=0,
            p_category_id=self.category,
            p_subcategory_id=self.subcategory,
            p_uom=self.uom,
            p_quality_standard=['ISO 9001:2015']
        )

        url = '/api/configapp/tblproductmaster/'
        update_payload = {
            'id': product.id,
            'p_name': 'Combed Yarn 40s - Updated',
            'p_short_name': 'CY-40s-U',
            'p_description': 'Updated specs',
            'p_packing_quantity': 100,
            'p_rol': 0,
            'p_msl': 0,
            'p_quality_standard': [
                'ISO 9001:2015',
                'BCI (Better Cotton)',
                'Uster 5% Statistics Standard'
            ]
        }
        response = self.client.put(url, update_payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

        product.refresh_from_db()
        self.assertEqual(len(product.p_quality_standard), 3)
        self.assertIn('BCI (Better Cotton)', product.p_quality_standard)
        self.assertIn('Uster 5% Statistics Standard', product.p_quality_standard)

    def test_product_dropdown_includes_quality_standard(self):
        product = TblProductMaster.objects.create(
            p_code='PRD-TEST-003',
            p_article_no='ART-003',
            p_name='Recycled Polyester Fabric',
            p_short_name='RPET-FAB',
            p_description='Eco recycled polyester',
            p_packing_quantity=200,
            p_rol=0,
            p_msl=0,
            p_category_id=self.category,
            p_subcategory_id=self.subcategory,
            p_uom=self.uom,
            p_quality_standard=['GRS (Global Recycled Standard)', 'OEKO-TEX Made in Green']
        )

        url = f'/api/agencyapp/dropdown/products/?p_subcategory_id={self.subcategory.id}'
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        items = response.json()
        target = next((item for item in items if item['id'] == product.id), None)
        self.assertIsNotNone(target, "Created product should be present in dropdown response")
        self.assertIn('p_quality_standard', target)
        self.assertEqual(target['p_quality_standard'], ['GRS (Global Recycled Standard)', 'OEKO-TEX Made in Green'])
