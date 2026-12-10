from rest_framework import serializers

class OpenOrderStatusReportRequestSerializer(serializers.Serializer):
    duration = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    from_date = serializers.DateField(required=False, allow_null=True)
    to_date = serializers.DateField(required=False, allow_null=True)
    start_date = serializers.DateField(required=False, allow_null=True)
    end_date = serializers.DateField(required=False, allow_null=True)
    business_type = serializers.CharField(required=False, allow_null=True, allow_blank=True, default="agency")
    
    customer_id = serializers.IntegerField(required=False, allow_null=True)
    customer_name = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    
    supplier_id = serializers.IntegerField(required=False, allow_null=True)
    supplier_name = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    
    order_status = serializers.CharField(required=False, allow_null=True, allow_blank=True, default="OPEN")

    page = serializers.IntegerField(required=False, allow_null=True, default=1, min_value=1)
    page_size = serializers.IntegerField(required=False, allow_null=True, default=10, min_value=0)

class OpenOrderStatusSummarySerializer(serializers.Serializer):
    total_records = serializers.IntegerField()
    total_product_quantity = serializers.FloatField()
    total_scheduled_quantity = serializers.FloatField()
    total_shipment_quantity = serializers.FloatField()
    total_balance_quantity = serializers.FloatField()
    business_type = serializers.CharField()

class PaginationMetaSerializer(serializers.Serializer):
    total_records = serializers.IntegerField()
    page = serializers.IntegerField()
    page_size = serializers.IntegerField()
    total_pages = serializers.IntegerField()
    has_next = serializers.BooleanField()
    has_previous = serializers.BooleanField()

class OpenOrderStatusReportResponseSerializer(serializers.Serializer):
    success = serializers.BooleanField(default=True)
    message = serializers.CharField()
    summary = OpenOrderStatusSummarySerializer()
    pagination = PaginationMetaSerializer(required=False)
    data = serializers.ListField()
