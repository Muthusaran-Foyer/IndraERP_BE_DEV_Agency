from rest_framework import status
from rest_framework.views import APIView
from rest_framework.response import Response
from ..services.open_order_drilldown import get_open_order_summary, get_open_order_details


def _merge_params(request):
    params = {}
    if isinstance(getattr(request, "data", None), dict):
        params.update(request.data)
    q = getattr(request, "query_params", getattr(request, "GET", {}))
    for k, v in q.items():
        if k not in params or params[k] in (None, ""):
            params[k] = v
    return params


class SupplierOpenOrderStatusReportAPIView(APIView):
    """API 1: Supplier Open Order Status summary list (Supplier PO x Product)."""
    authentication_classes = []
    permission_classes = []

    def get(self, request, *args, **kwargs):
        return self._handle(request)

    def post(self, request, *args, **kwargs):
        return self._handle(request)

    def _handle(self, request):
        try:
            result = get_open_order_summary(_merge_params(request), perspective="supplier")
            return Response(result, status=status.HTTP_200_OK)
        except Exception as ex:
            return Response(
                {"success": False, "message": f"Failed to load supplier open order status: {ex}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class SupplierOpenOrderStatusDetailsAPIView(APIView):
    """API 2: Lazy-loaded schedule-level drilldown for a Supplier PO + Product."""
    authentication_classes = []
    permission_classes = []

    def get(self, request, *args, **kwargs):
        return self._handle(request)

    def post(self, request, *args, **kwargs):
        return self._handle(request)

    def _handle(self, request):
        try:
            result = get_open_order_details(_merge_params(request))
            return Response(result, status=status.HTTP_200_OK)
        except ValueError as e:
            return Response({"success": False, "message": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as ex:
            return Response(
                {"success": False, "message": f"Failed to load schedule details: {ex}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
