from rest_framework import serializers


class ExecutiveDashboardFilterRequestSerializer(serializers.Serializer):
    business_type = serializers.ChoiceField(
        choices=["agency"],
        default="agency",
        required=False,
        help_text="Business type filter: 'agency' only."
    )
    start_date = serializers.CharField(
        required=False,
        allow_null=True,
        allow_blank=True,
        help_text="Start date filter in YYYY-MM-DD format."
    )
    end_date = serializers.CharField(
        required=False,
        allow_null=True,
        allow_blank=True,
        help_text="End date filter in YYYY-MM-DD format."
    )
    company_id = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    agency_id = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    currency = serializers.CharField(
        default="EUR",
        required=False,
        allow_blank=True,
        help_text="Target currency code or ID from TblCurrencyMaster (e.g. 'EUR', 'USD', 'INR', 'GBP')."
    )
    country_code = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    customer_id = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    supplier_id = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    salesman_id = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    brand_id = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    category_id = serializers.CharField(required=False, allow_null=True, allow_blank=True)


class ExecutiveDashboardBaseResponseSerializer(serializers.Serializer):
    status = serializers.CharField(default="success")
    data = serializers.JSONField()
