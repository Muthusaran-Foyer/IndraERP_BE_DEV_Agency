from datetime import datetime
from decimal import Decimal
from django.db.models import Q, Count, Sum, F, FloatField
from django.utils import timezone


class CurrencyHelper:
    """Helper to retrieve currency rates and format amounts dynamically."""
    
    DEFAULT_CURRENCY = 'INR'
    DEFAULT_SYMBOL = '₹'
    
    SYMBOLS = {
        'INR': '₹',
        'USD': '$',
        'EUR': '€',
        'EURO': '€',
        'GBP': '£',
    }

    @classmethod
    def get_currency_maps(cls):
        """
        Loads currency masters and returns:
          - rates: map of id and code (upper) to conversion_factor (float)
          - codes: map of id to currency_code
          - symbols: map of code to symbol
        """
        from configapp.models import TblCurrencyMaster

        rates = {}
        codes = {}
        symbols = dict(cls.SYMBOLS)

        try:
            for c in TblCurrencyMaster.objects.filter(Q(deleted=False) | Q(deleted__isnull=True)):
                code = (c.currency_code or '').strip().upper()
                rate = float(c.conversion_factor) if c.conversion_factor is not None else 1.0
                
                rates[c.id] = rate
                rates[str(c.id)] = rate
                if code:
                    rates[code] = rate
                    codes[c.id] = code
                    codes[str(c.id)] = code

                    if code == 'EURO':
                        symbols['EURO'] = '€'
                        symbols['EUR'] = '€'
                        rates['EUR'] = rate
        except Exception:
            pass

        return rates, codes, symbols

    @classmethod
    def resolve_target_currency(cls, currency_input, rates, codes, symbols):
        """
        Determines the target currency code, conversion rate, and symbol based on input.
        Supports currency codes ('INR', 'USD', 'EUR', 'EURO', 'GBP') and currency IDs (1, 2, 3, 4).
        """
        if not currency_input:
            target_code = cls.DEFAULT_CURRENCY
        else:
            cleaned = str(currency_input).strip().upper()
            if cleaned in codes:
                target_code = codes[cleaned]
            elif cleaned == 'EUR':
                target_code = 'EURO' if 'EURO' in rates else 'EUR'
            elif cleaned in rates and not cleaned.isdigit():
                target_code = cleaned
            else:
                target_code = cleaned

        target_rate = rates.get(target_code, 1.0)
        target_symbol = symbols.get(target_code, symbols.get(cls.DEFAULT_CURRENCY, '₹'))
        return target_code, target_rate, target_symbol

    @classmethod
    def format_amount(cls, amount: float, symbol: str) -> str:
        if amount is None:
            return f"{symbol}0"
        if amount == int(amount):
            return f"{symbol}{int(amount):,}"
        return f"{symbol}{amount:,.2f}"

    @classmethod
    def format_compact_amount(cls, amount: float, symbol: str) -> str:
        if amount is None or amount == 0:
            return f"{symbol}0"
        abs_amt = abs(amount)
        if abs_amt >= 1_000_000_000:
            val = round(amount / 1_000_000_000.0, 1)
            return f"{symbol}{val:g}B"
        if abs_amt >= 1_000_000:
            val = round(amount / 1_000_000.0, 1)
            return f"{symbol}{val:g}M"
        if abs_amt >= 1_000:
            val = round(amount / 1_000.0, 1)
            return f"{symbol}{val:g}K"
        if amount == int(amount):
            return f"{symbol}{int(amount):,}"
        return f"{symbol}{amount:,.2f}"


class BaseKPIService:
    @classmethod
    def _apply_date_filters(cls, qs, date_field: str, from_date=None, to_date=None):
        if from_date and to_date:
            qs = qs.filter(**{f"{date_field}__date__range": [from_date, to_date]})
        elif from_date:
            qs = qs.filter(**{f"{date_field}__date__gte": from_date})
        elif to_date:
            qs = qs.filter(**{f"{date_field}__date__lte": to_date})
        return qs


