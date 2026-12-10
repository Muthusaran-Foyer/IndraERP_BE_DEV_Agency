import logging
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework_simplejwt.authentication import JWTAuthentication
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes

from ..serializers.shipment_details import ShipmentDetailsRequestSerializer
from ..services.shipment_details_service import ShipmentDetailsService, NoDataFoundError

logger = logging.getLogger(__name__)

class ShipmentDetailsReportView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(name='order_type', type=OpenApiTypes.STR, required=False, description="1 = Agency (default: 1)"),
            OpenApiParameter(name='type', type=OpenApiTypes.STR, required=False, description="1 = Agency (default: 1)"),
            OpenApiParameter(name='salesperson', type=OpenApiTypes.INT, required=False, description="Salesperson ID filter"),
            OpenApiParameter(name='salesperson_id', type=OpenApiTypes.INT, required=False, description="Salesperson ID filter"),
            OpenApiParameter(name='customer', type=OpenApiTypes.INT, required=False, description="Customer ID filter"),
            OpenApiParameter(name='customer_id', type=OpenApiTypes.INT, required=False, description="Customer ID filter"),
            OpenApiParameter(name='supplier', type=OpenApiTypes.INT, required=False, description="Supplier ID filter"),
            OpenApiParameter(name='supplier_id', type=OpenApiTypes.INT, required=False, description="Supplier ID filter"),
            OpenApiParameter(name='product', type=OpenApiTypes.INT, required=False, description="Product ID filter"),
            OpenApiParameter(name='product_id', type=OpenApiTypes.INT, required=False, description="Product ID filter"),
            OpenApiParameter(name='duration', type=OpenApiTypes.STR, required=False, description="Duration filter (all, this month, last month, last 3 months, last 6 months, last 9 months, last 1 year, custom date)"),
            OpenApiParameter(name='from_date', type=OpenApiTypes.STR, required=False, description="Start date (YYYY-MM-DD)"),
            OpenApiParameter(name='to_date', type=OpenApiTypes.STR, required=False, description="End date (YYYY-MM-DD)"),
            OpenApiParameter(name='start_date', type=OpenApiTypes.STR, required=False, description="Start date (YYYY-MM-DD)"),
            OpenApiParameter(name='end_date', type=OpenApiTypes.STR, required=False, description="End date (YYYY-MM-DD)"),
            OpenApiParameter(name='page', type=OpenApiTypes.INT, required=False, description="Page number"),
            OpenApiParameter(name='page_size', type=OpenApiTypes.INT, required=False, description="Page size"),
        ],
        request=ShipmentDetailsRequestSerializer,
        responses={
            200: OpenApiTypes.OBJECT,
            400: OpenApiTypes.OBJECT,
            500: OpenApiTypes.OBJECT
        },
        description="Generates a hierarchical shipment/dispatch details report."
    )
    def get(self, request, *args, **kwargs):
        return self._process_report(request)

    def post(self, request, *args, **kwargs):
        return self._process_report(request)

    def _extract_params(self, request):
        params = getattr(request, 'query_params', getattr(request, 'GET', {}))
        data = {}
        if isinstance(getattr(request, 'data', None), dict):
            data.update(request.data)
        for k, v in params.items():
            if k not in data or data[k] in (None, ""):
                data[k] = v

        # Parameter aliases mapping
        if 'type' in data and not data.get('order_type'):
            data['order_type'] = data['type']
        if 'salesperson_id' in data and not data.get('salesperson'):
            data['salesperson'] = data['salesperson_id']
        if 'customer_id' in data and not data.get('customer'):
            data['customer'] = data['customer_id']
        if 'supplier_id' in data and not data.get('supplier'):
            data['supplier'] = data['supplier_id']
        if 'product_id' in data and not data.get('product'):
            data['product'] = data['product_id']
        if 'start_date' in data and not data.get('from_date'):
            data['from_date'] = data['start_date']
        if 'end_date' in data and not data.get('to_date'):
            data['to_date'] = data['end_date']

        return data

    def _process_report(self, request):
        raw_data = self._extract_params(request)
        serializer = ShipmentDetailsRequestSerializer(data=raw_data)
        if not serializer.is_valid():
            return Response(
                {
                    "success": False,
                    "message": "Validation failed",
                    "errors": serializer.errors
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            service = ShipmentDetailsService()
            report_data = service.get_shipment_details_report(serializer.validated_data)
            return Response(report_data, status=status.HTTP_200_OK)
        except NoDataFoundError as e:
            return Response(
                {
                    "success": True,
                    "message": str(e),
                    "summary": {
                        "total_shipments": 0,
                        "invoice_amount": 0.0,
                        "commission_amount": 0.0
                    },
                    "data": []
                },
                status=status.HTTP_200_OK
            )
        except Exception as e:
            logger.error(f"Unexpected error in ShipmentDetailsReportView: {str(e)}", exc_info=True)
            return Response(
                {
                    "success": False,
                    "message": "An unexpected error occurred while generating the report.",
                    "error_details": str(e)
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
