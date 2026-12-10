from rest_framework import serializers, status
from rest_framework.views import APIView
from rest_framework.response import Response
from drf_spectacular.utils import extend_schema
from ..services.shipment_report_service import ShipmentReportService, InvalidPayloadError

class ShipmentReportRequestSerializer(serializers.Serializer):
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
    
    sales_person = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    sales_person_id = serializers.IntegerField(required=False, allow_null=True)
    sales_person_name = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    
    product_id = serializers.IntegerField(required=False, allow_null=True)
    product_name = serializers.CharField(required=False, allow_null=True, allow_blank=True)

    page = serializers.IntegerField(required=False, allow_null=True, default=1, min_value=1)
    page_size = serializers.IntegerField(required=False, allow_null=True, default=10, min_value=0)


class ShipmentReportAPIView(APIView):
    """
    API View to generate Shipment Report for Agency business type.
    Payload parameters:
    - duration (Required): e.g. "1" (this month), "2" (last month), "3" (last 3 months), "7" (custom), etc.
    - from_date / start_date & to_date / end_date: YYYY-MM-DD format (required for custom date)
    - business_type (Optional): "agency" (default: "agency")
    - customer_id / customer_name (Optional)
    - supplier_id / supplier_name (Optional)
    - sales_person_id / sales_person_name (Optional)
    - product_id / product_name (Optional)
    """
    authentication_classes = []
    permission_classes = []

    @extend_schema(
        request=ShipmentReportRequestSerializer,
        description="Shipment Report API for Agency business type"
    )
    def get(self, request, *args, **kwargs):
        return self.post(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        try:
            payload = {}
            if isinstance(getattr(request, 'data', None), dict):
                payload.update(request.data)
            params = getattr(request, 'query_params', getattr(request, 'GET', {}))
            for k, v in params.items():
                if k not in payload or payload[k] in (None, ""):
                    payload[k] = v

            serializer = ShipmentReportRequestSerializer(data=payload)
            if not serializer.is_valid():
                return Response(
                    {
                        "success": False,
                        "message": "Validation failed",
                        "errors": serializer.errors
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

            service = ShipmentReportService()
            report_data = service.get_shipment_report(serializer.validated_data)
            return Response(report_data, status=status.HTTP_200_OK)

        except InvalidPayloadError as e:
            return Response(
                {
                    "success": False,
                    "message": str(e)
                },
                status=status.HTTP_400_BAD_REQUEST
            )
        except Exception as ex:
            return Response(
                {
                    "success": False,
                    "message": f"An error occurred while generating shipment report: {str(ex)}"
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