class EnquiryKPIService(BaseKPIService):
    """
    Service to calculate Enquiry KPI Metrics for Agency.
    """

    @classmethod
    def get_enquiry_kpis(cls, business_type: str, com_key=None, from_date=None, to_date=None) -> dict:
        b_type = (business_type or '').strip().lower()
        if b_type == 'agency':
            return cls._calculate_agency_kpi(com_key=com_key, from_date=from_date, to_date=to_date)
        else:
            raise ValueError(f"Invalid business_type '{business_type}'. Allowed values: 'agency'.")

    @classmethod
    def _calculate_agency_kpi(cls, com_key=None, from_date=None, to_date=None) -> dict:
        from agencyapp.models import TblEnquiryheader

        qs = TblEnquiryheader.objects.filter(
            Q(deleted=False) | Q(deleted__isnull=True)
        )
        if com_key:
            qs = qs.filter(com_key=com_key)

        qs = cls._apply_date_filters(qs, 'e_date', from_date, to_date)
        total_enquiries = qs.count()

        converted_qs = qs.filter(
            TblEnquiryheaderinQuotationheader__isnull=False
        ).filter(
            Q(TblEnquiryheaderinQuotationheader__deleted=False) | Q(TblEnquiryheaderinQuotationheader__deleted__isnull=True)
        ).distinct()
        converted_to_offer = converted_qs.count()

        pending_enquiries = max(0, total_enquiries - converted_to_offer)
        success_rate = round((converted_to_offer / total_enquiries) * 100, 2) if total_enquiries > 0 else 0.0

        now = timezone.now()
        start_of_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        this_month_qs = TblEnquiryheader.objects.filter(
            Q(deleted=False) | Q(deleted__isnull=True),
            e_date__gte=start_of_month
        )
        if com_key:
            this_month_qs = this_month_qs.filter(com_key=com_key)
        this_month_enquiries = this_month_qs.count()

        return cls._format_response(
            business_type="agency",
            total_enquiries=total_enquiries,
            converted_to_offer=converted_to_offer,
            pending_enquiries=pending_enquiries,
            success_rate=success_rate,
            this_month_enquiries=this_month_enquiries
        )

    @classmethod
    def _format_response(
        cls,
        business_type: str,
        total_enquiries: int,
        converted_to_offer: int,
        pending_enquiries: int,
        success_rate: float,
        this_month_enquiries: int
    ) -> dict:
        success_rate_percentage = f"{success_rate:.2f}%" if success_rate % 1 != 0 else f"{int(success_rate)}%"

        cards = [
            {
                "key": "total_enquiries",
                "title": "Total Enquiry",
                "value": str(total_enquiries),
                "raw_value": total_enquiries,
                "subtext": "All Active Enquiries"
            },
            {
                "key": "success_rate",
                "title": "Success Rate",
                "value": success_rate_percentage,
                "raw_value": success_rate,
                "converted_count": converted_to_offer,
                "percentage": success_rate,
                "subtext": "Converted to Offer"
            },
            {
                "key": "pending_enquiries",
                "title": "Pending Enquiry Reply",
                "value": str(pending_enquiries),
                "raw_value": pending_enquiries,
                "subtext": "No Customer Offer"
            },
            {
                "key": "this_month_enquiries",
                "title": "This Month Enquiry",
                "value": str(this_month_enquiries),
                "raw_value": this_month_enquiries,
                "subtext": "Received This Month"
            }
        ]

        return {
            "business_type": business_type,
            "total_enquiries": total_enquiries,
            "converted_to_offer": converted_to_offer,
            "pending_enquiries": pending_enquiries,
            "success_rate": success_rate,
            "success_rate_percentage": success_rate_percentage,
            "this_month_enquiries": this_month_enquiries,
            "cards": cards
        }


