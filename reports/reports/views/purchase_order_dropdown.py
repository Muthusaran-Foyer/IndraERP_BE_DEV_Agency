from django.core.cache import cache
from django.http import HttpResponse
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.renderers import JSONRenderer
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication
from drf_spectacular.utils import extend_schema

from agencyapp import models as app_models


class TblPurchaseOrderHeaderDropdown(APIView):
    """
    Returns a lightweight list of purchase orders for use in dropdowns.
    Response fields: id, po_code
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={
            200: {
                'type': 'array',
                'items': {
                    'type': 'object',
                    'properties': {
                        'id':       {'type': 'integer'},
                        'po_code':  {'type': 'string'},
                    }
                }
            }
        },
        description="Dropdown list of purchase order headers (id, po_code)."
    )
    def get(self, request, *args, **kwargs):
        try:
            cache_key = "tblpurchaseorderheader_dropdown"
            cached_data = cache.get(cache_key)
            if cached_data:
                return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = (
                app_models.TblPurchaseOrderHeader.objects
                .filter(deleted=False)
                .only('id', 'po_code')
                .order_by('po_code')
            )

            data = [
                {
                    'id': obj.id,
                    'po_code': obj.po_code,
                }
                for obj in queryset
            ]

            output = JSONRenderer().render(data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)
