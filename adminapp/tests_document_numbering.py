from django.test import TestCase
from adminapp.models import TblDocumentMaster
from adminapp.services import DocumentNumberService, DOCUMENT_CODE_MAP
from agencyapp.models import (
    TblEnquiryheader,
    TblQuotationheader,
    TblMasterOrder,
    TblOffersMaster,
    TblSchedule,
    TblShipmentHeader,
)

class GlobalTblDocumentMasterNumberingTestCase(TestCase):
    """
    Test suite verifying document numbering using TblDocumentMaster table data across Agency, Trading, and Store.
    """

    def setUp(self):
        # Populate TblDocumentMaster rows matching actual database schema
        TblDocumentMaster.objects.all().delete()
        TblDocumentMaster.objects.create(
            id=7015,
            autogen_formname="Enquiry",
            autogen_type="Automatic",
            autogen_prefix="ENQ",
            autogen_suffix="ENQ",  # Suffix set in DB, but service MUST ignore it
            autogen_startno="0010061",  # Series starting at 0010061
            workflow_status=0,
        )
        TblDocumentMaster.objects.create(
            id=8015,
            autogen_formname="Quotation",
            autogen_type="Automatic",
            autogen_prefix="QTN",
            autogen_startno="1",
            doc_length=7,
            workflow_status=0,
        )
        TblDocumentMaster.objects.create(
            id=3007,
            autogen_formname="Schedule",
            autogen_type="Automatic",
            autogen_prefix="SCH",
            autogen_startno="2021001",
            workflow_status=0,
        )
        TblDocumentMaster.objects.create(
            id=6014,
            autogen_formname="General Order",
            autogen_type="Automatic",
            autogen_prefix="ORD",
            autogen_startno="2021001",
            workflow_status=0,
        )
        TblDocumentMaster.objects.create(
            id=3009,
            autogen_formname="Shipment",
            autogen_type="Automatic",
            autogen_prefix="SHP",
            autogen_startno="2021001",
            workflow_status=0,
        )
        TblDocumentMaster.objects.create(
            id=4013,
            autogen_formname="General Offer",
            autogen_type="Automatic",
            autogen_prefix="GOF",
            autogen_startno="2021001",
            workflow_status=0,
        )
        TblDocumentMaster.objects.create(
            id=5001,
            autogen_formname="Purchase Order",
            autogen_type="Automatic",
            autogen_prefix="PO",
            autogen_startno="1",
            doc_length=6,
            workflow_status=0,
        )
        TblDocumentMaster.objects.create(
            id=5002,
            autogen_formname="Packing List",
            autogen_type="Automatic",
            autogen_prefix="PKL",
            autogen_startno="1",
            doc_length=7,
            workflow_status=0,
        )
        TblDocumentMaster.objects.create(
            id=5003,
            autogen_formname="One To One Invoice",
            autogen_type="Automatic",
            autogen_prefix="INV",
            autogen_startno="1",
            doc_length=7,
            workflow_status=0,
        )
        TblDocumentMaster.objects.create(
            id=5004,
            autogen_formname="Supplier Price List",
            autogen_type="Automatic",
            autogen_prefix="SPL",
            autogen_startno="1",
            doc_length=7,
            workflow_status=0,
        )
        TblDocumentMaster.objects.create(
            id=5005,
            autogen_formname="Goods Inward",
            autogen_type="Automatic",
            autogen_prefix="GIN",
            autogen_startno="1",
            doc_length=7,
            workflow_status=0,
        )
        TblDocumentMaster.objects.create(
            id=5006,
            autogen_formname="One To One Many",
            autogen_type="Automatic",
            autogen_prefix="MNV",
            autogen_startno="1",
            doc_length=7,
            workflow_status=0,
        )
        TblDocumentMaster.objects.create(
            id=5007,
            autogen_formname="Despatch",
            autogen_type="Automatic",
            autogen_prefix="DSP",
            autogen_startno="1",
            doc_length=7,
            workflow_status=0,
        )
        TblDocumentMaster.objects.create(
            id=5008,
            autogen_formname="Item Transfer",
            autogen_type="Automatic",
            autogen_prefix="ITR",
            autogen_startno="1",
            doc_length=7,
            workflow_status=0,
        )
        TblDocumentMaster.objects.create(
            id=5009,
            autogen_formname="Store",
            autogen_type="Automatic",
            autogen_prefix="STR",
            autogen_startno="1",
            doc_length=7,
            workflow_status=0,
        )

    def test_custom_padded_series_without_suffix(self):
        """
        Verify series starting at 0010061 generates ENQ0010061, ENQ0010062, ENQ0010063
        without suffix (ignoring autogen_suffix="ENQ").
        """
        no1 = DocumentNumberService.generate_next_number("TblEnquiry")
        no2 = DocumentNumberService.generate_next_number("TblEnquiryTrading")
        no3 = DocumentNumberService.generate_next_number("TblEnquiryStore")

        self.assertEqual(no1, "ENQ0010061")
        self.assertEqual(no2, "ENQ0010062")
        self.assertEqual(no3, "ENQ0010063")

        # Verify DB autogen_startno was incremented to "0010064" preserving 7-digit padding
        doc_master = TblDocumentMaster.objects.get(autogen_formname="Enquiry")
        self.assertEqual(doc_master.autogen_startno, "0010064")