class CustomerOrderKPIService(BaseKPIService):
    """
    Service to calculate Customer Order KPI Metrics for Agency.
    Cards:
      1. Total Orders (total_orders)
      2. Unique Customers (unique_customers)
      3. Total Order Value (total_order_value) - dynamically calculated and converted as per requested currency
      4. This Month Orders (this_month_orders)
    """

    @classmethod
    def get_order_kpis(cls, business_type: str, currency=None, com_key=None, from_date=None, to_date=None) -> dict:
        b_type = (business_type or '').strip().lower()
        if b_type == 'agency':
            return cls._calculate_agency_orders(currency=currency, com_key=com_key, from_date=from_date, to_date=to_date)
        else:
            raise ValueError(f"Invalid business_type '{business_type}'. Allowed values: 'agency'.")

    @classmethod
    def _compute_order_values(cls, order_details_qs, order_rel: str, target_rate: float, rates_map: dict):
        """
        Calculates total value converted to target currency using base currency exchange factors.
        """
        total_val = 0.0
        for item in order_details_qs:
            qty = float(item.quantity or 0.0)
            price = float(getattr(item, 'selling_price', None) if getattr(item, 'selling_price', None) is not None else getattr(item, 'price', 0.0) or 0.0)
            line_raw = qty * price

            # Resolve currency of this line item
            parent = getattr(item, order_rel, None)
            item_curr = getattr(item, 'currency_id', None) or (getattr(parent, 'so_cus_currency', None) if parent else None)
            
            line_rate = rates_map.get(item_curr)
            if line_rate is None and item_curr is not None:
                try:
                    line_rate = rates_map.get(int(item_curr))
                except (TypeError, ValueError):
                    pass
            if line_rate is None:
                line_rate = 1.0  # default factor

            # Convert to base EUR then to target
            line_in_base = line_raw * float(line_rate)
            line_in_target = line_in_base / float(target_rate) if target_rate > 0 else line_in_base
            total_val += line_in_target

        return total_val

    @classmethod
    def _calculate_agency_orders(cls, currency=None, com_key=None, from_date=None, to_date=None) -> dict:
        from agencyapp.models import TblMasterOrder, TblOrderDetails

        qs = TblMasterOrder.objects.filter(Q(deleted=False) | Q(deleted__isnull=True))
        if com_key:
            qs = qs.filter(com_key=com_key)
        qs = cls._apply_date_filters(qs, 'so_order_date', from_date, to_date)

        total_orders = qs.count()
        unique_customers = qs.filter(so_cutomer_id__isnull=False).values('so_cutomer_id').distinct().count()

        # Currency conversion
        rates, codes, symbols = CurrencyHelper.get_currency_maps()
        target_code, target_rate, target_symbol = CurrencyHelper.resolve_target_currency(currency, rates, codes, symbols)

        order_details = TblOrderDetails.objects.filter(agen_trad_po_id__in=qs).select_related('agen_trad_po_id')
        total_val = cls._compute_order_values(order_details, 'agen_trad_po_id', target_rate, rates)

        # Current month orders
        now = timezone.now()
        this_month_qs = TblMasterOrder.objects.filter(
            Q(deleted=False) | Q(deleted__isnull=True),
            so_order_date__year=now.year,
            so_order_date__month=now.month
        )
        if com_key:
            this_month_qs = this_month_qs.filter(com_key=com_key)
        this_month_orders = this_month_qs.count()

        return cls._format_order_response(
            business_type="agency",
            currency_code=target_code,
            currency_symbol=target_symbol,
            total_orders=total_orders,
            unique_customers=unique_customers,
            total_order_value_raw=round(total_val, 2),
            this_month_orders=this_month_orders
        )

    @classmethod
    def _format_order_response(
        cls,
        business_type: str,
        currency_code: str,
        currency_symbol: str,
        total_orders: int,
        unique_customers: int,
        total_order_value_raw: float,
        this_month_orders: int
    ) -> dict:
        formatted_val = CurrencyHelper.format_amount(total_order_value_raw, currency_symbol)

        cards = [
            {
                "key": "total_orders",
                "title": "Total Orders",
                "value": str(total_orders),
                "raw_value": total_orders,
                "subtext": "All Active Orders"
            },
            {
                "key": "unique_customers",
                "title": "Unique Customers",
                "value": str(unique_customers),
                "raw_value": unique_customers,
                "subtext": "Distinct Ordering Clients"
            },
            {
                "key": "total_order_value",
                "title": "Total Order Value",
                "value": formatted_val,
                "raw_value": total_order_value_raw,
                "subtext": f"In {currency_code}"
            },
            {
                "key": "this_month_orders",
                "title": "This Month Orders",
                "value": str(this_month_orders),
                "raw_value": this_month_orders,
                "subtext": "Placed This Month"
            }
        ]

        return {
            "business_type": business_type,
            "currency": currency_code,
            "currency_symbol": currency_symbol,
            "total_orders": total_orders,
            "unique_customers": unique_customers,
            "total_order_value": formatted_val,
            "total_order_value_raw": total_order_value_raw,
            "this_month_orders": this_month_orders,
            "cards": cards
        }


class CustomerOfferKPIService(BaseKPIService):
    """
    Service to calculate Customer Offer (Quotation) KPI Metrics for Agency (TblQuotationheader).
    Cards:
      1. Total Offers (total_offers)
      2. This Month Offers (this_month_offers)
      3. Total Customers (total_customers)
      4. Top Customer Name (top_customer_name)
    """

    @classmethod
    def get_customer_offer_kpis(cls, business_type: str, com_key=None, from_date=None, to_date=None) -> dict:
        b_type = (business_type or '').strip().lower()
        if b_type == 'agency':
            from agencyapp.models import TblQuotationheader
            model_class = TblQuotationheader
        else:
            raise ValueError(f"Invalid business_type '{business_type}'. Allowed values: 'agency'.")

        qs = model_class.objects.filter(Q(deleted=False) | Q(deleted__isnull=True))
        if com_key:
            qs = qs.filter(com_key=com_key)
        qs = cls._apply_date_filters(qs, 'q_date', from_date, to_date)

        total_offers = qs.count()

        # This month offers
        now = timezone.now()
        this_month_qs = model_class.objects.filter(
            Q(deleted=False) | Q(deleted__isnull=True),
            q_date__year=now.year,
            q_date__month=now.month
        )
        if com_key:
            this_month_qs = this_month_qs.filter(com_key=com_key)
        this_month_offers = this_month_qs.count()

        # Unique customers
        total_customers = qs.filter(q_customer_id__isnull=False).values('q_customer_id').distinct().count()

        # Top customer by quotation volume
        top_cust_qs = qs.filter(
            q_customer_id__isnull=False
        ).values(
            'q_customer_id__com_displayname',
            'q_customer_id__com_name',
            'q_customer_id__company_id'
        ).annotate(
            volume=Sum('q_total_value'),
            offer_count=Count('id')
        ).order_by(F('volume').desc(nulls_last=True), '-offer_count').first()

        if top_cust_qs:
            com_name = (top_cust_qs.get('q_customer_id__com_name') or '').strip()
            display_name = (top_cust_qs.get('q_customer_id__com_displayname') or '').strip()
            company_id = (top_cust_qs.get('q_customer_id__company_id') or '').strip()
            top_customer_name = com_name or display_name or company_id or "-"
        else:
            top_customer_name = "-"

        cards = [
            {
                "key": "total_offers",
                "title": "Total Offer",
                "label": "Total Offer",
                "value": str(total_offers),
                "raw_value": total_offers,
                "subtext": "All Active Offers"
            },
            {
                "key": "this_month_offers",
                "title": "This Month Offer",
                "label": "This Month Offer",
                "value": str(this_month_offers),
                "raw_value": this_month_offers,
                "subtext": "Quoted This Month"
            },
            {
                "key": "total_customers",
                "title": "Total Customers",
                "label": "Total Customers",
                "value": str(total_customers),
                "raw_value": total_customers,
                "subtext": "Unique Clients Quoted"
            },
            {
                "key": "top_customer_name",
                "title": "Top Customer Name",
                "label": "Top Customer Name",
                "value": top_customer_name,
                "raw_value": None,
                "subtext": "By Quotation Volume"
            }
        ]

        return {
            "business_type": b_type,
            "total_offers": total_offers,
            "this_month_offers": this_month_offers,
            "total_customers": total_customers,
            "top_customer_name": top_customer_name,
            "cards": cards
        }


