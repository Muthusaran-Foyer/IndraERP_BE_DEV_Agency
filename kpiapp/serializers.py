from rest_framework import serializers


class BaseKPIRequestSerializer(serializers.Serializer):
    business_type = serializers.ChoiceField(
        choices=['agency'],
        required=True,
        help_text="Business domain type: 'agency'"
    )
    com_key = serializers.DecimalField(
        max_digits=18,
        decimal_places=0,
        required=False,
        allow_null=True,
        help_text="Optional company key filter"
    )
    from_date = serializers.DateField(
        required=False,
        allow_null=True,
        help_text="Optional start date filter (YYYY-MM-DD)"
    )
    to_date = serializers.DateField(
        required=False,
        allow_null=True,
        help_text="Optional end date filter (YYYY-MM-DD)"
    )


class EnquiryKPIRequestSerializer(BaseKPIRequestSerializer):
    pass


class CustomerOrderKPIRequestSerializer(BaseKPIRequestSerializer):
    currency = serializers.CharField(
        required=False,
        allow_blank=True,
        allow_null=True,
        help_text="Target currency code (e.g. 'USD', 'EUR', 'INR', 'GBP') or currency ID"
    )
    currency_type = serializers.CharField(
        required=False,
        allow_blank=True,
        allow_null=True,
        help_text="Alias for currency"
    )


class OfferKPIRequestSerializer(BaseKPIRequestSerializer):
    pass


class ScheduleKPIRequestSerializer(BaseKPIRequestSerializer):
    pass


class ShipmentKPIRequestSerializer(BaseKPIRequestSerializer):
    pass


class DebitNoteKPIRequestSerializer(BaseKPIRequestSerializer):
    pass


class PaymentKPIRequestSerializer(BaseKPIRequestSerializer):
    currency = serializers.CharField(
        required=False,
        default='INR',
        help_text="Target currency code: 'INR', 'USD', 'EUR', 'EURO', 'GBP' or ID '1', '2', '3', '4'"
    )


class InvoiceKPIRequestSerializer(BaseKPIRequestSerializer):
    currency = serializers.CharField(
        required=False,
        default='INR',
        help_text="Target currency code: 'INR', 'USD', 'EUR', 'EURO', 'GBP' or ID '1', '2', '3', '4'"
    )


class StoreRfqKPIRequestSerializer(BaseKPIRequestSerializer):
    business_type = serializers.ChoiceField(
        choices=['agency'],
        required=False,
        default='agency',
        help_text="Business domain type (default: 'agency')"
    )


class KPICardItemSerializer(serializers.Serializer):
    key = serializers.CharField(help_text="Unique metric key identifier")
    title = serializers.CharField(help_text="Display label for the KPI card")
    label = serializers.CharField(required=False, allow_null=True, help_text="Alternative label identifier")
    value = serializers.CharField(help_text="Formatted display value")
    raw_value = serializers.DecimalField(max_digits=18, decimal_places=2, required=False, allow_null=True, help_text="Numeric value")
    subtext = serializers.CharField(help_text="Secondary descriptive text")
    converted_count = serializers.IntegerField(required=False, help_text="Count of converted records if applicable")
    percentage = serializers.FloatField(required=False, help_text="Percentage value if applicable")


class EnquiryKPIResponseSerializer(serializers.Serializer):
    business_type = serializers.CharField(help_text="The queried business type: agency")
    total_enquiries = serializers.IntegerField(help_text="Total active enquiry count")
    converted_to_offer = serializers.IntegerField(help_text="Number of enquiries converted to customer offer")
    pending_enquiries = serializers.IntegerField(help_text="Pending enquiry replies awaiting customer offer")
    success_rate = serializers.FloatField(help_text="Offer conversion success rate as numeric percentage")
    success_rate_percentage = serializers.CharField(help_text="Offer conversion success rate formatted with % symbol")
    this_month_enquiries = serializers.IntegerField(help_text="Number of enquiries received during the current month")
    cards = KPICardItemSerializer(many=True, help_text="Array of 4 formatted KPI cards for UI rendering")


