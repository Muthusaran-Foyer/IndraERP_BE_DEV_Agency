"""
Common ZUGFeRD Invoice Representation and Base Mapper.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP
from datetime import date, datetime
from typing import List, Optional
from django.conf import settings
from django.core.exceptions import PermissionDenied, ObjectDoesNotExist

from .constants import map_uom_to_unece


@dataclass
class ZUGFeRDParty:
    name: str
    code: Optional[str] = None
    street: Optional[str] = None
    city: Optional[str] = None
    zip_code: Optional[str] = None
    country: str = "DE"
    state: Optional[str] = None
    vat_id: Optional[str] = None
    tax_number: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    web: Optional[str] = None
    tax_remark: Optional[str] = None


@dataclass
class ZUGFeRDPayment:
    iban: Optional[str] = None
    bic: Optional[str] = None
    bank_name: Optional[str] = None
    payment_terms: Optional[str] = None
    due_date: Optional[date] = None
    payment_means_code: str = "42"  # 42 = Payment to bank account (SEPA)
    bank_address: Optional[str] = None
    swift: Optional[str] = None


@dataclass
class ZUGFeRDTaxItem:
    category: str = "S"  # S = Standard rate
    rate: Decimal = Decimal("19.00")
    taxable_amount: Decimal = Decimal("0.00")
    tax_amount: Decimal = Decimal("0.00")


@dataclass
class ZUGFeRDInvoiceItem:
    line_id: int
    product_code: str
    description: str
    quantity: Decimal
    unit: str  # UN/ECE Rec 20 UOM code
    unit_price: Decimal
    discount_amount: Decimal = Decimal("0.00")
    net_amount: Decimal = Decimal("0.00")
    tax_rate: Decimal = Decimal("19.00")
    tax_category: str = "S"
    tax_amount: Decimal = Decimal("0.00")
    total_amount: Decimal = Decimal("0.00")
    material: Optional[str] = None
    warp: Optional[str] = None
    unit_label: Optional[str] = None


@dataclass
class ZUGFeRDTotals:
    line_net_amount: Decimal = Decimal("0.00")
    discount_amount: Decimal = Decimal("0.00")
    shipping_amount: Decimal = Decimal("0.00")
    tax_amount: Decimal = Decimal("0.00")
    grand_total: Decimal = Decimal("0.00")
    payable_amount: Decimal = Decimal("0.00")


@dataclass
class ZUGFeRDInvoiceData:
    invoice_number: str
    invoice_date: date
    due_date: Optional[date]
    currency: str
    profile: str = "EN16931"
    business_process_type: str = "OUT-380"  # BT-23: Business Process Type (defaults to 'OUT-380' recognized by DATEV)
    invoice_type_code: str = "380"  # 380 = Commercial Invoice
    buyer_reference: Optional[str] = None
    delivery_date: Optional[date] = None

    customer_code: Optional[str] = None
    shipment_no: Optional[str] = None
    despatch_number: Optional[str] = None
    customer_order_no: Optional[str] = None
    order_confirmation_no: Optional[str] = None
    processed_by: Optional[str] = None
    payment_terms_text: Optional[str] = None
    delivery_terms_text: Optional[str] = None
    notes: List[str] = field(default_factory=list)
    lang: str = "de"

    seller: ZUGFeRDParty = field(default_factory=lambda: ZUGFeRDParty(name="ERP Seller Company"))
    buyer: ZUGFeRDParty = field(default_factory=lambda: ZUGFeRDParty(name="Customer Company"))

    items: List[ZUGFeRDInvoiceItem] = field(default_factory=list)
    taxes: List[ZUGFeRDTaxItem] = field(default_factory=list)
    payment: ZUGFeRDPayment = field(default_factory=ZUGFeRDPayment)
    totals: ZUGFeRDTotals = field(default_factory=ZUGFeRDTotals)


def quantize_amount(val) -> Decimal:
    """Helper to round decimal amounts to 2 decimal places."""
    if val is None:
        return Decimal("0.00")
    d = Decimal(str(val))
    return d.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def normalize_country_code(country_str: Optional[str], default: str = "DE") -> str:
    """Normalize free-text country string to ISO 3166-1 2-letter alpha-2 code."""
    if not country_str:
        return default
    c = str(country_str).strip()
    if len(c) == 2 and c.isalpha():
        return c.upper()
    c_lower = c.lower()
    mapping = {
        'germany': 'DE',
        'deutschland': 'DE',
        'india': 'IN',
        'bharat': 'IN',
        'united states': 'US',
        'usa': 'US',
        'united kingdom': 'GB',
        'uk': 'GB',
        'france': 'FR',
        'italy': 'IT',
        'spain': 'ES',
        'austria': 'AT',
        'switzerland': 'CH',
        'netherlands': 'NL',
        'belgium': 'BE',
        'poland': 'PL',
        'czech republic': 'CZ',
        'czechia': 'CZ',
    }
    return mapping.get(c_lower, default)


class BaseZUGFeRDMapper(ABC):
    """
    Abstract base mapper for converting Django Invoice models to ZUGFeRDInvoiceData.
    """

    def __init__(self, user=None):
        self.user = user

    @abstractmethod
    def get_invoice_object(self, invoice_id: int):
        """Fetch the specific Django invoice instance by ID."""
        pass

    @abstractmethod
    def to_zugferd(self, invoice_id: int, lang: str = "de") -> ZUGFeRDInvoiceData:
        """Convert the Django invoice object into a normalized ZUGFeRDInvoiceData structure."""
        pass

    def check_tenant_permission(self, invoice_obj):
        """Verify multi-tenant isolation and user permissions."""
        if not self.user:
            return

        if not self.user.is_authenticated:
            raise PermissionDenied("Authentication required to generate invoice.")

        if getattr(self.user, 'is_superuser', False) or getattr(self.user, 'is_staff', False):
            return

        user_com_key = getattr(self.user, 'com_key', None)
        invoice_com_key = getattr(invoice_obj, 'com_key', None)

        if str(invoice_com_key) in ('2147483647', '0', 'None', ''):
            shipment = getattr(invoice_obj, 'otoi_shipment_id', None) or getattr(invoice_obj, 'otmi_shipment_id', None)
            if shipment and getattr(shipment, 'com_key', None):
                invoice_com_key = shipment.com_key
            else:
                return

        if user_com_key is not None and invoice_com_key is not None:
            try:
                if int(user_com_key) != int(invoice_com_key):
                    raise PermissionDenied("Access denied: You do not have permission to access invoices from another tenant.")
            except (ValueError, TypeError):
                pass

    def get_invoice_currency(self, invoice_obj, fallback="EUR") -> str:
        """
        Dynamically resolve invoice currency from the record.
        1. Checks invoice_obj.otmi_currency / otoi_currency / currency
        2. Checks linked order's so_cus_currency (or quotation)
        3. Looks up TblCurrencyMaster code if ID / number is provided
        4. Normalizes code (e.g. 'EURO' -> 'EUR') and validates 3-letter ISO code
        """
        curr_val = (
            getattr(invoice_obj, 'otmi_currency', None)
            or getattr(invoice_obj, 'otoi_currency', None)
            or getattr(invoice_obj, 'currency', None)
        )

        if not curr_val:
            despatch = getattr(invoice_obj, 'otmi_despatch_i_ds', None) or getattr(invoice_obj, 'otoi_shipment_id', None)
            if despatch:
                order = getattr(despatch, 'd_order_id', None) or getattr(despatch, 's_order_id', None)
                if order:
                    curr_val = getattr(order, 'so_cus_currency', None)
                    if not curr_val and getattr(order, 'so_quotation_id', None):
                        curr_val = getattr(order.so_quotation_id, 'q_currency_code', None)

        code = None
        if curr_val:
            if hasattr(curr_val, 'currency_code') and curr_val.currency_code:
                code = str(curr_val.currency_code).strip()
            elif isinstance(curr_val, str) and not curr_val.strip().isdigit():
                code = curr_val.strip()
            else:
                try:
                    from configapp.models import TblCurrencyMaster
                    c_id = int(float(str(curr_val).strip()))
                    c = TblCurrencyMaster.objects.filter(pk=c_id).first()
                    if c and c.currency_code:
                        code = str(c.currency_code).strip()
                except Exception:
                    pass

        if not code:
            code = fallback

        code = (code or fallback).upper()
        if code in ("EURO", "EUR", "INR", "RS", "RUPEE"):
            return "EUR"

        if len(code) == 3 and code.isalpha():
            return code

        return fallback

    def get_seller_party(self, com_key=None, invoice_obj=None, seller_obj=None) -> ZUGFeRDParty:
        """Fetch the organization / seller company details dynamically from TblSystemsetup."""
        from adminapp.models import TblSystemsetup

        ck = com_key or (getattr(invoice_obj, 'com_key', None) if invoice_obj else None)

        # Look up TblSystemsetup by com_key or fallback
        setup = None
        if ck:
            setup = TblSystemsetup.objects.filter(com_key=ck, deleted=False).first()
        if not setup and invoice_obj and getattr(invoice_obj, 'com_key', None):
            setup = TblSystemsetup.objects.filter(com_key=invoice_obj.com_key, deleted=False).first()
        if not setup:
            setup = TblSystemsetup.objects.filter(deleted=False).first() or TblSystemsetup.objects.first()

        name = getattr(setup, 'company_name', None) or "Eurotextiles GmbH & Co. KG"
        street = getattr(setup, 'company_address_line_1', None) or "Frankfurter Straße 63-69"
        if getattr(setup, 'company_address_line_2', None):
            street = f"{street}, {setup.company_address_line_2}"
        city = getattr(setup, 'compant_city', None) or "Eschborn"
        zip_code = getattr(setup, 'company_zip_code', None) or "65760"
        country = normalize_country_code(getattr(setup, 'company_country', 'DE'))
        state = getattr(setup, 'company_state', None) or "Hessen"
        vat_id = getattr(setup, 'company_vat_no', None) or "DE279479010"
        tax_number = getattr(setup, 'company_tax_no', None) or "046 315 61005"
        email = getattr(setup, 'emailid', None) or "info@eurotextiles.de"
        phone = getattr(setup, 'company_phone', None) or "+49 6174/259 80"
        web = getattr(setup, 'company_web', None) or "www.eurotextiles.de"
        tax_remark = "(Steuerfreie innergemeinschaftliche Lieferung)"

        return ZUGFeRDParty(
            name=name,
            code="EUROTEXTILES",
            street=street,
            city=city,
            zip_code=zip_code,
            country=country or "DE",
            state=state,
            vat_id=vat_id,
            tax_number=tax_number,
            email=email,
            phone=phone,
            web=web,
            tax_remark=tax_remark
        )

    def get_buyer_party(self, customer_obj) -> ZUGFeRDParty:
        """Map Customer company model (TblMasterCompanydetails) into ZUGFeRDParty."""
        if not customer_obj:
            return ZUGFeRDParty(
                name="Customer",
                country="DE"
            )

        return ZUGFeRDParty(
            name=customer_obj.com_name or customer_obj.com_displayname or "Customer",
            code=customer_obj.com_code or str(customer_obj.id),
            street=customer_obj.com_street or "",
            city=customer_obj.com_city or "",
            zip_code=customer_obj.com_zip or "",
            country=normalize_country_code(customer_obj.com_country),
            state=customer_obj.com_state,
            vat_id=customer_obj.com_ustid or customer_obj.tax_no or "",
            tax_number=customer_obj.tax_no or "",
            email=customer_obj.com_email or "",
            phone=customer_obj.com_phone or customer_obj.com_mobile or "",
            web=customer_obj.com_web or "",
            tax_remark=customer_obj.com_no_tax
        )

    def get_seller_payment(self, com_key=None, seller_obj=None, invoice_obj=None, payment_terms_obj=None, due_date=None) -> ZUGFeRDPayment:
        """Fetch bank details and payment terms dynamically based on the resolved seller and TblSystemsetupBankdetails."""
        from adminapp.models import TblSystemsetup, TblSystemsetupBankdetails
        from configapp.models import TblMasterCompanybank

        ck = com_key or (getattr(invoice_obj, 'com_key', None) if invoice_obj else None)

        bank_record = None

        # 1. Fetch from TblSystemsetup
        setup = None
        if ck:
            setup = TblSystemsetup.objects.filter(com_key=ck, deleted=False).first()
        if not setup:
            setup = TblSystemsetup.objects.filter(deleted=False).first() or TblSystemsetup.objects.first()

        if setup and getattr(setup, 'bankdetails', None):
            bank_record = setup.bankdetails

        # 2. Direct lookup in TblSystemsetupBankdetails
        if not bank_record:
            if ck:
                bank_record = TblSystemsetupBankdetails.objects.filter(company_key=ck, deleted=False).first()
            if not bank_record:
                bank_record = TblSystemsetupBankdetails.objects.filter(deleted=False).first() or TblSystemsetupBankdetails.objects.first()

        # 3. Fallback to TblMasterCompanybank if TblSystemsetupBankdetails is unavailable
        if not bank_record:
            bank_record = TblMasterCompanybank.objects.filter(deleted=False).first() or TblMasterCompanybank.objects.first()

        terms_name = None
        if payment_terms_obj:
            terms_name = getattr(payment_terms_obj, 'pt_details', None) or getattr(payment_terms_obj, 'pt_name', str(payment_terms_obj))
        if not terms_name and invoice_obj:
            terms_name = getattr(invoice_obj, 'otmi_payment_terms', None) or getattr(invoice_obj, 'otoi_payment_terms', None)

        raw_iban = getattr(bank_record, 'iban', None) or getattr(bank_record, 'ibanno', None) or ""
        clean_iban = str(raw_iban).replace(" ", "").strip().upper()

        raw_bic = (
            getattr(bank_record, 'bic', None)
            or getattr(bank_record, 'swiftcode', None)
            or getattr(bank_record, 'swift', None)
            or ""
        )
        clean_bic = str(raw_bic).replace(" ", "").strip().upper()

        bank_name = (
            getattr(bank_record, 'b_name', None)
            or getattr(bank_record, 'bankname', None)
            or ""
        )
        bank_address = (
            getattr(bank_record, 'b_address', None)
            or getattr(bank_record, 'address', None)
            or getattr(bank_record, 'bankaddress', None)
            or ""
        )

        return ZUGFeRDPayment(
            iban=clean_iban,
            bic=clean_bic,
            bank_name=bank_name,
            payment_terms=terms_name or "",
            due_date=due_date,
            payment_means_code="42",
            bank_address=bank_address,
            swift=clean_bic
        )