class SupplierOfferKPIService(BaseKPIService):
    """
    Service to calculate Supplier Offer KPI Metrics for Agency (TblOffersMaster).
    Cards:
      1. Total Offers (total_offers)
      2. This Month Offers (this_month_offers)
      3. Total Suppliers (total_suppliers)
      4. Top Supplier Name (top_supplier_name)
    """

    @classmethod
    def get_supplier_offer_kpis(cls, business_type: str, com_key=None, from_date=None, to_date=None) -> dict:
        b_type = (business_type or '').strip().lower()
        if b_type == 'agency':
            from agencyapp.models import TblOffersMaster
            model_class = TblOffersMaster
        else:
            raise ValueError(f"Invalid business_type '{business_type}'. Allowed values: 'agency'.")

        qs = model_class.objects.filter(Q(deleted=False) | Q(deleted__isnull=True))
        if com_key:
            qs = qs.filter(com_key=com_key)
        qs = cls._apply_date_filters(qs, 'offer_date', from_date, to_date)

        total_offers = qs.count()

        # This month offers
        now = timezone.now()
        start_of_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        this_month_qs = model_class.objects.filter(
            Q(deleted=False) | Q(deleted__isnull=True),
            offer_date__gte=start_of_month
        )
        if com_key:
            this_month_qs = this_month_qs.filter(com_key=com_key)
        this_month_offers = this_month_qs.count()

        # Unique suppliers (com_id)
        total_suppliers = qs.filter(com_id__isnull=False).values('com_id').distinct().count()

        # Top supplier by offer quotation volume / value
        details_rel = 'OFFER_ID_inTblOffersMaster'

        top_supp_qs = qs.filter(
            com_id__isnull=False
        ).values(
            'com_id__com_displayname',
            'com_id__com_name',
            'com_id__company_id'
        ).annotate(
            volume=Sum(F(f"{details_rel}__quantity") * F(f"{details_rel}__price"), output_field=FloatField()),
            offer_count=Count('id', distinct=True)
        ).order_by(F('volume').desc(nulls_last=True), '-offer_count').first()

        if top_supp_qs:
            com_name = (top_supp_qs.get('com_id__com_name') or '').strip()
            display_name = (top_supp_qs.get('com_id__com_displayname') or '').strip()
            company_id = (top_supp_qs.get('com_id__company_id') or '').strip()
            top_supplier_name = com_name or display_name or company_id or "-"
        else:
            top_supplier_name = "-"

        cards = [
            {
                "key": "total_offers",
                "title": "Total Offer",
                "label": "Total Offer",
                "value": str(total_offers),
                "raw_value": total_offers,
                "subtext": "All Active Offers"
            },
            {
                "key": "this_month_offers",
                "title": "This Month Offer",
                "label": "This Month Offer",
                "value": str(this_month_offers),
                "raw_value": this_month_offers,
                "subtext": "Received This Month"
            },
            {
                "key": "total_suppliers",
                "title": "Total Suppliers",
                "label": "Total Suppliers",
                "value": str(total_suppliers),
                "raw_value": total_suppliers,
                "subtext": "Unique Vendors"
            },
            {
                "key": "top_supplier_name",
                "title": "Top Supplier Name",
                "label": "Top Supplier Name",
                "value": top_supplier_name,
                "raw_value": None,
                "subtext": "Based On Quotations"
            }
        ]

        return {
            "business_type": b_type,
            "total_offers": total_offers,
            "this_month_offers": this_month_offers,
            "total_suppliers": total_suppliers,
            "top_supplier_name": top_supplier_name,
            "cards": cards
        }


