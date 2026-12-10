from rest_framework import serializers

class ShipmentDetailsRequestSerializer(serializers.Serializer):
    order_type = serializers.CharField(
        required=False,
        allow_null=True,
        allow_blank=True,
        default=1,
        help_text="1 -> Agency (default: 1)"
    )
    salesperson = serializers.CharField(
        required=False,
        allow_null=True,
        allow_blank=True,
        default=None,
        help_text="Optional ID of Salesperson (User)"
    )
    customer = serializers.CharField(
        required=False,
        allow_null=True,
        allow_blank=True,
        default=None,
        help_text="Optional ID of Customer"
    )
    supplier = serializers.CharField(
        required=False,
        allow_null=True,
        allow_blank=True,
        default=None,
        help_text="Optional ID of Supplier"
    )
    product = serializers.CharField(
        required=False,
        allow_null=True,
        allow_blank=True,
        default=None,
        help_text="Optional ID of Product"
    )
    duration = serializers.CharField(
        required=False,
        allow_null=True,
        allow_blank=True,
        default=None,
        help_text="Duration preset (all, this month, last month, last 3 months, last 6 months, last 9 months, last 1 year, custom date or 0..7)"
    )
    from_date = serializers.CharField(
        required=False,
        allow_null=True,
        allow_blank=True,
        default=None,
        help_text="Format: YYYY-MM-DD"
    )
    to_date = serializers.CharField(
        required=False,
        allow_null=True,
        allow_blank=True,
        default=None,
        help_text="Format: YYYY-MM-DD"
    )
    start_date = serializers.CharField(
        required=False,
        allow_null=True,
        allow_blank=True,
        default=None,
        help_text="Alias for from_date"
    )
    end_date = serializers.CharField(
        required=False,
        allow_null=True,
        allow_blank=True,
        default=None,
        help_text="Alias for to_date"
    )
    page = serializers.IntegerField(
        required=False,
        default=1,
        min_value=1,
        help_text="Page number for pagination"
    )
    page_size = serializers.IntegerField(
        required=False,
        default=100,
        min_value=1,
        help_text="Number of records per page"
    )

    def _sanitize_int(self, val):
        if val in (None, "") or str(val).strip().lower() in ("null", "undefined", "none", "all", "0", "nan", "select", ""):
            return None
        try:
            return int(val)
        except (ValueError, TypeError):
            return None

    def validate(self, attrs):
        order_type = self._sanitize_int(attrs.get('order_type'))
        attrs['order_type'] = 1 if order_type is None else order_type
        attrs['salesperson'] = self._sanitize_int(attrs.get('salesperson'))
        attrs['customer'] = self._sanitize_int(attrs.get('customer'))
        attrs['supplier'] = self._sanitize_int(attrs.get('supplier'))
        attrs['product'] = self._sanitize_int(attrs.get('product'))

        from_date = attrs.get('from_date') or attrs.get('start_date')
        to_date = attrs.get('to_date') or attrs.get('end_date')

        if from_date in ("null", "undefined", "none", ""):
            from_date = None
        if to_date in ("null", "undefined", "none", ""):
            to_date = None

        attrs['from_date'] = from_date
        attrs['to_date'] = to_date

        duration = attrs.get('duration')
        if duration in ("null", "undefined", "none", ""):
            duration = None
        attrs['duration'] = duration

        return attrs
