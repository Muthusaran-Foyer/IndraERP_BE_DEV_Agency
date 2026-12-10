"""
Tests for ZUGFeRD Electronic Invoice Service.
"""

from django.test import TestCase
from services.zugferd.service import ZUGFeRDInvoiceService


class ZUGFeRDInvoiceServiceTest(TestCase):
    def test_invalid_invoice_type_raises(self):
        service = ZUGFeRDInvoiceService()
        with self.assertRaises(ValueError):
            service.get_mapper("unknown_type")
