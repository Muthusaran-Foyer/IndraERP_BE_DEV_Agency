"""
ZUGFeRD / Factur-X XML Generator for EN16931 Profile.
"""

from lxml import etree
from datetime import date
from decimal import Decimal
from typing import Union

from .base_mapper import ZUGFeRDInvoiceData, quantize_amount

# Standard ZUGFeRD / Factur-X CII Namespaces
CII_NAMESPACES = {
    'rsm': 'urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100',
    'ram': 'urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100',
    'udt': 'urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100',
    'qdt': 'urn:un:unece:uncefact:data:standard:QualifiedDataType:100',
    'xsi': 'http://www.w3.org/2001/XMLSchema-instance',
}

PROFILE_GUIDELINES = {
    'EN16931': 'urn:cen.eu:en16931:2017',
}


class ZUGFeRDXMLGenerator:
    """
    Decoupled XML Generator that turns normalized ZUGFeRDInvoiceData into Factur-X / ZUGFeRD XML bytes.
    """

    def __init__(self, data: ZUGFeRDInvoiceData):
        self.data = data

    def _format_date(self, d: Union[date, str, None]) -> str:
        if isinstance(d, date):
            return d.strftime("%Y%m%d")
        if isinstance(d, str):
            try:
                dt = date.fromisoformat(d.split("T")[0])
                return dt.strftime("%Y%m%d")
            except ValueError:
                pass
        return date.today().strftime("%Y%m%d")

    def _fmt_dec(self, val: Union[Decimal, float, str, int, None], decimals=2) -> str:
        d = quantize_amount(val)
        return f"{d:.{decimals}f}"

    def generate_xml(self) -> bytes:
        ns = CII_NAMESPACES
        rsm = f"{{{ns['rsm']}}}"
        ram = f"{{{ns['ram']}}}"
        udt = f"{{{ns['udt']}}}"

        # Root element
        root = etree.Element(
            f"{rsm}CrossIndustryInvoice",
            nsmap=ns
        )

        # 1. ExchangedDocumentContext
        ctx = etree.SubElement(root, f"{rsm}ExchangedDocumentContext")
        
        # BT-23: Business Process Type (e.g., 'OUT-380' recognized by DATEV)
        bp_type = getattr(self.data, 'business_process_type', 'OUT-380')
        if bp_type:
            bp = etree.SubElement(ctx, f"{ram}BusinessProcessSpecifiedDocumentContextParameter")
            etree.SubElement(bp, f"{ram}ID").text = str(bp_type).strip()

        guideline = etree.SubElement(ctx, f"{ram}GuidelineSpecifiedDocumentContextParameter")
        profile_key = str(getattr(self.data, 'profile', '') or 'EN16931').upper()
        guideline_id = PROFILE_GUIDELINES.get(profile_key, PROFILE_GUIDELINES['EN16931'])
        etree.SubElement(guideline, f"{ram}ID").text = guideline_id

        # 2. ExchangedDocument
        doc = etree.SubElement(root, f"{rsm}ExchangedDocument")
        etree.SubElement(doc, f"{ram}ID").text = self.data.invoice_number
        etree.SubElement(doc, f"{ram}TypeCode").text = self.data.invoice_type_code

        issue_dt = etree.SubElement(doc, f"{ram}IssueDateTime")
        dt_str = etree.SubElement(issue_dt, f"{udt}DateTimeString", format="102")
        dt_str.text = self._format_date(self.data.invoice_date)

        # BT-22: Included Notes (Notes / Payment terms description)
        notes_to_include = []
        if getattr(self.data, 'notes', None):
            notes_to_include.extend(self.data.notes)
        if getattr(self.data, 'payment_terms_text', None):
            notes_to_include.append(self.data.payment_terms_text)
        for note_text in notes_to_include:
            if note_text and str(note_text).strip():
                note_elem = etree.SubElement(doc, f"{ram}IncludedNote")
                etree.SubElement(note_elem, f"{ram}Content").text = str(note_text).strip()

        # 3. SupplyChainTradeTransaction
        tx = etree.SubElement(root, f"{rsm}SupplyChainTradeTransaction")

        # 3.1 Line Items
        for item in self.data.items:
            line = etree.SubElement(tx, f"{ram}IncludedSupplyChainTradeLineItem")

            # Line Document
            line_doc = etree.SubElement(line, f"{ram}AssociatedDocumentLineDocument")
            etree.SubElement(line_doc, f"{ram}LineID").text = str(item.line_id)

            # Product
            prod = etree.SubElement(line, f"{ram}SpecifiedTradeProduct")
            if item.product_code:
                etree.SubElement(prod, f"{ram}SellerAssignedID").text = str(item.product_code)
            etree.SubElement(prod, f"{ram}Name").text = item.description or "Product"
            
            desc_parts = []
            if getattr(item, 'material', None):
                desc_parts.append(str(item.material))
            if getattr(item, 'warp', None):
                desc_parts.append(str(item.warp))
            if desc_parts:
                etree.SubElement(prod, f"{ram}Description").text = " / ".join(desc_parts)

            # Line Agreement (Prices)
            agreement = etree.SubElement(line, f"{ram}SpecifiedLineTradeAgreement")
            if getattr(item, 'discount_amount', Decimal("0.00")) > Decimal("0.00"):
                gross_price = etree.SubElement(agreement, f"{ram}GrossPriceProductTradePrice")
                etree.SubElement(gross_price, f"{ram}ChargeAmount").text = self._fmt_dec(item.unit_price, 4)

            net_price = etree.SubElement(agreement, f"{ram}NetPriceProductTradePrice")
            etree.SubElement(net_price, f"{ram}ChargeAmount").text = self._fmt_dec(item.unit_price, 4)

            # Line Delivery
            delivery = etree.SubElement(line, f"{ram}SpecifiedLineTradeDelivery")
            billed_qty = etree.SubElement(delivery, f"{ram}BilledQuantity", unitCode=item.unit or "C62")
            billed_qty.text = self._fmt_dec(item.quantity, 4)

            # Line Settlement
            settlement = etree.SubElement(line, f"{ram}SpecifiedLineTradeSettlement")

            line_tax = etree.SubElement(settlement, f"{ram}ApplicableTradeTax")
            etree.SubElement(line_tax, f"{ram}TypeCode").text = "VAT"
            etree.SubElement(line_tax, f"{ram}CategoryCode").text = item.tax_category or "S"
            etree.SubElement(line_tax, f"{ram}RateApplicablePercent").text = self._fmt_dec(item.tax_rate)

            monetary_sum = etree.SubElement(settlement, f"{ram}SpecifiedTradeSettlementLineMonetarySummation")
            etree.SubElement(monetary_sum, f"{ram}LineTotalAmount").text = self._fmt_dec(item.net_amount)

        # 3.2 Header Trade Agreement
        hdr_agreement = etree.SubElement(tx, f"{ram}ApplicableHeaderTradeAgreement")

        if self.data.buyer_reference:
            etree.SubElement(hdr_agreement, f"{ram}BuyerReference").text = self.data.buyer_reference

        # Seller Party
        seller = etree.SubElement(hdr_agreement, f"{ram}SellerTradeParty")
        etree.SubElement(seller, f"{ram}Name").text = self.data.seller.name

        # Seller Contact (DefinedTradeContact: Person, Phone, Email)
        contact_person = getattr(self.data, 'processed_by', None) or getattr(self.data.seller, 'contact_name', None)
        if self.data.seller.email or self.data.seller.phone or contact_person:
            contact = etree.SubElement(seller, f"{ram}DefinedTradeContact")
            if contact_person:
                etree.SubElement(contact, f"{ram}PersonName").text = str(contact_person).strip()
            if self.data.seller.phone:
                phone_comm = etree.SubElement(contact, f"{ram}TelephoneUniversalCommunication")
                etree.SubElement(phone_comm, f"{ram}CompleteNumber").text = str(self.data.seller.phone).strip()
            if self.data.seller.email:
                email_comm = etree.SubElement(contact, f"{ram}EmailURIUniversalCommunication")
                etree.SubElement(email_comm, f"{ram}URIID").text = str(self.data.seller.email).strip()

        seller_addr = etree.SubElement(seller, f"{ram}PostalTradeAddress")
        if self.data.seller.zip_code:
            etree.SubElement(seller_addr, f"{ram}PostcodeCode").text = self.data.seller.zip_code
        if self.data.seller.street:
            etree.SubElement(seller_addr, f"{ram}LineOne").text = self.data.seller.street
        if self.data.seller.city:
            etree.SubElement(seller_addr, f"{ram}CityName").text = self.data.seller.city
        etree.SubElement(seller_addr, f"{ram}CountryID").text = self.data.seller.country or "DE"

        # BT-34: Seller electronic address
        if self.data.seller.email:
            s_comm = etree.SubElement(seller, f"{ram}URIUniversalCommunication")
            etree.SubElement(s_comm, f"{ram}URIID", schemeID="EM").text = str(self.data.seller.email).strip()

        if self.data.seller.vat_id:
            seller_vat = etree.SubElement(seller, f"{ram}SpecifiedTaxRegistration")
            etree.SubElement(seller_vat, f"{ram}ID", schemeID="VA").text = self.data.seller.vat_id

        if self.data.seller.tax_number:
            seller_tax = etree.SubElement(seller, f"{ram}SpecifiedTaxRegistration")
            etree.SubElement(seller_tax, f"{ram}ID", schemeID="FC").text = self.data.seller.tax_number

        # Buyer Party
        buyer = etree.SubElement(hdr_agreement, f"{ram}BuyerTradeParty")
        buyer_code = self.data.customer_code or getattr(self.data.buyer, 'code', None)
        if buyer_code:
            etree.SubElement(buyer, f"{ram}ID").text = str(buyer_code).strip()
        etree.SubElement(buyer, f"{ram}Name").text = self.data.buyer.name

        buyer_addr = etree.SubElement(buyer, f"{ram}PostalTradeAddress")
        if self.data.buyer.zip_code:
            etree.SubElement(buyer_addr, f"{ram}PostcodeCode").text = self.data.buyer.zip_code
        if self.data.buyer.street:
            etree.SubElement(buyer_addr, f"{ram}LineOne").text = self.data.buyer.street
        if self.data.buyer.city:
            etree.SubElement(buyer_addr, f"{ram}CityName").text = self.data.buyer.city
        etree.SubElement(buyer_addr, f"{ram}CountryID").text = self.data.buyer.country or "DE"

        # BT-49: Buyer electronic address
        if self.data.buyer.email:
            b_comm = etree.SubElement(buyer, f"{ram}URIUniversalCommunication")
            etree.SubElement(b_comm, f"{ram}URIID", schemeID="EM").text = str(self.data.buyer.email).strip()

        if self.data.buyer.vat_id:
            buyer_vat = etree.SubElement(buyer, f"{ram}SpecifiedTaxRegistration")
            etree.SubElement(buyer_vat, f"{ram}ID", schemeID="VA").text = self.data.buyer.vat_id

        # 3.3 Header Trade Delivery
        hdr_delivery = etree.SubElement(tx, f"{ram}ApplicableHeaderTradeDelivery")
        delivery_event = etree.SubElement(hdr_delivery, f"{ram}ActualDeliverySupplyChainEvent")
        deliv_dt = etree.SubElement(delivery_event, f"{ram}OccurrenceDateTime")
        etree.SubElement(deliv_dt, f"{udt}DateTimeString", format="102").text = self._format_date(self.data.delivery_date or self.data.invoice_date)

        # 3.4 Header Trade Settlement
        hdr_settlement = etree.SubElement(tx, f"{ram}ApplicableHeaderTradeSettlement")
        etree.SubElement(hdr_settlement, f"{ram}InvoiceCurrencyCode").text = self.data.currency or "EUR"

        # Payment Means
        if self.data.payment and self.data.payment.iban:
            pay_means = etree.SubElement(hdr_settlement, f"{ram}SpecifiedTradeSettlementPaymentMeans")
            etree.SubElement(pay_means, f"{ram}TypeCode").text = self.data.payment.payment_means_code or "42"

            creditor_acc = etree.SubElement(pay_means, f"{ram}PayeePartyCreditorFinancialAccount")
            clean_iban = str(self.data.payment.iban).replace(" ", "").strip().upper()
            etree.SubElement(creditor_acc, f"{ram}IBANID").text = clean_iban

            clean_bic = str(self.data.payment.bic).replace(" ", "").strip().upper() if self.data.payment.bic else ""
            if clean_bic:
                creditor_inst = etree.SubElement(pay_means, f"{ram}PayeeSpecifiedCreditorFinancialInstitution")
                etree.SubElement(creditor_inst, f"{ram}BICID").text = clean_bic

        # Tax Breakdown
        for tax in self.data.taxes:
            header_tax = etree.SubElement(hdr_settlement, f"{ram}ApplicableTradeTax")
            etree.SubElement(header_tax, f"{ram}CalculatedAmount").text = self._fmt_dec(tax.tax_amount)
            etree.SubElement(header_tax, f"{ram}TypeCode").text = "VAT"
            etree.SubElement(header_tax, f"{ram}BasisAmount").text = self._fmt_dec(tax.taxable_amount)
            etree.SubElement(header_tax, f"{ram}CategoryCode").text = tax.category or "S"
            etree.SubElement(header_tax, f"{ram}RateApplicablePercent").text = self._fmt_dec(tax.rate)

        # Payment Terms
        pay_terms = etree.SubElement(hdr_settlement, f"{ram}SpecifiedTradePaymentTerms")
        if self.data.payment and self.data.payment.payment_terms:
            etree.SubElement(pay_terms, f"{ram}Description").text = self.data.payment.payment_terms

        if self.data.due_date:
            due_dt = etree.SubElement(pay_terms, f"{ram}DueDateDateTime")
            etree.SubElement(due_dt, f"{udt}DateTimeString", format="102").text = self._format_date(self.data.due_date)

        # Header Monetary Summation
        summation = etree.SubElement(hdr_settlement, f"{ram}SpecifiedTradeSettlementHeaderMonetarySummation")
        etree.SubElement(summation, f"{ram}LineTotalAmount").text = self._fmt_dec(self.data.totals.line_net_amount)
        etree.SubElement(summation, f"{ram}ChargeTotalAmount").text = self._fmt_dec(self.data.totals.shipping_amount)
        etree.SubElement(summation, f"{ram}AllowanceTotalAmount").text = self._fmt_dec(self.data.totals.discount_amount)

        tax_basis = self.data.totals.line_net_amount - self.data.totals.discount_amount + self.data.totals.shipping_amount
        etree.SubElement(summation, f"{ram}TaxBasisTotalAmount").text = self._fmt_dec(tax_basis)

        tax_total = etree.SubElement(summation, f"{ram}TaxTotalAmount", currencyID=self.data.currency or "EUR")
        tax_total.text = self._fmt_dec(self.data.totals.tax_amount)

        etree.SubElement(summation, f"{ram}GrandTotalAmount").text = self._fmt_dec(self.data.totals.grand_total)
        etree.SubElement(summation, f"{ram}TotalPrepaidAmount").text = self._fmt_dec(0)
        etree.SubElement(summation, f"{ram}DuePayableAmount").text = self._fmt_dec(self.data.totals.payable_amount)

        # Serialize XML
        return etree.tostring(root, pretty_print=True, xml_declaration=True, encoding="UTF-8")