class ScheduleKPIService(BaseKPIService):
    """
    Service to calculate Schedule KPI Metrics:
      1. Total Schedule (total_schedules)
      2. Dispatched Count (dispatched_count)
      3. Pending Shipment (pending_shipment)
      4. Pending Schedule (pending_schedule - where order is found but no schedule is created)
    """

    @classmethod
    def get_schedule_kpis(cls, business_type: str, com_key=None, from_date=None, to_date=None) -> dict:
        b_type = (business_type or '').strip().lower()
        if b_type == 'agency':
            return cls._calculate_agency_schedule(com_key, from_date, to_date)
        else:
            raise ValueError(f"Invalid business_type '{business_type}'. Allowed: 'agency'.")

    @classmethod
    def _calculate_agency_schedule(cls, com_key, from_date, to_date):
        from agencyapp.models import TblSchedule, TblShipmentHeader, TblMasterOrder

        qs = TblSchedule.objects.filter(Q(deleted=False) | Q(deleted__isnull=True))
        if com_key:
            qs = qs.filter(com_key=com_key)
        qs = cls._apply_date_filters(qs, 'sh_date', from_date, to_date)

        # Count distinct schedules by sh_code so 1 schedule = 1 count (matching grouped list view)
        distinct_qs = qs.exclude(sh_code__isnull=True).exclude(sh_code='')
        total_schedules = distinct_qs.values('sh_code').distinct().count()

        active_shipments = TblShipmentHeader.objects.filter(Q(deleted=False) | Q(deleted__isnull=True))
        if com_key:
            active_shipments = active_shipments.filter(com_key=com_key)

        dispatched_qs = distinct_qs.filter(
            Q(shipments__in=active_shipments) |
            Q(sh_status=True)
        )
        dispatched_count = dispatched_qs.values('sh_code').distinct().count()
        pending_shipment = max(0, total_schedules - dispatched_count)

        order_qs = TblMasterOrder.objects.filter(Q(deleted=False) | Q(deleted__isnull=True))
        if com_key:
            order_qs = order_qs.filter(com_key=com_key)

        scheduled_order_ids = TblSchedule.objects.filter(
            Q(deleted=False) | Q(deleted__isnull=True),
            sh_order_id__isnull=False
        ).values_list('sh_order_id_id', flat=True)

        pending_schedule = order_qs.exclude(id__in=scheduled_order_ids).count()

        return cls._format_response("agency", total_schedules, dispatched_count, pending_shipment, pending_schedule)

    @classmethod
    def _format_response(cls, b_type, total, dispatched, pending_ship, pending_sch):
        cards = [
            {"key": "total_schedules", "title": "Total Schedule", "label": "Total Schedule", "value": str(total), "raw_value": total, "subtext": "All Active Schedules"},
            {"key": "dispatched_count", "title": "Dispatched Count", "label": "Dispatched", "value": str(dispatched), "raw_value": dispatched, "subtext": "Linked to Shipments"},
            {"key": "pending_shipment", "title": "Pending Shipment", "label": "Pending Shipment", "value": str(pending_ship), "raw_value": pending_ship, "subtext": "Awaiting Shipment"},
            {"key": "pending_schedule", "title": "Pending Schedule", "label": "Pending Schedule", "value": str(pending_sch), "raw_value": pending_sch, "subtext": "Orders Without Schedule"}
        ]
        return {
            "business_type": b_type,
            "total_schedules": total,
            "dispatched_count": dispatched,
            "dispatched": dispatched,
            "pending_shipment": pending_ship,
            "pending_schedule": pending_sch,
            "cards": cards
        }


