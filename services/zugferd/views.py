"""
ZUGFeRD API Views.
Exposes endpoints for generating and downloading ZUGFeRD electronic invoices.
"""

import traceback
from django.http import HttpResponse, Http404
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status
from django.core.exceptions import PermissionDenied, ObjectDoesNotExist
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes

from .service import ZUGFeRDInvoiceService
from .validator import ZUGFeRDValidationError


class BaseZUGFeRDDownloadView(APIView):
    """
    Base API view for generating and returning ZUGFeRD invoices.
    """
    permission_classes = [IsAuthenticated]
    invoice_type: str = None

    def perform_content_negotiation(self, request, force=False):
        from rest_framework.renderers import BaseRenderer
        class PassthroughRenderer(BaseRenderer):
            media_type = '*/*'
            format = '*'
            def render(self, data, accepted_media_type=None, renderer_context=None):
                if isinstance(data, (dict, list)):
                    import json
                    return json.dumps(data).encode('utf-8')
                if isinstance(data, str):
                    return data.encode('utf-8')
                return data
        return (PassthroughRenderer(), PassthroughRenderer().media_type)

    @extend_schema(
        parameters=[
            OpenApiParameter(name='format', type=OpenApiTypes.STR, required=False, description="Output format: 'pdf' (PDF/A-3 with embedded XML) or 'xml' (ZUGFeRD XML file)"),
            OpenApiParameter(name='lang', type=OpenApiTypes.STR, required=False, description="Language code: 'de' or 'en' (default: 'de')"),
            OpenApiParameter(name='seller_id', type=OpenApiTypes.INT, required=False, description="Optional seller company ID override (TblMasterCompanydetails pk)")
        ],
        responses={
            200: OpenApiTypes.BINARY,
            400: OpenApiTypes.OBJECT,
            403: OpenApiTypes.OBJECT,
            404: OpenApiTypes.OBJECT,
        }
    )
    def get(self, request, pk, *args, **kwargs):
        format_type = request.query_params.get('format', 'pdf')
        lang_type = request.query_params.get('lang', 'de')
        seller_id_raw = (
            request.query_params.get('seller_id') or
            request.query_params.get('seller') or
            request.query_params.get('company_id')
        )
        seller_id = None
        if seller_id_raw:
            try:
                seller_id = int(seller_id_raw)
            except (ValueError, TypeError):
                seller_id = None

        try:
            service = ZUGFeRDInvoiceService(user=request.user)
            file_bytes, content_type, filename = service.generate(
                invoice_type=self.invoice_type,
                invoice_id=pk,
                format_type=format_type,
                lang=lang_type,
                seller_id=seller_id
            )
            response = HttpResponse(file_bytes, content_type=content_type)
            response['Content-Disposition'] = f'attachment; filename="{filename}"'
            return response
        except ZUGFeRDValidationError as e:
            return Response(
                {
                    "error": "ZUGFeRD Invoice Validation Failed",
                    "details": e.errors
                },
                status=status.HTTP_400_BAD_REQUEST
            )
        except PermissionDenied as e:
            return Response(
                {"error": str(e)},
                status=status.HTTP_403_FORBIDDEN
            )
        except (ObjectDoesNotExist, Http404) as e:
            import logging
            logging.error(f"ZUGFeRD VIEW EXCEPTION FOR pk={pk}, type={self.invoice_type}: {e}", exc_info=True)
            return Response(
                {"error": f"Invoice with ID {pk} not found for type {self.invoice_type}: {str(e)}"},
                status=status.HTTP_404_NOT_FOUND
            )
        except Exception as e:
            traceback.print_exc()
            return Response(
                {"error": f"Failed to generate ZUGFeRD document: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
