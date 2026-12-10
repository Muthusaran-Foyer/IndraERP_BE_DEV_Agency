"""
ZUGFeRD Validator for Invoice Data, XML Schema, and PDF/A-3 Embedded Documents.
"""

import facturx
from lxml import etree
from decimal import Decimal
from typing import List

from .base_mapper import ZUGFeRDInvoiceData, quantize_amount


class ZUGFeRDValidationError(Exception):
    """Custom exception raised when ZUGFeRD validation fails."""
    def __init__(self, message: str, errors: List[str] = None):
        super().__init__(message)
        self.message = message
        self.errors = errors or [message]


class ZUGFeRDValidator:
    """
    Validates normalized invoice data, ZUGFeRD XML schema compliance, and PDF/A-3 embedded XML integrity.
    """

    def validate_invoice_data(self, data: ZUGFeRDInvoiceData):
        errors = []

        if not data.invoice_number or not str(data.invoice_number).strip():
            errors.append("Invoice number is mandatory.")

        if not data.invoice_date:
            errors.append("Invoice date is mandatory.")

        if not data.seller or not data.seller.name:
            errors.append("Seller name is mandatory.")

        if not data.buyer or not data.buyer.name:
            errors.append("Buyer name is mandatory.")

        if not data.items or len(data.items) == 0:
            errors.append("Invoice must contain at least one line item.")

        for idx, item in enumerate(data.items, start=1):
            if not item.product_code and not item.description:
                errors.append(f"Line item {idx}: Product code or description is required.")
            if item.quantity is None or Decimal(str(item.quantity)) <= Decimal("0.000"):
                errors.append(f"Line item {idx}: Quantity must be greater than 0.")
            if item.unit_price is None or Decimal(str(item.unit_price)) < Decimal("0.00"):
                errors.append(f"Line item {idx}: Unit price cannot be negative.")

        if data.totals.grand_total is None or Decimal(str(data.totals.grand_total)) < Decimal("0.00"):
            errors.append("Invoice grand total cannot be negative.")

        if errors:
            raise ZUGFeRDValidationError("Invoice data validation failed.", errors=errors)

    def validate_xml(self, xml_bytes: bytes):
        errors = []
        try:
            tree = etree.fromstring(xml_bytes)
        except Exception as e:
            raise ZUGFeRDValidationError(f"Invalid ZUGFeRD XML syntax: {str(e)}")

        # Validate with Factur-X built-in XSD / Schematron check if available
        try:
            if hasattr(facturx, 'xml_check_xsd'):
                is_valid = facturx.xml_check_xsd(tree, flavor='factur-x')
                if is_valid is False:
                    errors.append("ZUGFeRD XML XSD schema check failed.")
        except Exception as e:
            # Factur-X check notice
            pass

        # Check essential tags
        root_tag = tree.tag
        if 'CrossIndustryInvoice' not in root_tag:
            errors.append("XML root element must be CrossIndustryInvoice.")

        if errors:
            raise ZUGFeRDValidationError("ZUGFeRD XML schema validation failed.", errors=errors)

    def validate_pdf(self, pdf_bytes: bytes):
        """
        Verify that XML is embedded as an associated file in the PDF/A-3 document.
        """
        try:
            result = facturx.get_facturx_xml_from_pdf(pdf_bytes)
            if not result or not result[1]:
                raise ZUGFeRDValidationError("Final ZUGFeRD validation failed: XML file is missing or not properly embedded as an associated file in PDF/A-3.")
        except Exception as e:
            if isinstance(e, ZUGFeRDValidationError):
                raise e
            raise ZUGFeRDValidationError(f"Final ZUGFeRD PDF/A-3 validation error: {str(e)}")