class ShipmentKPIService(BaseKPIService):
    """
    Service to calculate Shipment KPI Metrics:
      1. Total Shipments (total_shipments)
      2. Shipment Created But No Invoice Created Yet (pending_invoice)
      3. Most Used Mother Vessel (most_used_mother_vessel)
      4. Total Mother Vessel Count (total_mother_vessels)
    """

    @classmethod
    def get_shipment_kpis(cls, business_type: str, com_key=None, from_date=None, to_date=None) -> dict:
        b_type = (business_type or '').strip().lower()
        if b_type == 'agency':
            from agencyapp.models import TblShipmentHeader
            qs = TblShipmentHeader.objects.filter(Q(deleted=False) | Q(deleted__isnull=True))
            if com_key:
                qs = qs.filter(com_key=com_key)
            qs = cls._apply_date_filters(qs, 's_bl_date', from_date, to_date)
            total = qs.count()
            pending_inv = qs.filter(Q(s_inv_no__isnull=True) | Q(s_inv_no='')).count()

            top_vessel_qs = qs.exclude(s_mother_vessel__isnull=True).exclude(s_mother_vessel='').values('s_mother_vessel').annotate(cnt=Count('id')).order_by('-cnt').first()
            top_vessel = top_vessel_qs.get('s_mother_vessel') if top_vessel_qs else "-"
            vessel_cnt = qs.exclude(s_mother_vessel__isnull=True).exclude(s_mother_vessel='').values('s_mother_vessel').distinct().count()
        else:
            raise ValueError(f"Invalid business_type '{business_type}'. Allowed: 'agency'.")

        cards = [
            {"key": "total_shipments", "title": "Total Shipments", "value": str(total), "raw_value": total, "subtext": "All Active Shipments"},
            {"key": "pending_invoice", "title": "Pending Invoice", "value": str(pending_inv), "raw_value": pending_inv, "subtext": "Shipment Created, No Invoice"},
            {"key": "most_used_mother_vessel", "title": "Most Used Mother Vessel", "value": top_vessel, "raw_value": None, "subtext": "Top Carrier / Vessel"},
            {"key": "total_mother_vessels", "title": "Total Mother Vessels", "value": str(vessel_cnt), "raw_value": vessel_cnt, "subtext": "Unique Vessels Count"}
        ]

        return {
            "business_type": b_type,
            "total_shipments": total,
            "pending_invoice": pending_inv,
            "most_used_mother_vessel": top_vessel,
            "total_mother_vessels": vessel_cnt,
            "cards": cards
        }


class DebitNoteKPIService(BaseKPIService):
    """
    Service to calculate Debit Note KPI Metrics:
      1. Total Debit Note (total_debit_notes)
      2. Received Count (received_count)
      3. Pending Count (pending_count)
      4. Top Supplier Name (top_supplier_name - based on created debit note count)
    """

    @classmethod
    def get_debit_note_kpis(cls, business_type: str, com_key=None, from_date=None, to_date=None) -> dict:
        b_type = (business_type or '').strip().lower()
        if b_type == 'agency':
            from agencyapp.models import TblGeneratedebitnote
            qs = TblGeneratedebitnote.objects.filter(Q(deleted=False) | Q(deleted__isnull=True))
            if com_key:
                qs = qs.filter(com_key=com_key)
            qs = cls._apply_date_filters(qs, 'created_date', from_date, to_date)
            total = qs.count()
            received = qs.filter(dn_status=1).count()
            pending = max(0, total - received)

            top_supp = qs.filter(dn_shipment_id__s_supplier_id__isnull=False).values(
                'dn_shipment_id__s_supplier_id__com_displayname',
                'dn_shipment_id__s_supplier_id__com_name'
            ).annotate(cnt=Count('id')).order_by('-cnt').first()

            top_supp_name = top_supp.get('dn_shipment_id__s_supplier_id__com_displayname') or top_supp.get('dn_shipment_id__s_supplier_id__com_name') if top_supp else "-"
        else:
            raise ValueError(f"Invalid business_type '{business_type}'. Allowed: 'agency'.")

        cards = [
            {"key": "total_debit_notes", "title": "Total Debit Note", "value": str(total), "raw_value": total, "subtext": "All Active Debit Notes"},
            {"key": "received_count", "title": "Received Count", "value": str(received), "raw_value": received, "subtext": "Processed / Received"},
            {"key": "pending_count", "title": "Pending", "value": str(pending), "raw_value": pending, "subtext": "Awaiting Settlement"},
            {"key": "top_supplier_name", "title": "Top Supplier Name", "value": top_supp_name, "raw_value": None, "subtext": "Based On Created Count"}
        ]

        return {
            "business_type": b_type,
            "total_debit_notes": total,
            "received_count": received,
            "pending_count": pending,
            "top_supplier_name": top_supp_name,
            "cards": cards
        }


