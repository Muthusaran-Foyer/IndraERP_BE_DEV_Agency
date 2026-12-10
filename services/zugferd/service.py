"""
Common ZUGFeRD Invoice Service.
Single reusable engine for ZUGFeRD electronic invoice generation across Trading & Store.
"""

from typing import Tuple, Dict, Any
from .xml_generator import ZUGFeRDXMLGenerator
from .pdf_generator import ZUGFeRDPDFGenerator
from .validator import ZUGFeRDValidator, ZUGFeRDValidationError


class ZUGFeRDInvoiceService:
    """
    Unified ZUGFeRD Electronic Invoice Generation Engine.
    """

    MAPPERS = {}

    def __init__(self, user=None):
        self.user = user
        self.validator = ZUGFeRDValidator()

    def get_mapper(self, invoice_type: str):
        mapper_cls = self.MAPPERS.get(invoice_type.lower())
        if not mapper_cls:
            valid_types = list(self.MAPPERS.keys())
            raise ValueError(f"Invalid invoice type '{invoice_type}'. Valid types are: {valid_types}")
        return mapper_cls(user=self.user)

    def generate(self, invoice_type: str, invoice_id: int, format_type: str = "pdf", lang: str = "de", seller_id: int = None) -> Tuple[bytes, str, str]:
        """
        Executes complete ZUGFeRD pipeline:
        1. Select Mapper
        2. Load & Normalize Django Invoice into ZUGFeRDInvoiceData
        3. Validate normalized data
        4. Generate ZUGFeRD XML
        5. Validate XML
        6. Generate PDF/A-3 & embed XML
        7. Validate final PDF/A-3 document
        8. Return (file_bytes, content_type, filename)
        """
        # 1. Select Mapper
        mapper = self.get_mapper(invoice_type)

        # 2. Normalize Invoice
        invoice_data = mapper.to_zugferd(invoice_id, lang=lang, seller_id=seller_id)

        # 3. Validate Invoice Data
        self.validator.validate_invoice_data(invoice_data)

        # 4. Generate XML
        xml_gen = ZUGFeRDXMLGenerator(invoice_data)
        xml_bytes = xml_gen.generate_xml()

        # 5. Validate XML
        self.validator.validate_xml(xml_bytes)

        if format_type.lower() == "xml":
            filename = f"ZUGFeRD-invoice-{invoice_data.invoice_number}.xml"
            return xml_bytes, "application/xml", filename

        # 6. Generate PDF/A-3 & Embed XML
        pdf_gen = ZUGFeRDPDFGenerator(invoice_data, lang=lang)
        final_pdf_bytes = pdf_gen.generate_zugferd_pdf(xml_bytes)

        # 7. Validate Final Document
        self.validator.validate_pdf(final_pdf_bytes)

        filename = f"ZUGFeRD-invoice-{invoice_data.invoice_number}.pdf"
        return final_pdf_bytes, "application/pdf", filename