class CustomerOrderKPIResponseSerializer(serializers.Serializer):
    business_type = serializers.CharField(help_text="The queried business type: agency")
    currency = serializers.CharField(help_text="Currency code used for totals")
    currency_symbol = serializers.CharField(help_text="Currency symbol used for formatting")
    total_orders = serializers.IntegerField(help_text="Total active customer order count")
    unique_customers = serializers.IntegerField(help_text="Number of distinct customers who placed orders")
    total_order_value = serializers.CharField(help_text="Total monetary order value formatted in target currency")
    total_order_value_raw = serializers.FloatField(help_text="Numeric total order value in target currency")
    this_month_orders = serializers.IntegerField(help_text="Number of orders placed in the current month")
    cards = KPICardItemSerializer(many=True, help_text="Array of 4 formatted KPI cards for UI rendering")


class CustomerOfferKPIResponseSerializer(serializers.Serializer):
    business_type = serializers.CharField(help_text="The queried business type: agency")
    total_offers = serializers.IntegerField(help_text="Total customer offers / quotations count")
    this_month_offers = serializers.IntegerField(help_text="Number of customer offers created during the current month")
    total_customers = serializers.IntegerField(help_text="Number of distinct customers quoted")
    top_customer_name = serializers.CharField(help_text="Top customer name by offer volume")
    cards = KPICardItemSerializer(many=True, help_text="Array of 4 formatted KPI cards for UI rendering")


class SupplierOfferKPIResponseSerializer(serializers.Serializer):
    business_type = serializers.CharField(help_text="The queried business type: agency")
    total_offers = serializers.IntegerField(help_text="Total supplier offers count")
    this_month_offers = serializers.IntegerField(help_text="Number of supplier offers received during the current month")
    total_suppliers = serializers.IntegerField(help_text="Number of distinct suppliers who submitted offers")
    top_supplier_name = serializers.CharField(help_text="Top supplier name by offer volume")
    cards = KPICardItemSerializer(many=True, help_text="Array of 4 formatted KPI cards for UI rendering")


class ScheduleKPIResponseSerializer(serializers.Serializer):
    business_type = serializers.CharField()
    total_schedules = serializers.IntegerField()
    dispatched_count = serializers.IntegerField()
    dispatched = serializers.IntegerField(required=False)
    pending_shipment = serializers.IntegerField()
    pending_schedule = serializers.IntegerField()
    cards = KPICardItemSerializer(many=True)


class ShipmentKPIResponseSerializer(serializers.Serializer):
    business_type = serializers.CharField()
    total_shipments = serializers.IntegerField()
    pending_invoice = serializers.IntegerField()
    most_used_mother_vessel = serializers.CharField()
    total_mother_vessels = serializers.IntegerField()
    cards = KPICardItemSerializer(many=True)


class DebitNoteKPIResponseSerializer(serializers.Serializer):
    business_type = serializers.CharField()
    total_debit_notes = serializers.IntegerField()
    received_count = serializers.IntegerField()
    pending_count = serializers.IntegerField()
    top_supplier_name = serializers.CharField()
    cards = KPICardItemSerializer(many=True)


class PaymentKPIResponseSerializer(serializers.Serializer):
    business_type = serializers.CharField()
    currency = serializers.CharField(required=False)
    currency_symbol = serializers.CharField(required=False)
    total_payments = serializers.IntegerField()
    total_amount_received = serializers.CharField()
    total_amount_received_raw = serializers.FloatField()
    unique_customers = serializers.IntegerField()
    top_paying_customer = serializers.CharField()
    cards = KPICardItemSerializer(many=True)


class InvoiceKPIResponseSerializer(serializers.Serializer):
    business_type = serializers.CharField()
    currency = serializers.CharField(required=False)
    currency_symbol = serializers.CharField(required=False)
    total_invoices = serializers.IntegerField()
    revenue_pipeline = serializers.CharField()
    revenue_pipeline_raw = serializers.FloatField(required=False)
    revenue_pipeline_formatted = serializers.CharField(required=False)
    pending_invoices = serializers.IntegerField()
    active_customers = serializers.IntegerField()
    cards = KPICardItemSerializer(many=True)


class StoreRfqKPIResponseSerializer(serializers.Serializer):
    business_type = serializers.CharField(help_text="Domain type: agency")
    total_rfqs = serializers.IntegerField(help_text="TOTAL RFQS (Records Generated)")
    suppliers_contacted = serializers.IntegerField(help_text="SUPPLIERS CONTACTED")
    store_enquiries = serializers.IntegerField(help_text="SOURCE ENQUIRIES")
    mails_dispatched = serializers.IntegerField(help_text="MAILS DISPATCHED (Supplier Notifications)")
    cards = KPICardItemSerializer(many=True, help_text="4 standard KPI cards")


