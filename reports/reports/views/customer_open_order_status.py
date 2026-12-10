from rest_framework import status
from rest_framework.views import APIView
from rest_framework.response import Response
from drf_spectacular.utils import extend_schema
from ..serializers.open_order_status_serializer import (
    OpenOrderStatusReportRequestSerializer,
    OpenOrderStatusReportResponseSerializer
)
from ..services.open_order_status_service import OpenOrderStatusService, InvalidPayloadError

class CustomerOpenOrderStatusReportAPIView(APIView):
    """
    API View to generate Customer Open Order Status Report for Agency business type.
    Payload parameters:
    - duration (Optional): "1" (this month), "2" (last month), "3" (last 3 months), "7" (custom)
    - from_date / start_date & to_date / end_date: YYYY-MM-DD format (required for custom date)
    - customer_id / customer_name (Optional)
    - business_type (Optional): "agency" (default: "agency")
    - order_status (Optional): "OPEN" (default), "CLOSED", or "ALL"
    """
    authentication_classes = []
    permission_classes = []

    @extend_schema(
        request=OpenOrderStatusReportRequestSerializer,
        responses={200: OpenOrderStatusReportResponseSerializer},
        description="Customer Open Order Status Report with Main Summary and Sub Hierarchy (PO -> Schedule -> Shipment -> Invoice -> Payment)"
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

            serializer = OpenOrderStatusReportRequestSerializer(data=payload)
            if not serializer.is_valid():
                return Response(
                    {
                        "success": False,
                        "message": "Validation failed",
                        "errors": serializer.errors
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

            service = OpenOrderStatusService()
            report_data = service.get_open_order_status_report(
                serializer.validated_data,
                report_perspective="customer"
            )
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
                    "message": f"An error occurred while generating customer open order status report: {str(ex)}"
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