class PaymentKPIService(BaseKPIService):
    """
    Service to calculate Payment KPI Metrics:
      1. Total Payment Count (total_payments)
      2. Total Amount Received (total_amount_received) - dynamically converted as per requested currency
      3. Unique Customer Count (unique_customers)
      4. Top Customer Who Paid Most (top_paying_customer)
    """

    @classmethod
    def get_payment_kpis(cls, business_type: str, currency=None, com_key=None, from_date=None, to_date=None) -> dict:
        b_type = (business_type or '').strip().lower()

        rates, codes, symbols = CurrencyHelper.get_currency_maps()
        target_code, target_rate, target_symbol = CurrencyHelper.resolve_target_currency(currency, rates, codes, symbols)

        if b_type == 'agency':
            from agencyapp.models import TblCommissionrecieve
            qs = TblCommissionrecieve.objects.filter(Q(deleted=False) | Q(deleted__isnull=True))
            if com_key:
                qs = qs.filter(com_key=com_key)
            qs = cls._apply_date_filters(qs, 'cr_date', from_date, to_date)

            total_payments = qs.count()
            unique_customers = qs.filter(cr_shipment_id__s_cust_sup__isnull=False).values('cr_shipment_id__s_cust_sup').distinct().count()

            curr_totals = qs.values('cr_shipment_id__s_schedules__sh_order_id__so_cus_currency').annotate(tot=Sum('cr_commission_recieved'))
            tot_amt = 0.0
            for row in curr_totals:
                c_id = row['cr_shipment_id__s_schedules__sh_order_id__so_cus_currency'] or 3
                raw = float(row['tot'] or 0.0)
                r = rates.get(c_id, rates.get(str(c_id), 1.0))
                tot_amt += (raw * r) / target_rate if target_rate > 0 else (raw * r)

            top_cust = qs.filter(cr_shipment_id__s_cust_sup__isnull=False).values(
                'cr_shipment_id__s_cust_sup__com_name',
                'cr_shipment_id__s_cust_sup__com_displayname'
            ).annotate(paid=Sum('cr_commission_recieved')).order_by('-paid').first()

            top_paying = top_cust.get('cr_shipment_id__s_cust_sup__com_name') or top_cust.get('cr_shipment_id__s_cust_sup__com_displayname') if top_cust else "-"
        else:
            raise ValueError(f"Invalid business_type '{business_type}'. Allowed: 'agency'.")

        formatted_amt = CurrencyHelper.format_amount(round(tot_amt, 2), target_symbol)
        compact_amt = CurrencyHelper.format_compact_amount(round(tot_amt, 2), target_symbol)

        cards = [
            {"key": "total_payments", "title": "Total Payment Count", "label": "Total Payment Count", "value": str(total_payments), "raw_value": total_payments, "subtext": "Processed Transactions"},
            {"key": "total_amount_received", "title": "Total Amount Received", "label": "Total Amount Received", "value": formatted_amt, "compact_value": compact_amt, "raw_value": round(tot_amt, 2), "subtext": f"In {target_code}"},
            {"key": "unique_customers", "title": "Unique Customer Count", "label": "Unique Customer Count", "value": str(unique_customers), "raw_value": unique_customers, "subtext": "Paying Accounts"},
            {"key": "top_paying_customer", "title": "Top Customer Paid Most", "label": "Top Customer Paid Most", "value": top_paying, "raw_value": None, "subtext": "By Total Remitted"}
        ]

        return {
            "business_type": b_type,
            "currency": target_code,
            "currency_symbol": target_symbol,
            "total_payments": total_payments,
            "total_amount_received": formatted_amt,
            "total_amount_received_raw": round(tot_amt, 2),
            "unique_customers": unique_customers,
            "top_paying_customer": top_paying,
            "cards": cards
        }


class InvoiceKPIService(BaseKPIService):
    """
    Service to calculate Customer Invoice KPI Metrics for Agency:
      - Agency: TblCommissionrecieve

    Cards (as per UI specification):
      1. Total Invoices (total_invoices) -> "REGISTERED CUSTOMER INVOICES"
      2. Revenue Pipeline (revenue_pipeline) -> "TOTAL INVOICED REVENUE" (dynamically converted by requested currency)
      3. Pending Invoices (pending_invoices) -> "AWAITING PAYMENT / APPROVAL"
      4. Active Customers (active_customers) -> "CUSTOMERS INVOICED"
    """

    @classmethod
    def get_invoice_kpis(cls, business_type: str, currency=None, com_key=None, from_date=None, to_date=None) -> dict:
        b_type = (business_type or '').strip().lower()

        rates, codes, symbols = CurrencyHelper.get_currency_maps()
        target_code, target_rate, target_symbol = CurrencyHelper.resolve_target_currency(currency, rates, codes, symbols)

        if b_type == 'agency':
            from agencyapp.models import TblCommissionrecieve
            qs = TblCommissionrecieve.objects.filter(Q(deleted=False) | Q(deleted__isnull=True))
            if com_key:
                qs = qs.filter(com_key=com_key)
            qs = cls._apply_date_filters(qs, 'cr_date', from_date, to_date)

            total_invoices = qs.count()
            active_customers = qs.filter(cr_shipment_id__s_cust_sup__isnull=False).values('cr_shipment_id__s_cust_sup').distinct().count()
            pending_invoices = qs.filter(
                Q(cr_commission_recieved__isnull=True) | Q(cr_commission_recieved=0)
            ).count()

            curr_totals = qs.values('cr_shipment_id__s_order_id__so_cus_currency').annotate(tot=Sum('cr_commission_recieved'))
            total_rev = 0.0
            for row in curr_totals:
                c_id = row['cr_shipment_id__s_order_id__so_cus_currency'] or 3
                raw = float(row['tot'] or 0.0)
                r = rates.get(c_id, rates.get(str(c_id), 1.0))
                total_rev += (raw * r) / target_rate if target_rate > 0 else (raw * r)
        else:
            raise ValueError(f"Invalid business_type '{business_type}'. Allowed: 'agency'.")

        formatted_rev = CurrencyHelper.format_amount(round(total_rev, 2), target_symbol)
        compact_rev = CurrencyHelper.format_compact_amount(round(total_rev, 2), target_symbol)

        cards = [
            {
                "key": "total_invoices",
                "title": "Total Invoices",
                "label": "Total Invoices",
                "value": str(total_invoices),
                "raw_value": total_invoices,
                "subtext": "REGISTERED CUSTOMER INVOICES"
            },
            {
                "key": "revenue_pipeline",
                "title": "Revenue Pipeline",
                "label": "Revenue Pipeline",
                "value": compact_rev,
                "compact_value": compact_rev,
                "formatted_value": formatted_rev,
                "raw_value": round(total_rev, 2),
                "subtext": "TOTAL INVOICED REVENUE"
            },
            {
                "key": "pending_invoices",
                "title": "Pending Invoices",
                "label": "Pending Invoices",
                "value": str(pending_invoices),
                "raw_value": pending_invoices,
                "subtext": "AWAITING PAYMENT / APPROVAL"
            },
            {
                "key": "active_customers",
                "title": "Active Customers",
                "label": "Active Customers",
                "value": str(active_customers),
                "raw_value": active_customers,
                "subtext": "CUSTOMERS INVOICED"
            }
        ]

        return {
            "business_type": b_type,
            "currency": target_code,
            "currency_symbol": target_symbol,
            "total_invoices": total_invoices,
            "revenue_pipeline": compact_rev,
            "revenue_pipeline_raw": round(total_rev, 2),
            "revenue_pipeline_formatted": formatted_rev,
            "pending_invoices": pending_invoices,
            "active_customers": active_customers,
            "cards": cards
        }


class StoreRfqKPIService(BaseKPIService):
    """
    Service to calculate RFQ KPI Metrics (Agency Domain):
      1. TOTAL AGENCY RFQS (total_rfqs) -> RECORDS GENERATED
      2. SUPPLIERS CONTACTED (suppliers_contacted) -> 1 RECORD / SUPPLIER
      3. AGENCY ENQUIRIES (store_enquiries) -> SOURCE ENQUIRIES
      4. MAILS DISPATCHED (mails_dispatched) -> SUPPLIER NOTIFICATIONS
    """

    @classmethod
    def get_rfq_kpis(cls, business_type: str = 'agency', com_key=None, from_date=None, to_date=None) -> dict:
        b_type = (business_type or 'agency').strip().lower()
        if b_type != 'agency':
            raise ValueError(f"Invalid business_type '{business_type}'. Allowed: 'agency'.")

        from agencyapp.models import TblRfqAgency
        qs = TblRfqAgency.objects.filter(Q(deleted=False) | Q(deleted__isnull=True), deleted_date__isnull=True)

        if com_key:
            qs = qs.filter(com_key=com_key)

        qs = cls._apply_date_filters(qs, 'rfq_date', from_date, to_date)

        # 1. TOTAL RFQS
        total_rfqs = qs.count()

        # 2. SUPPLIERS CONTACTED
        single_suppliers = set(qs.filter(supplier_id__isnull=False).values_list('supplier_id', flat=True))
        suppliers_contacted = len(single_suppliers)

        if suppliers_contacted > 0:
            ratio = round(total_rfqs / suppliers_contacted, 1)
            ratio_str = f"{int(ratio)}" if ratio.is_integer() else f"{ratio}"
            subtext_suppliers = f"{ratio_str} RECORD / SUPPLIER"
        else:
            subtext_suppliers = "1 RECORD / SUPPLIER"

        # 3. SOURCE ENQUIRIES
        store_enquiries = qs.filter(enquiry_id__isnull=False).values('enquiry_id').distinct().count()

        # 4. MAILS DISPATCHED (Supplier Notifications)
        mails_dispatched = qs.filter(Q(is_mail_sent=True) | Q(status__iexact='Sent')).count()

        title_prefix = "AGENCY "
        cards = [
            {
                "key": "total_rfqs",
                "title": f"TOTAL {title_prefix}RFQS".strip(),
                "value": str(total_rfqs),
                "raw_value": total_rfqs,
                "subtext": "RECORDS GENERATED"
            },
            {
                "key": "suppliers_contacted",
                "title": "SUPPLIERS CONTACTED",
                "value": str(suppliers_contacted),
                "raw_value": suppliers_contacted,
                "subtext": subtext_suppliers
            },
            {
                "key": "store_enquiries",
                "title": f"{title_prefix}ENQUIRIES".strip(),
                "value": str(store_enquiries),
                "raw_value": store_enquiries,
                "subtext": "SOURCE ENQUIRIES"
            },
            {
                "key": "mails_dispatched",
                "title": "MAILS DISPATCHED",
                "value": str(mails_dispatched),
                "raw_value": mails_dispatched,
                "subtext": "SUPPLIER NOTIFICATIONS"
            }
        ]

        return {
            "business_type": b_type,
            "total_rfqs": total_rfqs,
            "suppliers_contacted": suppliers_contacted,
            "store_enquiries": store_enquiries,
            "mails_dispatched": mails_dispatched,
            "cards": cards
        }


