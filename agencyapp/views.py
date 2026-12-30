from rest_framework.views import APIView
from rest_framework.generics import ListAPIView
from rest_framework.response import Response
from rest_framework import status, serializers
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework.renderers import JSONRenderer
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes, inline_serializer
from django.shortcuts import get_object_or_404
from django.http import HttpResponse
from django.db.models import Q, Count, Sum, F, Avg, FloatField, Max
from django.db import transaction
from django.utils import timezone
from django.core.cache import cache
import datetime
from adminapp.services import DocumentNumberService
from . import models as app_models
from . import serializers as app_serializers
from configapp import models as config_models
try:
    from notificationapp.services.approval_status_service import (
        apply_approval_status_filter,
        extract_approval_filter_params,
        is_approval_filter_keyword,
    )
except (ImportError, AttributeError):
    from notificationapp.services.approval_filter_helpers import (
        apply_approval_status_filter,
        extract_approval_filter_params,
        is_approval_filter_keyword,
    )
from notificationapp.services.export_helpers import (
    exclude_deleted,
    filter_active_details,
    get_currency_map,
    resolve_approval_label,
    resolve_currency_label,
    resolve_uom_name,
    resolve_user_label,
)
from agencyapp.dropdowns.utils import get_approval_dropdown_q, is_record_eligible_for_dropdown


def get_request_data(request):
    data = {}
    if hasattr(request, 'query_params') and request.query_params:
        data.update(request.query_params.dict() if hasattr(request.query_params, 'dict') else dict(request.query_params))
    if hasattr(request, 'data') and isinstance(request.data, dict) and request.data:
        data.update(request.data)
    return data

def is_paginate_enabled(data):
    paginate = data.get('paginate', 'true')
    if isinstance(paginate, bool):
        return paginate
    return str(paginate).lower() not in ['false', '0', 'no']

def parse_id_list(val):
    if not val:
        return []
    if isinstance(val, (list, tuple)):
        res = []
        for x in val:
            if isinstance(x, int):
                res.append(x)
            elif str(x).strip().isdigit():
                res.append(int(str(x).strip()))
        return res
    parts = [p.strip() for p in str(val).split(',') if p.strip()]
    return [int(p) for p in parts if p.isdigit()]

def parse_str_list(val):
    if not val:
        return []
    if isinstance(val, (list, tuple)):
        return [str(x).strip() for x in val if str(x).strip()]
    return [p.strip() for p in str(val).split(',') if p.strip()]

def is_paginate_enabled(data):
    val = data.get('paginate')
    if val is not None:
        return str(val).lower().strip() not in ['false', '0', 'no', 'off', 'f']
    return True


def _handle_agency_record_delete(request, instance, event_code, deleted_message, cache_invalidate_fn=None):
    """
    Execute Agency record deletion, or intercept and trigger Delete Approval
    when an active APPROVAL workflow matches the record's delete event.
    """
    from notificationapp.publishers import EventPublisher
    from notificationapp.services.approval_status_service import (
        has_matching_delete_approval_workflow,
        trigger_approval_for_instance,
    )

    if has_matching_delete_approval_workflow(instance, event_code=event_code):
        approval_req = trigger_approval_for_instance(
            instance,
            request.user,
            event_code=event_code,
            force_reapproval=True,
        )
        if cache_invalidate_fn:
            cache_invalidate_fn()
        else:
            cache.clear()
        return Response(
            {
                "message": "Delete request submitted for approval.",
                "approval_required": True,
                "approvalstatus": "PENDING",
                "approval_request_id": approval_req.id if approval_req else None,
            },
            status=status.HTTP_200_OK,
        )

    EventPublisher.publish(
        event_type=event_code,
        instance=instance,
        user=request.user,
    )
    from django.contrib.contenttypes.models import ContentType
    from notificationapp.models.approval import ApprovalRequest
    try:
        ct = ContentType.objects.get_for_model(instance.__class__)
        ApprovalRequest.objects.filter(
            content_type=ct,
            object_id=instance.pk,
            status='PENDING'
        ).exclude(
            workflow__event__event_code__icontains='DELETE'
        ).update(status='CANCELLED')
    except Exception:
        pass
    instance.delete()
    if cache_invalidate_fn:
        cache_invalidate_fn()
    else:
        cache.clear()
    return Response({"message": deleted_message}, status=status.HTTP_200_OK)





#===================TblEnquiryheader Model API's===============================#
class TblEnquiryheaderCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated] 

    def _invalidate_cache(self):
        cache.clear()

    @extend_schema(request=app_serializers.TblEnquiryheaderSerializer, responses={201: app_serializers.TblEnquiryheaderSerializer})
    def post(self, request, *args, **kwargs):
        serializer = app_serializers.TblEnquiryheaderSerializer(data=request.data)
        if serializer.is_valid():
            instance = serializer.save()
            self._invalidate_cache()
            
            from notificationapp.publishers import EventPublisher
            EventPublisher.publish(event_type="AGENCY_ENQUIRY_CREATED",instance=instance,user=request.user)

            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=False, description="ID of the item")],
        responses={200: app_serializers.TblEnquiryheaderSerializer(many=True)})
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            if id:
                module = get_object_or_404(app_models.TblEnquiryheader.objects.prefetch_related('TblEnquiryheaderindetails'), pk=id)
                serializer = app_serializers.TblEnquiryheaderSerializer(module)
                return Response(serializer.data)
            else:
                modules = list(app_models.TblEnquiryheader.objects.prefetch_related('TblEnquiryheaderindetails').filter(Q(deleted=False) | Q(deleted__isnull=True)).order_by('-id')[:1000])
                serializer = app_serializers.TblEnquiryheaderSerializer(modules, many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblEnquiryheaderSerializer, responses={200: app_serializers.TblEnquiryheaderSerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblEnquiryheader, pk=id)
            serializer = app_serializers.TblEnquiryheaderSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                instance = serializer.save()
                self._invalidate_cache()
                from notificationapp.publishers import EventPublisher
                EventPublisher.publish(
                    event_type="AGENCY_ENQUIRY_UPDATED",
                    instance=instance,
                    user=request.user
                )
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblEnquiryheaderSerializer, responses={200: app_serializers.TblEnquiryheaderSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblEnquiryheader, pk=id)
            serializer = app_serializers.TblEnquiryheaderSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                instance = serializer.save()
                self._invalidate_cache()
                from notificationapp.publishers import EventPublisher
                EventPublisher.publish(
                    event_type="AGENCY_ENQUIRY_UPDATED",
                    instance=instance,
                    user=request.user
                )
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=417)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=True, description="ID of the item")],
        responses={200: OpenApiTypes.OBJECT}
    )
    def delete(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            module = get_object_or_404(app_models.TblEnquiryheader, pk=id)
            return _handle_agency_record_delete(
                request,
                module,
                "AGENCY_ENQUIRY_DELETED",
                "Deleted successfully",
                self._invalidate_cache,
            )
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class TblEnquiryheaderList(APIView):
    """
    Unpaginated list API view for Agency Enquiries (TblEnquiryheader).
    Returns all enquiry headers with full details without pagination.
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(name='customer_id', type=OpenApiTypes.STR, required=False, description="Filter by customer ID(s)"),
            OpenApiParameter(name='sales_person', type=OpenApiTypes.STR, required=False, description="Filter by sales person ID(s)"),
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False, description="Filter from date (YYYY-MM-DD)"),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False, description="Filter to date (YYYY-MM-DD)"),
            OpenApiParameter(name='status', type=OpenApiTypes.STR, required=False, description="Filter by approval status"),
            OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False, description="Search keyword"),
            OpenApiParameter(name='com_key', type=OpenApiTypes.INT, required=False, description="Company Key"),
        ],
        responses={200: app_serializers.TblEnquiryheaderAdditionalSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            customer_id = data.get('customer_id', '') or data.get('customerId', '')
            sales_person = data.get('sales_person', '') or data.get('salesPersonId', '')
            from_val = data.get('from', '') or data.get('from_date', '')
            to_val = data.get('to', '') or data.get('to_date', '')
            status_val = data.get('status', '')
            search = data.get('search', '')
            com_key = data.get('com_key', '')

            import hashlib
            query_hash = hashlib.md5(str(dict(data)).encode()).hexdigest()
            cache_key = f"tblenquiryheader_unpaginated_list_{query_hash}"
            cached_data = cache.get(cache_key)
            if cached_data:
                return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = app_models.TblEnquiryheader.objects.select_related(
                'e_customer_id', 'e_contact_id', 'e_sales_person'
            ).prefetch_related(
                'TblEnquiryheaderindetails__ed_product_id'
            ).filter(Q(deleted=False) | Q(deleted__isnull=True))

            if com_key:
                queryset = queryset.filter(com_key=com_key)
            if from_val and to_val:
                queryset = queryset.filter(e_date__range=[from_val, to_val])
            elif from_val:
                queryset = queryset.filter(e_date__gte=from_val)
            elif to_val:
                queryset = queryset.filter(e_date__lte=to_val)

            if customer_id:
                c_ids = [c.strip() for c in customer_id.split(',') if c.strip().isdigit()]
                if c_ids:
                    queryset = queryset.filter(e_customer_id__in=c_ids)

            if sales_person:
                sp_ids = [sp.strip() for sp in sales_person.split(',') if sp.strip().isdigit()]
                if sp_ids:
                    queryset = queryset.filter(e_sales_person__in=sp_ids)

            if status_val and status_val.lower() != 'all':
                queryset = queryset.filter(approvalstatus__iexact=status_val)

            if search:
                queryset = queryset.filter(
                    Q(e_code__icontains=search) |
                    Q(e_customer_id__com_name__icontains=search) |
                    Q(e_customer_id__com_displayname__icontains=search) |
                    Q(e_contact_id__first_name__icontains=search) |
                    Q(e_contact_id__last_name__icontains=search) |
                    Q(e_sales_person__first_name__icontains=search) |
                    Q(e_sales_person__last_name__icontains=search) |
                    Q(e_sales_person__username__icontains=search) |
                    Q(TblEnquiryheaderindetails__ed_description__icontains=search) |
                    Q(TblEnquiryheaderindetails__ed_product_id__p_name__icontains=search) |
                    Q(TblEnquiryheaderindetails__ed_product_id__p_code__icontains=search)
                ).distinct()

            queryset = queryset.order_by('-id')
            serializer = app_serializers.TblEnquiryheaderAdditionalSerializer(queryset, many=True)
            output = JSONRenderer().render(serializer.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblEnquiryheaderAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblEnquiryheader.objects.select_related(
        'e_customer_id', 'e_contact_id', 'e_sales_person'
    ).prefetch_related(
        'TblEnquiryheaderindetails__ed_product_id'
    ).filter(
        Q(deleted=False) | Q(deleted__isnull=True)
    ).order_by('-id')
    serializer_class = app_serializers.TblEnquiryheaderAdditionalSerializer

    def get_queryset(self):
        qs = app_models.TblEnquiryheader.objects.select_related(
            'e_customer_id', 'e_contact_id', 'e_sales_person'
        ).prefetch_related(
            'TblEnquiryheaderindetails__ed_product_id'
        ).filter(
            Q(deleted=False) | Q(deleted__isnull=True)
        )
        params = getattr(self.request, 'query_params', None)
        if params is None:
            params = getattr(self.request, 'GET', {})

        com_key = params.get('com_key') or params.get('comKey')
        if com_key and str(com_key).strip().isdigit():
            qs = qs.filter(com_key=int(str(com_key).strip()))

        from_val = params.get('from') or params.get('from_date') or params.get('fromDate') or params.get('date_from') or params.get('start_date')
        to_val = params.get('to') or params.get('to_date') or params.get('toDate') or params.get('date_to') or params.get('end_date')
        if from_val and to_val:
            if len(str(from_val)) <= 10 and len(str(to_val)) <= 10:
                qs = qs.filter(e_date__range=[f"{from_val} 00:00:00", f"{to_val} 23:59:59"])
            else:
                qs = qs.filter(e_date__range=[from_val, to_val])
        elif from_val:
            qs = qs.filter(e_date__gte=f"{from_val} 00:00:00" if len(str(from_val)) <= 10 else from_val)
        elif to_val:
            qs = qs.filter(e_date__lte=f"{to_val} 23:59:59" if len(str(to_val)) <= 10 else to_val)

        code_val = params.get('code') or params.get('e_code') or params.get('enquiry_code')
        if code_val and str(code_val).strip() != '':
            qs = qs.filter(e_code__icontains=str(code_val).strip())

        customer_val = params.get('customer') or params.get('customer_id') or params.get('customerId') or params.get('customer_ids') or params.get('e_customer_id')
        if customer_val and str(customer_val).strip() != '':
            c_ids = parse_id_list(customer_val)
            cust_q = Q()
            if c_ids:
                cust_q |= Q(e_customer_id__in=c_ids)
            c_str = str(customer_val).strip()
            cust_q |= Q(e_customer_id__com_name__icontains=c_str) | Q(e_customer_id__com_displayname__icontains=c_str) | Q(e_customer_id__com_code__icontains=c_str)
            qs = qs.filter(cust_q)

        sales_person_val = params.get('sales_person') or params.get('sales_person_id') or params.get('salesPersonId') or params.get('e_sales_person')
        if sales_person_val and str(sales_person_val).strip() != '' and str(sales_person_val).strip().lower() != 'all':
            sp_ids = parse_id_list(sales_person_val)
            sp_q = Q()
            if sp_ids:
                sp_q |= Q(e_sales_person__in=sp_ids)
            sp_str = str(sales_person_val).strip()
            sp_q |= Q(e_sales_person__username__icontains=sp_str) | Q(e_sales_person__first_name__icontains=sp_str) | Q(e_sales_person__last_name__icontains=sp_str)
            qs = qs.filter(sp_q)

        status_val = str(params.get('status', '') or '').strip()
        approvalstatus_val = params.get('approvalstatus') or params.get('approval_status') or params.get('approvalStatus')
        approvalflow_val = params.get('approvalflow') or params.get('approval_flow')

        if status_val and status_val.lower() != 'all':
            s_upper = status_val.upper().strip()
            if s_upper in ['AUTO APPROVAL', 'AUTO_APPROVAL', 'AUTOAPPROVAL', 'AUTO APPROVED']:
                qs = qs.filter(Q(approvalflow=False) | Q(approvalflow__isnull=True))
            elif s_upper in ['APPROVED', 'APPROVE']:
                qs = qs.filter(approvalstatus__iexact='APPROVED')
            elif s_upper in ['PENDING', 'DRAFT']:
                qs = qs.filter(approvalstatus__iexact='PENDING')
            elif s_upper in ['REJECTED', 'REJECT']:
                qs = qs.filter(approvalstatus__iexact='REJECTED')
            elif s_upper in ['CANCELLED', 'CANCEL']:
                qs = qs.filter(approvalstatus__iexact='CANCELLED')
            else:
                qs = qs.filter(Q(e_status__iexact=status_val) | Q(approvalstatus__iexact=status_val))

        if approvalstatus_val and str(approvalstatus_val).strip() != '' and str(approvalstatus_val).strip().lower() != 'all':
            statuses = parse_str_list(approvalstatus_val)
            if statuses:
                status_q = Q()
                for s in statuses:
                    s_upper = s.upper().strip()
                    if s_upper in ['AUTO APPROVAL', 'AUTO_APPROVAL', 'AUTOAPPROVAL', 'AUTO APPROVED']:
                        status_q |= Q(approvalflow=False) | Q(approvalflow__isnull=True)
                    elif s_upper in ['APPROVED', 'APPROVE', '1']:
                        status_q |= Q(approvalstatus__iexact='APPROVED')
                    elif s_upper in ['PENDING', 'DRAFT', '0']:
                        status_q |= Q(approvalstatus__iexact='PENDING')
                    elif s_upper in ['REJECTED', 'REJECT', '2']:
                        status_q |= Q(approvalstatus__iexact='REJECTED')
                    elif s_upper in ['CANCELLED', 'CANCEL']:
                        status_q |= Q(approvalstatus__iexact='CANCELLED')
                    else:
                        status_q |= Q(approvalstatus__iexact=s)
                if status_q:
                    qs = qs.filter(status_q)

        if approvalflow_val is not None and str(approvalflow_val).strip() != '':
            val = str(approvalflow_val).strip().lower() in ['true', '1']
            if val:
                qs = qs.filter(approvalflow=True)
            else:
                qs = qs.filter(Q(approvalflow=False) | Q(approvalflow__isnull=True))

        return qs.order_by('-id')

    @extend_schema(
        parameters=[
            OpenApiParameter(name='page', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='paginate', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='com_key', type=OpenApiTypes.INT, required=False),
        ],
        responses={200: app_serializers.TblEnquiryheaderAdditionalSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            paginate_param = request.query_params.get('paginate', 'true')
            if paginate_param.lower() == 'false':
                return TblEnquiryheaderList.as_view()(request._request)

            page = request.query_params.get('page', '1')
            import hashlib
            query_hash = hashlib.md5(str(dict(sorted(request.query_params.items()))).encode()).hexdigest()
            cache_key = f"tblenquiryheader_additional_{query_hash}_page_{page}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = self.get_queryset()
            paginated_queryset = self.paginate_queryset(queryset)
            if paginated_queryset is not None:
                serialize = self.get_serializer(paginated_queryset, many=True)
                response = self.get_paginated_response(serialize.data)
                output = JSONRenderer().render(response.data)
                cache.set(cache_key, output, 3600)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)

            serialize = self.get_serializer(queryset, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblEnquiryheaderSearch(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblEnquiryheader.objects.filter(Q(deleted=False) | Q(deleted__isnull=True)).order_by('-id')
    serializer_class = app_serializers.TblEnquiryheaderSerializer

    @extend_schema(
        parameters=[
            OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='com_key', type=OpenApiTypes.INT, required=False),
        ],
        responses={200: app_serializers.TblEnquiryheaderSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = data.get('search', '')
            page = data.get('page', '1')
            com_key = data.get('com_key') or data.get('comKey') or ''
            cache_key = f"tblenquiryheader_search_{search}_com_{com_key}_page_{page}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = app_models.TblEnquiryheader.objects.select_related(
                'e_customer_id', 'e_contact_id', 'e_sales_person'
            ).prefetch_related('TblEnquiryheaderindetails').filter(
                Q(deleted=False) | Q(deleted__isnull=True)
            )
            if com_key:
                queryset = queryset.filter(com_key=com_key)

            queryset = queryset.filter(
                Q(e_code__icontains=search) |
                Q(TblEnquiryheaderindetails__ed_description__icontains=search) |
                Q(TblEnquiryheaderindetails__ed_product_id__p_name__icontains=search) |
                Q(TblEnquiryheaderindetails__ed_product_id__p_code__icontains=search) |
                Q(e_customer_id__com_name__icontains=search) |
                Q(e_customer_id__com_displayname__icontains=search) |
                Q(e_contact_id__first_name__icontains=search) |
                Q(e_contact_id__last_name__icontains=search) |
                Q(e_sales_person__first_name__icontains=search) |
                Q(e_sales_person__last_name__icontains=search) |
                Q(e_sales_person__username__icontains=search)
            ).distinct().order_by('-id')

            paginated_queryset = self.paginate_queryset(queryset)
            if paginated_queryset is not None:
                serialize = self.get_serializer(paginated_queryset, many=True)
                response = self.get_paginated_response(serialize.data)
                output = JSONRenderer().render(response.data)
                cache.set(cache_key, output, 3600)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)

            serialize = self.get_serializer(queryset, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblEnquiryheaderFilter(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblEnquiryheader.objects.all()
    serializer_class = app_serializers.TblEnquiryheaderSerializer
    
    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False, description="Start date (YYYY-MM-DD)"),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False, description="End date (YYYY-MM-DD)"),
            OpenApiParameter(name='page', type=OpenApiTypes.STR, required=False, description="Page number for pagination"),
            OpenApiParameter(name='paginate', type=OpenApiTypes.STR, required=False, description="Enable pagination (true/false)"),
            OpenApiParameter(name='customer', type=OpenApiTypes.STR, required=False, description="Filter by Customer ID(s) or Customer Name/Code"),
            OpenApiParameter(name='customer_id', type=OpenApiTypes.STR, required=False, description="Alias for customer"),
            OpenApiParameter(name='customerId', type=OpenApiTypes.STR, required=False, description="Alias for customer"),
            OpenApiParameter(name='customer_ids', type=OpenApiTypes.STR, required=False, description="Comma-separated Customer IDs"),
            OpenApiParameter(name='sales_person', type=OpenApiTypes.STR, required=False, description="Filter by Sales Person ID(s) or Username/Name"),
            OpenApiParameter(name='sales_person_id', type=OpenApiTypes.STR, required=False, description="Alias for sales_person"),
            OpenApiParameter(name='salesPersonId', type=OpenApiTypes.STR, required=False, description="Alias for sales_person"),
            OpenApiParameter(name='supplier', type=OpenApiTypes.STR, required=False, description="Filter by Supplier ID(s) or Supplier Name/Code"),
            OpenApiParameter(name='supplier_id', type=OpenApiTypes.STR, required=False, description="Alias for supplier"),
            OpenApiParameter(name='product', type=OpenApiTypes.STR, required=False, description="Filter by Product ID(s) or Product Name/Code"),
            OpenApiParameter(name='product_id', type=OpenApiTypes.STR, required=False, description="Alias for product"),
            OpenApiParameter(name='code', type=OpenApiTypes.STR, required=False, description="Filter by Enquiry Code"),
            OpenApiParameter(name='e_code', type=OpenApiTypes.STR, required=False, description="Alias for code"),
            OpenApiParameter(name='enquiry_code', type=OpenApiTypes.STR, required=False, description="Alias for code"),
            OpenApiParameter(name='status', type=OpenApiTypes.STR, required=False, description="Filter by Enquiry Status"),
            OpenApiParameter(name='approvalstatus', type=OpenApiTypes.STR, required=False, description="Filter by approval status (APPROVED/PENDING/REJECTED/CANCELLED)"),
            OpenApiParameter(name='approval_status', type=OpenApiTypes.STR, required=False, description="Alias for approvalstatus"),
            OpenApiParameter(name='com_key', type=OpenApiTypes.STR, required=False, description="Company Key filter"),
            OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False, description="Universal search across enquiry code, customer, sales person, product"),
        ],
        responses={200: app_serializers.TblEnquiryheaderSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = get_request_data(request)
            from_val = data.get('from', '') or data.get('from_date', '') or data.get('fromDate', '') or data.get('start_date', '')
            to_val = data.get('to', '') or data.get('to_date', '') or data.get('toDate', '') or data.get('end_date', '')
            page = data.get('page', '1')
            paginate = is_paginate_enabled(data)

            customer_val = data.get('customer') or data.get('customer_id') or data.get('customerId') or data.get('customer_ids') or data.get('customer_name') or data.get('e_customer_id')
            sales_person_val = data.get('sales_person') or data.get('sales_person_id') or data.get('salesPersonId') or data.get('sales_person_name') or data.get('e_sales_person')
            supplier_val = data.get('supplier') or data.get('supplier_id') or data.get('supplierId') or data.get('supplier_ids')
            product_val = data.get('product') or data.get('product_id') or data.get('productId') or data.get('product_name')
            code_val = data.get('code', '') or data.get('e_code', '') or data.get('enquiry_code', '')
            status_val = str(data.get('status', '') or '').strip()
            approvalstatus_val = data.get('approvalstatus') or data.get('approval_status') or data.get('approvalStatus')
            approvalflow_val = data.get('approvalflow') or data.get('approval_flow')
            com_key_val = data.get('com_key', '')
            search_val = data.get('search') or data.get('q') or data.get('search_query')

            import hashlib
            query_hash = hashlib.md5(str(dict(sorted(data.items()))).encode()).hexdigest()
            cache_key = f"tblenquiryheader_filter_{query_hash}_page_{page}_pag_{paginate}"
            cached_data = cache.get(cache_key)
            if cached_data:
                return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblEnquiryheader.objects.select_related(
                'e_customer_id', 'e_sales_person', 'created_by'
            ).prefetch_related(
                'TblEnquiryheaderindetails',
                'TblEnquiryheaderindetails__ed_product_id'
            ).filter(
                Q(deleted=False) | Q(deleted__isnull=True)
            ).order_by('-id')

            if from_val and to_val:
                if len(str(from_val)) <= 10 and len(str(to_val)) <= 10:
                    qs = qs.filter(e_date__range=[f"{from_val} 00:00:00", f"{to_val} 23:59:59"])
                else:
                    qs = qs.filter(e_date__range=[from_val, to_val])
            elif from_val:
                qs = qs.filter(e_date__gte=f"{from_val} 00:00:00" if len(str(from_val)) <= 10 else from_val)
            elif to_val:
                qs = qs.filter(e_date__lte=f"{to_val} 23:59:59" if len(str(to_val)) <= 10 else to_val)

            if customer_val and str(customer_val).strip() != '':
                c_ids = parse_id_list(customer_val)
                cust_q = Q()
                if c_ids:
                    cust_q |= Q(e_customer_id__in=c_ids)
                c_str = str(customer_val).strip()
                cust_q |= Q(e_customer_id__com_name__icontains=c_str) | Q(e_customer_id__com_displayname__icontains=c_str) | Q(e_customer_id__com_code__icontains=c_str)
                qs = qs.filter(cust_q)

            if sales_person_val and str(sales_person_val).strip() != '':
                sp_ids = parse_id_list(sales_person_val)
                sp_q = Q()
                if sp_ids:
                    sp_q |= Q(e_sales_person__in=sp_ids)
                sp_str = str(sales_person_val).strip()
                sp_q |= Q(e_sales_person__username__icontains=sp_str) | Q(e_sales_person__first_name__icontains=sp_str) | Q(e_sales_person__last_name__icontains=sp_str)
                qs = qs.filter(sp_q)

            if product_val and str(product_val).strip() != '':
                p_ids = parse_id_list(product_val)
                prod_q = Q()
                if p_ids:
                    prod_q |= Q(TblEnquiryheaderindetails__ed_product_id__in=p_ids)
                p_str = str(product_val).strip()
                prod_q |= (
                    Q(TblEnquiryheaderindetails__ed_product_id__p_name__icontains=p_str) |
                    Q(TblEnquiryheaderindetails__ed_product_id__p_code__icontains=p_str)
                )
                qs = qs.filter(prod_q)

            if code_val and str(code_val).strip() != '':
                qs = qs.filter(e_code__icontains=str(code_val).strip())

            if com_key_val and str(com_key_val).strip().isdigit():
                qs = qs.filter(com_key=int(str(com_key_val).strip()))

            if status_val and status_val.lower() != 'all' and not is_approval_filter_keyword(status_val):
                qs = qs.filter(Q(e_status__iexact=status_val) | Q(approvalstatus__iexact=status_val))

            qs = apply_approval_status_filter(
                qs,
                app_models.TblEnquiryheader,
                approvalstatus_val=approvalstatus_val,
                status_val=status_val,
                approvalflow_val=approvalflow_val,
            )

            if search_val and str(search_val).strip() != '':
                s_query = str(search_val).strip()
                qs = qs.filter(
                    Q(e_code__icontains=s_query) |
                    Q(e_customer_id__com_name__icontains=s_query) |
                    Q(e_customer_id__com_displayname__icontains=s_query) |
                    Q(e_sales_person__username__icontains=s_query) |
                    Q(TblEnquiryheaderindetails__ed_product_id__p_name__icontains=s_query)
                )

            qs = qs.distinct()

            if not paginate:
                serialize = app_serializers.TblEnquiryheaderSerializer(list(qs[:1000]), many=True)
                output = JSONRenderer().render(serialize.data)
                cache.set(cache_key, output, 3600)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)

            paginated_queryset = self.paginate_queryset(qs)
            if paginated_queryset is not None:
                serialize = app_serializers.TblEnquiryheaderSerializer(paginated_queryset, many=True)
                response = self.get_paginated_response(serialize.data)
                output = JSONRenderer().render(response.data)
                cache.set(cache_key, output, 3600)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)

            serialize = app_serializers.TblEnquiryheaderSerializer(qs, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

    def post(self, request, *args, **kwargs):
        return self.get(request, *args, **kwargs)


class TblEnquiryheaderExport(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False, description="Filter records from date (YYYY-MM-DD)"),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False, description="Filter records to date (YYYY-MM-DD)"),
            OpenApiParameter(name='customer_id', type=OpenApiTypes.STR, required=False, description="Filter by customer ID(s)"),
            OpenApiParameter(name='sales_person', type=OpenApiTypes.STR, required=False, description="Filter by sales person ID(s)"),
            OpenApiParameter(name='status', type=OpenApiTypes.STR, required=False, description="Filter by approval status"),
            OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False, description="Search term"),
            OpenApiParameter(name='com_key', type=OpenApiTypes.INT, required=False, description="Company Key"),
        ],
        responses={200: OpenApiTypes.BINARY}
    )
    def get(self, request, *args, **kwargs):
        import csv
        from django.http import StreamingHttpResponse
        from django.db.models import Q

        class Echo:
            def write(self, value):
                return value

        def code_writer(row):
            pseudo_buffer = Echo()
            writer = csv.writer(pseudo_buffer)
            return writer.writerow(row)

        data = request.query_params
        from_val = data.get('from', '') or data.get('from_date', '')
        to_val = data.get('to', '') or data.get('to_date', '')
        customer_id = data.get('customer_id', '') or data.get('customerId', '')
        sales_person = data.get('sales_person', '') or data.get('salesPersonId', '')
        status_val = data.get('status', '')
        search = data.get('search', '')
        com_key = data.get('com_key', '')

        queryset = exclude_deleted(
            app_models.TblEnquirydetails.objects.select_related(
                'ed_pid',
                'ed_pid__e_customer_id',
                'ed_pid__e_contact_id',
                'ed_pid__e_sales_person',
                'ed_product_id',
                'ed_product_id__p_uom'
            ),
            "ed_pid__",
        )

        if com_key:
            queryset = queryset.filter(ed_pid__com_key=com_key)
        if from_val and to_val:
            queryset = queryset.filter(ed_pid__e_date__range=[from_val, to_val])
        elif from_val:
            queryset = queryset.filter(ed_pid__e_date__gte=from_val)
        elif to_val:
            queryset = queryset.filter(ed_pid__e_date__lte=to_val)

        if customer_id:
            c_ids = [c.strip() for c in customer_id.split(',') if c.strip().isdigit()]
            if c_ids:
                queryset = queryset.filter(ed_pid__e_customer_id__in=c_ids)
        if sales_person:
            sp_ids = [sp.strip() for sp in sales_person.split(',') if sp.strip().isdigit()]
            if sp_ids:
                queryset = queryset.filter(ed_pid__e_sales_person__in=sp_ids)

        if status_val and status_val.lower() != 'all':
            s_upper = status_val.upper().strip()
            if s_upper in ['AUTO APPROVAL', 'AUTO_APPROVAL', 'AUTOAPPROVAL', 'AUTO APPROVED']:
                queryset = queryset.filter(Q(ed_pid__approvalflow=False) | Q(ed_pid__approvalflow__isnull=True))
            elif s_upper in ['APPROVED', 'APPROVE']:
                queryset = queryset.filter(ed_pid__approvalstatus__iexact='APPROVED')
            elif s_upper in ['PENDING', 'DRAFT']:
                queryset = queryset.filter(ed_pid__approvalstatus__iexact='PENDING')
            elif s_upper in ['REJECTED', 'REJECT']:
                queryset = queryset.filter(ed_pid__approvalstatus__iexact='REJECTED')
            elif s_upper in ['CANCELLED', 'CANCEL']:
                queryset = queryset.filter(ed_pid__approvalstatus__iexact='CANCELLED')
            else:
                queryset = queryset.filter(ed_pid__approvalstatus__iexact=status_val)

        if search:
            queryset = queryset.filter(
                Q(ed_pid__e_code__icontains=search) |
                Q(ed_pid__e_customer_id__com_name__icontains=search) |
                Q(ed_pid__e_customer_id__com_displayname__icontains=search) |
                Q(ed_product_id__p_name__icontains=search) |
                Q(ed_product_id__p_code__icontains=search) |
                Q(ed_description__icontains=search)
            )

        queryset = queryset.order_by('ed_pid_id', 'id')

        def stream_csv():
            yield code_writer([
                "Enquiry Code",
                "Enquiry Date",
                "Customer Code",
                "Customer Name",
                "Contact Name",
                "Sales Person",
                "Approval Status",
                "Product Code",
                "Product Name",
                "Quantity",
                "UOM",
                "Description"
            ])
            
            for detail in queryset.iterator(chunk_size=10000):
                header = detail.ed_pid
                customer_code = header.e_customer_id.com_code if header and header.e_customer_id else ""
                customer_name = header.e_customer_id.com_name if header and header.e_customer_id else ""
                contact_name = f"{header.e_contact_id.first_name or ''} {header.e_contact_id.last_name or ''}".strip() if header and header.e_contact_id else ""
                sales_person = resolve_user_label(header.e_sales_person) if header else ""
                approval_status = resolve_approval_label(header)
                product_code = detail.ed_product_id.p_code if detail.ed_product_id else ""
                product_name = detail.ed_product_id.p_name if detail.ed_product_id else ""
                uom_name = resolve_uom_name(detail=detail, product=detail.ed_product_id)
                
                yield code_writer([
                    header.e_code if header else "",
                    header.e_date.strftime("%Y-%m-%d %H:%M:%S") if header and header.e_date else "",
                    customer_code,
                    customer_name,
                    contact_name,
                    sales_person,
                    approval_status,
                    product_code,
                    product_name,
                    detail.ed_quantity,
                    uom_name,
                    detail.ed_description or ""
                ])

        response = StreamingHttpResponse(stream_csv(), content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="enquiries_export.csv"'
        return response


class TblEnquiryheaderExportRfq(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: OpenApiTypes.BINARY})
    def get(self, request, pk=None, *args, **kwargs):
        enquiry_id = pk or kwargs.get('pk') or request.query_params.get('id')
        enquiry = get_object_or_404(
            exclude_deleted(
                app_models.TblEnquiryheader.objects.select_related(
                    'e_customer_id', 'e_contact_id', 'e_sales_person'
                ),
                "",
            ),
            pk=enquiry_id
        )

        import io
        from reportlab.lib.pagesizes import A4
        from reportlab.lib import colors
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            rightMargin=36,
            leftMargin=36,
            topMargin=36,
            bottomMargin=36
        )

        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            'RfqTitle',
            parent=styles['Heading1'],
            fontSize=18,
            leading=22,
            textColor=colors.HexColor('#1e293b'),
            alignment=1,
            spaceAfter=14
        )
        meta_label_style = ParagraphStyle(
            'MetaLabel',
            parent=styles['Normal'],
            fontSize=9,
            leading=12,
            fontName='Helvetica-Bold',
            textColor=colors.HexColor('#475569')
        )
        meta_val_style = ParagraphStyle(
            'MetaVal',
            parent=styles['Normal'],
            fontSize=9,
            leading=12,
            textColor=colors.HexColor('#0f172a')
        )
        cell_header_style = ParagraphStyle(
            'CellHeader',
            parent=styles['Normal'],
            fontSize=9,
            leading=11,
            fontName='Helvetica-Bold',
            textColor=colors.white,
            alignment=1
        )
        cell_style = ParagraphStyle(
            'CellText',
            parent=styles['Normal'],
            fontSize=8,
            leading=11,
            textColor=colors.HexColor('#1e293b')
        )

        elements = []

        elements.append(Paragraph("REQUEST FOR QUOTATION (RFQ)", title_style))
        elements.append(Spacer(1, 10))

        cust_name = enquiry.e_customer_id.com_name if enquiry.e_customer_id else "N/A"
        date_str = enquiry.e_date.strftime("%d-%b-%Y") if enquiry.e_date else "N/A"
        sp_name = enquiry.e_sales_person.username if enquiry.e_sales_person else "N/A"

        header_data = [
            [
                Paragraph("RFQ / Enquiry Ref:", meta_label_style),
                Paragraph(str(enquiry.e_code or enquiry.id), meta_val_style),
                Paragraph("Date:", meta_label_style),
                Paragraph(date_str, meta_val_style)
            ],
            [
                Paragraph("Document Type:", meta_label_style),
                Paragraph("Official Supplier RFQ", meta_val_style),
                Paragraph("Prepared By:", meta_label_style),
                Paragraph(str(sp_name), meta_val_style)
            ]
        ]
        htable = Table(header_data, colWidths=[100, 160, 80, 180])
        htable.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#f8fafc')),
            ('BOX', (0, 0), (-1, -1), 0.5, colors.HexColor('#cbd5e1')),
            ('INNERGRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e2e8f0')),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ]))
        elements.append(htable)
        elements.append(Spacer(1, 18))

        prod_table_data = [[
            Paragraph("#", cell_header_style),
            Paragraph("Product Code & Name", cell_header_style),
            Paragraph("Description", cell_header_style),
            Paragraph("Quantity", cell_header_style),
            Paragraph("UOM", cell_header_style),
        ]]

        items = enquiry.TblEnquiryheaderindetails.select_related('ed_product_id', 'ed_product_id__p_uom').all()
        for idx, item in enumerate(items, 1):
            p = item.ed_product_id
            p_code = getattr(p, 'p_code', '') or ''
            p_name = getattr(p, 'p_name', '') or ''
            title = f"<b>{p_code}</b> - {p_name}" if p_code else (p_name or "Item")
            desc = item.ed_description or getattr(p, 'p_description', '') or "-"
            uom_name = resolve_uom_name(detail=item, product=p) or 'Mtrs'
            qty_str = f"{float(item.ed_quantity):,.2f}" if item.ed_quantity else "1.00"

            prod_table_data.append([
                Paragraph(str(idx), cell_style),
                Paragraph(title, cell_style),
                Paragraph(desc, cell_style),
                Paragraph(qty_str, cell_style),
                Paragraph(str(uom_name), cell_style),
            ])

        ptable = Table(prod_table_data, colWidths=[30, 180, 190, 70, 50])
        ptable.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0f172a')),
            ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#cbd5e1')),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f8fafc')]),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ]))
        elements.append(ptable)
        elements.append(Spacer(1, 24))

        footer_text = (
            "Please provide your lowest quotation, delivery schedule, and payment terms for the items requested above. "
            "For clarifications, kindly reach out to our purchasing department."
        )
        elements.append(Paragraph(footer_text, ParagraphStyle('FooterNote', parent=styles['Italic'], fontSize=8, leading=11, textColor=colors.HexColor('#64748b'))))

        doc.build(elements)

        pdf_value = buffer.getvalue()
        buffer.close()

        response = HttpResponse(pdf_value, content_type='application/pdf')
        filename = f"RFQ_{enquiry.e_code or enquiry.id}.pdf"
        response['Content-Disposition'] = f'inline; filename="{filename}"'
        return response

#===================TblQuotationheader Model API's===============================#
class TblQuotationheaderCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated] 

    def _invalidate_cache(self):
        cache.clear()

    @extend_schema(request=app_serializers.TblQuotationheaderSerializer, responses={201: app_serializers.TblQuotationheaderSerializer})
    def post(self, request, *args, **kwargs):
        serializer = app_serializers.TblQuotationheaderSerializer(data=request.data)
        if serializer.is_valid():
            instance = serializer.save()
            self._invalidate_cache()
            from notificationapp.publishers import EventPublisher
            EventPublisher.publish(
                event_type="AGENCY_CUSTOMER_OFFER_CREATED",
                instance=instance,
                user=request.user
            )
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[
            OpenApiParameter(name='id', type=OpenApiTypes.INT, required=False),
        ],
        responses={200: app_serializers.TblQuotationheaderSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id', None)
            if id is not None:
                module = get_object_or_404(
                    app_models.TblQuotationheader.objects.select_related(
                        'q_customer_id', 'q_sales_person', 'q_enquiry_id', 'q_payment_terms'
                    ).prefetch_related('TblQuotationheaderinQuotationdetails', 'TblQuotationheaderinQuotationdetails__qd_product_id'),
                    pk=id
                )
                serializer = app_serializers.TblQuotationheaderSerializer(module)
                return Response(serializer.data, status=status.HTTP_200_OK)
            else:
                modules = list(
                    app_models.TblQuotationheader.objects.select_related(
                        'q_customer_id', 'q_sales_person', 'q_enquiry_id', 'q_payment_terms'
                    ).prefetch_related('TblQuotationheaderinQuotationdetails', 'TblQuotationheaderinQuotationdetails__qd_product_id').order_by('-id')[:1000]
                )
                serializer = app_serializers.TblQuotationheaderSerializer(modules, many=True)
                return Response(serializer.data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblQuotationheaderSerializer, responses={200: app_serializers.TblQuotationheaderSerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id', None)
            if id is None:
                id = request.data.get('id', None)
            module = get_object_or_404(app_models.TblQuotationheader, pk=id)
            serializer = app_serializers.TblQuotationheaderSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                instance = serializer.save()
                self._invalidate_cache()
                from notificationapp.publishers import EventPublisher
                EventPublisher.publish(
                    event_type="AGENCY_CUSTOMER_OFFER_UPDATED",
                    instance=instance,
                    user=request.user
                )
                return Response(serializer.data, status=status.HTTP_200_OK)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblQuotationheaderSerializer, responses={200: app_serializers.TblQuotationheaderSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id', None)
            if id is None:
                id = request.data.get('id', None)
            module = get_object_or_404(app_models.TblQuotationheader, pk=id)
            serializer = app_serializers.TblQuotationheaderSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                instance = serializer.save()
                self._invalidate_cache()
                from notificationapp.publishers import EventPublisher
                EventPublisher.publish(
                    event_type="AGENCY_CUSTOMER_OFFER_UPDATED",
                    instance=instance,
                    user=request.user
                )
                return Response(serializer.data, status=status.HTTP_200_OK)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[
            OpenApiParameter(name='id', type=OpenApiTypes.INT, required=True),
        ],
        responses={200: OpenApiTypes.OBJECT}
    )
    def delete(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id', None)
            module = get_object_or_404(app_models.TblQuotationheader, pk=id)
            return _handle_agency_record_delete(
                request,
                module,
                "AGENCY_CUSTOMER_OFFER_DELETED",
                "TblQuotationheader Deleted Successfully",
                self._invalidate_cache,
            )
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class TblQuotationheaderAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblQuotationheader.objects.select_related(
        'q_customer_id', 'q_sales_person', 'q_enquiry_id', 'q_payment_terms'
    ).prefetch_related(
        'TblQuotationheaderinQuotationdetails',
        'TblQuotationheaderinQuotationdetails__qd_product_id'
    ).order_by('-id')
    queryset = app_models.TblQuotationheader.objects.select_related(
        'q_customer_id', 'q_sales_person', 'q_enquiry_id', 'q_payment_terms'
    ).prefetch_related(
        'TblQuotationheaderinQuotationdetails',
        'TblQuotationheaderinQuotationdetails__qd_product_id'
    ).order_by('-id')
    serializer_class = app_serializers.TblQuotationheaderAdditionalSerializer

    @extend_schema(
        responses={200: app_serializers.TblQuotationheaderAdditionalSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            page = request.query_params.get('page', '1')
            for_dropdown = request.query_params.get('for_dropdown', '').lower() in ['true', '1'] or request.query_params.get('dropdown', '').lower() in ['true', '1']
            cache_key = f"tblquotationheader_additional_page_{page}{'_dropdown' if for_dropdown else ''}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = self.get_queryset()
            if for_dropdown:
                queryset = queryset.filter(get_approval_dropdown_q())
            paginated_queryset = self.paginate_queryset(queryset)
            if paginated_queryset is not None:
                serialize = self.get_serializer(paginated_queryset, many=True)
                response = self.get_paginated_response(serialize.data)
                output = JSONRenderer().render(response.data)
                cache.set(cache_key, output, 3600)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)

            serialize = self.get_serializer(queryset, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblQuotationheaderSearch(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblQuotationheader.objects.all()
    serializer_class = app_serializers.TblQuotationheaderSerializer

    @extend_schema(
        parameters=[
            OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='page', type=OpenApiTypes.INT, required=False),
        ],
        responses={200: app_serializers.TblQuotationheaderSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = data.get('search', '')
            page = data.get('page', '1')
            cache_key = f"tblquotationheader_search_{search}_page_{page}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = app_models.TblQuotationheader.objects.select_related(
                'q_customer_id', 'q_sales_person', 'q_enquiry_id', 'q_payment_terms'
            ).prefetch_related(
                'TblQuotationheaderinQuotationdetails__qd_product_id'
            ).filter(
                Q(q_code__icontains=search) |
                Q(q_quotedescription__icontains=search) |
                Q(q_specialdescription__icontains=search) |
                Q(q_lead_time__icontains=search) |
                Q(q_delivery_terms__icontains=search) |
                Q(q_customer_id__com_name__icontains=search) |
                Q(q_customer_id__com_displayname__icontains=search) |
                Q(q_sales_person__first_name__icontains=search) |
                Q(q_sales_person__last_name__icontains=search) |
                Q(q_sales_person__username__icontains=search) |
                Q(q_enquiry_id__e_code__icontains=search) |
                Q(TblQuotationheaderinQuotationdetails__qd_product_id__p_name__icontains=search) |
                Q(TblQuotationheaderinQuotationdetails__qd_product_id__p_code__icontains=search) |
                Q(TblQuotationheaderinQuotationdetails__qd_description__icontains=search)
            ).distinct().order_by('-id')

            paginated_queryset = self.paginate_queryset(queryset)
            if paginated_queryset is not None:
                serialize = self.get_serializer(paginated_queryset, many=True)
                response = self.get_paginated_response(serialize.data)
                output = JSONRenderer().render(response.data)
                cache.set(cache_key, output, 3600)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)

            serialize = self.get_serializer(queryset, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblQuotationheaderFilter(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblQuotationheader.objects.all()
    serializer_class = app_serializers.TblQuotationheaderSerializer
    
    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False, description="Start date (YYYY-MM-DD)"),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False, description="End date (YYYY-MM-DD)"),
            OpenApiParameter(name='page', type=OpenApiTypes.STR, required=False, description="Page number for pagination"),
            OpenApiParameter(name='paginate', type=OpenApiTypes.STR, required=False, description="Enable pagination (true/false)"),
            OpenApiParameter(name='customer', type=OpenApiTypes.STR, required=False, description="Filter by Customer ID(s) or Customer Name/Code"),
            OpenApiParameter(name='customer_id', type=OpenApiTypes.STR, required=False, description="Alias for customer"),
            OpenApiParameter(name='customerId', type=OpenApiTypes.STR, required=False, description="Alias for customer"),
            OpenApiParameter(name='customer_ids', type=OpenApiTypes.STR, required=False, description="Comma-separated Customer IDs"),
            OpenApiParameter(name='sales_person', type=OpenApiTypes.STR, required=False, description="Filter by Sales Person ID(s) or Username/Name"),
            OpenApiParameter(name='sales_person_id', type=OpenApiTypes.STR, required=False, description="Alias for sales_person"),
            OpenApiParameter(name='salesPersonId', type=OpenApiTypes.STR, required=False, description="Alias for sales_person"),
            OpenApiParameter(name='product', type=OpenApiTypes.STR, required=False, description="Filter by Product ID(s) or Product Name/Code/Description"),
            OpenApiParameter(name='product_id', type=OpenApiTypes.STR, required=False, description="Alias for product"),
            OpenApiParameter(name='code', type=OpenApiTypes.STR, required=False, description="Filter by Quotation Code"),
            OpenApiParameter(name='q_code', type=OpenApiTypes.STR, required=False, description="Alias for code"),
            OpenApiParameter(name='quotation_code', type=OpenApiTypes.STR, required=False, description="Alias for code"),
            OpenApiParameter(name='status', type=OpenApiTypes.STR, required=False, description="Filter by Quotation Status"),
            OpenApiParameter(name='approvalstatus', type=OpenApiTypes.STR, required=False, description="Filter by approval status (APPROVED/PENDING/REJECTED/CANCELLED)"),
            OpenApiParameter(name='approval_status', type=OpenApiTypes.STR, required=False, description="Alias for approvalstatus"),
            OpenApiParameter(name='com_key', type=OpenApiTypes.STR, required=False, description="Company Key filter"),
            OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False, description="Universal search across quotation code, customer, sales person, product"),
        ],
        responses={200: app_serializers.TblQuotationheaderSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = get_request_data(request)
            from_val = data.get('from', '') or data.get('from_date', '') or data.get('fromDate', '') or data.get('start_date', '')
            to_val = data.get('to', '') or data.get('to_date', '') or data.get('toDate', '') or data.get('end_date', '')
            page = data.get('page', '1')
            paginate = is_paginate_enabled(data)

            customer_val = data.get('customer') or data.get('customer_id') or data.get('customerId') or data.get('customer_ids') or data.get('customer_name') or data.get('q_customer_id')
            sales_person_val = data.get('sales_person') or data.get('sales_person_id') or data.get('salesPersonId') or data.get('sales_person_name') or data.get('q_sales_person')
            product_val = data.get('product') or data.get('product_id') or data.get('productId') or data.get('product_name')
            code_val = data.get('code', '') or data.get('q_code', '') or data.get('quotation_code', '')
            status_val = str(data.get('status', '') or '').strip()
            approvalstatus_val = data.get('approvalstatus') or data.get('approval_status') or data.get('approvalStatus')
            approvalflow_val = data.get('approvalflow') or data.get('approval_flow')
            com_key_val = data.get('com_key', '')
            search_val = data.get('search') or data.get('q') or data.get('search_query')

            import hashlib
            query_hash = hashlib.md5(str(dict(sorted(data.items()))).encode()).hexdigest()
            cache_key = f"tblquotationheader_filter_{query_hash}_page_{page}_pag_{paginate}"
            cached_data = cache.get(cache_key)
            if cached_data:
                return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblQuotationheader.objects.select_related(
                'q_customer_id', 'q_sales_person', 'q_enquiry_id', 'q_payment_terms', 'created_by'
            ).prefetch_related(
                'TblQuotationheaderinQuotationdetails',
                'TblQuotationheaderinQuotationdetails__qd_product_id'
            ).filter(
                Q(deleted=False) | Q(deleted__isnull=True)
            ).order_by('-id')

            if from_val and to_val:
                qs = qs.filter(q_date__range=[str(from_val)[:10], str(to_val)[:10]])
            elif from_val:
                qs = qs.filter(q_date__gte=str(from_val)[:10])
            elif to_val:
                qs = qs.filter(q_date__lte=str(to_val)[:10])

            if customer_val and str(customer_val).strip() != '':
                c_ids = parse_id_list(customer_val)
                cust_q = Q()
                if c_ids:
                    cust_q |= Q(q_customer_id__in=c_ids)
                c_str = str(customer_val).strip()
                cust_q |= Q(q_customer_id__com_name__icontains=c_str) | Q(q_customer_id__com_displayname__icontains=c_str) | Q(q_customer_id__com_code__icontains=c_str)
                qs = qs.filter(cust_q)

            if sales_person_val and str(sales_person_val).strip() != '':
                sp_ids = parse_id_list(sales_person_val)
                sp_q = Q()
                if sp_ids:
                    sp_q |= Q(q_sales_person__in=sp_ids)
                sp_str = str(sales_person_val).strip()
                sp_q |= Q(q_sales_person__username__icontains=sp_str) | Q(q_sales_person__first_name__icontains=sp_str) | Q(q_sales_person__last_name__icontains=sp_str)
                qs = qs.filter(sp_q)

            if product_val and str(product_val).strip() != '':
                p_ids = parse_id_list(product_val)
                prod_q = Q()
                if p_ids:
                    prod_q |= Q(TblQuotationheaderinQuotationdetails__qd_product_id__in=p_ids)
                p_str = str(product_val).strip()
                prod_q |= (
                    Q(TblQuotationheaderinQuotationdetails__qd_product_id__p_name__icontains=p_str) |
                    Q(TblQuotationheaderinQuotationdetails__qd_product_id__p_code__icontains=p_str)
                )
                qs = qs.filter(prod_q)

            if code_val and str(code_val).strip() != '':
                qs = qs.filter(q_code__icontains=str(code_val).strip())

            if com_key_val and str(com_key_val).strip().isdigit():
                qs = qs.filter(com_key=int(str(com_key_val).strip()))

            if status_val and status_val.lower() != 'all' and not is_approval_filter_keyword(status_val):
                qs = qs.filter(Q(q_status__iexact=status_val) | Q(approvalstatus__iexact=status_val))

            if approvalstatus_val and str(approvalstatus_val).strip() != '' and str(approvalstatus_val).strip().lower() != 'all':
                statuses = parse_str_list(approvalstatus_val)
                if statuses:
                    status_q = Q()
                    for s in statuses:
                        s_upper = s.upper().strip()
                        if s_upper in ['AUTO APPROVAL', 'AUTO_APPROVAL', 'AUTOAPPROVAL', 'AUTO APPROVED', 'DEFAULT APPROVE', 'DEFAULT APPROVAL']:
                            status_q |= (
                                (Q(approvalflow=False) | Q(approvalflow__isnull=True))
                                & (Q(approvalstatus__isnull=True) | Q(approvalstatus='') | Q(approvalstatus__iexact='AUTO APPROVED') | Q(approvalstatus__iexact='AUTO APPROVAL'))
                            )
                        elif s_upper in ['APPROVED', 'APPROVE', '1']:
                            status_q |= Q(approvalstatus__iexact='APPROVED')
                        elif s_upper in ['PENDING', 'DRAFT', '0']:
                            status_q |= Q(approvalstatus__iexact='PENDING')
                        elif s_upper in ['REJECTED', 'REJECT', '2']:
                            status_q |= Q(approvalstatus__iexact='REJECTED')
                        elif s_upper in ['CANCELLED', 'CANCEL']:
                            status_q |= Q(approvalstatus__iexact='CANCELLED')
                        else:
                            status_q |= Q(approvalstatus__iexact=s)
                    if status_q:
                        qs = qs.filter(status_q)

            if search_val and str(search_val).strip() != '':
                s_query = str(search_val).strip()
                qs = qs.filter(
                    Q(q_code__icontains=s_query) |
                    Q(q_customer_id__com_name__icontains=s_query) |
                    Q(q_customer_id__com_displayname__icontains=s_query) |
                    Q(q_sales_person__username__icontains=s_query) |
                    Q(TblQuotationheaderinQuotationdetails__qd_product_id__p_name__icontains=s_query)
                )

            qs = qs.distinct()

            if not paginate:
                serialize = app_serializers.TblQuotationheaderSerializer(list(qs[:1000]), many=True)
                output = JSONRenderer().render(serialize.data)
                cache.set(cache_key, output, 3600)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)

            paginated_queryset = self.paginate_queryset(qs)
            if paginated_queryset is not None:
                serialize = app_serializers.TblQuotationheaderSerializer(paginated_queryset, many=True)
                response = self.get_paginated_response(serialize.data)
                output = JSONRenderer().render(response.data)
                cache.set(cache_key, output, 3600)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)

            serialize = app_serializers.TblQuotationheaderSerializer(qs, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

    def post(self, request, *args, **kwargs):
        return self.get(request, *args, **kwargs)


class TblQuotationheaderExport(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False, description="Filter records from date (YYYY-MM-DD)"),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False, description="Filter records to date (YYYY-MM-DD)"),
            OpenApiParameter(name='customer_id', type=OpenApiTypes.STR, required=False, description="Filter by customer ID(s)"),
            OpenApiParameter(name='sales_person', type=OpenApiTypes.STR, required=False, description="Filter by sales person user ID(s)"),
            OpenApiParameter(name='min_amount', type=OpenApiTypes.NUMBER, required=False, description="Minimum total value"),
            OpenApiParameter(name='max_amount', type=OpenApiTypes.NUMBER, required=False, description="Maximum total value"),
            OpenApiParameter(name='status', type=OpenApiTypes.STR, required=False, description="Filter by status value"),
            OpenApiParameter(name='code', type=OpenApiTypes.STR, required=False, description="Filter by quotation code"),
            OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False, description="Search term"),
            OpenApiParameter(name='com_key', type=OpenApiTypes.INT, required=False, description="Company key"),
        ],
        responses={200: OpenApiTypes.BINARY}
    )
    def get(self, request, *args, **kwargs):
        import csv
        from django.http import StreamingHttpResponse

        class Echo:
            def write(self, value):
                return value

        def code_writer(row):
            pseudo_buffer = Echo()
            writer = csv.writer(pseudo_buffer)
            return writer.writerow(row)

        data = request.query_params
        from_val = data.get('from', '') or data.get('from_date', '')
        to_val = data.get('to', '') or data.get('to_date', '')
        customer_id = data.get('customer_id', '') or data.get('customerId', '')
        sales_person = data.get('sales_person', '') or data.get('salesPersonId', '')
        min_amount = data.get('min_amount', '') or data.get('minAmount', '')
        max_amount = data.get('max_amount', '') or data.get('maxAmount', '')
        status_val = data.get('status', '')
        code_val = data.get('code', '')
        search = data.get('search', '')
        com_key = data.get('com_key', '')

        # Query all quotation line items joining quotation header and master tables
        queryset = exclude_deleted(
            app_models.TblQuotationdetails.objects.select_related(
                'qd_pid',
                'qd_pid__q_customer_id',
                'qd_pid__q_enquiry_id',
                'qd_pid__q_payment_terms',
                'qd_pid__q_sales_person',
                'qd_pid__q_catalog_id',
                'qd_product_id',
                'qd_product_id__p_uom'
            ),
            "qd_pid__",
        )

        if com_key:
            queryset = queryset.filter(qd_pid__com_key=com_key)
        if from_val and to_val:
            queryset = queryset.filter(qd_pid__q_date__range=[from_val, to_val])
        elif from_val:
            queryset = queryset.filter(qd_pid__q_date__gte=from_val)
        elif to_val:
            queryset = queryset.filter(qd_pid__q_date__lte=to_val)

        if customer_id:
            c_ids = [c.strip() for c in customer_id.split(',') if c.strip().isdigit()]
            if c_ids:
                queryset = queryset.filter(qd_pid__q_customer_id__in=c_ids)

        if sales_person:
            sp_ids = [sp.strip() for sp in sales_person.split(',') if sp.strip().isdigit()]
            if sp_ids:
                queryset = queryset.filter(qd_pid__q_sales_person__in=sp_ids)

        if min_amount:
            queryset = queryset.filter(qd_pid__q_total_value__gte=min_amount)
        if max_amount:
            queryset = queryset.filter(qd_pid__q_total_value__lte=max_amount)

        if code_val:
            queryset = queryset.filter(qd_pid__q_code__icontains=code_val)

        if status_val and status_val.lower() != 'all':
            status_lower = str(status_val).lower().strip()
            if status_lower in ['approved', 'approve', 'active', 'true']:
                queryset = queryset.filter(Q(qd_pid__approvalstatus__iexact='APPROVED') | Q(qd_pid__q_approved_status=1) | Q(qd_pid__q_status=True))
            elif status_lower in ['pending', 'draft']:
                queryset = queryset.filter(Q(qd_pid__approvalstatus__iexact='PENDING') | Q(qd_pid__approvalstatus__isnull=True, qd_pid__q_approved_status__in=[0, None]) | Q(qd_pid__q_approved_status=0))
            elif status_lower in ['rejected', 'reject']:
                queryset = queryset.filter(Q(qd_pid__approvalstatus__iexact='REJECTED') | Q(qd_pid__q_approved_status=2))
            elif status_lower in ['cancelled', 'cancel', 'inactive', 'false']:
                queryset = queryset.filter(Q(qd_pid__approvalstatus__iexact='CANCELLED') | Q(qd_pid__q_status=False))
            elif status_val.isdigit():
                val_int = int(status_val)
                queryset = queryset.filter(Q(qd_pid__q_approved_status=val_int) | Q(qd_pid__q_status=bool(val_int)))
            else:
                queryset = queryset.filter(qd_pid__approvalstatus__iexact=status_val)

        if search:
            queryset = queryset.filter(
                Q(qd_pid__q_code__icontains=search) |
                Q(qd_pid__q_customer_id__com_name__icontains=search) |
                Q(qd_pid__q_customer_id__com_displayname__icontains=search) |
                Q(qd_pid__q_quotedescription__icontains=search) |
                Q(qd_pid__q_specialdescription__icontains=search) |
                Q(qd_product_id__p_name__icontains=search) |
                Q(qd_product_id__p_code__icontains=search) |
                Q(qd_description__icontains=search)
            )

        queryset = queryset.order_by('qd_pid_id', 'id')
        currency_map = get_currency_map()

        def stream_csv():
            yield code_writer([
                "Quotation Code",
                "Quotation Date",
                "Customer Code",
                "Customer Name",
                "Enquiry Code",
                "Sales Person",
                "Payment Terms",
                "Delivery Terms",
                "Currency",
                "Validity Days",
                "Lead Time",
                "Freight Cost",
                "Approval Status",
                "Total Value",
                "Catalog Name",
                "Product Code",
                "Product Name",
                "Quantity",
                "UOM",
                "Unit Price",
                "Amount",
                "Line Description"
            ])

            for detail in queryset.iterator(chunk_size=10000):
                header = detail.qd_pid
                customer_code = header.q_customer_id.com_code if header and header.q_customer_id else ""
                customer_name = header.q_customer_id.com_name if header and header.q_customer_id else ""
                enquiry_code = header.q_enquiry_id.e_code if header and header.q_enquiry_id else ""
                sales_person = resolve_user_label(header.q_sales_person) if header else ""
                payment_terms = header.q_payment_terms.pt_name if header and header.q_payment_terms else ""
                catalog_name = header.q_catalog_id.pc_name if header and header.q_catalog_id else ""

                fallback_appr = None
                if header:
                    if header.q_approved_status == 1:
                        fallback_appr = "APPROVED"
                    elif header.q_approved_status == 2:
                        fallback_appr = "REJECTED"
                appr_text = resolve_approval_label(header, fallback=fallback_appr)

                product_code = detail.qd_product_id.p_code if detail.qd_product_id else ""
                product_name = detail.qd_product_id.p_name if detail.qd_product_id else ""
                uom_name = resolve_uom_name(detail=detail, product=detail.qd_product_id)

                yield code_writer([
                    header.q_code if header else "",
                    header.q_date.strftime("%Y-%m-%d") if header and header.q_date else "",
                    customer_code,
                    customer_name,
                    enquiry_code,
                    sales_person,
                    payment_terms,
                    header.q_delivery_terms if header else "",
                    resolve_currency_label(header.q_currency_code, currency_map) if header else "",
                    header.q_validity_days if header else "",
                    header.q_lead_time or "" if header else "",
                    header.q_freight_cost if header else "",
                    appr_text,
                    header.q_total_value if header else "",
                    catalog_name,
                    product_code,
                    product_name,
                    detail.qd_quantity if detail.qd_quantity is not None else "",
                    uom_name,
                    detail.qd_unit_price if detail.qd_unit_price is not None else "",
                    detail.qd_amount if detail.qd_amount is not None else "",
                    detail.qd_description or ""
                ])

        response = StreamingHttpResponse(stream_csv(), content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="customer_offers_export.csv"'
        return response

#===================TblMasterOrder Model API's===============================#
class TblMasterOrderCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated] 

    def _invalidate_cache(self):
        cache.clear()

    @extend_schema(request=app_serializers.TblMasterOrderSerializer, responses={201: app_serializers.TblMasterOrderSerializer})
    def post(self, request, *args, **kwargs):
        serializer = app_serializers.TblMasterOrderSerializer(data=request.data)
        if serializer.is_valid():
            instance = serializer.save()
            self._invalidate_cache()
            
            from notificationapp.publishers import EventPublisher
            EventPublisher.publish(
                event_type="AGENCY_CUSTOMER_ORDER_CREATED",
                instance=instance,
                user=request.user
            )
            
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=False, description="ID of the item")],
        responses={200: app_serializers.TblMasterOrderSerializer(many=True)})
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            if id:
                module = get_object_or_404(app_models.TblMasterOrder.objects.select_related('so_cutomer_id', 'so_supplier_id', 'so_sales_person_id', 'so_cus_payment_term_id').prefetch_related('agen_trad_po_idFROMTblMasterOrder'), pk=id)
                serializer = app_serializers.TblMasterOrderSerializer(module)
                return Response(serializer.data)
            else:
                qs = app_models.TblMasterOrder.objects.select_related(
                    'so_cutomer_id', 'so_supplier_id', 'so_sales_person_id', 'so_cus_payment_term_id'
                ).prefetch_related('agen_trad_po_idFROMTblMasterOrder').filter(Q(deleted=False) | Q(deleted__isnull=True))
                
                so_customer_id = request.query_params.get('so_cutomer_id') or request.query_params.get('customer_id')
                if so_customer_id:
                    qs = qs.filter(so_cutomer_id=so_customer_id)
                
                for_dropdown = request.query_params.get('for_dropdown', '').lower() in ['true', '1'] or request.query_params.get('dropdown', '').lower() in ['true', '1']
                if for_dropdown:
                    qs = qs.filter(get_approval_dropdown_q())
                    
                modules = list(qs.order_by('-id')[:1000])
                serializer = app_serializers.TblMasterOrderSerializer(modules, many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblMasterOrderSerializer, responses={200: app_serializers.TblMasterOrderSerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblMasterOrder, pk=id)
            serializer = app_serializers.TblMasterOrderSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                instance = serializer.save()
                self._invalidate_cache()
                from notificationapp.publishers import EventPublisher
                EventPublisher.publish(
                    event_type="AGENCY_CUSTOMER_ORDER_UPDATED",
                    instance=instance,
                    user=request.user
                )
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblMasterOrderSerializer, responses={200: app_serializers.TblMasterOrderSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblMasterOrder, pk=id)
            serializer = app_serializers.TblMasterOrderSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                instance = serializer.save()
                self._invalidate_cache()
                from notificationapp.publishers import EventPublisher
                EventPublisher.publish(
                    event_type="AGENCY_CUSTOMER_ORDER_UPDATED",
                    instance=instance,
                    user=request.user
                )
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=417)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=True, description="ID of the item")],
        responses={200: OpenApiTypes.OBJECT}
    )
    def delete(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            module = get_object_or_404(app_models.TblMasterOrder, pk=id)
            return _handle_agency_record_delete(
                request,
                module,
                "AGENCY_CUSTOMER_ORDER_DELETED",
                "Deleted successfully",
                self._invalidate_cache,
            )
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class TblMasterOrderAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblMasterOrder.objects.select_related(
        'so_sales_person_id', 'so_cutomer_id', 'so_supplier_id', 'so_cus_payment_term_id', 'so_quotation_id', 'q_catalog_id'
    ).prefetch_related(
        'agen_trad_po_idFROMTblMasterOrder__category_id',
        'agen_trad_po_idFROMTblMasterOrder__product_id'
    ).all().order_by('-id')
    serializer_class = app_serializers.TblMasterOrderAdditionalSerializer

    @extend_schema(
        responses={200: app_serializers.TblMasterOrderAdditionalSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            page = request.query_params.get('page', '1')
            for_dropdown = request.query_params.get('for_dropdown', '').lower() in ['true', '1'] or request.query_params.get('dropdown', '').lower() in ['true', '1']
            cache_key = f"tblmasterorder_additional_page_{page}{'_dropdown' if for_dropdown else ''}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = self.get_queryset()
            if for_dropdown:
                queryset = queryset.filter(get_approval_dropdown_q())
            paginated_queryset = self.paginate_queryset(queryset)
            if paginated_queryset is not None:
                serialize = self.get_serializer(paginated_queryset, many=True)
                response = self.get_paginated_response(serialize.data)
                output = JSONRenderer().render(response.data)
                cache.set(cache_key, output, 3600)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)

            serialize = self.get_serializer(queryset, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblMasterOrderAmendHistoryView(ListAPIView):
    """
    Returns full amendment history records for a master order ID in agencyapp.
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    serializer_class = app_serializers.TblMasterOrderHistorySerializer

    @extend_schema(
        parameters=[
            OpenApiParameter(name='order_id', type=OpenApiTypes.INT, required=False, description="Master Order ID"),
        ],
        responses={200: app_serializers.TblMasterOrderHistorySerializer(many=True)}
    )
    def get(self, request, order_id=None, *args, **kwargs):
        try:
            oid = order_id or request.query_params.get('order_id')
            if not oid:
                return Response({"Error": "order_id path or query parameter is required"}, status=status.HTTP_400_BAD_REQUEST)

            queryset = app_models.TblMasterOrderHistory.objects.prefetch_related('lines').filter(order_id=oid).order_by('-amendment_no')
            serializer = self.get_serializer(queryset, many=True)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class TblMasterOrderSearch(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblMasterOrder.objects.all()
    serializer_class = app_serializers.TblMasterOrderSerializer

    @extend_schema(
        parameters=[
            OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='page', type=OpenApiTypes.INT, required=False),
        ],
        responses={200: app_serializers.TblMasterOrderSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = data.get('search', '')
            page = data.get('page', '1')
            cache_key = f"tblmasterorder_search_{search}_page_{page}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = app_models.TblMasterOrder.objects.select_related(
                'so_sales_person_id', 'so_cutomer_id', 'so_supplier_id'
            ).prefetch_related('agen_trad_po_idFROMTblMasterOrder').filter(
                Q(so_code__icontains=search) |
                Q(so_cus_pono__icontains=search) |
                Q(so_sup_scno__icontains=search) |
                Q(so_cus_delivery_terms__icontains=search) |
                Q(so_remarks__icontains=search) |
                Q(so_tax_remarks__icontains=search) |
                Q(so_cutomer_id__com_name__icontains=search) |
                Q(so_cutomer_id__com_displayname__icontains=search) |
                Q(so_supplier_id__com_name__icontains=search) |
                Q(so_supplier_id__com_displayname__icontains=search) |
                Q(so_sales_person_id__first_name__icontains=search) |
                Q(so_sales_person_id__last_name__icontains=search) |
                Q(so_sales_person_id__username__icontains=search) |
                Q(agen_trad_po_idFROMTblMasterOrder__order_description__icontains=search) |
                Q(agen_trad_po_idFROMTblMasterOrder__customer_des__icontains=search) |
                Q(agen_trad_po_idFROMTblMasterOrder__design_detail__icontains=search) |
                Q(agen_trad_po_idFROMTblMasterOrder__product_id__p_name__icontains=search) |
                Q(agen_trad_po_idFROMTblMasterOrder__product_id__p_code__icontains=search)
            ).distinct().order_by('-id')

            paginated_queryset = self.paginate_queryset(queryset)
            if paginated_queryset is not None:
                serialize = self.get_serializer(paginated_queryset, many=True)
                response = self.get_paginated_response(serialize.data)
                output = JSONRenderer().render(response.data)
                cache.set(cache_key, output, 3600)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)

            serialize = self.get_serializer(queryset, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblMasterOrderFilter(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblMasterOrder.objects.all()
    serializer_class = app_serializers.TblMasterOrderSerializer
    
    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False, description="Start date (YYYY-MM-DD)"),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False, description="End date (YYYY-MM-DD)"),
            OpenApiParameter(name='page', type=OpenApiTypes.STR, required=False, description="Page number for pagination"),
            OpenApiParameter(name='paginate', type=OpenApiTypes.STR, required=False, description="Enable pagination (true/false)"),
            OpenApiParameter(name='customer', type=OpenApiTypes.STR, required=False, description="Filter by Customer ID(s) or Customer Name/Code"),
            OpenApiParameter(name='customer_id', type=OpenApiTypes.STR, required=False, description="Alias for customer"),
            OpenApiParameter(name='customerId', type=OpenApiTypes.STR, required=False, description="Alias for customer"),
            OpenApiParameter(name='customer_ids', type=OpenApiTypes.STR, required=False, description="Comma-separated Customer IDs"),
            OpenApiParameter(name='supplier', type=OpenApiTypes.STR, required=False, description="Filter by Supplier ID(s) or Supplier Name/Code"),
            OpenApiParameter(name='supplier_id', type=OpenApiTypes.STR, required=False, description="Alias for supplier"),
            OpenApiParameter(name='supplierId', type=OpenApiTypes.STR, required=False, description="Alias for supplier"),
            OpenApiParameter(name='supplier_ids', type=OpenApiTypes.STR, required=False, description="Comma-separated Supplier IDs"),
            OpenApiParameter(name='sales_person', type=OpenApiTypes.STR, required=False, description="Filter by Sales Person ID(s) or Username/Name"),
            OpenApiParameter(name='sales_person_id', type=OpenApiTypes.STR, required=False, description="Alias for sales_person"),
            OpenApiParameter(name='salesPersonId', type=OpenApiTypes.STR, required=False, description="Alias for sales_person"),
            OpenApiParameter(name='product', type=OpenApiTypes.STR, required=False, description="Filter by Product ID(s) or Product Name/Code/Description"),
            OpenApiParameter(name='product_id', type=OpenApiTypes.STR, required=False, description="Alias for product"),
            OpenApiParameter(name='code', type=OpenApiTypes.STR, required=False, description="Filter by Master Order Code, Supplier SC No, Customer PO No"),
            OpenApiParameter(name='so_code', type=OpenApiTypes.STR, required=False, description="Alias for code"),
            OpenApiParameter(name='order_code', type=OpenApiTypes.STR, required=False, description="Alias for code"),
            OpenApiParameter(name='supplier_sc_no', type=OpenApiTypes.STR, required=False, description="Filter by Supplier SC No"),
            OpenApiParameter(name='so_sup_scno', type=OpenApiTypes.STR, required=False, description="Alias for supplier_sc_no"),
            OpenApiParameter(name='customer_po_no', type=OpenApiTypes.STR, required=False, description="Filter by Customer PO No"),
            OpenApiParameter(name='so_cus_pono', type=OpenApiTypes.STR, required=False, description="Alias for customer_po_no"),
            OpenApiParameter(name='min_amount', type=OpenApiTypes.STR, required=False, description="Minimum order value"),
            OpenApiParameter(name='max_amount', type=OpenApiTypes.STR, required=False, description="Maximum order value"),
            OpenApiParameter(name='approvalstatus', type=OpenApiTypes.STR, required=False, description="Filter by approval status (APPROVED/PENDING/REJECTED/CANCELLED)"),
            OpenApiParameter(name='approval_status', type=OpenApiTypes.STR, required=False, description="Alias for approvalstatus"),
            OpenApiParameter(name='com_key', type=OpenApiTypes.STR, required=False, description="Company Key filter"),
            OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False, description="Universal search across order code, customer, supplier, SC no, PO no, product"),
        ],
        responses={200: app_serializers.TblMasterOrderSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = get_request_data(request)
            from_val = data.get('from', '') or data.get('from_date', '') or data.get('fromDate', '') or data.get('start_date', '')
            to_val = data.get('to', '') or data.get('to_date', '') or data.get('toDate', '') or data.get('end_date', '')
            page = data.get('page', '1')
            paginate = is_paginate_enabled(data)

            customer_val = data.get('customer') or data.get('customer_id') or data.get('customerId') or data.get('customer_ids') or data.get('customer_name') or data.get('so_cutomer_id')
            supplier_val = data.get('supplier') or data.get('supplier_id') or data.get('supplierId') or data.get('supplier_ids') or data.get('supplier_name') or data.get('so_supplier_id')
            sales_person_val = data.get('sales_person') or data.get('sales_person_id') or data.get('salesPersonId') or data.get('sales_person_name') or data.get('so_sales_person_id')
            product_val = data.get('product') or data.get('product_id') or data.get('productId') or data.get('product_name')
            code_val = data.get('code', '') or data.get('so_code', '') or data.get('order_code', '')
            sup_scno_val = data.get('supplier_sc_no', '') or data.get('so_sup_scno', '')
            cus_pono_val = data.get('customer_po_no', '') or data.get('so_cus_pono', '')
            min_amount = data.get('min_amount', '') or data.get('minAmount', '')
            max_amount = data.get('max_amount', '') or data.get('maxAmount', '')
            approvalstatus_val, status_val, approvalflow_val = extract_approval_filter_params(data)
            com_key_val = data.get('com_key', '')
            search_val = data.get('search') or data.get('q') or data.get('search_query')

            import hashlib
            query_hash = hashlib.md5(str(dict(sorted(data.items()))).encode()).hexdigest()
            cache_key = f"tblmasterorder_filter_{query_hash}_page_{page}_pag_{paginate}"
            cached_data = cache.get(cache_key)
            if cached_data:
                return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblMasterOrder.objects.select_related(
                'so_cutomer_id', 'so_supplier_id', 'so_sales_person_id', 'so_cus_payment_term_id', 'created_by'
            ).prefetch_related(
                'agen_trad_po_idFROMTblMasterOrder',
                'agen_trad_po_idFROMTblMasterOrder__product_id'
            ).filter(
                Q(deleted=False) | Q(deleted__isnull=True)
            ).order_by('-id')

            if from_val and to_val:
                qs = qs.filter(so_order_date__range=[str(from_val)[:10], str(to_val)[:10]])
            elif from_val:
                qs = qs.filter(so_order_date__gte=str(from_val)[:10])
            elif to_val:
                qs = qs.filter(so_order_date__lte=str(to_val)[:10])

            if customer_val and str(customer_val).strip() != '':
                c_ids = parse_id_list(customer_val)
                cust_q = Q()
                if c_ids:
                    cust_q |= Q(so_cutomer_id__in=c_ids)
                c_str = str(customer_val).strip()
                cust_q |= Q(so_cutomer_id__com_name__icontains=c_str) | Q(so_cutomer_id__com_displayname__icontains=c_str) | Q(so_cutomer_id__com_code__icontains=c_str)
                qs = qs.filter(cust_q)

            if supplier_val and str(supplier_val).strip() != '':
                sup_ids = parse_id_list(supplier_val)
                sup_q = Q()
                if sup_ids:
                    sup_q |= Q(so_supplier_id__in=sup_ids)
                sup_str = str(supplier_val).strip()
                sup_q |= Q(so_supplier_id__com_name__icontains=sup_str) | Q(so_supplier_id__com_displayname__icontains=sup_str) | Q(so_supplier_id__com_code__icontains=sup_str)
                qs = qs.filter(sup_q)

            if sales_person_val and str(sales_person_val).strip() != '':
                sp_ids = parse_id_list(sales_person_val)
                sp_q = Q()
                if sp_ids:
                    sp_q |= Q(so_sales_person_id__in=sp_ids)
                sp_str = str(sales_person_val).strip()
                sp_q |= Q(so_sales_person_id__username__icontains=sp_str) | Q(so_sales_person_id__first_name__icontains=sp_str) | Q(so_sales_person_id__last_name__icontains=sp_str)
                qs = qs.filter(sp_q)

            if product_val and str(product_val).strip() != '':
                p_ids = parse_id_list(product_val)
                prod_q = Q()
                if p_ids:
                    prod_q |= Q(agen_trad_po_idFROMTblMasterOrder__product_id__in=p_ids)
                p_str = str(product_val).strip()
                prod_q |= (
                    Q(agen_trad_po_idFROMTblMasterOrder__product_id__p_name__icontains=p_str) |
                    Q(agen_trad_po_idFROMTblMasterOrder__product_id__p_code__icontains=p_str)
                )
                qs = qs.filter(prod_q)

            if code_val and str(code_val).strip() != '':
                c_search = str(code_val).strip()
                qs = qs.filter(
                    Q(so_code__icontains=c_search) |
                    Q(so_sup_scno__icontains=c_search) |
                    Q(so_cus_pono__icontains=c_search)
                )

            if sup_scno_val and str(sup_scno_val).strip() != '':
                qs = qs.filter(so_sup_scno__icontains=str(sup_scno_val).strip())

            if cus_pono_val and str(cus_pono_val).strip() != '':
                qs = qs.filter(so_cus_pono__icontains=str(cus_pono_val).strip())

            if min_amount and str(min_amount).replace('.', '', 1).isdigit():
                qs = qs.filter(so_order_value__gte=float(min_amount))
            if max_amount and str(max_amount).replace('.', '', 1).isdigit():
                qs = qs.filter(so_order_value__lte=float(max_amount))

            if com_key_val and str(com_key_val).strip().isdigit():
                qs = qs.filter(com_key=int(str(com_key_val).strip()))

            if approvalstatus_val and str(approvalstatus_val).strip() != '' and str(approvalstatus_val).strip().lower() != 'all':
                statuses = parse_str_list(approvalstatus_val)
                if statuses:
                    status_q = Q()
                    for s in statuses:
                        s_upper = s.upper().strip()
                        if s_upper in ['AUTO APPROVAL', 'AUTO_APPROVAL', 'AUTOAPPROVAL', 'AUTO APPROVED', 'DEFAULT APPROVE', 'DEFAULT APPROVAL']:
                            status_q |= (
                                (Q(approvalflow=False) | Q(approvalflow__isnull=True))
                                & (Q(approvalstatus__isnull=True) | Q(approvalstatus='') | Q(approvalstatus__iexact='AUTO APPROVED') | Q(approvalstatus__iexact='AUTO APPROVAL'))
                            )
                        elif s_upper in ['APPROVED', 'APPROVE', '1']:
                            status_q |= Q(approvalstatus__iexact='APPROVED') | Q(so_approval=1)
                        elif s_upper in ['PENDING', 'DRAFT', '0']:
                            status_q |= Q(approvalstatus__iexact='PENDING') | Q(so_approval=0)
                        elif s_upper in ['REJECTED', 'REJECT', '2']:
                            status_q |= Q(approvalstatus__iexact='REJECTED')
                        elif s_upper in ['CANCELLED', 'CANCEL']:
                            status_q |= Q(approvalstatus__iexact='CANCELLED')
                        else:
                            status_q |= Q(approvalstatus__iexact=s)
                    if status_q:
                        qs = qs.filter(status_q)

            if search_val and str(search_val).strip() != '':
                s_query = str(search_val).strip()
                qs = qs.filter(
                    Q(so_code__icontains=s_query) |
                    Q(so_sup_scno__icontains=s_query) |
                    Q(so_cus_pono__icontains=s_query) |
                    Q(so_cutomer_id__com_name__icontains=s_query) |
                    Q(so_cutomer_id__com_displayname__icontains=s_query) |
                    Q(so_supplier_id__com_name__icontains=s_query) |
                    Q(so_supplier_id__com_displayname__icontains=s_query) |
                    Q(so_sales_person_id__username__icontains=s_query) |
                    Q(agen_trad_po_idFROMTblMasterOrder__product_id__p_name__icontains=s_query)
                )

            qs = qs.distinct()

            if not paginate:
                serialize = app_serializers.TblMasterOrderSerializer(list(qs[:1000]), many=True)
                output = JSONRenderer().render(serialize.data)
                cache.set(cache_key, output, 3600)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)

            paginated_queryset = self.paginate_queryset(qs)
            if paginated_queryset is not None:
                serialize = app_serializers.TblMasterOrderSerializer(paginated_queryset, many=True)
                response = self.get_paginated_response(serialize.data)
                output = JSONRenderer().render(response.data)
                cache.set(cache_key, output, 3600)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)

            serialize = app_serializers.TblMasterOrderSerializer(qs, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

    def post(self, request, *args, **kwargs):
        return self.get(request, *args, **kwargs)


class TblMasterOrderExport(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False, description="Filter records from date (YYYY-MM-DD)"),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False, description="Filter records to date (YYYY-MM-DD)"),
            OpenApiParameter(name='customer_id', type=OpenApiTypes.STR, required=False, description="Filter by customer ID(s)"),
            OpenApiParameter(name='supplier_id', type=OpenApiTypes.STR, required=False, description="Filter by supplier ID(s)"),
            OpenApiParameter(name='sales_person', type=OpenApiTypes.STR, required=False, description="Filter by sales person user ID(s)"),
            OpenApiParameter(name='min_amount', type=OpenApiTypes.NUMBER, required=False, description="Minimum commission/amount"),
            OpenApiParameter(name='max_amount', type=OpenApiTypes.NUMBER, required=False, description="Maximum commission/amount"),
            OpenApiParameter(name='status', type=OpenApiTypes.STR, required=False, description="Filter by status"),
            OpenApiParameter(name='code', type=OpenApiTypes.STR, required=False, description="Filter by order code"),
            OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False, description="Search term"),
            OpenApiParameter(name='com_key', type=OpenApiTypes.INT, required=False, description="Company key"),
        ],
        responses={200: OpenApiTypes.BINARY}
    )
    def get(self, request, *args, **kwargs):
        import csv
        from django.http import StreamingHttpResponse
        from django.db.models import Q
        from configapp.models import TblMasterCompanydetails, TblProductMaster
        from django.contrib.auth import get_user_model
        User = get_user_model()

        class Echo:
            def write(self, value):
                return value

        def code_writer(row):
            pseudo_buffer = Echo()
            writer = csv.writer(pseudo_buffer)
            return writer.writerow(row)

        data = request.data if request.method == 'POST' else request.query_params
        from_val = data.get('from', '') or data.get('from_date', '') or data.get('fromDate', '') or data.get('start_date', '')
        to_val = data.get('to', '') or data.get('to_date', '') or data.get('toDate', '') or data.get('end_date', '')
        customer_id = data.get('customer', '') or data.get('customer_id', '') or data.get('customerId', '') or data.get('customer_ids', '')
        supplier_id = data.get('supplier', '') or data.get('supplier_id', '') or data.get('supplierId', '') or data.get('supplier_ids', '')
        sales_person = data.get('sales_person', '') or data.get('sales_person_id', '') or data.get('salesPersonId', '')
        min_amount = data.get('min_amount', '') or data.get('minAmount', '')
        max_amount = data.get('max_amount', '') or data.get('maxAmount', '')
        status_val = data.get('status', '') or data.get('approvalstatus', '') or data.get('approval_status', '')
        code_val = data.get('code', '') or data.get('so_code', '') or data.get('order_code', '')
        supplier_sc_no = data.get('supplier_sc_no', '') or data.get('so_sup_scno', '')
        customer_po_no = data.get('customer_po_no', '') or data.get('so_cus_pono', '')
        product_val = data.get('product', '') or data.get('product_id', '')
        search = data.get('search', '') or data.get('q', '')
        com_key = data.get('com_key', '')

        # Query order line items joining header and masters
        queryset = exclude_deleted(
            app_models.TblOrderDetails.objects.select_related(
                'agen_trad_po_id',
                'agen_trad_po_id__so_cutomer_id',
                'agen_trad_po_id__so_supplier_id',
                'agen_trad_po_id__so_sales_person_id',
                'agen_trad_po_id__so_cus_payment_term_id',
                'agen_trad_po_id__so_quotation_id',
                'category_id',
                'product_id',
                'product_id__p_uom'
            ),
            "agen_trad_po_id__",
        )

        if com_key:
            queryset = queryset.filter(agen_trad_po_id__com_key=com_key)
        if from_val and to_val:
            queryset = queryset.filter(agen_trad_po_id__so_order_date__range=[str(from_val)[:10], str(to_val)[:10]])
        elif from_val:
            queryset = queryset.filter(agen_trad_po_id__so_order_date__gte=str(from_val)[:10])
        elif to_val:
            queryset = queryset.filter(agen_trad_po_id__so_order_date__lte=str(to_val)[:10])

        if customer_id:
            if isinstance(customer_id, list):
                queryset = queryset.filter(agen_trad_po_id__so_cutomer_id_id__in=customer_id)
            elif str(customer_id).strip().isdigit():
                queryset = queryset.filter(agen_trad_po_id__so_cutomer_id_id=int(customer_id))
            elif ',' in str(customer_id):
                c_ids = [c.strip() for c in str(customer_id).split(',') if c.strip().isdigit()]
                if c_ids:
                    queryset = queryset.filter(agen_trad_po_id__so_cutomer_id_id__in=c_ids)
            else:
                matched = TblMasterCompanydetails.objects.filter(
                    Q(com_name__icontains=str(customer_id).strip()) | Q(com_code__icontains=str(customer_id).strip())
                ).values_list('id', flat=True)
                queryset = queryset.filter(agen_trad_po_id__so_cutomer_id_id__in=list(matched))

        if supplier_id:
            if isinstance(supplier_id, list):
                queryset = queryset.filter(agen_trad_po_id__so_supplier_id_id__in=supplier_id)
            elif str(supplier_id).strip().isdigit():
                queryset = queryset.filter(agen_trad_po_id__so_supplier_id_id=int(supplier_id))
            elif ',' in str(supplier_id):
                su_ids = [su.strip() for su in str(supplier_id).split(',') if su.strip().isdigit()]
                if su_ids:
                    queryset = queryset.filter(agen_trad_po_id__so_supplier_id_id__in=su_ids)
            else:
                matched = TblMasterCompanydetails.objects.filter(
                    Q(com_name__icontains=str(supplier_id).strip()) | Q(com_code__icontains=str(supplier_id).strip())
                ).values_list('id', flat=True)
                queryset = queryset.filter(agen_trad_po_id__so_supplier_id_id__in=list(matched))

        if sales_person:
            if isinstance(sales_person, list):
                queryset = queryset.filter(agen_trad_po_id__so_sales_person_id_id__in=sales_person)
            elif str(sales_person).strip().isdigit():
                queryset = queryset.filter(agen_trad_po_id__so_sales_person_id_id=int(sales_person))
            elif ',' in str(sales_person):
                sp_ids = [sp.strip() for sp in str(sales_person).split(',') if sp.strip().isdigit()]
                if sp_ids:
                    queryset = queryset.filter(agen_trad_po_id__so_sales_person_id_id__in=sp_ids)
            else:
                matched = User.objects.filter(
                    Q(username__icontains=str(sales_person).strip()) | Q(first_name__icontains=str(sales_person).strip())
                ).values_list('id', flat=True)
                queryset = queryset.filter(agen_trad_po_id__so_sales_person_id_id__in=list(matched))

        if min_amount:
            queryset = queryset.filter(agen_trad_po_id__so_commision__gte=min_amount)
        if max_amount:
            queryset = queryset.filter(agen_trad_po_id__so_commision__lte=max_amount)

        if code_val:
            queryset = queryset.filter(agen_trad_po_id__so_code__icontains=str(code_val).strip())

        if supplier_sc_no:
            queryset = queryset.filter(agen_trad_po_id__so_sup_scno__icontains=str(supplier_sc_no).strip())

        if customer_po_no:
            queryset = queryset.filter(agen_trad_po_id__so_cus_pono__icontains=str(customer_po_no).strip())

        if product_val:
            if isinstance(product_val, list):
                queryset = queryset.filter(product_id_id__in=product_val)
            elif str(product_val).strip().isdigit():
                queryset = queryset.filter(product_id_id=int(product_val))
            elif ',' in str(product_val):
                p_ids = [p.strip() for p in str(product_val).split(',') if p.strip().isdigit()]
                if p_ids:
                    queryset = queryset.filter(product_id_id__in=p_ids)
            else:
                matched = TblProductMaster.objects.filter(
                    Q(p_name__icontains=str(product_val).strip()) | Q(p_code__icontains=str(product_val).strip())
                ).values_list('id', flat=True)
                queryset = queryset.filter(product_id_id__in=list(matched))

        if status_val and str(status_val).lower() != 'all':
            status_lower = str(status_val).lower().strip()
            if status_lower in ['auto approved', 'auto_approved', 'auto approval', 'auto_approval', 'autoapproval']:
                queryset = queryset.filter(Q(agen_trad_po_id__approvalflow=False) | Q(agen_trad_po_id__approvalflow__isnull=True))
            elif status_lower in ['approved', 'approve', 'active', 'true', '1']:
                queryset = queryset.filter(Q(agen_trad_po_id__approvalstatus__iexact='APPROVED') | Q(agen_trad_po_id__so_approval=1))
            elif status_lower in ['pending', 'draft']:
                queryset = queryset.filter(Q(agen_trad_po_id__approvalstatus__iexact='PENDING') | Q(agen_trad_po_id__approvalstatus__isnull=True, agen_trad_po_id__so_approval__in=[0, None]) | Q(agen_trad_po_id__so_approval=0))
            elif status_lower in ['rejected', 'reject']:
                queryset = queryset.filter(Q(agen_trad_po_id__approvalstatus__iexact='REJECTED') | Q(agen_trad_po_id__so_approval=2))
            elif status_lower in ['cancelled', 'cancel', 'inactive', 'false', '0']:
                queryset = queryset.filter(Q(agen_trad_po_id__approvalstatus__iexact='CANCELLED') | Q(agen_trad_po_id__so_approval=0))
            elif str(status_val).isdigit():
                queryset = queryset.filter(agen_trad_po_id__so_approval=int(status_val))
            else:
                queryset = queryset.filter(agen_trad_po_id__approvalstatus__iexact=str(status_val).strip())

        if search:
            queryset = queryset.filter(
                Q(agen_trad_po_id__so_code__icontains=search) |
                Q(agen_trad_po_id__so_cus_pono__icontains=search) |
                Q(agen_trad_po_id__so_sup_scno__icontains=search) |
                Q(agen_trad_po_id__so_cutomer_id__com_name__icontains=search) |
                Q(agen_trad_po_id__so_supplier_id__com_name__icontains=search) |
                Q(agen_trad_po__icontains=search) |
                Q(order_description__icontains=search) |
                Q(product_id__p_name__icontains=search) |
                Q(product_id__p_code__icontains=search)
            )

        queryset = queryset.order_by('agen_trad_po_id_id', 'id')

        def stream_csv():
            yield code_writer([
                "Order Code",
                "Order Date",
                "Customer Code",
                "Customer Name",
                "Supplier Code",
                "Supplier Name",
                "Sales Person",
                "Customer PO No",
                "Customer PO Date",
                "Supplier SC No",
                "Supplier SC Date",
                "Payment Terms",
                "Delivery Terms",
                "Commission",
                "Discount",
                "Approval Status",
                "Quotation Code",
                "Remarks",
                "Line Item PO",
                "Category Name",
                "Product Code",
                "Product Name",
                "Quantity",
                "UOM",
                "Pending Quantity",
                "Price",
                "Selling Price",
                "Packing",
                "Line Description"
            ])

            for detail in queryset.iterator(chunk_size=10000):
                header = detail.agen_trad_po_id
                customer_code = header.so_cutomer_id.com_code if header and header.so_cutomer_id else ""
                customer_name = header.so_cutomer_id.com_name if header and header.so_cutomer_id else ""
                supplier_code = header.so_supplier_id.com_code if header and header.so_supplier_id else ""
                supplier_name = header.so_supplier_id.com_name if header and header.so_supplier_id else ""
                sales_person = resolve_user_label(header.so_sales_person_id) if header else ""
                payment_terms = header.so_cus_payment_term_id.pt_name if header and header.so_cus_payment_term_id else ""
                quotation_code = header.so_quotation_id.q_code if header and header.so_quotation_id else ""

                fallback_appr = "APPROVED" if (header and header.so_approval == 1) else ("REJECTED" if (header and header.so_approval == 2) else None)
                appr_text = resolve_approval_label(header, fallback=fallback_appr)

                category_name = (getattr(detail.category_id, 'cat_name', None) or getattr(detail.category_id, 'pg_name', None) or "") if detail.category_id else ""
                product_code = detail.product_id.p_code if detail.product_id else ""
                product_name = detail.product_id.p_name if detail.product_id else ""
                uom_name = resolve_uom_name(detail=detail, product=detail.product_id)

                yield code_writer([
                    header.so_code if header else "",
                    header.so_order_date.strftime("%Y-%m-%d") if header and header.so_order_date else "",
                    customer_code,
                    customer_name,
                    supplier_code,
                    supplier_name,
                    sales_person,
                    header.so_cus_pono or "" if header else "",
                    header.so_cus_po_date.strftime("%Y-%m-%d %H:%M:%S") if header and header.so_cus_po_date else "",
                    header.so_sup_scno or "" if header else "",
                    header.so_sup_sc_date.strftime("%Y-%m-%d %H:%M:%S") if header and header.so_sup_sc_date else "",
                    payment_terms,
                    header.so_cus_delivery_terms or "" if header else "",
                    header.so_commision if header and header.so_commision is not None else "",
                    header.so_discount if header and header.so_discount is not None else "",
                    appr_text,
                    quotation_code,
                    header.so_remarks or "" if header else "",
                    detail.agen_trad_po or "",
                    category_name,
                    product_code,
                    product_name,
                    detail.quantity if detail.quantity is not None else "",
                    uom_name,
                    detail.pending_quantity if detail.pending_quantity is not None else "",
                    detail.price if detail.price is not None else "",
                    detail.selling_price if detail.selling_price is not None else "",
                    detail.packing or "",
                    detail.order_description or ""
                ])

        response = StreamingHttpResponse(stream_csv(), content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="customer_orders_export.csv"'
        return response

    def post(self, request, *args, **kwargs):
        return self.get(request, *args, **kwargs)

class TblMasterOrderAvailableBalanceAPIView(APIView):
    """
    Returns available order quantity for scheduling (Order -> Schedule)
    and available scheduled quantity for shipping (Schedule -> Shipment)
    for a given Sales Order and optional product.
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(name='order_id', type=OpenApiTypes.INT, required=False, description="Order ID (TblMasterOrder)"),
            OpenApiParameter(name='product_id', type=OpenApiTypes.INT, required=False, description="Product ID (TblProductMaster) - Optional"),
        ],
        responses={200: OpenApiTypes.OBJECT}
    )
    def get(self, request, order_id=None, *args, **kwargs):
        try:
            oid = order_id or request.query_params.get('order_id') or request.query_params.get('so_id')
            if not oid:
                return Response({"Error": "order_id parameter is required."}, status=status.HTTP_400_BAD_REQUEST)

            order = get_object_or_404(
                app_models.TblMasterOrder.objects.select_related('so_cutomer_id', 'so_supplier_id'),
                pk=oid
            )

            product_id = request.query_params.get('product_id')

            # Fetch order line items
            order_details_qs = app_models.TblOrderDetails.objects.select_related(
                'product_id', 'product_id__p_uom', 'category_id'
            ).filter(agen_trad_po_id=order)

            if product_id:
                order_details_qs = order_details_qs.filter(product_id_id=product_id)

            # Get all non-deleted schedules for this order
            schedules = app_models.TblSchedule.objects.filter(
                sh_order_id=order
            ).filter(
                Q(deleted=False) | Q(deleted__isnull=True)
            )

            # Aggregate scheduled qty by product
            scheduled_by_product = {}
            for sch in schedules:
                pid = sch.sh_product_id_id
                qty = float(sch.sh_sheduled_quantity or 0)
                scheduled_by_product[pid] = scheduled_by_product.get(pid, 0.0) + qty

            # Get all shipments for this order/schedules
            shipment_details = app_models.TblShipmentDetails.objects.filter(
                Q(sd_order_detail_id__agen_trad_po_id=order) | Q(sd_schedule_id__sh_order_id=order)
            ).select_related('sd_product_id', 'sd_order_detail_id')

            shipped_by_product = {}
            for sd in shipment_details:
                pid = sd.sd_product_id_id or (sd.sd_order_detail_id.product_id_id if sd.sd_order_detail_id else None)
                if pid:
                    qty = float(sd.sd_quantity or 0)
                    shipped_by_product[pid] = shipped_by_product.get(pid, 0.0) + qty

            products_result = []
            for item in order_details_qs:
                p = item.product_id
                pid = p.id if p else None
                order_qty = float(item.quantity or 0)
                tot_scheduled = scheduled_by_product.get(pid, 0.0)
                tot_shipped = shipped_by_product.get(pid, 0.0)

                avail_sched = max(0.0, order_qty - tot_scheduled)
                unshipped_sched = max(0.0, tot_scheduled - tot_shipped)
                avail_shipment = max(0.0, order_qty - tot_shipped)

                products_result.append({
                    "order_detail_id": item.id,
                    "product_id": pid,
                    "product_code": p.p_code if p else "",
                    "product_name": p.p_name if p else "",
                    "uom": item.uom or (p.p_uom.uom_name if p and p.p_uom else ""),
                    "order_quantity": round(order_qty, 3),
                    "total_scheduled_quantity": round(tot_scheduled, 3),
                    "available_schedule_quantity": round(avail_sched, 3),
                    "total_shipped_quantity": round(tot_shipped, 3),
                    "unshipped_scheduled_quantity": round(unshipped_sched, 3),
                    "available_shipment_quantity": round(avail_shipment, 3),
                    "is_fully_scheduled": avail_sched <= 0,
                    "is_fully_shipped": avail_shipment <= 0
                })

            response_data = {
                "order_id": order.id,
                "order_code": order.so_code,
                "customer": {
                    "id": order.so_cutomer_id.id if order.so_cutomer_id else None,
                    "com_name": order.so_cutomer_id.com_name if order.so_cutomer_id else "",
                    "com_code": order.so_cutomer_id.com_code if order.so_cutomer_id else ""
                },
                "supplier": {
                    "id": order.so_supplier_id.id if order.so_supplier_id else None,
                    "com_name": order.so_supplier_id.com_name if order.so_supplier_id else "",
                    "com_code": order.so_supplier_id.com_code if order.so_supplier_id else ""
                },
                "products": products_result
            }

            return Response(response_data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

#===================TblOffersMaster Model API's===============================#
class TblOffersMasterCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated] 

    def _invalidate_cache(self):
        cache.clear()

    @extend_schema(request=app_serializers.TblOffersMasterSerializer, responses={201: app_serializers.TblOffersMasterSerializer})
    def post(self, request, *args, **kwargs):
        serializer = app_serializers.TblOffersMasterSerializer(data=request.data)
        if serializer.is_valid():
            instance = serializer.save()
            self._invalidate_cache()
            from notificationapp.publishers import EventPublisher
            EventPublisher.publish(
                event_type="AGENCY_SUPPLIER_OFFER_CREATED",
                instance=instance,
                user=request.user
            )
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=False, description="ID of the item")],
        responses={200: app_serializers.TblOffersMasterSerializer(many=True)})
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            if id:
                module = get_object_or_404(app_models.TblOffersMaster.objects.prefetch_related('OFFER_ID_inTblOffersMaster'), pk=id)
                serializer = app_serializers.TblOffersMasterSerializer(module)
                return Response(serializer.data)
            else:
                modules = list(app_models.TblOffersMaster.objects.prefetch_related('OFFER_ID_inTblOffersMaster').all().order_by('-id')[:1000])
                serializer = app_serializers.TblOffersMasterSerializer(modules, many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblOffersMasterSerializer, responses={200: app_serializers.TblOffersMasterSerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblOffersMaster, pk=id)
            serializer = app_serializers.TblOffersMasterSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                instance = serializer.save()
                self._invalidate_cache()
                from notificationapp.publishers import EventPublisher
                EventPublisher.publish(
                    event_type="AGENCY_SUPPLIER_OFFER_UPDATED",
                    instance=instance,
                    user=request.user
                )
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblOffersMasterSerializer, responses={200: app_serializers.TblOffersMasterSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblOffersMaster, pk=id)
            serializer = app_serializers.TblOffersMasterSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                instance = serializer.save()
                self._invalidate_cache()
                from notificationapp.publishers import EventPublisher
                EventPublisher.publish(
                    event_type="AGENCY_SUPPLIER_OFFER_UPDATED",
                    instance=instance,
                    user=request.user
                )
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=417)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=True, description="ID of the item")],
        responses={200: OpenApiTypes.OBJECT}
    )
    def delete(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            module = get_object_or_404(app_models.TblOffersMaster, pk=id)
            return _handle_agency_record_delete(
                request,
                module,
                "AGENCY_SUPPLIER_OFFER_DELETED",
                "Deleted successfully",
                self._invalidate_cache,
            )
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class TblOffersMasterList(APIView):
    """
    Unpaginated list API view for Agency Supplier Offers (TblOffersMaster).
    Returns all supplier offers without pagination.
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: app_serializers.TblOffersMasterAdditionalSerializer(many=True)})
    def get(self, request, *args, **kwargs):
        try:
            for_dropdown = request.query_params.get('for_dropdown', '').lower() in ['true', '1'] or request.query_params.get('dropdown', '').lower() in ['true', '1']
            cache_key = f"tbloffersmaster_unpaginated_list{'_dropdown' if for_dropdown else ''}"
            cached_data = cache.get(cache_key)
            if cached_data:
                return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = app_models.TblOffersMaster.objects.select_related(
                'com_id', 'cust_id', 'payment_terms', 'contact_person', 'created_by', 'last_updated_by'
            ).prefetch_related(
                'OFFER_ID_inTblOffersMaster__category_id',
                'OFFER_ID_inTblOffersMaster__product_id'
            ).filter(Q(deleted=False) | Q(deleted__isnull=True))
            
            if for_dropdown:
                queryset = queryset.filter(get_approval_dropdown_q())

            queryset = queryset.order_by('-id')
            
            serializer = app_serializers.TblOffersMasterAdditionalSerializer(queryset, many=True)
            output = JSONRenderer().render(serializer.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblOffersMasterAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblOffersMaster.objects.select_related(
        'com_id', 'cust_id', 'payment_terms', 'contact_person'
    ).prefetch_related(
        'OFFER_ID_inTblOffersMaster__category_id',
        'OFFER_ID_inTblOffersMaster__product_id'
    ).all().order_by('-id')
    serializer_class = app_serializers.TblOffersMasterAdditionalSerializer

    @extend_schema(
        responses={200: app_serializers.TblOffersMasterAdditionalSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            paginate_param = request.query_params.get('paginate', 'true')
            if paginate_param.lower() == 'false':
                return TblOffersMasterList.as_view()(request._request)

            page = request.query_params.get('page', '1')
            for_dropdown = request.query_params.get('for_dropdown', '').lower() in ['true', '1'] or request.query_params.get('dropdown', '').lower() in ['true', '1']
            cache_key = f"tbloffersmaster_additional_page_{page}{'_dropdown' if for_dropdown else ''}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = self.get_queryset()
            if for_dropdown:
                queryset = queryset.filter(get_approval_dropdown_q())
            paginated_queryset = self.paginate_queryset(queryset)
            if paginated_queryset is not None:
                serialize = self.get_serializer(paginated_queryset, many=True)
                response = self.get_paginated_response(serialize.data)
                output = JSONRenderer().render(response.data)
                cache.set(cache_key, output, 3600)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)

            serialize = self.get_serializer(queryset, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblOffersMasterSearch(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblOffersMaster.objects.all()
    serializer_class = app_serializers.TblOffersMasterSerializer

    @extend_schema(
        parameters=[
            OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='page', type=OpenApiTypes.INT, required=False),
        ],
        responses={200: app_serializers.TblOffersMasterSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = data.get('search', '')
            page = data.get('page', '1')
            cache_key = f"tbloffersmaster_search_{search}_page_{page}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = app_models.TblOffersMaster.objects.select_related(
                'cust_id', 'contact_person', 'com_id', 'created_by', 'enquiry'
            ).prefetch_related('OFFER_ID_inTblOffersMaster__product_id').filter(
                Q(offer_no__icontains=search) |
                Q(description__icontains=search) |
                Q(place_dest__icontains=search) |
                Q(destination__icontains=search) |
                Q(offer_code__icontains=search) |
                Q(com_id__com_name__icontains=search) |
                Q(com_id__com_displayname__icontains=search) |
                Q(com_id__com_code__icontains=search) |
                Q(cust_id__com_name__icontains=search) |
                Q(cust_id__com_displayname__icontains=search) |
                Q(cust_id__com_code__icontains=search) |
                Q(enquiry__e_code__icontains=search) |
                Q(contact_person__first_name__icontains=search) |
                Q(contact_person__last_name__icontains=search) |
                Q(created_by__first_name__icontains=search) |
                Q(created_by__last_name__icontains=search) |
                Q(created_by__username__icontains=search) |
                Q(OFFER_ID_inTblOffersMaster__category_name__icontains=search) |
                Q(OFFER_ID_inTblOffersMaster__product_id__p_name__icontains=search) |
                Q(OFFER_ID_inTblOffersMaster__product_id__p_code__icontains=search)
            ).distinct().order_by('-id')

            paginated_queryset = self.paginate_queryset(queryset)
            if paginated_queryset is not None:
                serialize = self.get_serializer(paginated_queryset, many=True)
                response = self.get_paginated_response(serialize.data)
                output = JSONRenderer().render(response.data)
                cache.set(cache_key, output, 3600)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)

            serialize = self.get_serializer(queryset, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblOffersMasterFilter(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblOffersMaster.objects.all()
    serializer_class = app_serializers.TblOffersMasterSerializer
    
    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False, description="Start date (YYYY-MM-DD)"),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False, description="End date (YYYY-MM-DD)"),
            OpenApiParameter(name='page', type=OpenApiTypes.STR, required=False, description="Page number for pagination"),
            OpenApiParameter(name='paginate', type=OpenApiTypes.STR, required=False, description="Enable pagination (true/false)"),
            OpenApiParameter(name='customer', type=OpenApiTypes.STR, required=False, description="Filter by Customer ID(s) or Customer Name/Code"),
            OpenApiParameter(name='customer_id', type=OpenApiTypes.STR, required=False, description="Alias for customer"),
            OpenApiParameter(name='supplier', type=OpenApiTypes.STR, required=False, description="Filter by Supplier ID(s) or Supplier Name/Code"),
            OpenApiParameter(name='supplier_id', type=OpenApiTypes.STR, required=False, description="Alias for supplier"),
            OpenApiParameter(name='product', type=OpenApiTypes.STR, required=False, description="Filter by Product ID(s) or Product Name/Code"),
            OpenApiParameter(name='product_id', type=OpenApiTypes.STR, required=False, description="Alias for product"),
            OpenApiParameter(name='code', type=OpenApiTypes.STR, required=False, description="Filter by Offer Code"),
            OpenApiParameter(name='offer_code', type=OpenApiTypes.STR, required=False, description="Alias for code"),
            OpenApiParameter(name='approvalstatus', type=OpenApiTypes.STR, required=False, description="Filter by approval status (APPROVED/PENDING/REJECTED/CANCELLED)"),
            OpenApiParameter(name='approval_status', type=OpenApiTypes.STR, required=False, description="Alias for approvalstatus"),
            OpenApiParameter(name='com_key', type=OpenApiTypes.STR, required=False, description="Company Key filter"),
            OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False, description="Universal search across offer code, product, customer"),
        ],
        responses={200: app_serializers.TblOffersMasterSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = get_request_data(request)
            from_val = data.get('from', '') or data.get('from_date', '') or data.get('fromDate', '') or data.get('start_date', '')
            to_val = data.get('to', '') or data.get('to_date', '') or data.get('toDate', '') or data.get('end_date', '')
            page = data.get('page', '1')
            paginate = is_paginate_enabled(data)

            customer_val = data.get('customer') or data.get('customer_id') or data.get('customerId') or data.get('customer_ids') or data.get('customer_name') or data.get('cust_id')
            supplier_val = data.get('supplier') or data.get('supplier_id') or data.get('supplierId') or data.get('supplier_ids') or data.get('supplier_name') or data.get('com_id')
            product_val = data.get('product') or data.get('product_id') or data.get('productId') or data.get('product_name')
            code_val = data.get('code', '') or data.get('offer_code', '')
            approvalstatus_val, status_val, approvalflow_val = extract_approval_filter_params(data)
            com_key_val = data.get('com_key', '')
            search_val = data.get('search') or data.get('q') or data.get('search_query')

            import hashlib
            query_hash = hashlib.md5(str(dict(sorted(data.items()))).encode()).hexdigest()
            cache_key = f"tbloffersmaster_filter_{query_hash}_page_{page}_pag_{paginate}"
            cached_data = cache.get(cache_key)
            if cached_data:
                return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblOffersMaster.objects.select_related(
                'com_id', 'cust_id', 'created_by'
            ).prefetch_related(
                'OFFER_ID_inTblOffersMaster',
                'OFFER_ID_inTblOffersMaster__product_id'
            ).filter(
                Q(deleted=False) | Q(deleted__isnull=True)
            ).order_by('-id')

            if from_val and to_val:
                if len(str(from_val)) <= 10 and len(str(to_val)) <= 10:
                    qs = qs.filter(offer_date__range=[f"{from_val} 00:00:00", f"{to_val} 23:59:59"])
                else:
                    qs = qs.filter(offer_date__range=[from_val, to_val])
            elif from_val:
                qs = qs.filter(offer_date__gte=f"{from_val} 00:00:00" if len(str(from_val)) <= 10 else from_val)
            elif to_val:
                qs = qs.filter(offer_date__lte=f"{to_val} 23:59:59" if len(str(to_val)) <= 10 else to_val)

            if customer_val and str(customer_val).strip() != '':
                c_ids = parse_id_list(customer_val)
                cust_q = Q()
                if c_ids:
                    cust_q |= Q(cust_id__in=c_ids)
                c_str = str(customer_val).strip()
                cust_q |= Q(cust_id__com_name__icontains=c_str) | Q(cust_id__com_displayname__icontains=c_str)
                qs = qs.filter(cust_q)

            if supplier_val and str(supplier_val).strip() != '':
                sup_ids = parse_id_list(supplier_val)
                sup_q = Q()
                if sup_ids:
                    sup_q |= Q(com_id__in=sup_ids)
                sup_str = str(supplier_val).strip()
                sup_q |= Q(com_id__com_name__icontains=sup_str) | Q(com_id__com_displayname__icontains=sup_str)
                qs = qs.filter(sup_q)

            if product_val and str(product_val).strip() != '':
                p_ids = parse_id_list(product_val)
                prod_q = Q()
                if p_ids:
                    prod_q |= Q(OFFER_ID_inTblOffersMaster__product_id__in=p_ids)
                p_str = str(product_val).strip()
                prod_q |= (
                    Q(OFFER_ID_inTblOffersMaster__product_id__p_name__icontains=p_str) |
                    Q(OFFER_ID_inTblOffersMaster__product_id__p_code__icontains=p_str)
                )
                qs = qs.filter(prod_q)

            if code_val and str(code_val).strip() != '':
                qs = qs.filter(offer_code__icontains=str(code_val).strip())

            if com_key_val and str(com_key_val).strip().isdigit():
                qs = qs.filter(com_key=int(str(com_key_val).strip()))

            if approvalstatus_val and str(approvalstatus_val).strip() != '' and str(approvalstatus_val).strip().lower() != 'all':
                statuses = parse_str_list(approvalstatus_val)
                if statuses:
                    status_q = Q()
                    for s in statuses:
                        s_upper = s.upper().strip()
                        if s_upper in ['AUTO APPROVAL', 'AUTO_APPROVAL', 'AUTOAPPROVAL', 'AUTO APPROVED', 'DEFAULT APPROVE', 'DEFAULT APPROVAL']:
                            status_q |= (
                                (Q(approvalflow=False) | Q(approvalflow__isnull=True))
                                & (Q(approvalstatus__isnull=True) | Q(approvalstatus='') | Q(approvalstatus__iexact='AUTO APPROVED') | Q(approvalstatus__iexact='AUTO APPROVAL'))
                            )
                        elif s_upper in ['APPROVED', 'APPROVE', '1']:
                            status_q |= Q(approvalstatus__iexact='APPROVED')
                        elif s_upper in ['PENDING', 'DRAFT', '0']:
                            status_q |= Q(approvalstatus__iexact='PENDING')
                        elif s_upper in ['REJECTED', 'REJECT', '2']:
                            status_q |= Q(approvalstatus__iexact='REJECTED')
                        elif s_upper in ['CANCELLED', 'CANCEL']:
                            status_q |= Q(approvalstatus__iexact='CANCELLED')
                        else:
                            status_q |= Q(approvalstatus__iexact=s)
                    if status_q:
                        qs = qs.filter(status_q)

            if search_val and str(search_val).strip() != '':
                s_query = str(search_val).strip()
                qs = qs.filter(
                    Q(offer_code__icontains=s_query) |
                    Q(cust_id__com_name__icontains=s_query) |
                    Q(com_id__com_name__icontains=s_query) |
                    Q(OFFER_ID_inTblOffersMaster__product_id__p_name__icontains=s_query)
                )

            qs = qs.distinct()

            if not paginate:
                serialize = app_serializers.TblOffersMasterSerializer(list(qs[:1000]), many=True)
                output = JSONRenderer().render(serialize.data)
                cache.set(cache_key, output, 3600)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)

            paginated_queryset = self.paginate_queryset(qs)
            if paginated_queryset is not None:
                serialize = app_serializers.TblOffersMasterSerializer(paginated_queryset, many=True)
                response = self.get_paginated_response(serialize.data)
                output = JSONRenderer().render(response.data)
                cache.set(cache_key, output, 3600)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)

            serialize = app_serializers.TblOffersMasterSerializer(qs, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

    def post(self, request, *args, **kwargs):
        return self.get(request, *args, **kwargs)


class TblOffersMasterExport(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False, description="Filter records from date (YYYY-MM-DD)"),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False, description="Filter records to date (YYYY-MM-DD)"),
            OpenApiParameter(name='com_key', type=OpenApiTypes.INT, required=False, description="Filter by company key"),
            OpenApiParameter(name='supplier_id', type=OpenApiTypes.STR, required=False, description="Filter by supplier ID"),
            OpenApiParameter(name='customer_id', type=OpenApiTypes.STR, required=False, description="Filter by customer ID"),
            OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False, description="Search term"),
        ],
        responses={200: OpenApiTypes.BINARY}
    )
    def get(self, request, *args, **kwargs):
        import csv
        from django.http import StreamingHttpResponse

        class Echo:
            def write(self, value):
                return value

        def code_writer(row):
            pseudo_buffer = Echo()
            writer = csv.writer(pseudo_buffer)
            return writer.writerow(row)

        data = request.query_params
        from_val = data.get('from', '') or data.get('from_date', '')
        to_val = data.get('to', '') or data.get('to_date', '')
        com_key = data.get('com_key', '')
        supplier_id = data.get('supplier_id', '') or data.get('supplierId', '')
        customer_id = data.get('customer_id', '') or data.get('customerId', '')
        search = data.get('search', '')

        qs = exclude_deleted(
            app_models.TblOffersMaster.objects.select_related(
                'enquiry', 'com_id', 'cust_id', 'contact_person', 'payment_terms', 'created_by'
            ).prefetch_related(
                'OFFER_ID_inTblOffersMaster__category_id',
                'OFFER_ID_inTblOffersMaster__product_id',
                'OFFER_ID_inTblOffersMaster__product_id__p_uom'
            ),
            "",
        )

        approvalstatus_val, status_val, approvalflow_val = extract_approval_filter_params(data)
        qs = apply_approval_status_filter(
            qs,
            app_models.TblOffersMaster,
            approvalstatus_val=approvalstatus_val,
            status_val=status_val,
            approvalflow_val=approvalflow_val,
        )

        if com_key:
            qs = qs.filter(com_key=com_key)
        if supplier_id and str(supplier_id).isdigit():
            qs = qs.filter(com_id=int(supplier_id))
        if customer_id and str(customer_id).isdigit():
            qs = qs.filter(cust_id=int(customer_id))
        if from_val and to_val:
            qs = qs.filter(offer_date__date__range=[from_val, to_val])
        elif from_val:
            qs = qs.filter(offer_date__date__gte=from_val)
        elif to_val:
            qs = qs.filter(offer_date__date__lte=to_val)
        if search:
            qs = qs.filter(
                Q(offer_no__icontains=search) |
                Q(offer_code__icontains=search) |
                Q(description__icontains=search) |
                Q(com_id__com_name__icontains=search) |
                Q(cust_id__com_name__icontains=search)
            )

        qs = qs.order_by('-id')

        currency_map = {
            c.pk: (c.currency_code or c.currency_name or str(c.pk))
            for c in config_models.TblCurrencyMaster.objects.all()
        }

        def resolve_currency_value(raw_curr):
            if raw_curr is None or raw_curr == "":
                return ""
            try:
                return currency_map.get(int(raw_curr), str(raw_curr))
            except (TypeError, ValueError):
                return str(raw_curr)

        currency_map = {
            c.pk: (c.currency_code or c.currency_name or str(c.pk))
            for c in config_models.TblCurrencyMaster.objects.all()
        }

        def resolve_currency_value(raw_curr):
            if raw_curr is None or raw_curr == "":
                return ""
            try:
                return currency_map.get(int(raw_curr), str(raw_curr))
            except (TypeError, ValueError):
                return str(raw_curr)

        def stream_csv():
            yield code_writer([
                "Offer Code",
                "Offer No",
                "Offer Date",
                "Enquiry Code",
                "Supplier Name",
                "Customer Name",
                "Contact Person",
                "Payment Terms",
                "Validity Days",
                "Validity Date",
                "Product Code",
                "Product Name",
                "Category Name",
                "Quantity",
                "UOM",
                "Price",
                "Currency",
                "Currency",
                "Destination",
                "Payment Details",
                "Shipment Details",
                "Approval Status",
                "Created By"
                "Created By"
            ])

            for offer in qs.iterator(chunk_size=5000):
                supplier_name = offer.com_id.com_name if offer.com_id else ""
                customer_name = offer.cust_id.com_name if offer.cust_id else ""
                contact_name = f"{offer.contact_person.first_name or ''} {offer.contact_person.last_name or ''}".strip() if offer.contact_person else ""
                payment_term_name = offer.payment_terms.pt_name if offer.payment_terms else ""
                enquiry_code = offer.enquiry.e_code if offer.enquiry else ""
                creator = resolve_user_label(offer.created_by)
                offer_date_str = offer.offer_date.strftime("%Y-%m-%d %H:%M:%S") if offer.offer_date else ""
                validity_date_str = offer.validity_date.strftime("%Y-%m-%d %H:%M:%S") if offer.validity_date else ""

                def build_row(prod_code="", prod_name="", cat_name="", qty="", price="", curr=""):
                    return code_writer([
                        offer.offer_code or "",
                        offer.offer_no or "",
                        offer_date_str,
                        enquiry_code,
                        supplier_name,
                        customer_name,
                        contact_name,
                        payment_term_name,
                        offer.validity_days if offer.validity_days is not None else "",
                        validity_date_str,
                        prod_code,
                        prod_name,
                        cat_name,
                        qty,
                        price,
                        curr,
                        offer.destination or offer.place_dest or "",
                        offer.payment or "",
                        offer.shipment or "",
                        offer.approvalstatus or "",
                        creator,
                    ])

                details = list(offer.OFFER_ID_inTblOffersMaster.all())
                if details:
                    for detail in details:
                        prod_code = detail.product_id.p_code if detail.product_id else ""
                        prod_name = detail.product_id.p_name if detail.product_id else ""
                        cat_name = detail.category_name or (detail.category_id.cat_name if detail.category_id else "")
                        yield build_row(
                            prod_code=prod_code,
                            prod_name=prod_name,
                            cat_name=cat_name,
                            qty=detail.quantity if detail.quantity is not None else "",
                            price=detail.price if detail.price is not None else "",
                            curr=resolve_currency_value(detail.currency_id),
                        )
                else:
                    yield build_row()

        response = StreamingHttpResponse(stream_csv(), content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="supplier_offers_export.csv"'
        return response


#===================Agency Schedule Helpers===============================#
def format_grouped_agency_schedule_rows(rows):
    """
    Groups agency schedule line items by autogenerated sh_code and returns a list of consolidated schedule dicts.
    Each unique sh_code produces exactly one dictionary containing consolidated header details,
    aggregated quantities, and a nested 'products' array of product items.
    """
    from collections import OrderedDict
    grouped = OrderedDict()
    for r in rows:
        code = r.sh_code or f"SCH-{r.id}"
        if code not in grouped:
            order = r.sh_order_id
            cust = getattr(order, 'so_cutomer_id', None) if order else None
            supp = r.sh_supplier_id or (getattr(order, 'so_supplier_id', None) if order else None)
            sp = r.sh_sales_person
            store = r.sh_store_code

            grouped[code] = {
                'id': r.id,
                'sh_code': code,
                'schedule_code': code,
                'sh_type': r.sh_type,
                'sh_date': r.sh_date.isoformat() if r.sh_date else None,
                'sup_sh_date': r.sup_sh_date.isoformat() if r.sup_sh_date else None,
                'sh_status': bool(r.sh_status),
                'sh_record_status': getattr(r, 'sh_record_status', None) or 'Active',
                'approvalstatus': getattr(r, 'approvalstatus', None),
                'approvalflow': bool(getattr(r, 'approvalflow', False)),
                'sh_remarks': r.sh_remarks or '',
                'sh_supplier_po_no': r.sh_supplier_po_no or '',
                'com_key': r.com_key,
                'order': {
                    'id': order.id if order else None,
                    'so_code': getattr(order, 'so_code', '') if order else '',
                    'so_order_date': order.so_order_date.isoformat() if (order and hasattr(order, 'so_order_date') and order.so_order_date) else None,
                    'customer_id': cust.id if cust else None,
                    'customer_name': getattr(cust, 'com_name', '') if cust else '',
                    'customer_po_no': getattr(order, 'so_cus_pono', '') if order else '',
                    'supplier_sc_no': getattr(order, 'so_sup_scno', '') if order else '',
                } if order else None,
                'sh_order_id': app_serializers.represent_master_order(order),
                'order_no': getattr(order, 'so_code', '') if order else '',
                'customer_po_no': getattr(order, 'so_cus_pono', '') if order else '',
                'supplier_sc_no': getattr(order, 'so_sup_scno', '') if order else '',
                'customer_name': getattr(cust, 'com_name', '') if cust else '',
                'supplier_name': getattr(supp, 'com_name', '') if supp else '',
                'sh_supplier_id': app_serializers.represent_company(supp),
                'sh_sales_person': app_serializers.represent_sales_person(sp),
                'sales_person': {
                    'id': sp.id if sp else None,
                    'username': getattr(sp, 'username', '') if sp else '',
                    'display_name': getattr(sp, 'display_name', '') or getattr(sp, 'first_name', '') if sp else ''
                } if sp else None,
                'store': {
                    'id': store.id if store else None,
                    'sm_code': getattr(store, 'sm_code', '') if store else '',
                    'sm_name': getattr(store, 'sm_name', '') if store else '',
                } if store else None,
                'created_by': app_serializers.represent_user(r.created_by),
                'last_updated_by': app_serializers.represent_user(r.last_updated_by),
                'created_date': r.created_date.isoformat() if r.created_date else None,
                'last_updated_date': r.last_updated_date.isoformat() if r.last_updated_date else None,
                '_raw_products': []
            }

        p = r.sh_product_id
        uom_obj = getattr(p, 'p_uom', None) if p else None
        od = r.sh_order_detail_id
        grouped[code]['_raw_products'].append({
            'id': r.id,
            'sh_code': code,
            'sh_order_detail_id': r.sh_order_detail_id_id,
            'product_id': p.id if p else None,
            'product_code': getattr(p, 'p_code', '') if p else '',
            'product_name': getattr(p, 'p_name', '') if p else '',
            'product_article_no': getattr(p, 'p_article_no', '') if p else '',
            'uom': getattr(uom_obj, 'uom_name', '') if uom_obj else '',
            'sh_order_quantity': float(r.sh_order_quantity) if r.sh_order_quantity is not None else 0.0,
            'sh_sheduled_quantity': float(r.sh_sheduled_quantity) if r.sh_sheduled_quantity is not None else 0.0,
            'price': float(od.price) if (od and hasattr(od, 'price') and od.price is not None) else 0.0,
            'selling_price': float(od.selling_price) if (od and hasattr(od, 'selling_price') and od.selling_price is not None) else 0.0,
            'order_description': getattr(od, 'order_description', '') if od else '',
            'approvalflow': bool(getattr(r, 'approvalflow', False)),
            'approvalstatus': getattr(r, 'approvalstatus', None),
            'sh_date': r.sh_date.isoformat() if r.sh_date else None,
            'sup_sh_date': r.sup_sh_date.isoformat() if r.sup_sh_date else None,
            'sh_remarks': r.sh_remarks or '',
        })

    results = []
    for code, item in grouped.items():
        prods = item.pop('_raw_products')
        item['total_products'] = len(prods)
        item['sh_order_quantity'] = round(sum(p['sh_order_quantity'] for p in prods), 4)
        item['sh_sheduled_quantity'] = round(sum(p['sh_sheduled_quantity'] for p in prods), 4)
        item['product_ids'] = [p['product_id'] for p in prods if p.get('product_id')]
        if len(prods) == 1 and prods[0].get('product_id'):
            item['sh_product_id'] = prods[0]['product_id']
        else:
            item['sh_product_id'] = ", ".join(str(p['product_id']) for p in prods if p.get('product_id'))
        item['products'] = prods
        results.append(item)
    return results


def paginate_and_render_grouped_agency_schedules(view_instance, request, filtered_qs, cache_key):
    """
    Paginates agency schedules grouped by autogenerated sh_code, ensuring 1 schedule = 1 row in the list view.
    """
    data = get_request_data(request)
    paginate = is_paginate_enabled(data)

    distinct_codes_qs = (
        filtered_qs
        .exclude(sh_code__isnull=True)
        .exclude(sh_code='')
        .values('sh_code')
        .annotate(max_id=Max('id'))
        .order_by('-max_id')
    )

    if not paginate:
        code_items = list(distinct_codes_qs[:1000])
        page_codes = [c['sh_code'] for c in code_items]
        rows = list(
            app_models.TblSchedule.objects.filter(sh_code__in=page_codes)
            .select_related(
                'sh_order_id', 'sh_order_id__so_cutomer_id', 'sh_order_id__so_supplier_id',
                'sh_order_detail_id', 'sh_product_id', 'sh_product_id__p_uom',
                'sh_sales_person', 'sh_supplier_id', 'sh_store_code'
            )
            .order_by('-id')
        )
        code_to_rows = {}
        for r in rows:
            code_to_rows.setdefault(r.sh_code, []).append(r)
        ordered_rows = []
        for c in page_codes:
            ordered_rows.extend(code_to_rows.get(c, []))

        formatted_data = format_grouped_agency_schedule_rows(ordered_rows)
        output = JSONRenderer().render(formatted_data)
        cache.set(cache_key, output, 3600)
        return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)

    paginated_codes = view_instance.paginate_queryset(distinct_codes_qs)
    if paginated_codes is not None:
        page_codes = [c['sh_code'] for c in paginated_codes]
        rows = list(
            app_models.TblSchedule.objects.filter(sh_code__in=page_codes)
            .select_related(
                'sh_order_id', 'sh_order_id__so_cutomer_id', 'sh_order_id__so_supplier_id',
                'sh_order_detail_id', 'sh_product_id', 'sh_product_id__p_uom',
                'sh_sales_person', 'sh_supplier_id', 'sh_store_code'
            )
            .order_by('-id')
        )
        code_to_rows = {}
        for r in rows:
            code_to_rows.setdefault(r.sh_code, []).append(r)
        ordered_rows = []
        for c in page_codes:
            ordered_rows.extend(code_to_rows.get(c, []))

        formatted_data = format_grouped_agency_schedule_rows(ordered_rows)
        response = view_instance.get_paginated_response(formatted_data)
        output = JSONRenderer().render(response.data)
        cache.set(cache_key, output, 3600)
        return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)

    module = list(filtered_qs.select_related(
        'sh_order_id', 'sh_order_id__so_cutomer_id', 'sh_order_id__so_supplier_id',
        'sh_order_detail_id', 'sh_product_id', 'sh_product_id__p_uom',
        'sh_sales_person', 'sh_supplier_id', 'sh_store_code'
    ).order_by('-id')[:1000])
    formatted_data = format_grouped_agency_schedule_rows(module)
    output = JSONRenderer().render(formatted_data)
    cache.set(cache_key, output, 3600)
    return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)


#===================TblSchedule Model API's===============================#
class TblScheduleCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated] 

    def _invalidate_cache(self):
        cache.clear()

    @extend_schema(request=app_serializers.TblScheduleSerializer(many=True), responses={201: app_serializers.TblScheduleSerializer(many=True)})
    def post(self, request, *args, **kwargs):
        is_many = isinstance(request.data, list)
        data = request.data
        if not is_many and isinstance(data, dict):
            data = data.copy()
            if not data.get('sh_code'):
                data['sh_code'] = DocumentNumberService.generate_next_number("TblSchedule")
            if request.user and request.user.is_authenticated and 'created_by' not in data:
                data['created_by'] = request.user.id
        elif is_many:
            shared_sh_code = DocumentNumberService.generate_next_number("TblSchedule") if len(data) > 0 else None
            new_data = []
            for item in data:
                if isinstance(item, dict):
                    item_copy = item.copy()
                    if not item_copy.get('sh_code') and shared_sh_code:
                        item_copy['sh_code'] = shared_sh_code
                    if request.user and request.user.is_authenticated and 'created_by' not in item_copy:
                        item_copy['created_by'] = request.user.id
                    new_data.append(item_copy)
                else:
                    new_data.append(item)
            data = new_data

        serializer = app_serializers.TblScheduleSerializer(data=data, many=is_many)
        if serializer.is_valid():
            instances = serializer.save()
            self._invalidate_cache()
            from notificationapp.publishers import EventPublisher
            if is_many:
                for inst in instances:
                    EventPublisher.publish(
                        event_type="AGENCY_SCHEDULE_CREATED",
                        instance=inst,
                        user=request.user
                    )
            else:
                EventPublisher.publish(
                    event_type="AGENCY_SCHEDULE_CREATED",
                    instance=instances,
                    user=request.user
                )
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[
            OpenApiParameter(name='id', type=OpenApiTypes.STR, required=False, description="ID of the item"),
            OpenApiParameter(name='sh_code', type=OpenApiTypes.STR, required=False, description="Schedule Code to fetch consolidated details"),
        ],
        responses={200: OpenApiTypes.OBJECT})
    def get(self, request, sh_code=None, *args, **kwargs):
        try:
            target_sh_code = sh_code or request.query_params.get('sh_code') or request.query_params.get('code')
            if not target_sh_code and request.query_params:
                for param_key in request.query_params.keys():
                    for prefix in ('by-code/', 'by-sh-code/', 'sh_code/', 'sh-code/'):
                        if param_key.startswith(prefix):
                            extracted_code = param_key.split(prefix, 1)[1].strip().strip('/')
                            if extracted_code:
                                target_sh_code = extracted_code
                                break
                    if not target_sh_code and (param_key.startswith('SCH') or param_key.startswith('sch')):
                        target_sh_code = param_key.strip().strip('/')
                    if target_sh_code:
                        break

            raw_id = request.query_params.get('id')
            if not target_sh_code and raw_id and not str(raw_id).isdigit():
                target_sh_code = str(raw_id).strip()

            if not target_sh_code and raw_id and str(raw_id).isdigit():
                sample = app_models.TblSchedule.objects.filter(pk=int(raw_id)).first()
                if sample and sample.sh_code:
                    target_sh_code = sample.sh_code
                elif sample:
                    serializer = app_serializers.TblScheduleAdditionalSerializer(sample)
                    return Response(serializer.data)

            if target_sh_code:
                schedule_rows = list(
                    app_models.TblSchedule.objects
                    .select_related(
                        'sh_order_id', 'sh_order_id__so_cutomer_id', 'sh_order_id__so_supplier_id',
                        'sh_order_detail_id', 'sh_product_id', 'sh_product_id__p_uom',
                        'sh_sales_person', 'sh_supplier_id', 'sh_store_code'
                    )
                    .filter((Q(deleted=False) | Q(deleted__isnull=True)) & Q(sh_code=target_sh_code))
                    .order_by('id')
                )
                if not schedule_rows:
                    return Response({"Error": f"Schedule with code {target_sh_code} not found"}, status=status.HTTP_404_NOT_FOUND)

                first_row = schedule_rows[0]
                order = first_row.sh_order_id
                cust = getattr(order, 'so_cutomer_id', None) if order else None
                supp = first_row.sh_supplier_id or (getattr(order, 'so_supplier_id', None) if order else None)
                sp = first_row.sh_sales_person
                store = first_row.sh_store_code

                products = []
                for r in schedule_rows:
                    p = r.sh_product_id
                    uom_obj = getattr(p, 'p_uom', None) if p else None
                    od = r.sh_order_detail_id
                    products.append({
                        'id': r.id,
                        'sh_code': r.sh_code,
                        'sh_order_detail_id': r.sh_order_detail_id_id,
                        'product_id': p.id if p else None,
                        'product_code': getattr(p, 'p_code', '') if p else '',
                        'product_name': getattr(p, 'p_name', '') if p else '',
                        'product_article_no': getattr(p, 'p_article_no', '') if p else '',
                        'uom': getattr(uom_obj, 'uom_name', '') if uom_obj else '',
                        'sh_order_quantity': float(r.sh_order_quantity) if r.sh_order_quantity is not None else 0.0,
                        'sh_sheduled_quantity': float(r.sh_sheduled_quantity) if r.sh_sheduled_quantity is not None else 0.0,
                        'price': float(od.price) if (od and hasattr(od, 'price') and od.price is not None) else 0.0,
                        'selling_price': float(od.selling_price) if (od and hasattr(od, 'selling_price') and od.selling_price is not None) else 0.0,
                        'order_description': getattr(od, 'order_description', '') if od else '',
                        'approvalflow': bool(getattr(r, 'approvalflow', False)),
                        'approvalstatus': getattr(r, 'approvalstatus', None),
                        'sh_date': r.sh_date.isoformat() if r.sh_date else None,
                        'sup_sh_date': r.sup_sh_date.isoformat() if r.sup_sh_date else None,
                        'sh_remarks': r.sh_remarks or ''
                    })

                return Response({
                    'sh_code': first_row.sh_code,
                    'schedule_code': first_row.sh_code,
                    'sh_type': first_row.sh_type,
                    'sh_date': first_row.sh_date.isoformat() if first_row.sh_date else None,
                    'sup_sh_date': first_row.sup_sh_date.isoformat() if first_row.sup_sh_date else None,
                    'sh_status': bool(first_row.sh_status),
                    'sh_record_status': getattr(first_row, 'sh_record_status', None) or 'Active',
                    'approvalstatus': getattr(first_row, 'approvalstatus', None),
                    'approvalflow': bool(getattr(first_row, 'approvalflow', False)),
                    'sh_remarks': first_row.sh_remarks or '',
                    'sh_supplier_po_no': first_row.sh_supplier_po_no or '',
                    'com_key': first_row.com_key,
                    'order': {
                        'id': order.id if order else None,
                        'so_code': getattr(order, 'so_code', '') if order else '',
                        'so_order_date': order.so_order_date.isoformat() if (order and hasattr(order, 'so_order_date') and order.so_order_date) else None,
                        'customer_id': cust.id if cust else None,
                        'customer_name': getattr(cust, 'com_name', '') if cust else '',
                        'customer_po_no': getattr(order, 'so_cus_pono', '') if order else '',
                        'supplier_sc_no': getattr(order, 'so_sup_scno', '') if order else '',
                    } if order else None,
                    'sh_order_id': app_serializers.represent_master_order(order),
                    'order_no': getattr(order, 'so_code', '') if order else '',
                    'customer_po_no': getattr(order, 'so_cus_pono', '') if order else '',
                    'supplier_sc_no': getattr(order, 'so_sup_scno', '') if order else '',
                    'customer_name': getattr(cust, 'com_name', '') if cust else '',
                    'supplier_name': getattr(supp, 'com_name', '') if supp else '',
                    'sh_supplier_id': app_serializers.represent_company(supp),
                    'sales_person': {
                        'id': sp.id if sp else None,
                        'username': getattr(sp, 'username', '') if sp else '',
                        'display_name': getattr(sp, 'display_name', '') or getattr(sp, 'first_name', '') if sp else ''
                    } if sp else None,
                    'store': {
                        'id': store.id if store else None,
                        'sm_code': getattr(store, 'sm_code', '') if store else '',
                        'sm_name': getattr(store, 'sm_name', '') if store else '',
                    } if store else None,
                    'total_products': len(products),
                    'products': products
                })

            order_id = request.query_params.get('order_id') or request.query_params.get('sh_order_id')
            for_dropdown = request.query_params.get('for_dropdown', '').lower() in ['true', '1'] or request.query_params.get('dropdown', '').lower() in ['true', '1']
            qs = app_models.TblSchedule.objects.filter(Q(deleted=False) | Q(deleted__isnull=True))
            if order_id:
                qs = qs.filter(sh_order_id=order_id)
            if for_dropdown:
                qs = qs.filter(get_approval_dropdown_q())
            modules = list(
                qs.select_related(
                    'sh_order_id', 'sh_order_id__so_cutomer_id', 'sh_order_id__so_supplier_id',
                    'sh_order_detail_id', 'sh_product_id', 'sh_product_id__p_uom',
                    'sh_sales_person', 'sh_supplier_id', 'sh_store_code'
                ).order_by('-id')[:1000]
            )
            formatted_data = format_grouped_agency_schedule_rows(modules)
            return Response(formatted_data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @staticmethod
    def _sync_schedule_group_approval(instances):
        """Propagate approvalstatus from updated schedule rows to sibling rows sharing sh_code."""
        synced_pks = {inst.pk for inst in instances if getattr(inst, 'pk', None)}
        seen_codes = set()
        for inst in instances:
            sh_code = getattr(inst, 'sh_code', None)
            approvalstatus = getattr(inst, 'approvalstatus', None)
            if not sh_code or not approvalstatus or sh_code in seen_codes:
                continue
            seen_codes.add(sh_code)
            app_models.TblSchedule.objects.filter(
                Q(deleted=False) | Q(deleted__isnull=True),
                sh_code=sh_code,
            ).exclude(pk__in=synced_pks).update(approvalstatus=approvalstatus)

    @extend_schema(request=app_serializers.TblScheduleSerializer(many=True), responses={200: app_serializers.TblScheduleSerializer(many=True)})
    def put(self, request, *args, **kwargs):
        try:
            is_many = isinstance(request.data, list)
            if not is_many:
                id = request.data.get('id')
                module = get_object_or_404(app_models.TblSchedule, pk=id)
                data = request.data.copy()
                data['last_updated_by'] = request.user.id
                serializer = app_serializers.TblScheduleSerializer(instance=module, data=data, partial=True)
                if serializer.is_valid():
                    instance = serializer.save()
                    self._sync_schedule_group_approval([instance])
                    self._invalidate_cache()
                    from notificationapp.publishers import EventPublisher
                    EventPublisher.publish(
                        event_type="AGENCY_SCHEDULE_UPDATED",
                        instance=instance,
                        user=request.user
                    )
                    return Response(serializer.data)
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

            updated_instances = []
            with transaction.atomic():
                for item in request.data:
                    sched_id = item.get('id')
                    module = get_object_or_404(app_models.TblSchedule, pk=sched_id)
                    item_data = dict(item, last_updated_by=request.user.id)
                    serializer = app_serializers.TblScheduleSerializer(instance=module, data=item_data, partial=True)
                    if serializer.is_valid():
                        inst = serializer.save()
                        updated_instances.append(inst)
                    else:
                        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

                self._sync_schedule_group_approval(updated_instances)
                self._invalidate_cache()
                from notificationapp.publishers import EventPublisher
                for instance in updated_instances:
                    EventPublisher.publish(
                        event_type="AGENCY_SCHEDULE_UPDATED",
                        instance=instance,
                        user=request.user
                    )
            response_serializer = app_serializers.TblScheduleSerializer(updated_instances, many=True)
            return Response(response_serializer.data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblScheduleSerializer(many=True), responses={200: app_serializers.TblScheduleSerializer(many=True)})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            is_many = isinstance(request.data, list)
            if not is_many:
                id = request.data.get('id')
                module = get_object_or_404(app_models.TblSchedule, pk=id)
                data = request.data.copy()
                data['last_updated_by'] = request.user.id
                serializer = app_serializers.TblScheduleSerializer(instance=module, data=data, partial=True)
                if serializer.is_valid():
                    instance = serializer.save()
                    self._sync_schedule_group_approval([instance])
                    self._invalidate_cache()
                    from notificationapp.publishers import EventPublisher
                    EventPublisher.publish(
                        event_type="AGENCY_SCHEDULE_UPDATED",
                        instance=instance,
                        user=request.user
                    )
                    return Response(serializer.data)
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

            updated_instances = []
            with transaction.atomic():
                for item in request.data:
                    sched_id = item.get('id')
                    module = get_object_or_404(app_models.TblSchedule, pk=sched_id)
                    item_data = dict(item, last_updated_by=request.user.id)
                    serializer = app_serializers.TblScheduleSerializer(instance=module, data=item_data, partial=True)
                    if serializer.is_valid():
                        inst = serializer.save()
                        updated_instances.append(inst)
                    else:
                        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

                self._sync_schedule_group_approval(updated_instances)
                self._invalidate_cache()
                from notificationapp.publishers import EventPublisher
                for instance in updated_instances:
                    EventPublisher.publish(
                        event_type="AGENCY_SCHEDULE_UPDATED",
                        instance=instance,
                        user=request.user
                    )
            response_serializer = app_serializers.TblScheduleSerializer(updated_instances, many=True)
            return Response(response_serializer.data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=417)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=True, description="ID of the item")],
        responses={200: OpenApiTypes.OBJECT}
    )
    def delete(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            module = get_object_or_404(app_models.TblSchedule, pk=id)
            return _handle_agency_record_delete(
                request,
                module,
                "AGENCY_SCHEDULE_DELETED",
                "Deleted successfully",
                self._invalidate_cache,
            )
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class TblScheduleByCodeView(APIView):
    """
    Fetch an agency schedule and all its created products by its autogenerated code (sh_code).
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request, sh_code, *args, **kwargs):
        return TblScheduleCRUD().get(request, sh_code=sh_code, *args, **kwargs)


class TblScheduleAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    serializer_class = app_serializers.TblScheduleAdditionalSerializer

    def get_queryset(self):
        qs = app_models.TblSchedule.objects.select_related(
            'sh_order_id', 'sh_order_detail_id', 'sh_product_id', 'sh_sales_person', 'sh_store_code'
        ).filter(Q(deleted=False) | Q(deleted__isnull=True))
        order_id = self.request.query_params.get('sh_order_id') or self.request.query_params.get('order_id')
        if order_id:
            qs = qs.filter(sh_order_id_id=order_id)
        return qs.order_by('-id')

    @extend_schema(
        parameters=[
            OpenApiParameter(name='sh_order_id', type=OpenApiTypes.INT, required=False, description="Filter schedules by order ID"),
            OpenApiParameter(name='order_id', type=OpenApiTypes.INT, required=False, description="Alias for sh_order_id"),
        ],
        responses={200: app_serializers.TblScheduleAdditionalSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            page = request.query_params.get('page', '1')
            order_id = request.query_params.get('sh_order_id') or request.query_params.get('order_id') or ''
            try:
                cache.delete(f"tblschedule_additional_order_{order_id}_page_{page}")
            except Exception:
                pass
            cache_key = f"tblschedule_additional_order_{order_id}_v2_page_{page}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = self.get_queryset()
            return paginate_and_render_grouped_agency_schedules(self, request, queryset, cache_key)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblScheduleByOrderView(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    serializer_class = app_serializers.TblScheduleAdditionalSerializer

    @extend_schema(
        parameters=[
            OpenApiParameter(name='order_id', type=OpenApiTypes.INT, required=False, description="Order ID to filter schedule details"),
            OpenApiParameter(name='paginate', type=OpenApiTypes.BOOL, required=False, description="Set to false for unpaginated list"),
        ],
        responses={200: app_serializers.TblScheduleAdditionalSerializer(many=True)}
    )
    def get(self, request, order_id=None, *args, **kwargs):
        try:
            oid = order_id or request.query_params.get('order_id') or request.query_params.get('sh_order_id')
            if not oid:
                return Response({"Error": "order_id parameter is required"}, status=status.HTTP_400_BAD_REQUEST)

            queryset = app_models.TblSchedule.objects.select_related(
                'sh_order_id', 'sh_order_detail_id', 'sh_product_id', 'sh_sales_person', 'sh_store_code'
            ).filter(
                (Q(deleted=False) | Q(deleted__isnull=True)) & Q(sh_order_id_id=oid)
            ).order_by('-id')

            for_dropdown = request.query_params.get('for_dropdown', '').lower() in ['true', '1'] or request.query_params.get('dropdown', '').lower() in ['true', '1']
            paginate_param = request.query_params.get('paginate', 'true').lower()
            if for_dropdown or paginate_param == 'false':
                queryset = queryset.filter(get_approval_dropdown_q())
            if paginate_param == 'false':
                serializer = self.get_serializer(queryset, many=True)
                return Response(serializer.data, status=status.HTTP_200_OK)

            paginated_qs = self.paginate_queryset(queryset)
            if paginated_qs is not None:
                serializer = self.get_serializer(paginated_qs, many=True)
                return self.get_paginated_response(serializer.data)

            serializer = self.get_serializer(queryset, many=True)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class TblScheduleByShCodeView(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    serializer_class = app_serializers.TblScheduleSerializer

    @extend_schema(
        parameters=[
            OpenApiParameter(name='sh_code', type=OpenApiTypes.STR, required=False, description="Schedule Code (e.g. SCH0011336) to filter products/schedules"),
            OpenApiParameter(name='paginate', type=OpenApiTypes.BOOL, required=False, description="Set to false for unpaginated list"),
        ],
        responses={200: app_serializers.TblScheduleSerializer(many=True)}
    )
    def get(self, request, sh_code=None, *args, **kwargs):
        try:
            code = sh_code or request.query_params.get('sh_code')
            if not code:
                return Response({"Error": "sh_code parameter is required"}, status=status.HTTP_400_BAD_REQUEST)
            return TblScheduleCRUD().get(request, sh_code=code, *args, **kwargs)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class TblScheduleSearch(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblSchedule.objects.all()
    serializer_class = app_serializers.TblScheduleSerializer

    @extend_schema(
        parameters=[OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False)],
        responses={200: app_serializers.TblScheduleSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = data.get('search', '')
            page = data.get('page', '1')
            cache_key = f"tblschedule_search_{search}_page_{page}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblSchedule.objects.select_related(
                'sh_order_id', 'sh_order_id__so_cutomer_id', 'sh_order_id__so_supplier_id',
                'sh_product_id', 'sh_sales_person', 'sh_order_detail_id', 'sh_supplier_id'
            ).filter(
                Q(sh_code__icontains=search) |
                Q(sh_remarks__icontains=search) |
                Q(sh_supplier_po_no__icontains=search) |
                Q(sh_order_id__so_code__icontains=search) |
                Q(sh_order_id__so_cus_pono__icontains=search) |
                Q(sh_order_id__so_sup_scno__icontains=search) |
                Q(sh_order_id__so_cutomer_id__com_name__icontains=search) |
                Q(sh_order_id__so_cutomer_id__com_displayname__icontains=search) |
                Q(sh_order_id__so_cutomer_id__com_code__icontains=search) |
                Q(sh_order_id__so_supplier_id__com_name__icontains=search) |
                Q(sh_order_id__so_supplier_id__com_displayname__icontains=search) |
                Q(sh_order_id__so_supplier_id__com_code__icontains=search) |
                Q(sh_supplier_id__com_name__icontains=search) |
                Q(sh_supplier_id__com_displayname__icontains=search) |
                Q(sh_supplier_id__com_code__icontains=search) |
                Q(sh_product_id__p_code__icontains=search) |
                Q(sh_product_id__p_name__icontains=search)
            ).order_by('-id')
            return paginate_and_render_grouped_agency_schedules(self, request, qs, cache_key)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblScheduleFilter(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblSchedule.objects.all()
    serializer_class = app_serializers.TblScheduleSerializer
    
    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False, description="Start date (YYYY-MM-DD)"),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False, description="End date (YYYY-MM-DD)"),
            OpenApiParameter(name='page', type=OpenApiTypes.STR, required=False, description="Page number for pagination"),
            OpenApiParameter(name='paginate', type=OpenApiTypes.STR, required=False, description="Enable pagination (true/false)"),
            OpenApiParameter(name='order', type=OpenApiTypes.STR, required=False, description="Filter by Master Order ID(s) or Order Code"),
            OpenApiParameter(name='order_id', type=OpenApiTypes.STR, required=False, description="Alias for order"),
            OpenApiParameter(name='customer', type=OpenApiTypes.STR, required=False, description="Filter by Customer ID(s) or Customer Name/Code"),
            OpenApiParameter(name='customer_id', type=OpenApiTypes.STR, required=False, description="Alias for customer"),
            OpenApiParameter(name='supplier', type=OpenApiTypes.STR, required=False, description="Filter by Supplier ID(s) or Supplier Name/Code"),
            OpenApiParameter(name='supplier_id', type=OpenApiTypes.STR, required=False, description="Alias for supplier"),
            OpenApiParameter(name='sales_person', type=OpenApiTypes.STR, required=False, description="Filter by Sales Person ID(s) or Username/Name"),
            OpenApiParameter(name='sales_person_id', type=OpenApiTypes.STR, required=False, description="Alias for sales_person"),
            OpenApiParameter(name='product', type=OpenApiTypes.STR, required=False, description="Filter by Product ID(s) or Product Name/Code"),
            OpenApiParameter(name='product_id', type=OpenApiTypes.STR, required=False, description="Alias for product"),
            OpenApiParameter(name='code', type=OpenApiTypes.STR, required=False, description="Filter by Schedule Code or Supplier PO No"),
            OpenApiParameter(name='sh_code', type=OpenApiTypes.STR, required=False, description="Alias for code"),
            OpenApiParameter(name='supplier_po_no', type=OpenApiTypes.STR, required=False, description="Filter by Supplier PO No"),
            OpenApiParameter(name='sh_supplier_po_no', type=OpenApiTypes.STR, required=False, description="Alias for supplier_po_no"),
            OpenApiParameter(name='supplier_sc_no', type=OpenApiTypes.STR, required=False, description="Filter by Supplier SC No"),
            OpenApiParameter(name='customer_po_no', type=OpenApiTypes.STR, required=False, description="Filter by Customer PO No"),
            OpenApiParameter(name='status', type=OpenApiTypes.STR, required=False, description="Filter by Schedule Status"),
            OpenApiParameter(name='com_key', type=OpenApiTypes.STR, required=False, description="Company Key filter"),
            OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False, description="Universal search across schedule code, order, supplier PO no, SC no, customer, product"),
        ],
        responses={200: app_serializers.TblScheduleSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = get_request_data(request)
            from_val = data.get('from', '') or data.get('from_date', '') or data.get('fromDate', '') or data.get('start_date', '')
            to_val = data.get('to', '') or data.get('to_date', '') or data.get('toDate', '') or data.get('end_date', '')
            page = data.get('page', '1')
            paginate = is_paginate_enabled(data)

            order_val = data.get('order') or data.get('order_id') or data.get('orderId') or data.get('order_no') or data.get('sh_order_id')
            customer_val = data.get('customer') or data.get('customer_id') or data.get('customerId') or data.get('customer_ids') or data.get('customer_name')
            supplier_val = data.get('supplier') or data.get('supplier_id') or data.get('supplierId') or data.get('supplier_ids') or data.get('supplier_name') or data.get('sh_supplier_id')
            sales_person_val = data.get('sales_person') or data.get('sales_person_id') or data.get('salesPersonId') or data.get('sh_sales_person')
            product_val = data.get('product') or data.get('product_id') or data.get('productId') or data.get('product_name') or data.get('sh_product_id')
            code_val = data.get('code', '') or data.get('sh_code', '')
            sup_po_val = data.get('supplier_po_no', '') or data.get('sh_supplier_po_no', '')
            sup_sc_val = data.get('supplier_sc_no', '') or data.get('so_sup_scno', '')
            cus_po_val = data.get('customer_po_no', '') or data.get('so_cus_pono', '')
            approvalstatus_val, status_val, approvalflow_val = extract_approval_filter_params(data)
            com_key_val = data.get('com_key', '')
            search_val = data.get('search') or data.get('q') or data.get('search_query')

            import hashlib
            query_hash = hashlib.md5(str(dict(sorted(data.items()))).encode()).hexdigest()
            cache_key = f"tblschedule_filter_{query_hash}_page_{page}_pag_{paginate}"
            cached_data = cache.get(cache_key)
            if cached_data:
                return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblSchedule.objects.select_related(
                'sh_order_id', 'sh_order_detail_id', 'sh_product_id', 'sh_sales_person', 'sh_supplier_id',
                'sh_order_id__so_cutomer_id', 'sh_order_id__so_supplier_id', 'created_by'
            ).filter(
                Q(deleted=False) | Q(deleted__isnull=True)
            ).order_by('-id')

            if from_val and to_val:
                if len(str(from_val)) <= 10 and len(str(to_val)) <= 10:
                    qs = qs.filter(sh_date__range=[f"{from_val} 00:00:00", f"{to_val} 23:59:59"])
                else:
                    qs = qs.filter(sh_date__range=[from_val, to_val])
            elif from_val:
                qs = qs.filter(sh_date__gte=f"{from_val} 00:00:00" if len(str(from_val)) <= 10 else from_val)
            elif to_val:
                qs = qs.filter(sh_date__lte=f"{to_val} 23:59:59" if len(str(to_val)) <= 10 else to_val)

            if order_val and str(order_val).strip() != '':
                o_ids = parse_id_list(order_val)
                o_q = Q()
                if o_ids:
                    o_q |= Q(sh_order_id__in=o_ids)
                o_str = str(order_val).strip()
                o_q |= Q(sh_order_id__so_code__icontains=o_str)
                qs = qs.filter(o_q)

            if customer_val and str(customer_val).strip() != '':
                c_ids = parse_id_list(customer_val)
                cust_q = Q()
                if c_ids:
                    cust_q |= Q(sh_order_id__so_cutomer_id__in=c_ids)
                c_str = str(customer_val).strip()
                cust_q |= Q(sh_order_id__so_cutomer_id__com_name__icontains=c_str) | Q(sh_order_id__so_cutomer_id__com_displayname__icontains=c_str)
                qs = qs.filter(cust_q)

            if supplier_val and str(supplier_val).strip() != '':
                sup_ids = parse_id_list(supplier_val)
                sup_q = Q()
                if sup_ids:
                    sup_q |= Q(sh_supplier_id__in=sup_ids) | Q(sh_order_id__so_supplier_id__in=sup_ids)
                sup_str = str(supplier_val).strip()
                sup_q |= Q(sh_supplier_id__com_name__icontains=sup_str) | Q(sh_order_id__so_supplier_id__com_name__icontains=sup_str)
                qs = qs.filter(sup_q)

            if sales_person_val and str(sales_person_val).strip() != '':
                sp_ids = parse_id_list(sales_person_val)
                sp_q = Q()
                if sp_ids:
                    sp_q |= Q(sh_sales_person__in=sp_ids)
                sp_str = str(sales_person_val).strip()
                sp_q |= Q(sh_sales_person__username__icontains=sp_str) | Q(sh_sales_person__first_name__icontains=sp_str) | Q(sh_sales_person__last_name__icontains=sp_str)
                qs = qs.filter(sp_q)

            if product_val and str(product_val).strip() != '':
                p_ids = parse_id_list(product_val)
                prod_q = Q()
                if p_ids:
                    prod_q |= Q(sh_product_id__in=p_ids)
                p_str = str(product_val).strip()
                prod_q |= Q(sh_product_id__p_name__icontains=p_str) | Q(sh_product_id__p_code__icontains=p_str)
                qs = qs.filter(prod_q)

            if code_val and str(code_val).strip() != '':
                c_search = str(code_val).strip()
                qs = qs.filter(
                    Q(sh_code__icontains=c_search) |
                    Q(sh_supplier_po_no__icontains=c_search)
                )

            if sup_po_val and str(sup_po_val).strip() != '':
                qs = qs.filter(sh_supplier_po_no__icontains=str(sup_po_val).strip())

            if sup_sc_val and str(sup_sc_val).strip() != '':
                qs = qs.filter(sh_order_id__so_sup_scno__icontains=str(sup_sc_val).strip())

            if cus_po_val and str(cus_po_val).strip() != '':
                qs = qs.filter(sh_order_id__so_cus_pono__icontains=str(cus_po_val).strip())

            if status_val and status_val.lower() != 'all' and not is_approval_filter_keyword(status_val):
                if status_val.isdigit():
                    qs = qs.filter(sh_status=int(status_val))
                else:
                    qs = qs.filter(sh_status__iexact=status_val)

            qs = apply_approval_status_filter(
                qs,
                app_models.TblSchedule,
                approvalstatus_val=approvalstatus_val,
                status_val=status_val,
                approvalflow_val=approvalflow_val,
            )

            if com_key_val and str(com_key_val).strip().isdigit():
                qs = qs.filter(com_key=int(str(com_key_val).strip()))

            if search_val and str(search_val).strip() != '':
                s_query = str(search_val).strip()
                qs = qs.filter(
                    Q(sh_code__icontains=s_query) |
                    Q(sh_supplier_po_no__icontains=s_query) |
                    Q(sh_order_id__so_code__icontains=s_query) |
                    Q(sh_order_id__so_sup_scno__icontains=s_query) |
                    Q(sh_order_id__so_cus_pono__icontains=s_query) |
                    Q(sh_order_id__so_cutomer_id__com_name__icontains=s_query) |
                    Q(sh_supplier_id__com_name__icontains=s_query) |
                    Q(sh_product_id__p_name__icontains=s_query)
                )

            qs = qs.distinct()

            return paginate_and_render_grouped_agency_schedules(self, request, qs, cache_key)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

    def post(self, request, *args, **kwargs):
        return self.get(request, *args, **kwargs)


class TblScheduleExport(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: OpenApiTypes.BINARY})
    def get(self, request, *args, **kwargs):
        import csv
        from django.http import StreamingHttpResponse

        class Echo:
            def write(self, value):
                return value

        def code_writer(row):
            pseudo_buffer = Echo()
            writer = csv.writer(pseudo_buffer)
            return writer.writerow(row)

        queryset = exclude_deleted(
            app_models.TblSchedule.objects.select_related(
                'sh_order_id',
                'sh_order_detail_id',
                'sh_product_id',
                'sh_product_id__p_uom',
                'sh_sales_person',
                'sh_store_code'
            ),
            "",
        ).filter(
            Q(sh_order_id__isnull=True) | Q(sh_order_id__deleted=False) | Q(sh_order_id__deleted__isnull=True)
        )

        approvalstatus_val, status_val, approvalflow_val = extract_approval_filter_params(request.query_params, allow_status_fallback=False)
        queryset = apply_approval_status_filter(
            queryset,
            app_models.TblSchedule,
            approvalstatus_val=approvalstatus_val,
            status_val=status_val,
            approvalflow_val=approvalflow_val,
            allow_status_fallback=False,
        )
        queryset = queryset.order_by('id')

        def stream_csv():
            yield code_writer([
                "Schedule Code",
                "Schedule Type",
                "Order Code",
                "Order Detail PO",
                "Product Code",
                "Product Name",
                "Sales Person",
                "Store Code",
                "Store Name",
                "Order Quantity",
                "Scheduled Quantity",
                "UOM",
                "Schedule Date",
                "Approval Status",
                "Status",
                "Remarks",
                "Supplier Schedule Date"
            ])
            
            for schedule in queryset.iterator(chunk_size=10000):
                order_code = schedule.sh_order_id.so_code if schedule.sh_order_id else ""
                order_detail = schedule.sh_order_detail_id.agen_trad_po if schedule.sh_order_detail_id else ""
                product_code = schedule.sh_product_id.p_code if schedule.sh_product_id else ""
                product_name = schedule.sh_product_id.p_name if schedule.sh_product_id else ""
                sales_person = resolve_user_label(schedule.sh_sales_person)
                store_code = schedule.sh_store_code.sm_code if schedule.sh_store_code else ""
                store_name = schedule.sh_store_code.sm_name if schedule.sh_store_code else ""
                uom_name = resolve_uom_name(product=schedule.sh_product_id, order_detail=schedule.sh_order_detail_id)
                
                yield code_writer([
                    schedule.sh_code or "",
                    schedule.sh_type if schedule.sh_type is not None else "",
                    order_code,
                    order_detail,
                    product_code,
                    product_name,
                    sales_person,
                    store_code,
                    store_name,
                    schedule.sh_order_quantity if schedule.sh_order_quantity is not None else "",
                    schedule.sh_sheduled_quantity if schedule.sh_sheduled_quantity is not None else "",
                    uom_name,
                    schedule.sh_date.strftime("%Y-%m-%d %H:%M:%S") if schedule.sh_date else "",
                    resolve_approval_label(schedule),
                    "Active" if schedule.sh_status else "Inactive",
                    schedule.sh_remarks or "",
                    schedule.sup_sh_date.strftime("%Y-%m-%d %H:%M:%S") if schedule.sup_sh_date else ""
                ])

        response = StreamingHttpResponse(stream_csv(), content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="schedules_export.csv"'
        return response



#===================TblShipmentHeader Model API's===============================#
class TblShipmentHeaderCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated] 

    def _invalidate_cache(self):
        cache.clear()

    @extend_schema(request=app_serializers.TblShipmentHeaderSerializer, responses={201: app_serializers.TblShipmentHeaderSerializer})
    def post(self, request, *args, **kwargs):
        serializer = app_serializers.TblShipmentHeaderSerializer(data=request.data)
        if serializer.is_valid():
            instance = serializer.save()
            self._invalidate_cache()
            from notificationapp.publishers import EventPublisher
            EventPublisher.publish(
                event_type="AGENCY_SHIPMENT_CREATED",
                instance=instance,
                user=request.user
            )
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=False, description="ID of the item")],
        responses={200: app_serializers.TblShipmentHeaderSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id') or request.query_params.get('shipment_id') or request.query_params.get('s_id') or kwargs.get('id') or kwargs.get('pk')
            if id:
                module = get_object_or_404(app_models.TblShipmentHeader, pk=id)
                details_qs = list(app_models.TblShipmentDetails.objects.filter(sd_pid=module.id))
                serializer = app_serializers.TblShipmentHeaderSerializer(module, context={'grouped_details': {module.id: details_qs}})
                return Response(serializer.data)
            else:
                modules = list(app_models.TblShipmentHeader.objects.all().order_by('-id')[:1000])
                header_ids = [h.id for h in modules]
                details_qs = app_models.TblShipmentDetails.objects.filter(sd_pid__in=header_ids)
                grouped_details = {}
                for detail in details_qs:
                    pid = int(detail.sd_pid) if detail.sd_pid is not None else None
                    if pid is not None:
                        grouped_details.setdefault(pid, []).append(detail)
                serializer = app_serializers.TblShipmentHeaderSerializer(modules, many=True, context={'grouped_details': grouped_details})
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblShipmentHeaderSerializer, responses={200: app_serializers.TblShipmentHeaderSerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id') or request.query_params.get('id') or kwargs.get('id') or kwargs.get('pk')
            module = get_object_or_404(app_models.TblShipmentHeader, pk=id)
            serializer = app_serializers.TblShipmentHeaderSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                instance = serializer.save()
                self._invalidate_cache()
                from notificationapp.publishers import EventPublisher
                EventPublisher.publish(
                    event_type="AGENCY_SHIPMENT_UPDATED",
                    instance=instance,
                    user=request.user
                )
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblShipmentHeaderSerializer, responses={200: app_serializers.TblShipmentHeaderSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            id = request.data.get('id') or request.query_params.get('id') or kwargs.get('id') or kwargs.get('pk')
            module = get_object_or_404(app_models.TblShipmentHeader, pk=id)
            serializer = app_serializers.TblShipmentHeaderSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                instance = serializer.save()
                self._invalidate_cache()
                from notificationapp.publishers import EventPublisher
                EventPublisher.publish(
                    event_type="AGENCY_SHIPMENT_UPDATED",
                    instance=instance,
                    user=request.user
                )
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=417)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=True, description="ID of the item")],
        responses={200: OpenApiTypes.OBJECT}
    )
    def delete(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            module = get_object_or_404(app_models.TblShipmentHeader, pk=id)
            return _handle_agency_record_delete(
                request,
                module,
                "AGENCY_SHIPMENT_DELETED",
                "Deleted successfully",
                self._invalidate_cache,
            )
            return _handle_agency_record_delete(
                request,
                module,
                "AGENCY_SHIPMENT_DELETED",
                "Deleted successfully",
                self._invalidate_cache,
            )
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class ShipmentOrderCommissionAPIView(APIView):
    """
    Returns Order Commission Details for a given Agency Shipment ID.
    Supports lookup via URL parameter or query parameter:
      - GET /api/agencyapp/tblshipmentheader/order-commission/<shipment_id>/
      - GET /api/agencyapp/tblshipmentheader/order-commission/?shipment_id=<shipment_id>
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name='shipment_id',
                type=OpenApiTypes.STR,
                required=False,
                description="Shipment ID (pk) or Shipment Code (s_code)"
            )
        ],
        responses={200: OpenApiTypes.OBJECT},
        description="Get order commission details for a given agency shipment."
    )
    def get(self, request, shipment_id=None, *args, **kwargs):
        try:
            raw_id = (
                shipment_id
                or request.query_params.get('shipment_id')
                or request.query_params.get('id')
                or request.query_params.get('s_id')
                or kwargs.get('id')
                or kwargs.get('pk')
            )
            if not raw_id:
                return Response(
                    {"Error": "'shipment_id' parameter is required."},
                    status=status.HTTP_400_BAD_REQUEST
                )

            str_val = str(raw_id).strip()
            shipment = None
            if str_val.isdigit():
                shipment = app_models.TblShipmentHeader.objects.filter(pk=int(str_val)).exclude(deleted=True).first()
            if not shipment:
                shipment = app_models.TblShipmentHeader.objects.filter(s_code__iexact=str_val).exclude(deleted=True).first()

            if not shipment:
                return Response(
                    {"Error": f"Shipment '{raw_id}' not found."},
                    status=status.HTTP_404_NOT_FOUND
                )

            # 1. Collect schedules
            schedules = list(shipment.s_schedules.select_related(
                'sh_order_id', 'sh_order_id__so_cutomer_id', 'sh_order_id__so_supplier_id',
                'sh_order_id__so_sales_person_id', 'sh_order_id__so_cus_payment_term_id', 'sh_product_id'
            ).all())

            # Fallback legacy parsing
            if not schedules and getattr(shipment, 's_schedule_id', None):
                try:
                    sch_ids = [int(s.strip()) for s in str(shipment.s_schedule_id).split(',') if s.strip().isdigit()]
                    if sch_ids:
                        schedules = list(app_models.TblSchedule.objects.filter(id__in=sch_ids).select_related(
                            'sh_order_id', 'sh_order_id__so_cutomer_id', 'sh_order_id__so_supplier_id',
                            'sh_order_id__so_sales_person_id', 'sh_order_id__so_cus_payment_term_id', 'sh_product_id'
                        ))
                except Exception:
                    pass

            # Also check shipment details for linked schedules
            shipment_details = list(app_models.TblShipmentDetails.objects.filter(sd_pid=shipment.id).select_related(
                'sd_schedule_id', 'sd_schedule_id__sh_order_id', 'sd_product_id'
            ))
            for detail in shipment_details:
                if detail.sd_schedule_id and detail.sd_schedule_id not in schedules:
                    schedules.append(detail.sd_schedule_id)

            # 2. Extract unique orders
            orders_map = {}
            for sch in schedules:
                order = getattr(sch, 'sh_order_id', None)
                if order and order.id not in orders_map:
                    orders_map[order.id] = order

            # Fallback to s_order_code if no order on schedules
            if not orders_map and getattr(shipment, 's_order_code', None):
                s_ord_str = str(shipment.s_order_code).strip()
                if s_ord_str.isdigit():
                    ord_match = app_models.TblMasterOrder.objects.filter(Q(id=int(s_ord_str)) | Q(so_code=s_ord_str)).first()
                else:
                    ord_match = app_models.TblMasterOrder.objects.filter(so_code=s_ord_str).first()
                if ord_match:
                    orders_map[ord_match.id] = ord_match

            # 3. Build orders breakdown
            orders_list = []
            primary_commission_rate = 0.0
            inv_amt = float(shipment.s_inv_amt or 0.0)

            for ord_id, ord_obj in orders_map.items():
                comm_pct = float(ord_obj.so_commision or 0.0)
                if not primary_commission_rate and comm_pct:
                    primary_commission_rate = comm_pct

                est_commission = round(inv_amt * (comm_pct / 100.0), 2) if comm_pct and inv_amt else 0.0

                orders_list.append({
                    "order_id": ord_obj.id,
                    "order_code": getattr(ord_obj, 'so_code', ''),
                    "order_date": ord_obj.so_order_date.isoformat() if getattr(ord_obj, 'so_order_date', None) else None,
                    "so_commision": comm_pct,
                    "commission_percentage": comm_pct,
                    "customer_po_no": getattr(ord_obj, 'so_cus_pono', None),
                    "supplier_sc_no": getattr(ord_obj, 'so_sup_scno', None),
                    "customer": app_serializers.represent_company(ord_obj.so_cutomer_id),
                    "supplier": app_serializers.represent_company(ord_obj.so_supplier_id),
                    "sales_person": app_serializers.represent_sales_person(ord_obj.so_sales_person_id),
                    "currency": app_serializers.represent_currency(ord_obj.so_cus_currency),
                    "payment_terms": app_serializers.represent_payment_terms(ord_obj.so_cus_payment_term_id),
                    "estimated_commission_amount": est_commission,
                })

            # 4. Check for Debit Note
            debit_notes = list(app_models.TblGeneratedebitnote.objects.filter(
                dn_shipment_id=shipment
            ).filter(Q(deleted=False) | Q(deleted__isnull=True)))

            dn_info = None
            if debit_notes:
                dn = debit_notes[0]
                dn_info = {
                    "id": dn.id,
                    "dn_code": getattr(dn, 'dn_code', ''),
                    "dn_status": dn.dn_status,
                    "dn_shipment_amount": float(dn.dn_shipment_amount or 0.0),
                    "dn_fob_amount": dn.dn_fob_amount or "",
                    "dn_order_codes": dn.dn_order_codes or "",
                    "dn_currency": app_serializers.represent_currency(dn.dn_currency),
                }

            # 5. Check for Commission Receive
            commission_receipts = list(app_models.TblCommissionrecieve.objects.filter(
                cr_shipment_id=shipment
            ).filter(Q(deleted=False) | Q(deleted__isnull=True)))

            cr_info = None
            if commission_receipts:
                cr = commission_receipts[0]
                cr_info = {
                    "id": cr.id,
                    "cr_code": getattr(cr, 'cr_code', ''),
                    "cr_shipment_amount": float(cr.cr_shipment_amount or 0.0),
                    "cr_fab_amount": float(cr.cr_fab_amount or 0.0),
                    "cr_commission_amount": float(cr.cr_commission_amount or 0.0),
                    "cr_commission_recieved": float(cr.cr_commission_recieved or 0.0),
                }

            return Response({
                "shipment_id": shipment.id,
                "shipment_code": getattr(shipment, 's_code', ''),
                "shipment_invoice_no": getattr(shipment, 's_inv_no', ''),
                "shipment_invoice_date": shipment.s_inv_date.isoformat() if getattr(shipment, 's_inv_date', None) else None,
                "shipment_invoice_amount": inv_amt,
                "bl_no": getattr(shipment, 's_bl_no', ''),
                "commission_percentage": primary_commission_rate,
                "commission_received_status": bool(shipment.s_commission_recieved_status),
                "debit_note_status": bool(shipment.s_debit_note_status),
                "customer": app_serializers.represent_company(shipment.s_cust_sup),
                "supplier": app_serializers.represent_company(shipment.s_supplier_id),
                "sales_person": app_serializers.represent_sales_person(shipment.s_sales_person),
                "orders": orders_list,
                "debit_note": dn_info,
                "commission_receipt": cr_info,
            }, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class TblShipmentHeaderCurrencyAPIView(APIView):
    """Returns resolved currency code and ID for a shipment (debit note -> schedule order -> s_order_code)."""
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, shipment_id, *args, **kwargs):
        shipment = get_object_or_404(app_models.TblShipmentHeader, pk=shipment_id)
        from marketingapp.overview_cards import CurrencyConverter
        fallback_curr = None
        if shipment.s_order_code:
            fallback_curr = (
                app_models.TblMasterOrder.objects.filter(so_code=shipment.s_order_code)
                .values_list('so_cus_currency', flat=True)
                .first()
            )
        code, symbol = CurrencyConverter.get_shipment_currency(shipment, fallback_currency=fallback_curr)
        return Response({
            "shipment_id": shipment.id,
            "currency_code": code,
            "currency_symbol": symbol,
        }, status=status.HTTP_200_OK)


class TblShipmentHeaderAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblShipmentHeader.objects.select_related(
        's_cust_sup', 's_supplier_id', 's_sales_person', 'forwarder', 's_mother_vessel_id'
    ).all().order_by('-id')
    serializer_class = app_serializers.TblShipmentHeaderAdditionalSerializer

    @extend_schema(
        responses={200: app_serializers.TblShipmentHeaderAdditionalSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            page = request.query_params.get('page', '1')
            for_dropdown = request.query_params.get('for_dropdown', '').lower() in ['true', '1'] or request.query_params.get('dropdown', '').lower() in ['true', '1']
            cache_key = f"tblshipmentheader_additional_page_{page}{'_dropdown' if for_dropdown else ''}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = self.get_queryset()
            if for_dropdown:
                queryset = queryset.filter(get_approval_dropdown_q())
            paginated_queryset = self.paginate_queryset(queryset)
            if paginated_queryset is not None:
                header_ids = [h.id for h in paginated_queryset]
                details_qs = app_models.TblShipmentDetails.objects.select_related(
                    'sd_schedule_id', 'sd_order_detail_id', 'sd_product_id'
                ).filter(sd_pid__in=header_ids)
                
                grouped_details = {}
                for detail in details_qs:
                    pid = int(detail.sd_pid) if detail.sd_pid is not None else None
                    if pid is not None:
                        grouped_details.setdefault(pid, []).append(detail)
                        
                serialize = self.get_serializer(paginated_queryset, many=True, context={'grouped_details': grouped_details})
                response = self.get_paginated_response(serialize.data)
                output = JSONRenderer().render(response.data)
                cache.set(cache_key, output, 3600)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)

            header_ids = [h.id for h in queryset]
            details_qs = app_models.TblShipmentDetails.objects.select_related(
                'sd_schedule_id', 'sd_order_detail_id', 'sd_product_id'
            ).filter(sd_pid__in=header_ids)
            grouped_details = {}
            for detail in details_qs:
                pid = int(detail.sd_pid) if detail.sd_pid is not None else None
                if pid is not None:
                    grouped_details.setdefault(pid, []).append(detail)

            serialize = self.get_serializer(queryset, many=True, context={'grouped_details': grouped_details})
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblShipmentHeaderSearch(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblShipmentHeader.objects.all()
    serializer_class = app_serializers.TblShipmentHeaderSerializer

    @extend_schema(
        parameters=[OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False)],
        responses={200: app_serializers.TblShipmentHeaderSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = str(data.get('search', '') or '').strip()
            page = data.get('page', '1')
            cache_key = f"tblshipmentheader_search_{search}_page_{page}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblShipmentHeader.objects.select_related(
                's_cust_sup', 's_supplier_id', 's_sales_person', 'forwarder'
            ).prefetch_related('s_schedules', 'testreport', 'shipment_document').filter(
                Q(deleted=False) | Q(deleted__isnull=True)
            ).order_by('-id')

            if search:
                qs = qs.filter(
                    Q(s_code__icontains=search) |
                    Q(s_order_code__icontains=search) |
                    Q(s_schedule_id__icontains=search) |
                    Q(s_departure_port__icontains=search) |
                    Q(s_arrival_port__icontains=search) |
                    Q(s_bl_no__icontains=search) |
                    Q(s_inv_no__icontains=search) |
                    Q(s_container_no__icontains=search) |
                    Q(s_mother_vessel__icontains=search) |
                    Q(s_fleeder_vessel__icontains=search) |
                    Q(s_order_tax_remarks__icontains=search) |
                    Q(s_cust_sup__com_name__icontains=search) |
                    Q(s_cust_sup__com_displayname__icontains=search) |
                    Q(s_cust_sup__com_code__icontains=search) |
                    Q(s_supplier_id__com_name__icontains=search) |
                    Q(s_supplier_id__com_displayname__icontains=search) |
                    Q(s_supplier_id__com_code__icontains=search) |
                    Q(s_schedules__sh_code__icontains=search) |
                    Q(s_schedules__sh_product_id__p_name__icontains=search) |
                    Q(s_schedules__sh_product_id__p_code__icontains=search) |
                    Q(forwarder__forwarder_name__icontains=search) |
                    Q(forwarder__forwarder_code__icontains=search) |
                    Q(forwarder_url__icontains=search)
                ).distinct()

            paginated_queryset = self.paginate_queryset(qs)
            if paginated_queryset is not None:
                header_ids = [obj.id for obj in paginated_queryset]
                details_qs = app_models.TblShipmentDetails.objects.select_related(
                    'sd_schedule_id', 'sd_order_detail_id', 'sd_product_id', 'qs_standard'
                ).filter(sd_pid__in=header_ids)
                grouped_details = {}
                for detail in details_qs:
                    pid = int(detail.sd_pid) if detail.sd_pid is not None else None
                    if pid is not None:
                        grouped_details.setdefault(pid, []).append(detail)

                serialize = app_serializers.TblShipmentHeaderSerializer(paginated_queryset, many=True, context={'grouped_details': grouped_details})
                response = self.get_paginated_response(serialize.data)
                output = JSONRenderer().render(response.data)
                cache.set(cache_key, output, 3600)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)

            module = list(qs[:1000])
            header_ids = [obj.id for obj in module]
            details_qs = app_models.TblShipmentDetails.objects.select_related(
                'sd_schedule_id', 'sd_order_detail_id', 'sd_product_id', 'qs_standard'
            ).filter(sd_pid__in=header_ids)
            grouped_details = {}
            for detail in details_qs:
                pid = int(detail.sd_pid) if detail.sd_pid is not None else None
                if pid is not None:
                    grouped_details.setdefault(pid, []).append(detail)

            serialize = app_serializers.TblShipmentHeaderSerializer(module, many=True, context={'grouped_details': grouped_details})
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblShipmentHeaderFilter(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblShipmentHeader.objects.all()
    serializer_class = app_serializers.TblShipmentHeaderSerializer
    
    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False, description="Start date (YYYY-MM-DD)"),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False, description="End date (YYYY-MM-DD)"),
            OpenApiParameter(name='page', type=OpenApiTypes.STR, required=False, description="Page number for pagination"),
            OpenApiParameter(name='paginate', type=OpenApiTypes.STR, required=False, description="Enable pagination (true/false)"),
            OpenApiParameter(name='customer', type=OpenApiTypes.STR, required=False, description="Filter by Customer ID(s) or Customer Name/Code"),
            OpenApiParameter(name='customer_id', type=OpenApiTypes.STR, required=False, description="Alias for customer"),
            OpenApiParameter(name='customerId', type=OpenApiTypes.STR, required=False, description="Alias for customer"),
            OpenApiParameter(name='customer_ids', type=OpenApiTypes.STR, required=False, description="Comma-separated Customer IDs"),
            OpenApiParameter(name='supplier', type=OpenApiTypes.STR, required=False, description="Filter by Supplier ID(s) or Supplier Name/Code"),
            OpenApiParameter(name='supplier_id', type=OpenApiTypes.STR, required=False, description="Alias for supplier"),
            OpenApiParameter(name='supplierId', type=OpenApiTypes.STR, required=False, description="Alias for supplier"),
            OpenApiParameter(name='supplier_ids', type=OpenApiTypes.STR, required=False, description="Comma-separated Supplier IDs"),
            OpenApiParameter(name='sales_person', type=OpenApiTypes.STR, required=False, description="Filter by Sales Person ID(s) or Username/Name"),
            OpenApiParameter(name='sales_person_id', type=OpenApiTypes.STR, required=False, description="Alias for sales_person"),
            OpenApiParameter(name='salesPersonId', type=OpenApiTypes.STR, required=False, description="Alias for sales_person"),
            OpenApiParameter(name='forwarder', type=OpenApiTypes.STR, required=False, description="Filter by Forwarder ID(s) or Forwarder Name/Code"),
            OpenApiParameter(name='forwarder_id', type=OpenApiTypes.STR, required=False, description="Alias for forwarder"),
            OpenApiParameter(name='schedule', type=OpenApiTypes.STR, required=False, description="Filter by Schedule ID(s) or Schedule Code"),
            OpenApiParameter(name='schedule_id', type=OpenApiTypes.STR, required=False, description="Alias for schedule"),
            OpenApiParameter(name='s_schedule_id', type=OpenApiTypes.STR, required=False, description="Alias for schedule"),
            OpenApiParameter(name='order', type=OpenApiTypes.STR, required=False, description="Filter by Master Order ID(s) or Order Code"),
            OpenApiParameter(name='order_id', type=OpenApiTypes.STR, required=False, description="Alias for order"),
            OpenApiParameter(name='order_code', type=OpenApiTypes.STR, required=False, description="Alias for order"),
            OpenApiParameter(name='supplier_po_no', type=OpenApiTypes.STR, required=False, description="Filter by Supplier PO No"),
            OpenApiParameter(name='supplier_sc_no', type=OpenApiTypes.STR, required=False, description="Filter by Supplier SC No"),
            OpenApiParameter(name='customer_po_no', type=OpenApiTypes.STR, required=False, description="Filter by Customer PO No"),
            OpenApiParameter(name='product', type=OpenApiTypes.STR, required=False, description="Filter by Product ID(s) or Product Name/Code"),
            OpenApiParameter(name='product_id', type=OpenApiTypes.STR, required=False, description="Alias for product"),
            OpenApiParameter(name='code', type=OpenApiTypes.STR, required=False, description="Filter by Shipment Code, BL No, Invoice No, Container No"),
            OpenApiParameter(name='s_code', type=OpenApiTypes.STR, required=False, description="Alias for code"),
            OpenApiParameter(name='shipment_code', type=OpenApiTypes.STR, required=False, description="Alias for code"),
            OpenApiParameter(name='min_amount', type=OpenApiTypes.STR, required=False, description="Minimum invoice amount"),
            OpenApiParameter(name='max_amount', type=OpenApiTypes.STR, required=False, description="Maximum invoice amount"),
            OpenApiParameter(name='status', type=OpenApiTypes.STR, required=False, description="Filter by Shipment Status"),
            OpenApiParameter(name='approvalstatus', type=OpenApiTypes.STR, required=False, description="Filter by approval status (APPROVED/PENDING/REJECTED/CANCELLED)"),
            OpenApiParameter(name='approval_status', type=OpenApiTypes.STR, required=False, description="Alias for approvalstatus"),
            OpenApiParameter(name='com_key', type=OpenApiTypes.STR, required=False, description="Company Key filter"),
            OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False, description="Universal search across shipment code, order, schedule, supplier PO no, SC no, customer, product"),
        ],
        responses={200: app_serializers.TblShipmentHeaderSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = get_request_data(request)
            from_val = data.get('from', '') or data.get('from_date', '') or data.get('fromDate', '') or data.get('start_date', '')
            to_val = data.get('to', '') or data.get('to_date', '') or data.get('toDate', '') or data.get('end_date', '')
            page = data.get('page', '1')
            paginate = is_paginate_enabled(data)

            customer_val = data.get('customer') or data.get('customer_id') or data.get('customerId') or data.get('customer_ids') or data.get('customer_name') or data.get('s_cust_sup')
            supplier_val = data.get('supplier') or data.get('supplier_id') or data.get('supplierId') or data.get('supplier_ids') or data.get('supplier_name') or data.get('s_supplier_id')
            sales_person_val = data.get('sales_person') or data.get('sales_person_id') or data.get('salesPersonId') or data.get('sales_person_name') or data.get('s_sales_person')
            forwarder_val = data.get('forwarder') or data.get('forwarder_id') or data.get('forwarderId')
            schedule_val = data.get('schedule') or data.get('schedule_id') or data.get('s_schedule_id')
            order_val = data.get('order') or data.get('order_id') or data.get('orderId') or data.get('order_code') or data.get('s_order_code')
            sup_po_val = data.get('supplier_po_no', '') or data.get('sh_supplier_po_no', '')
            sup_sc_val = data.get('supplier_sc_no', '') or data.get('so_sup_scno', '')
            cus_po_val = data.get('customer_po_no', '') or data.get('so_cus_pono', '')
            product_val = data.get('product') or data.get('product_id') or data.get('productId') or data.get('product_name')
            code_val = data.get('code', '') or data.get('s_code', '') or data.get('shipment_code', '') or data.get('s_bl_no', '') or data.get('s_inv_no', '')
            min_amount = data.get('min_amount', '') or data.get('minAmount', '')
            max_amount = data.get('max_amount', '') or data.get('maxAmount', '')
            status_val = str(data.get('status', '') or '').strip()
            approvalstatus_val = data.get('approvalstatus') or data.get('approval_status') or data.get('approvalStatus')
            approvalflow_val = data.get('approvalflow') or data.get('approval_flow')
            com_key_val = data.get('com_key', '')
            search_val = data.get('search') or data.get('q') or data.get('search_query')

            import hashlib
            query_hash = hashlib.md5(str(dict(sorted(data.items()))).encode()).hexdigest()
            cache_key = f"tblshipmentheader_filter_{query_hash}_page_{page}_pag_{paginate}"
            cached_data = cache.get(cache_key)
            if cached_data:
                return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblShipmentHeader.objects.select_related(
                's_cust_sup', 's_supplier_id', 's_sales_person', 'forwarder', 'created_by'
            ).prefetch_related(
                's_schedules', 'testreport', 'shipment_document',
                's_schedules__sh_order_id', 's_schedules__sh_product_id'
            ).filter(
                Q(deleted=False) | Q(deleted__isnull=True)
            ).order_by('-id')

            if from_val and to_val:
                if len(str(from_val)) <= 10 and len(str(to_val)) <= 10:
                    qs = qs.filter(Q(s_etd__range=[f"{from_val} 00:00:00", f"{to_val} 23:59:59"]) | Q(s_inv_date__range=[f"{from_val} 00:00:00", f"{to_val} 23:59:59"]) | Q(created_date__range=[f"{from_val} 00:00:00", f"{to_val} 23:59:59"]))
                else:
                    qs = qs.filter(Q(s_etd__range=[from_val, to_val]) | Q(s_inv_date__range=[from_val, to_val]) | Q(created_date__range=[from_val, to_val]))
            elif from_val:
                from_dt = f"{from_val} 00:00:00" if len(str(from_val)) <= 10 else from_val
                qs = qs.filter(Q(s_etd__gte=from_dt) | Q(s_inv_date__gte=from_dt) | Q(created_date__gte=from_dt))
            elif to_val:
                to_dt = f"{to_val} 23:59:59" if len(str(to_val)) <= 10 else to_val
                qs = qs.filter(Q(s_etd__lte=to_dt) | Q(s_inv_date__lte=to_dt) | Q(created_date__lte=to_dt))

            if customer_val and str(customer_val).strip() != '':
                c_ids = parse_id_list(customer_val)
                cust_q = Q()
                if c_ids:
                    cust_q |= Q(s_cust_sup__in=c_ids)
                c_str = str(customer_val).strip()
                cust_q |= Q(s_cust_sup__com_name__icontains=c_str) | Q(s_cust_sup__com_displayname__icontains=c_str) | Q(s_cust_sup__com_code__icontains=c_str)
                qs = qs.filter(cust_q)

            if supplier_val and str(supplier_val).strip() != '':
                sup_ids = parse_id_list(supplier_val)
                sup_q = Q()
                if sup_ids:
                    sup_q |= Q(s_supplier_id__in=sup_ids)
                sup_str = str(supplier_val).strip()
                sup_q |= Q(s_supplier_id__com_name__icontains=sup_str) | Q(s_supplier_id__com_displayname__icontains=sup_str) | Q(s_supplier_id__com_code__icontains=sup_str)
                qs = qs.filter(sup_q)

            if sales_person_val and str(sales_person_val).strip() != '':
                sp_ids = parse_id_list(sales_person_val)
                sp_q = Q()
                if sp_ids:
                    sp_q |= Q(s_sales_person__in=sp_ids)
                sp_str = str(sales_person_val).strip()
                sp_q |= Q(s_sales_person__username__icontains=sp_str) | Q(s_sales_person__first_name__icontains=sp_str) | Q(s_sales_person__last_name__icontains=sp_str)
                qs = qs.filter(sp_q)

            if forwarder_val and str(forwarder_val).strip() != '':
                f_ids = parse_id_list(forwarder_val)
                f_q = Q()
                if f_ids:
                    f_q |= Q(forwarder__in=f_ids)
                f_str = str(forwarder_val).strip()
                f_q |= Q(forwarder__forwarder_name__icontains=f_str) | Q(forwarder__forwarder_code__icontains=f_str)
                qs = qs.filter(f_q)

            if schedule_val and str(schedule_val).strip() != '':
                sch_ids = parse_id_list(schedule_val)
                sch_q = Q()
                if sch_ids:
                    sch_q |= Q(s_schedules__in=sch_ids)
                sch_str = str(schedule_val).strip()
                sch_q |= Q(s_schedules__sh_code__icontains=sch_str) | Q(s_schedule_id__icontains=sch_str)
                qs = qs.filter(sch_q)

            if order_val and str(order_val).strip() != '':
                o_ids = parse_id_list(order_val)
                o_q = Q()
                if o_ids:
                    o_q |= Q(s_schedules__sh_order_id__in=o_ids)
                o_str = str(order_val).strip()
                o_q |= Q(s_order_code__icontains=o_str) | Q(s_schedules__sh_order_id__so_code__icontains=o_str)
                qs = qs.filter(o_q)

            if sup_po_val and str(sup_po_val).strip() != '':
                qs = qs.filter(s_schedules__sh_supplier_po_no__icontains=str(sup_po_val).strip())

            if sup_sc_val and str(sup_sc_val).strip() != '':
                qs = qs.filter(s_schedules__sh_order_id__so_sup_scno__icontains=str(sup_sc_val).strip())

            if cus_po_val and str(cus_po_val).strip() != '':
                qs = qs.filter(s_schedules__sh_order_id__so_cus_pono__icontains=str(cus_po_val).strip())

            if product_val and str(product_val).strip() != '':
                p_ids = parse_id_list(product_val)
                prod_q = Q()
                if p_ids:
                    prod_q |= Q(s_schedules__sh_product_id__in=p_ids)
                p_str = str(product_val).strip()
                prod_q |= (
                    Q(s_schedules__sh_product_id__p_name__icontains=p_str) |
                    Q(s_schedules__sh_product_id__p_code__icontains=p_str)
                )
                qs = qs.filter(prod_q)

            if code_val and str(code_val).strip() != '':
                c_search = str(code_val).strip()
                qs = qs.filter(
                    Q(s_code__icontains=c_search) |
                    Q(s_order_code__icontains=c_search) |
                    Q(s_bl_no__icontains=c_search) |
                    Q(s_inv_no__icontains=c_search) |
                    Q(s_container_no__icontains=c_search) |
                    Q(s_mother_vessel__icontains=c_search) |
                    Q(s_fleeder_vessel__icontains=c_search)
                )

            if min_amount and str(min_amount).replace('.', '', 1).isdigit():
                qs = qs.filter(s_inv_amt__gte=float(min_amount))
            if max_amount and str(max_amount).replace('.', '', 1).isdigit():
                qs = qs.filter(s_inv_amt__lte=float(max_amount))

            if com_key_val and str(com_key_val).strip().isdigit():
                qs = qs.filter(com_key=int(str(com_key_val).strip()))

            if status_val and status_val.lower() != 'all' and not is_approval_filter_keyword(status_val):
                if status_val.isdigit():
                    qs = qs.filter(s_status=int(status_val))
                else:
                    qs = qs.filter(s_status__iexact=status_val)

            qs = apply_approval_status_filter(
                qs,
                app_models.TblShipmentHeader,
                approvalstatus_val=approvalstatus_val,
                status_val=status_val,
                approvalflow_val=approvalflow_val,
            )

            if search_val and str(search_val).strip() != '':
                s_query = str(search_val).strip()
                qs = qs.filter(
                    Q(s_code__icontains=s_query) |
                    Q(s_order_code__icontains=s_query) |
                    Q(s_bl_no__icontains=s_query) |
                    Q(s_inv_no__icontains=s_query) |
                    Q(s_container_no__icontains=s_query) |
                    Q(s_cust_sup__com_name__icontains=s_query) |
                    Q(s_supplier_id__com_name__icontains=s_query) |
                    Q(s_sales_person__username__icontains=s_query) |
                    Q(s_schedules__sh_code__icontains=s_query) |
                    Q(s_schedules__sh_supplier_po_no__icontains=s_query) |
                    Q(s_schedules__sh_order_id__so_code__icontains=s_query) |
                    Q(s_schedules__sh_order_id__so_sup_scno__icontains=s_query) |
                    Q(s_schedules__sh_order_id__so_cus_pono__icontains=s_query) |
                    Q(s_schedules__sh_product_id__p_name__icontains=s_query)
                )

            qs = qs.distinct()

            if not paginate:
                header_ids = [obj.id for obj in qs[:1000]]
                details_qs = app_models.TblShipmentDetails.objects.select_related(
                    'sd_schedule_id', 'sd_schedule_id__sh_order_id', 'sd_order_detail_id', 'sd_product_id', 'qs_standard'
                ).filter(sd_pid__in=header_ids)
                grouped_details = {}
                for detail in details_qs:
                    pid = int(detail.sd_pid) if detail.sd_pid is not None else None
                    if pid is not None:
                        grouped_details.setdefault(pid, []).append(detail)
                serialize = app_serializers.TblShipmentHeaderSerializer(list(qs[:1000]), many=True, context={'grouped_details': grouped_details})
                output = JSONRenderer().render(serialize.data)
                cache.set(cache_key, output, 3600)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)

            paginated_queryset = self.paginate_queryset(qs)
            if paginated_queryset is not None:
                header_ids = [obj.id for obj in paginated_queryset]
                details_qs = app_models.TblShipmentDetails.objects.select_related(
                    'sd_schedule_id', 'sd_schedule_id__sh_order_id', 'sd_order_detail_id', 'sd_product_id', 'qs_standard'
                ).filter(sd_pid__in=header_ids)
                grouped_details = {}
                for detail in details_qs:
                    pid = int(detail.sd_pid) if detail.sd_pid is not None else None
                    if pid is not None:
                        grouped_details.setdefault(pid, []).append(detail)
                serialize = app_serializers.TblShipmentHeaderSerializer(paginated_queryset, many=True, context={'grouped_details': grouped_details})
                response = self.get_paginated_response(serialize.data)
                output = JSONRenderer().render(response.data)
                cache.set(cache_key, output, 3600)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)

            serialize = app_serializers.TblShipmentHeaderSerializer(qs, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

    def post(self, request, *args, **kwargs):
        return self.get(request, *args, **kwargs)


class TblShipmentHeaderExport(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False, description="Filter records from date (YYYY-MM-DD)"),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False, description="Filter records to date (YYYY-MM-DD)"),
            OpenApiParameter(name='customer_id', type=OpenApiTypes.STR, required=False, description="Filter by customer ID(s)"),
            OpenApiParameter(name='supplier_id', type=OpenApiTypes.STR, required=False, description="Filter by supplier ID(s)"),
            OpenApiParameter(name='sales_person', type=OpenApiTypes.STR, required=False, description="Filter by sales person user ID(s)"),
            OpenApiParameter(name='status', type=OpenApiTypes.STR, required=False, description="Filter by status"),
            OpenApiParameter(name='code', type=OpenApiTypes.STR, required=False, description="Filter by shipment code"),
            OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False, description="Search term"),
            OpenApiParameter(name='com_key', type=OpenApiTypes.INT, required=False, description="Company key"),
        ],
        responses={200: OpenApiTypes.BINARY}
    )
    def get(self, request, *args, **kwargs):
        import csv
        from django.http import StreamingHttpResponse

        class Echo:
            def write(self, value):
                return value

        def code_writer(row):
            pseudo_buffer = Echo()
            writer = csv.writer(pseudo_buffer)
            return writer.writerow(row)

        data = request.query_params
        from_val = data.get('from', '') or data.get('from_date', '')
        to_val = data.get('to', '') or data.get('to_date', '')
        customer_id = data.get('customer_id', '') or data.get('customerId', '')
        supplier_id = data.get('supplier_id', '') or data.get('supplierId', '')
        sales_person = data.get('sales_person', '') or data.get('sales_person_id', '') or data.get('salesPersonId', '')
        product_val = data.get('product', '') or data.get('product_id', '') or data.get('productId', '')
        order_code_val = data.get('order_code', '') or data.get('order_no', '')
        bl_no_val = data.get('bl_no', '')
        invoice_no_val = data.get('invoice_no', '') or data.get('invoiceCode', '')
        min_amt_val = data.get('min_amount', '')
        max_amt_val = data.get('max_amount', '')
        approvalstatus_val = data.get('approvalstatus', '') or data.get('approval_status', '')
        status_val = data.get('status', '')
        code_val = data.get('code', '')
        search = data.get('search', '')
        com_key = data.get('com_key', '')

        # Query shipment headers
        headers_qs = exclude_deleted(
            app_models.TblShipmentHeader.objects.select_related(
                's_cust_sup',
                's_supplier_id',
                's_sales_person'
            ),
            "",
        )

        if com_key:
            headers_qs = headers_qs.filter(com_key=com_key)
        if from_val and to_val:
            headers_qs = headers_qs.filter(s_etd__range=[from_val, to_val])
        elif from_val:
            headers_qs = headers_qs.filter(s_etd__gte=from_val)
        elif to_val:
            headers_qs = headers_qs.filter(s_etd__lte=to_val)

        if customer_id:
            c_ids = [c.strip() for c in customer_id.split(',') if c.strip().isdigit()]
            if c_ids:
                headers_qs = headers_qs.filter(s_cust_sup__in=c_ids)

        if supplier_id:
            su_ids = [su.strip() for su in supplier_id.split(',') if su.strip().isdigit()]
            if su_ids:
                headers_qs = headers_qs.filter(s_supplier_id__in=su_ids)

        if sales_person:
            sp_ids = [sp.strip() for sp in sales_person.split(',') if sp.strip().isdigit()]
            if sp_ids:
                headers_qs = headers_qs.filter(s_sales_person__in=sp_ids)

        if code_val:
            headers_qs = headers_qs.filter(Q(s_code__icontains=code_val) | Q(s_order_code__icontains=code_val))

        if order_code_val:
            headers_qs = headers_qs.filter(
                Q(s_order_code__icontains=order_code_val) | Q(s_schedules__sh_order_id__so_code__icontains=order_code_val)
            )
        if bl_no_val:
            headers_qs = headers_qs.filter(s_bl_no__icontains=bl_no_val)
        if invoice_no_val:
            headers_qs = headers_qs.filter(s_inv_no__icontains=invoice_no_val)
        if min_amt_val not in (None, ''):
            try:
                headers_qs = headers_qs.filter(s_inv_amt__gte=float(min_amt_val))
            except (TypeError, ValueError):
                pass
        if max_amt_val not in (None, ''):
            try:
                headers_qs = headers_qs.filter(s_inv_amt__lte=float(max_amt_val))
            except (TypeError, ValueError):
                pass
        if product_val and str(product_val).strip() != '':
            p_ids = [p.strip() for p in str(product_val).split(',') if p.strip().isdigit()]
            if p_ids:
                headers_qs = headers_qs.filter(s_schedules__sh_product_id__in=p_ids)
            else:
                headers_qs = headers_qs.filter(
                    Q(s_schedules__sh_product_id__p_name__icontains=str(product_val).strip())
                    | Q(s_schedules__sh_product_id__p_code__icontains=str(product_val).strip())
                )
        if approvalstatus_val and str(approvalstatus_val).lower() != 'all':
            ap_low = str(approvalstatus_val).strip().lower()
            if ap_low in ('auto approved', 'auto_approved', 'autoapproval'):
                headers_qs = headers_qs.filter(Q(approvalflow=False) | Q(approvalflow__isnull=True))
            else:
                headers_qs = headers_qs.filter(approvalflow=True, approvalstatus__iexact=approvalstatus_val)

        if status_val and status_val.lower() != 'all':
            if status_val.lower() == 'open':
                headers_qs = headers_qs.exclude(s_status=2)
            elif status_val.lower() == 'locked':
                headers_qs = headers_qs.filter(s_status=2)
            else:
                headers_qs = headers_qs.filter(
                    Q(approvalstatus__iexact=status_val) | Q(s_status=int(status_val) if status_val.isdigit() else -1)
                )

        if search:
            headers_qs = headers_qs.filter(
                Q(s_code__icontains=search) |
                Q(s_order_code__icontains=search) |
                Q(s_cust_sup__com_name__icontains=search) |
                Q(s_cust_sup__com_displayname__icontains=search) |
                Q(s_supplier_id__com_name__icontains=search) |
                Q(s_supplier_id__com_displayname__icontains=search) |
                Q(s_bl_no__icontains=search) |
                Q(s_inv_no__icontains=search) |
                Q(s_container_no__icontains=search)
            )

        headers_qs = headers_qs.distinct().order_by('-id')
        header_list = list(headers_qs)
        header_ids = [h.id for h in header_list]
        details_by_header = {}
        if header_ids:
            for det in app_models.TblShipmentDetails.objects.filter(
                sd_pid__in=header_ids
            ).select_related(
                'sd_product_id', 'sd_product_id__p_uom', 'sd_order_detail_id'
            ).order_by('id'):
                if det.sd_pid is not None:
                    details_by_header.setdefault(int(det.sd_pid), []).append(det)

        def stream_csv():
            yield code_writer([
                "Shipment Code",
                "Customer Code",
                "Customer Name",
                "Supplier Code",
                "Supplier Name",
                "Sales Person",
                "Order Code",
                "ETD",
                "ETA",
                "Departure Port",
                "Arrival Port",
                "BL No",
                "BL Date",
                "Invoice No",
                "Invoice Date",
                "Invoice Amount",
                "Balance Amount",
                "Gross Weight",
                "Container No",
                "Mother Vessel",
                "Feeder Vessel",
                "Approval Status",
                "Debit Note Status",
                "Commission Status",
                "Product Code",
                "Product Name",
                "Scheduled Quantity",
                "Shipped Quantity",
                "UOM"
            ])

            for header in header_list:
                customer_code = header.s_cust_sup.com_code if header.s_cust_sup else ""
                customer_name = header.s_cust_sup.com_name if header.s_cust_sup else ""
                supplier_code = header.s_supplier_id.com_code if header.s_supplier_id else ""
                supplier_name = header.s_supplier_id.com_name if header.s_supplier_id else ""
                sales_person = resolve_user_label(header.s_sales_person)
                appr_text = resolve_approval_label(header, fallback=("Active" if header.s_status == 1 else "Inactive"))
                base_cols = [
                    header.s_code or "",
                    customer_code,
                    customer_name,
                    supplier_code,
                    supplier_name,
                    sales_person,
                    header.s_order_code or "",
                    header.s_etd.strftime("%Y-%m-%d %H:%M:%S") if header.s_etd else "",
                    header.s_eta.strftime("%Y-%m-%d %H:%M:%S") if header.s_eta else "",
                    header.s_departure_port or "",
                    header.s_arrival_port or "",
                    header.s_bl_no or "",
                    header.s_bl_date.strftime("%Y-%m-%d %H:%M:%S") if header.s_bl_date else "",
                    header.s_inv_no or "",
                    header.s_inv_date.strftime("%Y-%m-%d %H:%M:%S") if header.s_inv_date else "",
                    header.s_inv_amt if header.s_inv_amt is not None else "",
                    header.s_bal_amt if header.s_bal_amt is not None else "",
                    header.s_gross_weight if header.s_gross_weight is not None else "",
                    header.s_container_no or "",
                    header.s_mother_vessel or "",
                    header.s_fleeder_vessel or "",
                    appr_text,
                    "Generated" if header.s_debit_note_status else "Pending",
                    "Received" if header.s_commission_recieved_status else "Pending",
                ]
                ship_details = details_by_header.get(header.id, [])
                if ship_details:
                    for det in ship_details:
                        prod_code = det.sd_product_id.p_code if det.sd_product_id else ""
                        prod_name = det.sd_product_id.p_name if det.sd_product_id else ""
                        uom_name = resolve_uom_name(detail=det, product=det.sd_product_id, order_detail=det.sd_order_detail_id)
                        yield code_writer(base_cols + [
                            prod_code,
                            prod_name,
                            det.sd_scheduled_quantity if det.sd_scheduled_quantity is not None else "",
                            det.sd_quantity if det.sd_quantity is not None else "",
                            uom_name,
                        ])
                else:
                    yield code_writer(base_cols + ["", "", "", "", ""])

        response = StreamingHttpResponse(stream_csv(), content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="shipments_export.csv"'
        return response

#===================TblGeneratedebitnote Model API's===============================#
class TblGeneratedebitnoteCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated] 

    def _invalidate_cache(self):
        cache.clear()

    @extend_schema(request=app_serializers.TblGeneratedebitnoteSerializer, responses={201: app_serializers.TblGeneratedebitnoteSerializer})
    def post(self, request, *args, **kwargs):
        serializer = app_serializers.TblGeneratedebitnoteSerializer(data=request.data)
        if serializer.is_valid():
            instance = serializer.save()
            if getattr(instance, 'dn_shipment_id', None):
                try:
                    shipment = instance.dn_shipment_id
                    shipment.s_debit_note_status = True
                    shipment.save(update_fields=['s_debit_note_status'])
                except Exception:
                    pass
            self._invalidate_cache()
            from notificationapp.publishers import EventPublisher
            EventPublisher.publish(
                event_type="AGENCY_DEBIT_NOTE_CREATED",
                instance=instance,
                user=request.user
            )
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=False, description="ID of the item")],
        responses={200: app_serializers.TblGeneratedebitnoteSerializer(many=True)})
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            qs = app_models.TblGeneratedebitnote.objects.select_related(
                'dn_shipment_id', 'dn_shipment_id__s_cust_sup', 'dn_shipment_id__s_supplier_id', 'dn_shipment_id__s_sales_person',
                'created_by', 'last_updated_by', 'deleted_by'
            ).prefetch_related(
                'dn_shipment_id__s_schedules',
                'dn_shipment_id__s_schedules__sh_order_id',
                'dn_shipment_id__s_schedules__sh_order_id__so_cus_payment_term_id',
                'dn_shipment_id__s_schedules__sh_product_id'
            )
            if id:
                module = get_object_or_404(qs, pk=id)
                serializer = app_serializers.TblGeneratedebitnoteSerializer(module)
                return Response(serializer.data)
            else:
                modules = list(qs.order_by('-id')[:1000])
                serializer = app_serializers.TblGeneratedebitnoteSerializer(modules, many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblGeneratedebitnoteSerializer, responses={200: app_serializers.TblGeneratedebitnoteSerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblGeneratedebitnote, pk=id)
            serializer = app_serializers.TblGeneratedebitnoteSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                instance = serializer.save()
                self._invalidate_cache()
                from notificationapp.publishers import EventPublisher
                EventPublisher.publish(
                    event_type="AGENCY_DEBIT_NOTE_UPDATED",
                    instance=instance,
                    user=request.user
                )
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblGeneratedebitnoteSerializer, responses={200: app_serializers.TblGeneratedebitnoteSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblGeneratedebitnote, pk=id)
            serializer = app_serializers.TblGeneratedebitnoteSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                instance = serializer.save()
                self._invalidate_cache()
                from notificationapp.publishers import EventPublisher
                EventPublisher.publish(
                    event_type="AGENCY_DEBIT_NOTE_UPDATED",
                    instance=instance,
                    user=request.user
                )
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=417)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=True, description="ID of the item")],
        responses={200: OpenApiTypes.OBJECT}
    )
    def delete(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            module = get_object_or_404(app_models.TblGeneratedebitnote, pk=id)
            return _handle_agency_record_delete(
                request,
                module,
                "AGENCY_DEBIT_NOTE_DELETED",
                "Deleted successfully",
                self._invalidate_cache,
            )
            return _handle_agency_record_delete(
                request,
                module,
                "AGENCY_DEBIT_NOTE_DELETED",
                "Deleted successfully",
                self._invalidate_cache,
            )
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class TblGeneratedebitnoteAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblGeneratedebitnote.objects.select_related(
        'dn_shipment_id', 'dn_shipment_id__s_cust_sup', 'dn_shipment_id__s_supplier_id', 'dn_shipment_id__s_sales_person',
        'created_by', 'last_updated_by', 'deleted_by'
    ).prefetch_related(
        'dn_shipment_id__s_schedules',
        'dn_shipment_id__s_schedules__sh_order_id',
        'dn_shipment_id__s_schedules__sh_order_id__so_cus_payment_term_id',
        'dn_shipment_id__s_schedules__sh_product_id'
    ).all().order_by('-id')
    serializer_class = app_serializers.TblGeneratedebitnoteAdditionalSerializer

    @extend_schema(
        responses={200: app_serializers.TblGeneratedebitnoteAdditionalSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            page = request.query_params.get('page', '1')
            cache_key = f"tblgeneratedebitnote_additional_page_{page}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = self.get_queryset()
            paginated_queryset = self.paginate_queryset(queryset)
            if paginated_queryset is not None:
                serialize = self.get_serializer(paginated_queryset, many=True)
                response = self.get_paginated_response(serialize.data)
                output = JSONRenderer().render(response.data)
                cache.set(cache_key, output, 3600)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)

            serialize = self.get_serializer(queryset, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblGeneratedebitnoteSearch(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblGeneratedebitnote.objects.all()
    serializer_class = app_serializers.TblGeneratedebitnoteSerializer

    @extend_schema(
        parameters=[OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False)],
        responses={200: app_serializers.TblGeneratedebitnoteSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = data.get('search', '')
            page = data.get('page', '1')
            cache_key = f"tblgeneratedebitnote_search_{search}_page_{page}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblGeneratedebitnote.objects.filter(Q(dn_code__icontains=search) | Q(dn_fob_amount__icontains=search) | Q(dn_order_codes__icontains=search)).order_by('-id')
            paginated_queryset = self.paginate_queryset(qs)
            if paginated_queryset is not None:
                serialize = app_serializers.TblGeneratedebitnoteSerializer(paginated_queryset, many=True)
                response = self.get_paginated_response(serialize.data)
                output = JSONRenderer().render(response.data)
                cache.set(cache_key, output, 3600)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)

            module = list(qs[:1000])
            serialize = app_serializers.TblGeneratedebitnoteSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblGeneratedebitnoteFilter(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblGeneratedebitnote.objects.all()
    serializer_class = app_serializers.TblGeneratedebitnoteSerializer
    
    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False, description="Start date (YYYY-MM-DD)"),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False, description="End date (YYYY-MM-DD)"),
            OpenApiParameter(name='page', type=OpenApiTypes.STR, required=False, description="Page number for pagination"),
            OpenApiParameter(name='paginate', type=OpenApiTypes.STR, required=False, description="Enable pagination (true/false)"),
            OpenApiParameter(name='customer', type=OpenApiTypes.STR, required=False, description="Filter by Customer ID(s) or Customer Name/Code"),
            OpenApiParameter(name='customer_id', type=OpenApiTypes.STR, required=False, description="Alias for customer"),
            OpenApiParameter(name='supplier', type=OpenApiTypes.STR, required=False, description="Filter by Supplier ID(s) or Supplier Name/Code"),
            OpenApiParameter(name='supplier_id', type=OpenApiTypes.STR, required=False, description="Alias for supplier"),
            OpenApiParameter(name='shipment', type=OpenApiTypes.STR, required=False, description="Filter by Shipment ID(s) or Shipment Code"),
            OpenApiParameter(name='shipment_id', type=OpenApiTypes.STR, required=False, description="Alias for shipment"),
            OpenApiParameter(name='code', type=OpenApiTypes.STR, required=False, description="Filter by Debit Note Code or Order Code"),
            OpenApiParameter(name='dn_code', type=OpenApiTypes.STR, required=False, description="Alias for code"),
            OpenApiParameter(name='min_amount', type=OpenApiTypes.STR, required=False, description="Minimum shipment amount"),
            OpenApiParameter(name='max_amount', type=OpenApiTypes.STR, required=False, description="Maximum shipment amount"),
            OpenApiParameter(name='approvalstatus', type=OpenApiTypes.STR, required=False, description="Filter by approval status (APPROVED/PENDING/REJECTED/CANCELLED)"),
            OpenApiParameter(name='approval_status', type=OpenApiTypes.STR, required=False, description="Alias for approvalstatus"),
            OpenApiParameter(name='com_key', type=OpenApiTypes.STR, required=False, description="Company Key filter"),
            OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False, description="Universal search across debit note code, shipment, orders, customer"),
        ],
        responses={200: app_serializers.TblGeneratedebitnoteSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = get_request_data(request)
            from_val = data.get('from', '') or data.get('from_date', '') or data.get('fromDate', '') or data.get('start_date', '')
            to_val = data.get('to', '') or data.get('to_date', '') or data.get('toDate', '') or data.get('end_date', '')
            page = data.get('page', '1')
            paginate = is_paginate_enabled(data)

            customer_val = data.get('customer') or data.get('customer_id') or data.get('customerId') or data.get('customer_ids') or data.get('customer_name')
            supplier_val = data.get('supplier') or data.get('supplier_id') or data.get('supplierId') or data.get('supplier_ids') or data.get('supplier_name')
            shipment_val = data.get('shipment') or data.get('shipment_id') or data.get('shipmentId') or data.get('dn_shipment_id')
            code_val = data.get('code', '') or data.get('dn_code', '') or data.get('debit_note_code', '')
            min_amount = data.get('min_amount', '') or data.get('minAmount', '')
            max_amount = data.get('max_amount', '') or data.get('maxAmount', '')
            approvalstatus_val, status_val, approvalflow_val = extract_approval_filter_params(data)
            com_key_val = data.get('com_key', '')
            search_val = data.get('search') or data.get('q') or data.get('search_query')

            import hashlib
            query_hash = hashlib.md5(str(dict(sorted(data.items()))).encode()).hexdigest()
            cache_key = f"tblgeneratedebitnote_filter_{query_hash}_page_{page}_pag_{paginate}"
            cached_data = cache.get(cache_key)
            if cached_data:
                return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblGeneratedebitnote.objects.select_related(
                'dn_shipment_id', 'dn_shipment_id__s_cust_sup', 'dn_shipment_id__s_supplier_id',
                'dn_shipment_id__s_sales_person', 'created_by'
            ).filter(
                Q(deleted=False) | Q(deleted__isnull=True)
            ).order_by('-id')

            if from_val and to_val:
                if len(str(from_val)) <= 10 and len(str(to_val)) <= 10:
                    qs = qs.filter(created_date__range=[f"{from_val} 00:00:00", f"{to_val} 23:59:59"])
                else:
                    qs = qs.filter(created_date__range=[from_val, to_val])
            elif from_val:
                qs = qs.filter(created_date__gte=f"{from_val} 00:00:00" if len(str(from_val)) <= 10 else from_val)
            elif to_val:
                qs = qs.filter(created_date__lte=f"{to_val} 23:59:59" if len(str(to_val)) <= 10 else to_val)

            if customer_val and str(customer_val).strip() != '':
                c_ids = parse_id_list(customer_val)
                cust_q = Q()
                if c_ids:
                    cust_q |= Q(dn_shipment_id__s_cust_sup__in=c_ids)
                c_str = str(customer_val).strip()
                cust_q |= Q(dn_shipment_id__s_cust_sup__com_name__icontains=c_str) | Q(dn_shipment_id__s_cust_sup__com_displayname__icontains=c_str)
                qs = qs.filter(cust_q)

            if supplier_val and str(supplier_val).strip() != '':
                sup_ids = parse_id_list(supplier_val)
                sup_q = Q()
                if sup_ids:
                    sup_q |= Q(dn_shipment_id__s_supplier_id__in=sup_ids)
                sup_str = str(supplier_val).strip()
                sup_q |= Q(dn_shipment_id__s_supplier_id__com_name__icontains=sup_str) | Q(dn_shipment_id__s_supplier_id__com_displayname__icontains=sup_str)
                qs = qs.filter(sup_q)

            if shipment_val and str(shipment_val).strip() != '':
                s_ids = parse_id_list(shipment_val)
                s_q = Q()
                if s_ids:
                    s_q |= Q(dn_shipment_id__in=s_ids)
                s_str = str(shipment_val).strip()
                s_q |= Q(dn_shipment_id__s_code__icontains=s_str)
                qs = qs.filter(s_q)

            if code_val and str(code_val).strip() != '':
                c_search = str(code_val).strip()
                qs = qs.filter(
                    Q(dn_code__icontains=c_search) |
                    Q(dn_order_codes__icontains=c_search)
                )

            if min_amount and str(min_amount).replace('.', '', 1).isdigit():
                qs = qs.filter(dn_shipment_amount__gte=float(min_amount))
            if max_amount and str(max_amount).replace('.', '', 1).isdigit():
                qs = qs.filter(dn_shipment_amount__lte=float(max_amount))

            if com_key_val and str(com_key_val).strip().isdigit():
                qs = qs.filter(com_key=int(str(com_key_val).strip()))

            if approvalstatus_val and str(approvalstatus_val).strip() != '' and str(approvalstatus_val).strip().lower() != 'all':
                statuses = parse_str_list(approvalstatus_val)
                if statuses:
                    status_q = Q()
                    for s in statuses:
                        s_upper = s.upper().strip()
                        if s_upper in ['AUTO APPROVAL', 'AUTO_APPROVAL', 'AUTOAPPROVAL', 'AUTO APPROVED', 'DEFAULT APPROVE', 'DEFAULT APPROVAL']:
                            status_q |= (
                                (Q(approvalflow=False) | Q(approvalflow__isnull=True))
                                & (Q(approvalstatus__isnull=True) | Q(approvalstatus='') | Q(approvalstatus__iexact='AUTO APPROVED') | Q(approvalstatus__iexact='AUTO APPROVAL'))
                            )
                        elif s_upper in ['APPROVED', 'APPROVE', '1']:
                            status_q |= Q(approvalstatus__iexact='APPROVED')
                        elif s_upper in ['PENDING', 'DRAFT', '0']:
                            status_q |= Q(approvalstatus__iexact='PENDING')
                        elif s_upper in ['REJECTED', 'REJECT', '2']:
                            status_q |= Q(approvalstatus__iexact='REJECTED')
                        elif s_upper in ['CANCELLED', 'CANCEL']:
                            status_q |= Q(approvalstatus__iexact='CANCELLED')
                        else:
                            status_q |= Q(approvalstatus__iexact=s)
                    if status_q:
                        qs = qs.filter(status_q)

            if search_val and str(search_val).strip() != '':
                s_query = str(search_val).strip()
                qs = qs.filter(
                    Q(dn_code__icontains=s_query) |
                    Q(dn_order_codes__icontains=s_query) |
                    Q(dn_shipment_id__s_code__icontains=s_query) |
                    Q(dn_shipment_id__s_cust_sup__com_name__icontains=s_query) |
                    Q(dn_shipment_id__s_supplier_id__com_name__icontains=s_query)
                )

            qs = qs.distinct()

            if not paginate:
                serialize = app_serializers.TblGeneratedebitnoteSerializer(list(qs[:1000]), many=True)
                output = JSONRenderer().render(serialize.data)
                cache.set(cache_key, output, 3600)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)

            paginated_queryset = self.paginate_queryset(qs)
            if paginated_queryset is not None:
                serialize = app_serializers.TblGeneratedebitnoteSerializer(paginated_queryset, many=True)
                response = self.get_paginated_response(serialize.data)
                output = JSONRenderer().render(response.data)
                cache.set(cache_key, output, 3600)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)

            serialize = app_serializers.TblGeneratedebitnoteSerializer(qs, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

    def post(self, request, *args, **kwargs):
        return self.get(request, *args, **kwargs)


class TblGeneratedebitnoteExport(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: OpenApiTypes.BINARY})
    def get(self, request, *args, **kwargs):
        import csv
        from django.http import StreamingHttpResponse
        from django.db.models import Q

        class Echo:
            def write(self, value):
                return value

        def code_writer(row):
            pseudo_buffer = Echo()
            writer = csv.writer(pseudo_buffer)
            return writer.writerow(row)

        queryset = exclude_deleted(app_models.TblGeneratedebitnote.objects.all(), "")

        search = request.query_params.get('search') or request.query_params.get('q')
        if search:
            queryset = queryset.filter(
                Q(dn_code__icontains=search) |
                Q(dn_shipment_id__s_code__icontains=search)
            )

        approvalstatus_val, status_val, approvalflow_val = extract_approval_filter_params(request.query_params)
        queryset = apply_approval_status_filter(
            queryset,
            app_models.TblGeneratedebitnote,
            approvalstatus_val=approvalstatus_val,
            status_val=status_val,
            approvalflow_val=approvalflow_val,
        )

        from_date = request.query_params.get('from_date')
        if from_date:
            queryset = queryset.filter(created_date__date__gte=from_date)

        to_date = request.query_params.get('to_date')
        if to_date:
            queryset = queryset.filter(created_date__date__lte=to_date)

        queryset = queryset.select_related(
            'dn_shipment_id',
            'created_by'
        ).order_by('id')
        currency_map = get_currency_map()

        def stream_csv():
            yield code_writer([
                "Debit Note Code",
                "Shipment Code",
                "Currency",
                "Shipment Amount",
                "Status",
                "FOB Amount",
                "Order Codes",
                "FOB Status",
                "Approval Status",
                "Created By",
                "Created Date"
            ])
            
            for note in queryset.iterator(chunk_size=10000):
                shipment_code = note.dn_shipment_id.s_code if note.dn_shipment_id else ""
                created_by = resolve_user_label(note.created_by)
                
                yield code_writer([
                    note.dn_code or "",
                    shipment_code,
                    resolve_currency_label(note.dn_currency, currency_map),
                    note.dn_shipment_amount if note.dn_shipment_amount is not None else "",
                    "Active" if note.dn_status else "Inactive",
                    note.dn_fob_amount or "",
                    note.dn_order_codes or "",
                    "Yes" if note.dn_fob_status else "No",
                    resolve_approval_label(note),
                    created_by,
                    note.created_date.strftime("%Y-%m-%d %H:%M:%S") if note.created_date else ""
                ])

        response = StreamingHttpResponse(stream_csv(), content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="debitnotes_export.csv"'
        return response

#===================TblCommissionrecieve Model API's===============================#
class TblCommissionrecieveCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated] 

    def _invalidate_cache(self):
        cache.clear()

    @extend_schema(request=app_serializers.TblCommissionrecieveSerializer, responses={201: app_serializers.TblCommissionrecieveSerializer})
    def post(self, request, *args, **kwargs):
        serializer = app_serializers.TblCommissionrecieveSerializer(data=request.data)
        if serializer.is_valid():
            instance = serializer.save()
            self._invalidate_cache()
            from notificationapp.publishers import EventPublisher
            EventPublisher.publish(
                event_type="AGENCY_COMMISION_RECEIVED_CREATED",
                instance=instance,
                user=request.user
            )
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=False, description="ID of the item")],
        responses={200: app_serializers.TblCommissionrecieveSerializer(many=True)})
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            qs = app_models.TblCommissionrecieve.objects.select_related(
                'cr_shipment_id', 'cr_shipment_id__s_cust_sup', 'cr_shipment_id__s_supplier_id', 'cr_shipment_id__s_sales_person',
                'created_by', 'last_updated_by', 'deleted_by'
            )
            if id:
                module = get_object_or_404(qs, pk=id)
                serializer = app_serializers.TblCommissionrecieveSerializer(module)
                return Response(serializer.data)
            else:
                modules = list(qs.order_by('-id')[:1000])
                serializer = app_serializers.TblCommissionrecieveSerializer(modules, many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblCommissionrecieveSerializer, responses={200: app_serializers.TblCommissionrecieveSerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblCommissionrecieve, pk=id)
            serializer = app_serializers.TblCommissionrecieveSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                instance = serializer.save()
                self._invalidate_cache()
                from notificationapp.publishers import EventPublisher
                EventPublisher.publish(
                    event_type="AGENCY_COMMISION_RECEIVED_UPDATED",
                    instance=instance,
                    user=request.user
                )
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblCommissionrecieveSerializer, responses={200: app_serializers.TblCommissionrecieveSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblCommissionrecieve, pk=id)
            serializer = app_serializers.TblCommissionrecieveSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                instance = serializer.save()
                self._invalidate_cache()
                from notificationapp.publishers import EventPublisher
                EventPublisher.publish(
                    event_type="AGENCY_COMMISION_RECEIVED_UPDATED",
                    instance=instance,
                    user=request.user
                )
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=417)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=True, description="ID of the item")],
        responses={200: OpenApiTypes.OBJECT}
    )
    def delete(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            module = get_object_or_404(app_models.TblCommissionrecieve, pk=id)
            return _handle_agency_record_delete(
                request,
                module,
                "AGENCY_COMMISION_RECEIVED_DELETED",
                "Deleted successfully",
                self._invalidate_cache,
            )
            return _handle_agency_record_delete(
                request,
                module,
                "AGENCY_COMMISION_RECEIVED_DELETED",
                "Deleted successfully",
                self._invalidate_cache,
            )
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class TblCommissionrecieveAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblCommissionrecieve.objects.select_related(
        'cr_shipment_id', 'cr_shipment_id__s_cust_sup', 'cr_shipment_id__s_supplier_id', 'cr_shipment_id__s_sales_person',
        'created_by', 'last_updated_by', 'deleted_by'
    ).all().order_by('-id')
    serializer_class = app_serializers.TblCommissionrecieveAdditionalSerializer

    @extend_schema(
        responses={200: app_serializers.TblCommissionrecieveAdditionalSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            page = request.query_params.get('page', '1')
            cache_key = f"tblcommissionrecieve_additional_page_{page}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = self.get_queryset()
            paginated_queryset = self.paginate_queryset(queryset)
            if paginated_queryset is not None:
                serialize = self.get_serializer(paginated_queryset, many=True)
                response = self.get_paginated_response(serialize.data)
                output = JSONRenderer().render(response.data)
                cache.set(cache_key, output, 3600)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)

            serialize = self.get_serializer(queryset, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblCommissionrecieveSearch(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblCommissionrecieve.objects.all()
    serializer_class = app_serializers.TblCommissionrecieveSerializer

    @extend_schema(
        parameters=[OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False)],
        responses={200: app_serializers.TblCommissionrecieveSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = data.get('search', '')
            page = data.get('page', '1')
            cache_key = f"tblcommissionrecieve_search_{search}_page_{page}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblCommissionrecieve.objects.filter(Q(cr_code__icontains=search) | Q(cr_commission_recieved__icontains=search)).order_by('-id')
            paginated_queryset = self.paginate_queryset(qs)
            if paginated_queryset is not None:
                serialize = app_serializers.TblCommissionrecieveSerializer(paginated_queryset, many=True)
                response = self.get_paginated_response(serialize.data)
                output = JSONRenderer().render(response.data)
                cache.set(cache_key, output, 3600)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)

            module = list(qs[:1000])
            serialize = app_serializers.TblCommissionrecieveSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblCommissionrecieveFilter(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblCommissionrecieve.objects.all()
    serializer_class = app_serializers.TblCommissionrecieveSerializer
    
    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False, description="Start date (YYYY-MM-DD)"),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False, description="End date (YYYY-MM-DD)"),
            OpenApiParameter(name='page', type=OpenApiTypes.STR, required=False, description="Page number for pagination"),
            OpenApiParameter(name='paginate', type=OpenApiTypes.STR, required=False, description="Enable pagination (true/false)"),
            OpenApiParameter(name='customer', type=OpenApiTypes.STR, required=False, description="Filter by Customer ID(s) or Customer Name/Code"),
            OpenApiParameter(name='customer_id', type=OpenApiTypes.STR, required=False, description="Alias for customer"),
            OpenApiParameter(name='supplier', type=OpenApiTypes.STR, required=False, description="Filter by Supplier ID(s) or Supplier Name/Code"),
            OpenApiParameter(name='supplier_id', type=OpenApiTypes.STR, required=False, description="Alias for supplier"),
            OpenApiParameter(name='shipment', type=OpenApiTypes.STR, required=False, description="Filter by Shipment ID(s) or Shipment Code"),
            OpenApiParameter(name='shipment_id', type=OpenApiTypes.STR, required=False, description="Alias for shipment"),
            OpenApiParameter(name='code', type=OpenApiTypes.STR, required=False, description="Filter by Commission Code"),
            OpenApiParameter(name='cr_code', type=OpenApiTypes.STR, required=False, description="Alias for code"),
            OpenApiParameter(name='min_amount', type=OpenApiTypes.STR, required=False, description="Minimum commission amount"),
            OpenApiParameter(name='max_amount', type=OpenApiTypes.STR, required=False, description="Maximum commission amount"),
            OpenApiParameter(name='com_key', type=OpenApiTypes.STR, required=False, description="Company Key filter"),
            OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False, description="Universal search across commission code, shipment, customer, supplier"),
        ],
        responses={200: app_serializers.TblCommissionrecieveSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = get_request_data(request)
            from_val = data.get('from', '') or data.get('from_date', '') or data.get('fromDate', '') or data.get('start_date', '')
            to_val = data.get('to', '') or data.get('to_date', '') or data.get('toDate', '') or data.get('end_date', '')
            page = data.get('page', '1')
            paginate = is_paginate_enabled(data)

            customer_val = data.get('customer') or data.get('customer_id') or data.get('customerId') or data.get('customer_ids') or data.get('customer_name')
            supplier_val = data.get('supplier') or data.get('supplier_id') or data.get('supplierId') or data.get('supplier_ids') or data.get('supplier_name')
            shipment_val = data.get('shipment') or data.get('shipment_id') or data.get('shipmentId') or data.get('cr_shipment_id')
            code_val = data.get('code', '') or data.get('cr_code', '') or data.get('commission_code', '')
            min_amount = data.get('min_amount', '') or data.get('minAmount', '')
            max_amount = data.get('max_amount', '') or data.get('maxAmount', '')
            com_key_val = data.get('com_key', '')
            approvalstatus_val, status_val, approvalflow_val = extract_approval_filter_params(data, allow_status_fallback=False)
            search_val = data.get('search') or data.get('q') or data.get('search_query')

            import hashlib
            query_hash = hashlib.md5(str(dict(sorted(data.items()))).encode()).hexdigest()
            cache_key = f"tblcommissionrecieve_filter_{query_hash}_page_{page}_pag_{paginate}"
            cached_data = cache.get(cache_key)
            if cached_data:
                return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblCommissionrecieve.objects.select_related(
                'cr_shipment_id', 'cr_shipment_id__s_cust_sup', 'cr_shipment_id__s_supplier_id',
                'cr_shipment_id__s_sales_person', 'created_by'
            ).filter(
                Q(deleted=False) | Q(deleted__isnull=True)
            ).order_by('-id')

            if from_val and to_val:
                if len(str(from_val)) <= 10 and len(str(to_val)) <= 10:
                    qs = qs.filter(Q(cr_date__range=[f"{from_val} 00:00:00", f"{to_val} 23:59:59"]) | Q(created_date__range=[f"{from_val} 00:00:00", f"{to_val} 23:59:59"]))
                else:
                    qs = qs.filter(Q(cr_date__range=[from_val, to_val]) | Q(created_date__range=[from_val, to_val]))
            elif from_val:
                from_dt = f"{from_val} 00:00:00" if len(str(from_val)) <= 10 else from_val
                qs = qs.filter(Q(cr_date__gte=from_dt) | Q(created_date__gte=from_dt))
            elif to_val:
                to_dt = f"{to_val} 23:59:59" if len(str(to_val)) <= 10 else to_val
                qs = qs.filter(Q(cr_date__lte=to_dt) | Q(created_date__lte=to_dt))

            if customer_val and str(customer_val).strip() != '':
                c_ids = parse_id_list(customer_val)
                cust_q = Q()
                if c_ids:
                    cust_q |= Q(cr_shipment_id__s_cust_sup__in=c_ids)
                c_str = str(customer_val).strip()
                cust_q |= Q(cr_shipment_id__s_cust_sup__com_name__icontains=c_str) | Q(cr_shipment_id__s_cust_sup__com_displayname__icontains=c_str)
                qs = qs.filter(cust_q)

            if supplier_val and str(supplier_val).strip() != '':
                sup_ids = parse_id_list(supplier_val)
                sup_q = Q()
                if sup_ids:
                    sup_q |= Q(cr_shipment_id__s_supplier_id__in=sup_ids)
                sup_str = str(supplier_val).strip()
                sup_q |= Q(cr_shipment_id__s_supplier_id__com_name__icontains=sup_str) | Q(cr_shipment_id__s_supplier_id__com_displayname__icontains=sup_str)
                qs = qs.filter(sup_q)

            if shipment_val and str(shipment_val).strip() != '':
                s_ids = parse_id_list(shipment_val)
                s_q = Q()
                if s_ids:
                    s_q |= Q(cr_shipment_id__in=s_ids)
                s_str = str(shipment_val).strip()
                s_q |= Q(cr_shipment_id__s_code__icontains=s_str)
                qs = qs.filter(s_q)

            if code_val and str(code_val).strip() != '':
                qs = qs.filter(cr_code__icontains=str(code_val).strip())

            if min_amount and str(min_amount).replace('.', '', 1).isdigit():
                qs = qs.filter(cr_commission_amount__gte=float(min_amount))
            if max_amount and str(max_amount).replace('.', '', 1).isdigit():
                qs = qs.filter(cr_commission_amount__lte=float(max_amount))

            if com_key_val and str(com_key_val).strip().isdigit():
                qs = qs.filter(com_key=int(str(com_key_val).strip()))

            qs = apply_approval_status_filter(
                qs,
                app_models.TblCommissionrecieve,
                approvalstatus_val=approvalstatus_val,
                status_val=status_val,
                approvalflow_val=approvalflow_val,
                allow_status_fallback=False,
            )

            if search_val and str(search_val).strip() != '':
                s_query = str(search_val).strip()
                qs = qs.filter(
                    Q(cr_code__icontains=s_query) |
                    Q(cr_shipment_id__s_code__icontains=s_query) |
                    Q(cr_shipment_id__s_cust_sup__com_name__icontains=s_query) |
                    Q(cr_shipment_id__s_supplier_id__com_name__icontains=s_query)
                )

            qs = qs.distinct()

            if not paginate:
                serialize = app_serializers.TblCommissionrecieveSerializer(list(qs[:1000]), many=True)
                output = JSONRenderer().render(serialize.data)
                cache.set(cache_key, output, 3600)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)

            paginated_queryset = self.paginate_queryset(qs)
            if paginated_queryset is not None:
                serialize = app_serializers.TblCommissionrecieveSerializer(paginated_queryset, many=True)
                response = self.get_paginated_response(serialize.data)
                output = JSONRenderer().render(response.data)
                cache.set(cache_key, output, 3600)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)

            serialize = app_serializers.TblCommissionrecieveSerializer(qs, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

    def post(self, request, *args, **kwargs):
        return self.get(request, *args, **kwargs)


class TblCommissionrecieveExport(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: OpenApiTypes.BINARY})
    def get(self, request, *args, **kwargs):
        import csv
        from django.http import StreamingHttpResponse
        from django.db.models import Q

        class Echo:
            def write(self, value):
                return value

        def code_writer(row):
            pseudo_buffer = Echo()
            writer = csv.writer(pseudo_buffer)
            return writer.writerow(row)

        queryset = exclude_deleted(app_models.TblCommissionrecieve.objects.all(), "")

        search = request.query_params.get('search') or request.query_params.get('q')
        if search:
            queryset = queryset.filter(
                Q(cr_code__icontains=search) |
                Q(cr_shipment_id__s_code__icontains=search)
            )

        approvalstatus = request.query_params.get('approvalstatus')
        if approvalstatus:
            if approvalstatus.strip().lower() in ('auto approved', 'auto_approved', 'autoapproval'):
                queryset = queryset.filter(Q(cr_shipment_id__approvalflow=False) | Q(cr_shipment_id__approvalflow__isnull=True))
            else:
                queryset = queryset.filter(cr_shipment_id__approvalstatus__iexact=approvalstatus)

        approvalflow = request.query_params.get('approvalflow')
        if approvalflow is not None and approvalflow != '':
            val = str(approvalflow).lower() in ['true', '1']
            queryset = queryset.filter(cr_shipment_id__approvalflow=val)

        from_date = request.query_params.get('from_date')
        if from_date:
            queryset = queryset.filter(cr_date__gte=from_date)

        to_date = request.query_params.get('to_date')
        if to_date:
            queryset = queryset.filter(cr_date__lte=to_date)

        queryset = queryset.select_related(
            'cr_shipment_id',
            'created_by'
        ).order_by('id')

        def stream_csv():
            yield code_writer([
                "Commission Code",
                "Commission Date",
                "Shipment Code",
                "Shipment Amount",
                "FOB Amount",
                "Commission Amount",
                "Commission Received",
                "Approval Status",
                "Created By",
                "Created Date"
            ])
            
            for note in queryset.iterator(chunk_size=10000):
                shipment_code = note.cr_shipment_id.s_code if note.cr_shipment_id else ""
                created_by = resolve_user_label(note.created_by)
                app_status = resolve_approval_label(note.cr_shipment_id)
                
                yield code_writer([
                    note.cr_code or "",
                    note.cr_date.strftime("%Y-%m-%d %H:%M:%S") if note.cr_date else "",
                    shipment_code,
                    note.cr_shipment_amount if note.cr_shipment_amount is not None else "",
                    note.cr_fab_amount if note.cr_fab_amount is not None else "",
                    note.cr_commission_amount if note.cr_commission_amount is not None else "",
                    note.cr_commission_recieved if note.cr_commission_recieved is not None else "",
                    app_status,
                    created_by,
                    note.created_date.strftime("%Y-%m-%d %H:%M:%S") if note.created_date else ""
                ])

        response = StreamingHttpResponse(stream_csv(), content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="commission_received_export.csv"'
        return response

def _format_agency_kpi_currency(value, symbol="$"):
    if not value or value == 0:
        return f"{symbol}0.0k"
    val = float(value)
    if abs(val) >= 1000000:
        return f"{symbol}{round(val / 1000000.0, 1)}M"
    return f"{symbol}{round(val / 1000.0, 1)}k"


def _format_agency_kpi_currency(value, symbol="$"):
    if not value or value == 0:
        return f"{symbol}0.0k"
    val = float(value)
    if abs(val) >= 1000000:
        return f"{symbol}{round(val / 1000000.0, 1)}M"
    return f"{symbol}{round(val / 1000.0, 1)}k"


class TblCommissionrecieveAgencyKPI(APIView):
    """
    API View to fetch 4 KPI cards for Agency Commission Received.
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={
            200: inline_serializer(
                name='AgencyCommissionKPIResponse',
                fields={
                    'total_commission_records': serializers.IntegerField(),
                    'total_commission_received': serializers.CharField(),
                    'total_commission_due': serializers.CharField(),
                    'total_shipment_value': serializers.CharField()
                }
            )
        }
    )
    def get(self, request, *args, **kwargs):
        try:
            from django.db.models import Sum, Q

            qs = app_models.TblCommissionrecieve.objects.filter(Q(deleted=False) | Q(deleted__isnull=True))
            total_commission_records = qs.count()

            rec_val = qs.aggregate(tot=Sum('cr_commission_recieved'))['tot'] or 0
            total_commission_received = _format_agency_kpi_currency(rec_val)

            due_val = qs.aggregate(tot=Sum('cr_commission_amount'))['tot'] or 0
            total_commission_due = _format_agency_kpi_currency(due_val)

            ship_val = qs.aggregate(tot=Sum('cr_shipment_amount'))['tot'] or 0
            total_shipment_value = _format_agency_kpi_currency(ship_val)

            return Response({
                "total_commission_records": total_commission_records,
                "total_commission_received": total_commission_received,
                "total_commission_due": total_commission_due,
                "total_shipment_value": total_shipment_value,
                "total_commission_received_raw": float(rec_val),
                "total_commission_due_raw": float(due_val),
                "total_shipment_value_raw": float(ship_val),
            }, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
# The dropdown API views have been moved to dropdownapi.py

#===================================================Report API's===================================================#
from reports.views.booking_details import BookingDetailsReportAPI
from reports.views.purchase_order_dropdown import TblPurchaseOrderHeaderDropdown
from reports.views.all_schedule_details import AllScheduleDetailsReportAPI
from reports.views.pending_schedule_for_order_details import PendingScheduleForOrderDetailsReportAPI
from reports.views.order_schedule_analytics import CustomerOrderScheduleAnalyticsAPIView
from reports.views.shipment_details_report import (
    ShipmentDetailsReportRequestSerializer,
    ShipmentDetailsReportResponseSerializer,
    ShipmentDetailsReportAPIView,
)


#===================================================Scheduled Orders API===========================================#
def get_scheduled_orders(order_type: int, schedule_code: str = None, order_no: str = None):
    """
    Dedicated service helper logic replicating legacy GetScheduledOrders from old ASP.NET application.
    - order_type: 1 = Agency, 2 = Trading
    - schedule_code: optional schedule code filter
    - order_no: optional fallback order code filter
    Returns list of dicts: [{"id": int, "order_code": str, "customer_name": str}]
    """
    if order_type == 1:
        schedule_model = app_models.TblSchedule
        order_model = app_models.TblMasterOrder
    else:
        raise ValueError("Invalid order type.")

    order_ids = []

    # 1. Query Schedule model if schedule_code is provided
    if schedule_code:
        schedule_code_str = str(schedule_code).strip()
        if schedule_code_str:
            schedules_qs = schedule_model.objects.filter(
                sh_code=schedule_code_str,
                sh_status=False,
                deleted=False
            ).filter(get_approval_dropdown_q())
            order_ids = list(
                schedules_qs.values_list('sh_order_id', flat=True)
                .exclude(sh_order_id__isnull=True)
                .distinct()
            )

    # 2. If Schedule records are found, query Order model for those order_ids
    if order_ids:
        orders_qs = (
            order_model.objects
            .filter(id__in=order_ids, deleted=False)
            .filter(get_approval_dropdown_q())
            .select_related('so_cutomer_id')
            .values('id', 'so_code', 'so_cutomer_id__com_displayname', 'so_cutomer_id__com_name')
            .order_by('so_code')
        )
        return [
            {
                "id": o['id'],
                "order_code": o['so_code'] or "",
                "customer_name": o['so_cutomer_id__com_displayname'] or o['so_cutomer_id__com_name'] or ""
            }
            for o in orders_qs
        ]

    # 3. Fallback: if no Schedule records are found and order_no is provided
    if order_no:
        order_no_str = str(order_no).strip()
        if order_no_str:
            orders_qs = (
                order_model.objects
                .filter(so_code=order_no_str, deleted=False)
                .filter(get_approval_dropdown_q())
                .select_related('so_cutomer_id')
                .values('id', 'so_code', 'so_cutomer_id__com_displayname', 'so_cutomer_id__com_name')
                .order_by('so_code')
            )
            return [
                {
                    "id": o['id'],
                    "order_code": o['so_code'] or "",
                    "customer_name": o['so_cutomer_id__com_displayname'] or o['so_cutomer_id__com_name'] or ""
                }
                for o in orders_qs
            ]

    # 4. Default return empty list
    return []


class ScheduledOrdersAPIView(APIView):
    """
    Replicates legacy GetScheduledOrders logic from old ASP.NET application.
    Endpoint: /agency/scheduled-orders/
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(name='type', type=OpenApiTypes.INT, required=True, description="1 = Agency, 2 = Trading"),
            OpenApiParameter(name='schedule_code', type=OpenApiTypes.STR, required=False, description="Schedule Code filter"),
            OpenApiParameter(name='order_no', type=OpenApiTypes.STR, required=False, description="Order No fallback filter"),
        ],
        responses={
            200: {
                'type': 'array',
                'items': {
                    'type': 'object',
                    'properties': {
                        'id': {'type': 'integer'},
                        'order_code': {'type': 'string'},
                        'customer_name': {'type': 'string'},
                    }
                }
            }
        },
        description="Get scheduled orders based on schedule_code or fallback order_no for Agency (1) or Trading (2) orders."
    )
    def get(self, request, *args, **kwargs):
        try:
            type_param = request.query_params.get('type')
            if type_param in (None, ""):
                return Response({"Error": "type parameter is required (1 = Agency, 2 = Trading)."}, status=status.HTTP_400_BAD_REQUEST)

            try:
                order_type = int(type_param)
            except (ValueError, TypeError):
                return Response({"Error": "type must be an integer (1 = Agency, 2 = Trading)."}, status=status.HTTP_400_BAD_REQUEST)

            if order_type not in (1, 2):
                return Response({"Error": "type must be either 1 (Agency) or 2 (Trading)."}, status=status.HTTP_400_BAD_REQUEST)

            schedule_code = request.query_params.get('schedule_code')
            order_no = request.query_params.get('order_no')

            data = get_scheduled_orders(order_type, schedule_code=schedule_code, order_no=order_no)
            return Response(data, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


#===================QualitySpecification Model API's===============================#
class QualitySpecificationCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def _invalidate_cache(self):
        cache.clear()

    @extend_schema(request=app_serializers.QualitySpecificationSerializer, responses={201: app_serializers.QualitySpecificationSerializer})
    def post(self, request, *args, **kwargs):
        serializer = app_serializers.QualitySpecificationSerializer(data=request.data)
        if serializer.is_valid():
            instance = serializer.save()
            self._invalidate_cache()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=False, description="ID of the item")],
        responses={200: app_serializers.QualitySpecificationSerializer(many=True)})
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            if id:
                module = get_object_or_404(app_models.QualitySpecification, pk=id)
                serializer = app_serializers.QualitySpecificationSerializer(module)
                return Response(serializer.data)
            else:
                modules = list(app_models.QualitySpecification.objects.all().order_by('-id')[:1000])
                serializer = app_serializers.QualitySpecificationSerializer(modules, many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.QualitySpecificationSerializer, responses={200: app_serializers.QualitySpecificationSerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id')
            module = get_object_or_404(app_models.QualitySpecification, pk=id)
            serializer = app_serializers.QualitySpecificationSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                instance = serializer.save()
                self._invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.QualitySpecificationSerializer, responses={200: app_serializers.QualitySpecificationSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            id = request.data.get('id')
            module = get_object_or_404(app_models.QualitySpecification, pk=id)
            serializer = app_serializers.QualitySpecificationSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                instance = serializer.save()
                self._invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=417)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=True, description="ID of the item")],
        responses={200: OpenApiTypes.OBJECT}
    )
    def delete(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            module = get_object_or_404(app_models.QualitySpecification, pk=id)
            module.delete()
            self._invalidate_cache()
            return Response({"message": "Deleted successfully"}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class QualitySpecificationList(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    serializer_class = app_serializers.QualitySpecificationSerializer

    @extend_schema(
        parameters=[
            OpenApiParameter(name='order_id', type=OpenApiTypes.INT, required=True, description="Order ID to filter by")
        ],
        responses={200: app_serializers.QualitySpecificationSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            order_id = request.query_params.get('order_id')
            if not order_id:
                return Response({"Error": "order_id query parameter is required."}, status=status.HTTP_400_BAD_REQUEST)

            page = request.query_params.get('page', '1')
            cache_key = f"quality_specifications_list_order_{order_id}_page_{page}"
            cached_data = cache.get(cache_key)
            if cached_data:
                return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = (
                app_models.QualitySpecification.objects
                .select_related('customer_id', 'order_id', 'shipment_id')
                .filter(order_id=order_id)
                .order_by('-id')
            )

            paginated_queryset = self.paginate_queryset(queryset)
            if paginated_queryset is not None:
                serialize = self.get_serializer(paginated_queryset, many=True)
                response = self.get_paginated_response(serialize.data)
                output = JSONRenderer().render(response.data)
                cache.set(cache_key, output, 3600)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)

            serialize = self.get_serializer(queryset, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)


class QualitySpecificationSearch(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    serializer_class = app_serializers.QualitySpecificationSerializer

    @extend_schema(
        parameters=[
            OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False, description="Search term")
        ],
        responses={200: app_serializers.QualitySpecificationSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            search = request.query_params.get('search', '')
            page = request.query_params.get('page', '1')
            cache_key = f"quality_specifications_search_{search}_page_{page}"
            cached_data = cache.get(cache_key)
            if cached_data:
                return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = (
                app_models.QualitySpecification.objects
                .select_related('customer_id', 'order_id', 'shipment_id')
                .filter(
                    Q(qs_standard__icontains=search) |
                    Q(standard_type__icontains=search) |
                    Q(customer_id__com_name__icontains=search) |
                    Q(order_id__so_code__icontains=search) |
                    Q(shipment_id__s_code__icontains=search)
                )
                .order_by('-id')
            )

            paginated_queryset = self.paginate_queryset(queryset)
            if paginated_queryset is not None:
                serialize = self.get_serializer(paginated_queryset, many=True)
                response = self.get_paginated_response(serialize.data)
                output = JSONRenderer().render(response.data)
                cache.set(cache_key, output, 3600)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)

            serialize = self.get_serializer(queryset, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)



def get_currency_code(currency_val):
    if not currency_val:
        return None
    if isinstance(currency_val, str) and not currency_val.isdigit():
        return currency_val
    try:
        from configapp.models import TblCurrencyMaster
        c = TblCurrencyMaster.objects.filter(pk=int(currency_val)).first()
        if c and c.currency_code:
            return c.currency_code
    except Exception:
        pass
    return None


class TransactionWorkflowAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @staticmethod
    def _resolve_stage_record(model, code_fields, transaction_ref, select_related=None, prefetch_related=None):
        """Resolve an Agency record by autogenerated code first, falling back to integer PK."""
        qs = model.objects
        if select_related:
            qs = qs.select_related(*select_related)
        if prefetch_related:
            qs = qs.prefetch_related(*prefetch_related)
        qs = qs.exclude(deleted=True)

        ref = str(transaction_ref or '').strip()
        if not ref:
            return None

        code_q = Q()
        for field in code_fields:
            code_q |= Q(**{f"{field}__iexact": ref})
        if code_q:
            match = qs.filter(code_q).first()
            if match:
                return match

        if ref.isdigit():
            return qs.filter(pk=int(ref)).first()

        return None

    @staticmethod
    def _resolve_stage_record(model, code_fields, transaction_ref, select_related=None, prefetch_related=None):
        """Resolve an Agency record by autogenerated code first, falling back to integer PK."""
        qs = model.objects
        if select_related:
            qs = qs.select_related(*select_related)
        if prefetch_related:
            qs = qs.prefetch_related(*prefetch_related)
        qs = qs.exclude(deleted=True)

        ref = str(transaction_ref or '').strip()
        if not ref:
            return None

        code_q = Q()
        for field in code_fields:
            code_q |= Q(**{f"{field}__iexact": ref})
        if code_q:
            match = qs.filter(code_q).first()
            if match:
                return match

        if ref.isdigit():
            return qs.filter(pk=int(ref)).first()

        return None

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name='type',
                type=OpenApiTypes.STR,
                required=False,
                description="Transaction/Stage type to query. Valid values: enquiry, supplier_offer, customer_offer, order, schedule, shipment, debit_note, commission. Defaults to 'enquiry'."
            )
        ],
        responses={
            200: app_serializers.TransactionWorkflowResponseSerializer,
            404: app_serializers.TransactionWorkflowErrorResponseSerializer
        },
        description="Fetch the complete transaction workflow, stages, status, and related records for a given transaction code or ID and stage type."
    )
    def get(self, request, transaction_id):
        # Get optional type from query parameters, default to 'enquiry'
        stage_type = request.query_params.get('type', 'enquiry').lower()
        resolved_transaction_pk = int(transaction_id) if str(transaction_id).strip().isdigit() else None
        
        enquiry_id = None
        supplier_offer_id = None
        customer_offer_id = None
        order_id = None
        schedule_id = None
        shipment_id = None
        debit_note_id = None
        commission_id = None
        
        if stage_type == 'enquiry':
            enq = self._resolve_stage_record(app_models.TblEnquiryheader, ['e_code'], transaction_id)
            if enq:
                enquiry_id = enq.id
                resolved_transaction_pk = enq.id
            elif str(transaction_id).strip().isdigit():
                enquiry_id = int(transaction_id)
            
        elif stage_type == 'supplier_offer':
            offer = self._resolve_stage_record(app_models.TblOffersMaster, ['offer_code', 'offer_no'], transaction_id)
            if offer:
                resolved_transaction_pk = offer.id
                if offer.enquiry:
                    enquiry_id = offer.enquiry.id
                else:
                    supplier_offer_id = offer.id
                
        elif stage_type == 'customer_offer':
            q = self._resolve_stage_record(app_models.TblQuotationheader, ['q_code'], transaction_id)
            if q:
                resolved_transaction_pk = q.id
                if q.q_enquiry_id:
                    enquiry_id = q.q_enquiry_id.id
                else:
                    customer_offer_id = q.id
                
        elif stage_type == 'order':
            order = self._resolve_stage_record(
                app_models.TblMasterOrder,
                ['so_code'],
                transaction_id,
                select_related=['so_quotation_id__q_enquiry_id'],
            )
            if order:
                resolved_transaction_pk = order.id
                if order.so_quotation_id and order.so_quotation_id.q_enquiry_id:
                    enquiry_id = order.so_quotation_id.q_enquiry_id.id
                else:
                    order_id = order.id
                
        elif stage_type == 'schedule':
            sch = self._resolve_stage_record(
                app_models.TblSchedule,
                ['sh_code'],
                transaction_id,
                select_related=['sh_order_id__so_quotation_id__q_enquiry_id'],
            )
            if sch:
                resolved_transaction_pk = sch.id
                if sch.sh_order_id:
                    order = sch.sh_order_id
                    if order.so_quotation_id and order.so_quotation_id.q_enquiry_id:
                        enquiry_id = order.so_quotation_id.q_enquiry_id.id
                    else:
                        order_id = order.id
                else:
                    schedule_id = sch.id
                
        elif stage_type == 'shipment':
            shipment = self._resolve_stage_record(
                app_models.TblShipmentHeader,
                ['s_code'],
                transaction_id,
                prefetch_related=['s_schedules__sh_order_id__so_quotation_id__q_enquiry_id'],
            )
            if shipment:
                resolved_transaction_pk = shipment.id
                first_sch = shipment.s_schedules.all().first()
                if first_sch and first_sch.sh_order_id:
                    order = first_sch.sh_order_id
                    if order.so_quotation_id and order.so_quotation_id.q_enquiry_id:
                        enquiry_id = order.so_quotation_id.q_enquiry_id.id
                    else:
                        order_id = order.id
                elif shipment.s_order_code:
                    order = app_models.TblMasterOrder.objects.filter(so_code=shipment.s_order_code).exclude(deleted=True).first()
                    if order:
                        if order.so_quotation_id and order.so_quotation_id.q_enquiry_id:
                            enquiry_id = order.so_quotation_id.q_enquiry_id.id
                        else:
                            order_id = order.id
                    else:
                        shipment_id = shipment.id
                else:
                    shipment_id = shipment.id
                    
        elif stage_type == 'debit_note':
            dn = self._resolve_stage_record(
                app_models.TblGeneratedebitnote,
                ['dn_code'],
                transaction_id,
                select_related=['dn_shipment_id'],
            )
            if dn:
                resolved_transaction_pk = dn.id
                if dn.dn_shipment_id:
                    shipment = app_models.TblShipmentHeader.objects.prefetch_related('s_schedules__sh_order_id__so_quotation_id__q_enquiry_id').filter(pk=dn.dn_shipment_id.id).exclude(deleted=True).first()
                    if shipment:
                        first_sch = shipment.s_schedules.all().first()
                        if first_sch and first_sch.sh_order_id:
                            order = first_sch.sh_order_id
                            if order.so_quotation_id and order.so_quotation_id.q_enquiry_id:
                                enquiry_id = order.so_quotation_id.q_enquiry_id.id
                            else:
                                order_id = order.id
                        elif shipment.s_order_code:
                            order = app_models.TblMasterOrder.objects.filter(so_code=shipment.s_order_code).exclude(deleted=True).first()
                            if order:
                                if order.so_quotation_id and order.so_quotation_id.q_enquiry_id:
                                    enquiry_id = order.so_quotation_id.q_enquiry_id.id
                                else:
                                    order_id = order.id
                            else:
                                shipment_id = shipment.id
                        else:
                            shipment_id = shipment.id
                else:
                    debit_note_id = dn.id
                        
        elif stage_type == 'commission':
            c = self._resolve_stage_record(
                app_models.TblCommissionrecieve,
                ['cr_code'],
                transaction_id,
                select_related=['cr_shipment_id'],
            )
            if c:
                resolved_transaction_pk = c.id
                if c.cr_shipment_id:
                    shipment = app_models.TblShipmentHeader.objects.prefetch_related('s_schedules__sh_order_id__so_quotation_id__q_enquiry_id').filter(pk=c.cr_shipment_id.id).exclude(deleted=True).first()
                    if shipment:
                        first_sch = shipment.s_schedules.all().first()
                        if first_sch and first_sch.sh_order_id:
                            order = first_sch.sh_order_id
                            if order.so_quotation_id and order.so_quotation_id.q_enquiry_id:
                                enquiry_id = order.so_quotation_id.q_enquiry_id.id
                            else:
                                order_id = order.id
                        elif shipment.s_order_code:
                            order = app_models.TblMasterOrder.objects.filter(so_code=shipment.s_order_code).exclude(deleted=True).first()
                            if order:
                                if order.so_quotation_id and order.so_quotation_id.q_enquiry_id:
                                    enquiry_id = order.so_quotation_id.q_enquiry_id.id
                                else:
                                    order_id = order.id
                            else:
                                shipment_id = shipment.id
                        else:
                            shipment_id = shipment.id
                else:
                    commission_id = c.id

        if not any([enquiry_id, supplier_offer_id, customer_offer_id, order_id, schedule_id, shipment_id, debit_note_id, commission_id]):
            return Response(
                {"success": False, "message": "Transaction not found or linkage is broken"},
                status=status.HTTP_404_NOT_FOUND
            )

        enquiry = None
        supplier_offers = []
        quotations = []
        orders = []
        schedules = []
        shipments = []
        debit_notes = []
        commissions = []

        if enquiry_id:
            # 1. Fetch root Enquiry
            enquiry = app_models.TblEnquiryheader.objects.prefetch_related(
                'TblEnquiryheaderindetails__ed_product_id',
                'e_customer_id'
            ).filter(pk=enquiry_id).exclude(deleted=True).first()

            if not enquiry:
                return Response(
                    {"success": False, "message": "Transaction not found"},
                    status=status.HTTP_404_NOT_FOUND
                )

            # 2. Fetch linked data using Django ORM
            supplier_offers = list(app_models.TblOffersMaster.objects.prefetch_related(
                'OFFER_ID_inTblOffersMaster__product_id',
                'com_id'
            ).filter(enquiry_id=enquiry.id).exclude(deleted=True))

            quotations = list(app_models.TblQuotationheader.objects.prefetch_related(
                'TblQuotationheaderinQuotationdetails__qd_product_id',
                'q_customer_id'
            ).filter(q_enquiry_id=enquiry.id).exclude(deleted=True))

            quotation_ids = [q.id for q in quotations]
            if quotation_ids:
                orders = list(app_models.TblMasterOrder.objects.prefetch_related(
                    'agen_trad_po_idFROMTblMasterOrder__product_id',
                    'so_cutomer_id',
                    'so_quotation_id'
                ).filter(so_quotation_id__in=quotation_ids).exclude(deleted=True))

            order_ids = [o.id for o in orders]
            if order_ids:
                schedules = list(app_models.TblSchedule.objects.select_related(
                    'sh_product_id',
                    'sh_order_id'
                ).filter(sh_order_id__in=order_ids).exclude(deleted=True))

            schedule_ids = [s.id for s in schedules]
            order_codes = [o.so_code for o in orders if o.so_code]
            shipments_filter = Q()
            if schedule_ids:
                shipments_filter |= Q(s_schedules__id__in=schedule_ids)
            if order_codes:
                shipments_filter |= Q(s_order_code__in=order_codes)
            if shipments_filter:
                shipments = list(app_models.TblShipmentHeader.objects.prefetch_related(
                    's_schedules',
                    's_cust_sup'
                ).filter(shipments_filter).exclude(deleted=True).distinct())

            shipment_ids = [sh.id for sh in shipments]
            if shipment_ids:
                debit_notes = list(app_models.TblGeneratedebitnote.objects.select_related(
                    'dn_shipment_id'
                ).filter(dn_shipment_id__in=shipment_ids).exclude(deleted=True))
                commissions = list(app_models.TblCommissionrecieve.objects.select_related(
                    'cr_shipment_id'
                ).filter(cr_shipment_id__in=shipment_ids).exclude(deleted=True))

        elif supplier_offer_id:
            offer = app_models.TblOffersMaster.objects.prefetch_related(
                'OFFER_ID_inTblOffersMaster__product_id',
                'com_id'
            ).filter(pk=supplier_offer_id).exclude(deleted=True).first()
            if not offer:
                return Response(
                    {"success": False, "message": "Transaction not found"},
                    status=status.HTTP_404_NOT_FOUND
                )
            supplier_offers = [offer]

        elif customer_offer_id:
            q = app_models.TblQuotationheader.objects.prefetch_related(
                'TblQuotationheaderinQuotationdetails__qd_product_id',
                'q_customer_id'
            ).filter(pk=customer_offer_id).exclude(deleted=True).first()
            if not q:
                return Response(
                    {"success": False, "message": "Transaction not found"},
                    status=status.HTTP_404_NOT_FOUND
                )
            quotations = [q]

        elif order_id:
            order = app_models.TblMasterOrder.objects.prefetch_related(
                'agen_trad_po_idFROMTblMasterOrder__product_id',
                'so_cutomer_id'
            ).filter(pk=order_id).exclude(deleted=True).first()

            if not order:
                return Response(
                    {"success": False, "message": "Transaction not found"},
                    status=status.HTTP_404_NOT_FOUND
                )
            orders = [order]

            schedules = list(app_models.TblSchedule.objects.select_related(
                'sh_product_id',
                'sh_order_id'
            ).filter(sh_order_id=order.id).exclude(deleted=True))

            schedule_ids = [s.id for s in schedules]
            shipments_filter = Q(s_order_code=order.so_code)
            if schedule_ids:
                shipments_filter |= Q(s_schedules__id__in=schedule_ids)
            shipments = list(app_models.TblShipmentHeader.objects.prefetch_related(
                's_schedules',
                's_cust_sup'
            ).filter(shipments_filter).exclude(deleted=True).distinct())

            shipment_ids = [sh.id for sh in shipments]
            if shipment_ids:
                debit_notes = list(app_models.TblGeneratedebitnote.objects.select_related(
                    'dn_shipment_id'
                ).filter(dn_shipment_id__in=shipment_ids).exclude(deleted=True))
                commissions = list(app_models.TblCommissionrecieve.objects.select_related(
                    'cr_shipment_id'
                ).filter(cr_shipment_id__in=shipment_ids).exclude(deleted=True))

        elif schedule_id:
            sch = app_models.TblSchedule.objects.select_related(
                'sh_product_id',
                'sh_order_id'
            ).filter(pk=schedule_id).exclude(deleted=True).first()
            if not sch:
                return Response(
                    {"success": False, "message": "Transaction not found"},
                    status=status.HTTP_404_NOT_FOUND
                )
            schedules = [sch]

            shipments = list(app_models.TblShipmentHeader.objects.prefetch_related(
                's_schedules',
                's_cust_sup'
            ).filter(s_schedules__id=sch.id).exclude(deleted=True).distinct())

            shipment_ids = [sh.id for sh in shipments]
            if shipment_ids:
                debit_notes = list(app_models.TblGeneratedebitnote.objects.select_related(
                    'dn_shipment_id'
                ).filter(dn_shipment_id__in=shipment_ids).exclude(deleted=True))
                commissions = list(app_models.TblCommissionrecieve.objects.select_related(
                    'cr_shipment_id'
                ).filter(cr_shipment_id__in=shipment_ids).exclude(deleted=True))

        elif shipment_id:
            shipment = app_models.TblShipmentHeader.objects.prefetch_related(
                's_schedules',
                's_cust_sup'
            ).filter(pk=shipment_id).exclude(deleted=True).first()
            if not shipment:
                return Response(
                    {"success": False, "message": "Transaction not found"},
                    status=status.HTTP_404_NOT_FOUND
                )
            shipments = [shipment]

            debit_notes = list(app_models.TblGeneratedebitnote.objects.select_related(
                'dn_shipment_id'
            ).filter(dn_shipment_id=shipment.id).exclude(deleted=True))
            commissions = list(app_models.TblCommissionrecieve.objects.select_related(
                'cr_shipment_id'
            ).filter(cr_shipment_id=shipment.id).exclude(deleted=True))

        elif debit_note_id:
            dn = app_models.TblGeneratedebitnote.objects.filter(pk=debit_note_id).exclude(deleted=True).first()
            if not dn:
                return Response(
                    {"success": False, "message": "Transaction not found"},
                    status=status.HTTP_404_NOT_FOUND
                )
            debit_notes = [dn]

        elif commission_id:
            c = app_models.TblCommissionrecieve.objects.filter(pk=commission_id).exclude(deleted=True).first()
            if not c:
                return Response(
                    {"success": False, "message": "Transaction not found"},
                    status=status.HTTP_404_NOT_FOUND
                )
            commissions = [c]

        # 3. Determine status calculations
        downstream_order = bool(orders or schedules or shipments or debit_notes or commissions)
        downstream_schedule = bool(schedules or shipments or debit_notes or commissions)
        downstream_shipment = bool(shipments or debit_notes or commissions)
        downstream_debit_note = bool(debit_notes or commissions)

        enquiry_completed = len(quotations) > 0 or downstream_order or (enquiry.approvalstatus == 'APPROVED' if enquiry else False)
        supplier_offer_completed = len(orders) > 0 or downstream_order or any(so.approvalstatus == 'APPROVED' for so in supplier_offers)
        customer_offer_completed = len(orders) > 0 or downstream_order or any(q.approvalstatus == 'APPROVED' for q in quotations)
        order_completed = downstream_schedule or any(o.approvalstatus == 'APPROVED' for o in orders)
        schedule_completed = downstream_shipment or any(s.sh_status is True for s in schedules)
        shipment_completed = downstream_debit_note or any(sh.approvalstatus == 'APPROVED' for sh in shipments)
        
        debit_note_completed = len(debit_notes) > 0 and (
            len(commissions) > 0
            or any(
                dn.approvalstatus == 'APPROVED'
                or (not dn.approvalflow and dn.approvalstatus is None)
                or dn.dn_status == 1
                for dn in debit_notes
            )
        )
        commission_completed = len(commissions) > 0

        enquiry_status = "PENDING"
        if enquiry:
            enquiry_status = "COMPLETED" if enquiry_completed else "CURRENT"
        elif downstream_order:
            enquiry_status = "COMPLETED"
            
        supplier_offer_status = "PENDING"
        if supplier_offers:
            supplier_offer_status = "COMPLETED" if supplier_offer_completed else "CURRENT"
        elif downstream_order or (enquiry and enquiry_completed):
            supplier_offer_status = "COMPLETED" if downstream_order else "CURRENT"
            
        customer_offer_status = "PENDING"
        if quotations:
            customer_offer_status = "COMPLETED" if customer_offer_completed else "CURRENT"
        elif downstream_order or (enquiry and enquiry_completed):
            customer_offer_status = "COMPLETED" if downstream_order else "CURRENT"
            
        order_status = "PENDING"
        if orders:
            order_status = "COMPLETED" if order_completed else "CURRENT"
        elif downstream_schedule:
            order_status = "COMPLETED"
        elif customer_offer_completed:
            order_status = "CURRENT"
            
        schedule_status = "PENDING"
        if schedules:
            schedule_status = "COMPLETED" if schedule_completed else "CURRENT"
        elif downstream_shipment:
            schedule_status = "COMPLETED"
        elif order_completed:
            schedule_status = "CURRENT"
            
        shipment_status = "PENDING"
        if shipments:
            shipment_status = "COMPLETED" if shipment_completed else "CURRENT"
        elif downstream_debit_note:
            shipment_status = "COMPLETED"
        elif schedule_completed:
            shipment_status = "CURRENT"
            
        debit_note_status = "PENDING"
        if debit_notes:
            debit_note_status = "COMPLETED" if debit_note_completed else "CURRENT"
        elif shipment_completed:
            debit_note_status = "CURRENT"
            
        commission_status = "PENDING"
        if commissions:
            commission_status = "COMPLETED" if commission_completed else "CURRENT"
        elif debit_note_completed:
            commission_status = "CURRENT"
        elif shipment_completed:
            commission_status = "PENDING"

        # 4. Determine Current Stage
        current_code = "ENQUIRY"
        current_name = "Enquiry"
        current_record_id = enquiry.id if enquiry else (orders[0].id if orders else (shipments[0].id if shipments else (debit_notes[0].id if debit_notes else (commissions[0].id if commissions else None))))
        
        if not enquiry:
            if orders:
                current_code = "CUSTOMER_ORDER"
                current_name = "Customer Order"
            elif shipments:
                current_code = "SHIPMENT"
                current_name = "Shipment"
            elif debit_notes:
                current_code = "DEBIT_NOTE"
                current_name = "Debit Note"
            elif commissions:
                current_code = "COMMISSION_RECEIVED"
                current_name = "Commission Received"

        if debit_note_completed and commission_completed:
            current_code = "COMMISSION_RECEIVED"
            current_name = "Commission Received"
            current_record_id = commissions[0].id if commissions else None
        elif debit_note_completed and not commissions:
            current_code = "COMMISSION_RECEIVED"
            current_name = "Commission Received"
            current_record_id = None
        elif debit_note_status == "CURRENT":
            current_code = "DEBIT_NOTE"
            current_name = "Debit Note"
            current_record_id = debit_notes[0].id if debit_notes else None
        elif commission_status == "CURRENT":
            current_code = "COMMISSION_RECEIVED"
            current_name = "Commission Received"
            current_record_id = commissions[0].id if commissions else None
        elif shipment_status == "CURRENT":
            current_code = "SHIPMENT"
            current_name = "Shipment"
            current_record_id = shipments[0].id if shipments else None
        elif schedule_status == "CURRENT":
            current_code = "SCHEDULE"
            current_name = "Schedule"
            current_record_id = schedules[0].id if schedules else None
        elif order_status == "CURRENT":
            current_code = "CUSTOMER_ORDER"
            current_name = "Customer Order"
            current_record_id = orders[0].id if orders else None
        elif customer_offer_status == "CURRENT" or supplier_offer_status == "CURRENT":
            if customer_offer_status == "CURRENT" and quotations:
                current_code = "CUSTOMER_OFFER"
                current_name = "Customer Offer"
                current_record_id = quotations[0].id
            elif supplier_offers:
                current_code = "SUPPLIER_OFFER"
                current_name = "Supplier Offer"
                current_record_id = supplier_offers[0].id
            else:
                current_code = "CUSTOMER_OFFER"
                current_name = "Customer Offer"
                current_record_id = None

        # 5. Serializers (In-View)
        def serialize_enquiry(e):
            return {
                "id": e.id,
                "enquiry_number": e.e_code or "",
                "enquiry_date": e.e_date.isoformat() if e.e_date else None,
                "customer_id": e.e_customer_id.id if e.e_customer_id else None,
                "customer_name": e.e_customer_id.com_name if e.e_customer_id else "",
                "enquiry_type": e.e_type,
                "status": e.approvalstatus or "PENDING",
                "created_date": e.created_date.isoformat() if e.created_date else None,
                "updated_date": e.last_updated_date.isoformat() if e.last_updated_date else None,
                "details": [
                    {
                        "id": d.id,
                        "product_id": d.ed_product_id.id if d.ed_product_id else None,
                        "product_name": d.ed_product_id.p_name if d.ed_product_id else "",
                        "quantity": float(d.ed_quantity) if d.ed_quantity is not None else 0.0,
                        "description": d.ed_description or ""
                    } for d in e.TblEnquiryheaderindetails.all()
                ]
            }

        def serialize_supplier_offer(so):
            first_line = so.OFFER_ID_inTblOffersMaster.filter(deleted=False).first() or so.OFFER_ID_inTblOffersMaster.first()
            so_curr = get_currency_code(first_line.currency_id) if (first_line and first_line.currency_id) else None
            so_code = so.offer_code or (f"SOF{so.id:07d}" if so.id else "")
            sup_code = so.com_id.com_code if (so.com_id and getattr(so.com_id, 'com_code', None)) else (f"CMP{so.com_id.id:07d}" if so.com_id else "")
            return {
                "id": so.id,
                "offer_number": so.offer_no or so_code,
                "offer_date": so.offer_date.isoformat() if so.offer_date else None,
                "offer_code": so_code,
                "description": so.description or "",
                "validity_date": so.validity_date.isoformat() if so.validity_date else None,
                "validity_days": float(so.validity_days) if so.validity_days is not None else 0.0,
                "supplier_id": sup_code,
                "supplier_code": sup_code,
                "supplier_name": so.com_id.com_name if so.com_id else "",
                "currency": so_curr or "EUR",
                "status": so.approvalstatus or "PENDING",
                "details": [
                    {
                        "id": d.id,
                        "product_id": d.product_id.p_code if (d.product_id and getattr(d.product_id, 'p_code', None)) else (f"PRD{d.product_id.id:07d}" if d.product_id else None),
                        "product_name": d.product_id.p_name if d.product_id else "",
                        "quantity": float(d.quantity) if d.quantity is not None else 0.0,
                        "rate": float(d.price) if d.price is not None else 0.0,
                        "currency": get_currency_code(d.currency_id) or so_curr or "EUR"
                    } for d in so.OFFER_ID_inTblOffersMaster.all() if not d.deleted
                ]
            }

        def serialize_customer_offer(co):
            cust_code = co.q_customer_id.com_code if (co.q_customer_id and getattr(co.q_customer_id, 'com_code', None)) else (f"CMP{co.q_customer_id.id:07d}" if co.q_customer_id else "")
            q_code = co.q_code or (f"QTN{co.id:07d}" if co.id else "")
            q_curr = get_currency_code(co.q_currency_code) or "EUR"
            return {
                "id": co.id,
                "offer_number": q_code,
                "offer_date": co.q_date.isoformat() if co.q_date else None,
                "customer_id": cust_code,
                "customer_name": co.q_customer_id.com_name if co.q_customer_id else "",
                "currency": q_curr,
                "amount": float(co.q_total_value) if co.q_total_value is not None else 0.0,
                "status": co.approvalstatus or "PENDING",
                "details": [
                    {
                        "id": d.id,
                        "product_id": d.qd_product_id.p_code if (d.qd_product_id and getattr(d.qd_product_id, 'p_code', None)) else (f"PRD{d.qd_product_id.id:07d}" if d.qd_product_id else None),
                        "product_name": d.qd_product_id.p_name if d.qd_product_id else "",
                        "uom": d.qd_uom or "",
                        "rate": float(d.qd_unit_price) if d.qd_unit_price is not None else 0.0,
                        "quantity": float(d.qd_quantity) if d.qd_quantity is not None else 0.0,
                        "amount": float(d.qd_amount) if d.qd_amount is not None else 0.0
                    } for d in co.TblQuotationheaderinQuotationdetails.all()
                ]
            }

        def serialize_customer_order(o):
            details = []
            total_amount = 0.0
            for d in o.agen_trad_po_idFROMTblMasterOrder.all():
                rate = float(d.selling_price if (d.selling_price is not None and float(d.selling_price) != 0) else (d.price or 0.0))
                amount = float(d.quantity or 0.0) * rate
                total_amount += amount
                details.append({
                    "id": d.id,
                    "product_id": d.product_id.p_code if (d.product_id and getattr(d.product_id, 'p_code', None)) else (f"PRD{d.product_id.id:07d}" if d.product_id else None),
                    "product_name": d.product_id.p_name if d.product_id else "",
                    "quantity": float(d.quantity) if d.quantity is not None else 0.0,
                    "rate": float(d.price) if d.price is not None else 0.0,
                    "selling_price": rate,
                    "amount": amount,
                    "uom": d.uom or ""
                })
            order_curr = None
            if o.so_cus_currency:
                order_curr = get_currency_code(o.so_cus_currency)
            if not order_curr and o.so_quotation_id:
                order_curr = get_currency_code(getattr(o.so_quotation_id, 'q_currency_code', None))
            if not order_curr:
                order_curr = "EUR"

            cust_code = o.so_cutomer_id.com_code if (o.so_cutomer_id and getattr(o.so_cutomer_id, 'com_code', None)) else (f"CMP{o.so_cutomer_id.id:07d}" if o.so_cutomer_id else "")
            order_code = o.so_code or (f"ORD{o.id:07d}" if o.id else "")

            return {
                "id": o.id,
                "order_number": order_code,
                "order_date": o.so_order_date.isoformat() if o.so_order_date else None,
                "customer_id": cust_code,
                "customer_name": o.so_cutomer_id.com_name if o.so_cutomer_id else "",
                "currency": order_curr,
                "amount": total_amount,
                "status": o.approvalstatus or ("COMPLETED" if order_completed else "PENDING"),
                "details": details
            }

        def serialize_schedule(s):
            order_code = s.sh_order_id.so_code if (s.sh_order_id and s.sh_order_id.so_code) else (f"ORD{s.sh_order_id.id:07d}" if s.sh_order_id else "")
            prod_code = s.sh_product_id.p_code if (s.sh_product_id and getattr(s.sh_product_id, 'p_code', None)) else (f"PRD{s.sh_product_id.id:07d}" if s.sh_product_id else "")
            sch_code = s.sh_code or (f"SCH{s.id:07d}" if s.id else "")
            return {
                "id": s.id,
                "schedule_number": sch_code,
                "schedule_date": s.sh_date.isoformat() if s.sh_date else None,
                "customer_order_id": order_code,
                "order_number": order_code,
                "planned_date": s.sup_sh_date.isoformat() if s.sup_sh_date else None,
                "product_id": prod_code,
                "product_name": s.sh_product_id.p_name if s.sh_product_id else "",
                "order_quantity": float(s.sh_order_quantity) if s.sh_order_quantity is not None else 0.0,
                "scheduled_quantity": float(s.sh_sheduled_quantity) if s.sh_sheduled_quantity is not None else 0.0,
                "status": s.sh_status
            }

        def serialize_shipment(s):
            details = app_models.TblShipmentDetails.objects.filter(sd_pid=s.id).select_related('sd_product_id')
            schedule_code = s.s_schedule_id or ""
            if not schedule_code and s.s_schedules.exists():
                sch_codes = [sch.sh_code or (f"SCH{sch.id:07d}" if sch.id else "") for sch in s.s_schedules.all()]
                schedule_code = ", ".join(filter(None, sch_codes))

            shipment_curr = None
            first_sch = s.s_schedules.all().first()
            if first_sch and first_sch.sh_order_id:
                order = first_sch.sh_order_id
                shipment_curr = get_currency_code(order.so_cus_currency) or get_currency_code(getattr(order.so_quotation_id, 'q_currency_code', None))
            elif s.s_order_code:
                order = app_models.TblMasterOrder.objects.filter(so_code=s.s_order_code).first()
                if order:
                    shipment_curr = get_currency_code(order.so_cus_currency) or get_currency_code(getattr(order.so_quotation_id, 'q_currency_code', None))
            if not shipment_curr:
                shipment_curr = "EUR"

            cust_code = s.s_cust_sup.com_code if (s.s_cust_sup and getattr(s.s_cust_sup, 'com_code', None)) else (f"CMP{s.s_cust_sup.id:07d}" if s.s_cust_sup else "")
            ship_code = s.s_code or (f"SHP{s.id:07d}" if s.id else "")

            return {
                "id": s.id,
                "shipment_number": ship_code,
                "shipment_date": s.s_etd.isoformat() if s.s_etd else None,
                "schedule_id": schedule_code,
                "schedule_number": schedule_code,
                "customer_id": cust_code,
                "customer_name": s.s_cust_sup.com_name if s.s_cust_sup else "",
                "currency": shipment_curr,
                "amount": float(s.s_inv_amt) if s.s_inv_amt is not None else 0.0,
                "status": s.approvalstatus or ("Dispatched" if s.doc_status else "Draft"),
                "details": [
                    {
                        "id": d.id,
                        "product_id": d.sd_product_id.p_code if (d.sd_product_id and getattr(d.sd_product_id, 'p_code', None)) else (f"PRD{d.sd_product_id.id:07d}" if d.sd_product_id else None),
                        "product_name": d.sd_product_id.p_name if d.sd_product_id else "",
                        "scheduled_quantity": float(d.sd_scheduled_quantity) if d.sd_scheduled_quantity is not None else 0.0,
                        "quantity": float(d.sd_quantity) if d.sd_quantity is not None else 0.0
                    } for d in details
                ]
            }

        def serialize_debit_note(dn):
            if dn.approvalstatus:
                dn_rec_status = dn.approvalstatus
            elif len(commissions) > 0 or (dn.dn_shipment_id and getattr(dn.dn_shipment_id, 's_commission_recieved_status', False)):
                dn_rec_status = "COMPLETED"
            elif not dn.approvalflow:
                dn_rec_status = "GENERATED"
            else:
                dn_rec_status = "PENDING"

            dn_code = dn.dn_code or (f"DBT{dn.id:07d}" if dn.id else "-")
            shipment_code = dn.dn_shipment_id.s_code if (dn.dn_shipment_id and dn.dn_shipment_id.s_code) else (f"SHP{dn.dn_shipment_id.id:07d}" if dn.dn_shipment_id else "-")

            dn_curr = get_currency_code(dn.dn_currency)
            if not dn_curr and dn.dn_shipment_id:
                first_sch = dn.dn_shipment_id.s_schedules.all().first()
                if first_sch and first_sch.sh_order_id:
                    order = first_sch.sh_order_id
                    dn_curr = get_currency_code(order.so_cus_currency) or get_currency_code(getattr(order.so_quotation_id, 'q_currency_code', None))
            if not dn_curr:
                dn_curr = "EUR"

            return {
                "id": dn.id,
                "debit_note_number": dn_code,
                "shipment_id": shipment_code,
                "shipment_number": shipment_code,
                "currency": dn_curr,
                "amount": float(dn.dn_shipment_amount) if dn.dn_shipment_amount is not None else 0.0,
                "status": dn_rec_status
            }

        def serialize_commission_received(c):
            cr_code = c.cr_code or (f"CMM{c.id:07d}" if c.id else "-")
            shipment_code = c.cr_shipment_id.s_code if (c.cr_shipment_id and c.cr_shipment_id.s_code) else (f"SHP{c.cr_shipment_id.id:07d}" if c.cr_shipment_id else "-")

            cr_curr = None
            if c.cr_shipment_id:
                first_sch = c.cr_shipment_id.s_schedules.all().first()
                if first_sch and first_sch.sh_order_id:
                    order = first_sch.sh_order_id
                    cr_curr = get_currency_code(order.so_cus_currency) or get_currency_code(getattr(order.so_quotation_id, 'q_currency_code', None))
            if not cr_curr:
                cr_curr = "EUR"

            return {
                "id": c.id,
                "commission_code": cr_code,
                "shipment_id": shipment_code,
                "shipment_number": shipment_code,
                "currency": cr_curr,
                "shipment_amount": float(c.cr_shipment_amount) if c.cr_shipment_amount is not None else 0.0,
                "commission_amount": float(c.cr_commission_amount) if c.cr_commission_amount is not None else 0.0,
                "commission_received": float(c.cr_commission_recieved) if c.cr_commission_recieved is not None else 0.0,
                "date": c.cr_date.isoformat() if c.cr_date else None
            }

        # 6. Assemble complete workflow stages
        # 6. Assemble complete workflow stages
        enquiry_record = serialize_enquiry(enquiry) if enquiry else None
        serialized_supplier_offers = [serialize_supplier_offer(so) for so in supplier_offers]
        serialized_quotations = [serialize_customer_offer(co) for co in quotations]
        serialized_orders = [serialize_customer_order(o) for o in orders]
        serialized_schedules = [serialize_schedule(s) for s in schedules]
        serialized_shipments = [serialize_shipment(s) for s in shipments]
        serialized_debit_notes = [serialize_debit_note(dn) for dn in debit_notes]
        serialized_commissions = [serialize_commission_received(c) for c in commissions]

        workflow_stages = [
            {
                "code": "ENQUIRY",
                "name": "Enquiry",
                "status": enquiry_status,
                "record_exists": enquiry_record is not None,
                "records": [enquiry_record] if enquiry_record else []
            },
            {
                "code": "SUPPLIER_OFFER",
                "name": "Supplier Offer",
                "status": supplier_offer_status,
                "record_exists": len(serialized_supplier_offers) > 0,
                "records": serialized_supplier_offers
            },
            {
                "code": "CUSTOMER_OFFER",
                "name": "Customer Offer",
                "status": customer_offer_status,
                "record_exists": len(serialized_quotations) > 0,
                "records": serialized_quotations
            },
            {
                "code": "CUSTOMER_ORDER",
                "name": "Customer Order",
                "status": order_status,
                "record_exists": len(serialized_orders) > 0,
                "records": serialized_orders
            },
            {
                "code": "SCHEDULE",
                "name": "Schedule",
                "status": schedule_status,
                "record_exists": len(serialized_schedules) > 0,
                "records": serialized_schedules
            },
            {
                "code": "SHIPMENT",
                "name": "Shipment",
                "status": shipment_status,
                "record_exists": len(serialized_shipments) > 0,
                "records": serialized_shipments
            },
            {
                "code": "DEBIT_NOTE",
                "name": "Debit Note",
                "status": debit_note_status,
                "record_exists": len(serialized_debit_notes) > 0,
                "records": serialized_debit_notes
            },
            {
                "code": "COMMISSION_RECEIVED",
                "name": "Commission Received",
                "status": commission_status,
                "record_exists": len(serialized_commissions) > 0,
                "records": serialized_commissions
            }
        ]

        # 7. Previous Stage Linkage
        previous_stage = None
        if current_code in ["DEBIT_NOTE", "COMMISSION_RECEIVED"]:
            previous_stage = {
                "code": "SHIPMENT",
                "name": "Shipment",
                "status": "COMPLETED",
                "record_id": shipments[0].id if shipments else None
            }
        elif current_code == "SHIPMENT":
            previous_stage = {
                "code": "SCHEDULE",
                "name": "Schedule",
                "status": "COMPLETED",
                "record_id": schedules[0].id if schedules else None
            }
        elif current_code == "SCHEDULE":
            previous_stage = {
                "code": "CUSTOMER_ORDER",
                "name": "Customer Order",
                "status": "COMPLETED",
                "record_id": orders[0].id if orders else None
            }
        elif current_code == "CUSTOMER_ORDER":
            previous_stage = {
                "code": "CUSTOMER_OFFER",
                "name": "Customer Offer",
                "status": "COMPLETED",
                "record_id": quotations[0].id if quotations else None
            }
        elif current_code in ["CUSTOMER_OFFER", "SUPPLIER_OFFER"]:
            previous_stage = {
                "code": "ENQUIRY",
                "name": "Enquiry",
                "status": "COMPLETED",
                "record_id": enquiry.id if enquiry else None
            }

        # 8. Previous History (All completed preceding stages)
        previous_stages = []
        history_codes = []
        if current_code in ["DEBIT_NOTE", "COMMISSION_RECEIVED"]:
            history_codes = ["ENQUIRY", "SUPPLIER_OFFER", "CUSTOMER_OFFER", "CUSTOMER_ORDER", "SCHEDULE", "SHIPMENT"]
        elif current_code == "SHIPMENT":
            history_codes = ["ENQUIRY", "SUPPLIER_OFFER", "CUSTOMER_OFFER", "CUSTOMER_ORDER", "SCHEDULE"]
        elif current_code == "SCHEDULE":
            history_codes = ["ENQUIRY", "SUPPLIER_OFFER", "CUSTOMER_OFFER", "CUSTOMER_ORDER"]
        elif current_code == "CUSTOMER_ORDER":
            history_codes = ["ENQUIRY", "SUPPLIER_OFFER", "CUSTOMER_OFFER"]
        elif current_code in ["CUSTOMER_OFFER", "SUPPLIER_OFFER"]:
            history_codes = ["ENQUIRY"]
        
        for code in history_codes:
            stg = next(s for s in workflow_stages if s["code"] == code)
            if stg["record_exists"]:
                previous_stages.append({
                    "code": stg["code"],
                    "name": stg["name"],
                    "record_id": stg["records"][0]["id"]
                })

        # 9. Next Stages
        next_stages = []
        if current_code == "ENQUIRY":
            next_stages = [
                {"code": "SUPPLIER_OFFER", "name": "Supplier Offer", "status": supplier_offer_status},
                {"code": "CUSTOMER_OFFER", "name": "Customer Offer", "status": customer_offer_status}
            ]
        elif current_code in ["SUPPLIER_OFFER", "CUSTOMER_OFFER"]:
            next_stages = [
                {"code": "CUSTOMER_ORDER", "name": "Customer Order", "status": order_status}
            ]
        elif current_code == "CUSTOMER_ORDER":
            next_stages = [
                {"code": "SCHEDULE", "name": "Schedule", "status": schedule_status}
            ]
        elif current_code == "SCHEDULE":
            next_stages = [
                {"code": "SHIPMENT", "name": "Shipment", "status": shipment_status}
            ]
        elif current_code == "SHIPMENT":
            next_stages = [
                {"code": "DEBIT_NOTE", "name": "Debit Note", "status": debit_note_status},
                {"code": "COMMISSION_RECEIVED", "name": "Commission Received", "status": commission_status}
            ]

        # 10. Construct Final Payload
        payload = {
            "success": True,
            "transaction_id": resolved_transaction_pk if resolved_transaction_pk is not None else transaction_id,
            "current_stage": {
                "code": current_code,
                "name": current_name,
                "status": "CURRENT",
                "record_id": current_record_id
            },
            "previous_stage": previous_stage,
            "previous_stages": previous_stages,
            "next_stages": next_stages,
            "workflow": workflow_stages
        }

        return Response(payload, status=status.HTTP_200_OK)


# ==================================================================================================== #
#                                           AGENCY KPI APIS                                            #
# ==================================================================================================== #

class TblEnquiryheaderKPI(APIView):
    """
    API View to fetch KPIs for Agency Enquiries.
    Cards:
      - Total Enquiries (ALL ACTIVE ENQUIRIES)
      - Ordered (SUCCESSFULLY CLOSED)
      - Pending (AWAITING RESPONSE)
      - Top Client (BY ENQUIRY VOLUME)
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(name='com_key', type=OpenApiTypes.INT, required=False, description="Filter by company key"),
            OpenApiParameter(name='from_date', type=OpenApiTypes.STR, required=False, description="Start date (YYYY-MM-DD)"),
            OpenApiParameter(name='to_date', type=OpenApiTypes.STR, required=False, description="End date (YYYY-MM-DD)"),
        ],
        responses={
            200: inline_serializer(
                name='AgencyEnquiryKPIResponse',
                fields={
                    'total_enquiries': serializers.IntegerField(),
                    'ordered': serializers.IntegerField(),
                    'pending': serializers.IntegerField(),
                    'top_client': serializers.CharField(),
                    'cards': serializers.ListField()
                }
            )
        },
        description="Returns KPI metrics for Agency Enquiries: Total Enquiries, Ordered, Pending, and Top Client."
    )
    def get(self, request, *args, **kwargs):
        try:
            com_key = request.query_params.get('com_key')
            from_date = request.query_params.get('from_date') or request.query_params.get('from')
            to_date = request.query_params.get('to_date') or request.query_params.get('to')

            qs = app_models.TblEnquiryheader.objects.filter(
                Q(deleted=False) | Q(deleted__isnull=True)
            )

            if com_key:
                qs = qs.filter(com_key=com_key)
            if from_date and to_date:
                qs = qs.filter(e_date__date__range=[from_date, to_date])
            elif from_date:
                qs = qs.filter(e_date__date__gte=from_date)
            elif to_date:
                qs = qs.filter(e_date__date__lte=to_date)

            total_enquiries = qs.count()

            # Enquiries converted to orders
            ordered_enquiries = qs.filter(
                TblEnquiryheaderinQuotationheader__so_quotation_idFROMTblQuotationheader__isnull=False,
                TblEnquiryheaderinQuotationheader__so_quotation_idFROMTblQuotationheader__deleted=False
            ).distinct().count()

            # Pending enquiries: Total minus Ordered
            pending_enquiries = max(0, total_enquiries - ordered_enquiries)

            # Top client by enquiry volume
            top_client_qs = qs.filter(
                e_customer_id__isnull=False
            ).values(
                'e_customer_id__com_displayname',
                'e_customer_id__com_name'
            ).annotate(
                volume=Count('id')
            ).order_by('-volume').first()

            if top_client_qs:
                top_client = top_client_qs.get('e_customer_id__com_displayname') or top_client_qs.get('e_customer_id__com_name') or "-"
            else:
                top_client = "-"

            return Response({
                "total_enquiries": total_enquiries,
                "ordered": ordered_enquiries,
                "pending": pending_enquiries,
                "top_client": top_client,
                "cards": [
                    {"label": "Total Enquiries", "value": total_enquiries, "subtext": "ALL ACTIVE ENQUIRIES"},
                    {"label": "Ordered", "value": ordered_enquiries, "subtext": "SUCCESSFULLY CLOSED"},
                    {"label": "Pending", "value": pending_enquiries, "subtext": "AWAITING RESPONSE"},
                    {"label": "Top Client", "value": top_client, "subtext": "BY ENQUIRY VOLUME"}
                ]
            }, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class TblQuotationheaderKPI(APIView):
    """
    API View to fetch KPIs for Agency Quotations / Customer Offers.
    Cards:
      - Total Offers (ALL ACTIVE OFFERS)
      - Converted (CONVERTED TO ORDERS)
      - Expiring Soon (WITHIN NEXT 7 DAYS)
      - Top Customer (BY OFFER VOLUME)
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(name='com_key', type=OpenApiTypes.INT, required=False, description="Filter by company key"),
            OpenApiParameter(name='from_date', type=OpenApiTypes.STR, required=False, description="Start date (YYYY-MM-DD)"),
            OpenApiParameter(name='to_date', type=OpenApiTypes.STR, required=False, description="End date (YYYY-MM-DD)"),
        ],
        responses={
            200: inline_serializer(
                name='AgencyQuotationKPIResponse',
                fields={
                    'total_offers': serializers.IntegerField(),
                    'converted': serializers.IntegerField(),
                    'expiring_soon': serializers.IntegerField(),
                    'top_customer': serializers.CharField(),
                    'cards': serializers.ListField()
                }
            )
        },
        description="Returns KPI metrics for Agency Quotations / Customer Offers: Total Offers, Converted, Expiring Soon, and Top Customer."
    )
    def get(self, request, *args, **kwargs):
        try:
            com_key = request.query_params.get('com_key')
            from_date = request.query_params.get('from_date') or request.query_params.get('from')
            to_date = request.query_params.get('to_date') or request.query_params.get('to')

            qs = app_models.TblQuotationheader.objects.filter(
                Q(deleted=False) | Q(deleted__isnull=True)
            )

            if com_key:
                qs = qs.filter(com_key=com_key)
            if from_date and to_date:
                qs = qs.filter(q_date__range=[from_date, to_date])
            elif from_date:
                qs = qs.filter(q_date__gte=from_date)
            elif to_date:
                qs = qs.filter(q_date__lte=to_date)

            total_offers = qs.count()

            # Converted to orders
            converted_offers = qs.filter(
                Q(so_quotation_idFROMTblQuotationheader__isnull=False, so_quotation_idFROMTblQuotationheader__deleted=False) | Q(q_status=True)
            ).distinct().count()

            # Expiring Soon (Within next 7 days and not yet converted)
            today = timezone.now().date()
            seven_days_later = today + datetime.timedelta(days=7)

            unconverted_qs = qs.exclude(
                Q(so_quotation_idFROMTblQuotationheader__isnull=False, so_quotation_idFROMTblQuotationheader__deleted=False) | Q(q_status=True)
            )

            expiring_soon = 0
            for quote in unconverted_qs:
                if quote.q_date and quote.q_validity_days is not None:
                    expiry_date = quote.q_date + datetime.timedelta(days=int(quote.q_validity_days))
                    if today <= expiry_date <= seven_days_later:
                        expiring_soon += 1

            # Top Customer by offer volume
            top_customer_qs = qs.filter(
                q_customer_id__isnull=False
            ).values(
                'q_customer_id__com_displayname',
                'q_customer_id__com_name'
            ).annotate(
                volume=Count('id')
            ).order_by('-volume').first()

            if top_customer_qs:
                top_customer = top_customer_qs.get('q_customer_id__com_displayname') or top_customer_qs.get('q_customer_id__com_name') or "-"
            else:
                top_customer = "-"

            return Response({
                "total_offers": total_offers,
                "converted": converted_offers,
                "expiring_soon": expiring_soon,
                "top_customer": top_customer,
                "cards": [
                    {"label": "Total Offers", "value": total_offers, "subtext": "ALL ACTIVE OFFERS"},
                    {"label": "Converted", "value": converted_offers, "subtext": "CONVERTED TO ORDERS"},
                    {"label": "Expiring Soon", "value": expiring_soon, "subtext": "WITHIN NEXT 7 DAYS"},
                    {"label": "Top Customer", "value": top_customer, "subtext": "BY OFFER VOLUME"}
                ]
            }, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class TblMasterOrderKPI(APIView):
    """
    API View to fetch KPIs for Agency Customer Orders.
    Cards:
      - Total Orders (ALL TIME)
      - Unique Customers (ALL TIME)
      - Total Order Value (ALL TIME)
      - This Month Orders (CURRENT MONTH)
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(name='com_key', type=OpenApiTypes.INT, required=False, description="Filter by company key"),
            OpenApiParameter(name='from_date', type=OpenApiTypes.STR, required=False, description="Start date (YYYY-MM-DD)"),
            OpenApiParameter(name='to_date', type=OpenApiTypes.STR, required=False, description="End date (YYYY-MM-DD)"),
        ],
        responses={
            200: inline_serializer(
                name='AgencyOrderKPIResponse',
                fields={
                    'total_orders': serializers.IntegerField(),
                    'unique_customers': serializers.IntegerField(),
                    'total_order_value': serializers.CharField(),
                    'total_order_value_raw': serializers.FloatField(),
                    'this_month_orders': serializers.IntegerField(),
                    'this_month_label': serializers.CharField(),
                    'cards': serializers.ListField()
                }
            )
        },
        description="Returns KPI metrics for Agency Customer Orders: Total Orders, Unique Customers, Total Order Value, and This Month Orders."
    )
    def get(self, request, *args, **kwargs):
        try:
            com_key = request.query_params.get('com_key')
            from_date = request.query_params.get('from_date') or request.query_params.get('from')
            to_date = request.query_params.get('to_date') or request.query_params.get('to')

            qs = app_models.TblMasterOrder.objects.filter(
                Q(deleted=False) | Q(deleted__isnull=True)
            )

            if com_key:
                qs = qs.filter(com_key=com_key)
            if from_date and to_date:
                qs = qs.filter(so_order_date__range=[from_date, to_date])
            elif from_date:
                qs = qs.filter(so_order_date__gte=from_date)
            elif to_date:
                qs = qs.filter(so_order_date__lte=to_date)

            total_orders = qs.count()

            # Unique Customers
            unique_customers = qs.filter(
                so_cutomer_id__isnull=False
            ).values('so_cutomer_id').distinct().count()

            # Total Order Value
            order_details = app_models.TblOrderDetails.objects.filter(
                agen_trad_po_id__in=qs
            )
            total_val = 0
            for item in order_details:
                qty = float(item.quantity or 0)
                price = float(item.selling_price if item.selling_price is not None else item.price or 0)
                total_val += (qty * price)

            if total_val == int(total_val):
                formatted_val = f"₹{int(total_val):,}"
            else:
                formatted_val = f"₹{total_val:,.2f}"

            # This Month Orders
            now = timezone.now()
            month_label = now.strftime("%B %Y").upper()
            this_month_orders = qs.filter(
                so_order_date__year=now.year,
                so_order_date__month=now.month
            ).count()

            return Response({
                "total_orders": total_orders,
                "unique_customers": unique_customers,
                "total_order_value": formatted_val,
                "total_order_value_raw": round(total_val, 2),
                "this_month_orders": this_month_orders,
                "this_month_label": month_label,
                "cards": [
                    {"label": "Total Orders", "value": total_orders, "subtext": "ALL TIME"},
                    {"label": "Unique Customers", "value": unique_customers, "subtext": "ALL TIME"},
                    {"label": "Total Order Value", "value": formatted_val, "subtext": "ALL TIME"},
                    {"label": "This Month Orders", "value": this_month_orders, "subtext": month_label}
                ]
            }, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class TblOffersMasterKPI(APIView):
    """
    API View to fetch KPIs for Agency Supplier Offers.
    Cards:
      - Total Offers (THIS CURRENT MONTH)
      - Converted (CONVERTED TO ORDERS)
      - Expiring Soon (WITHIN NEXT 7 DAYS)
      - Top Supplier (BY OFFER VOLUME)
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(name='com_key', type=OpenApiTypes.INT, required=False, description="Filter by company key"),
            OpenApiParameter(name='from_date', type=OpenApiTypes.STR, required=False, description="Start date (YYYY-MM-DD)"),
            OpenApiParameter(name='to_date', type=OpenApiTypes.STR, required=False, description="End date (YYYY-MM-DD)"),
        ],
        responses={
            200: inline_serializer(
                name='AgencySupplierOfferKPIResponse',
                fields={
                    'total_offers': serializers.IntegerField(),
                    'converted': serializers.IntegerField(),
                    'expiring_soon': serializers.IntegerField(),
                    'top_supplier': serializers.CharField(),
                    'cards': serializers.ListField()
                }
            )
        },
        description="Returns KPI metrics for Agency Supplier Offers: Total Offers, Converted, Expiring Soon, and Top Supplier."
    )
    def get(self, request, *args, **kwargs):
        try:
            com_key = request.query_params.get('com_key')
            from_date = request.query_params.get('from_date') or request.query_params.get('from')
            to_date = request.query_params.get('to_date') or request.query_params.get('to')

            qs = app_models.TblOffersMaster.objects.filter(
                Q(deleted=False) | Q(deleted__isnull=True)
            )

            if com_key:
                qs = qs.filter(com_key=com_key)
            if from_date and to_date:
                qs = qs.filter(offer_date__date__range=[from_date, to_date])
            elif from_date:
                qs = qs.filter(offer_date__date__gte=from_date)
            elif to_date:
                qs = qs.filter(offer_date__date__lte=to_date)

            now = timezone.now()
            total_offers = qs.count()

            # Converted to orders
            converted_offers = qs.filter(is_order=True).count()

            # Expiring Soon (Within next 7 days and not converted)
            seven_days_later = now + datetime.timedelta(days=7)
            expiring_soon = qs.filter(
                validity_date__gte=now,
                validity_date__lte=seven_days_later
            ).exclude(is_order=True).count()

            # Top Supplier by offer volume
            top_supplier_qs = qs.filter(
                com_id__isnull=False
            ).values(
                'com_id__com_displayname',
                'com_id__com_name'
            ).annotate(
                volume=Count('id')
            ).order_by('-volume').first()

            if top_supplier_qs:
                top_supplier = top_supplier_qs.get('com_id__com_displayname') or top_supplier_qs.get('com_id__com_name') or "-"
            else:
                top_supplier = "-"

            return Response({
                "total_offers": total_offers,
                "converted": converted_offers,
                "expiring_soon": expiring_soon,
                "top_supplier": top_supplier,
                "cards": [
                    {"label": "Total Offers", "value": total_offers, "subtext": "THIS CURRENT MONTH"},
                    {"label": "Converted", "value": converted_offers, "subtext": "CONVERTED TO ORDERS"},
                    {"label": "Expiring Soon", "value": expiring_soon, "subtext": "WITHIN NEXT 7 DAYS"},
                    {"label": "Top Supplier", "value": top_supplier, "subtext": "BY OFFER VOLUME"}
                ]
            }, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


# class TblScheduleKPI(APIView):
#     """
#     API View to fetch KPIs for Agency Schedules.
#     Cards:
#       - Total Schedules (THIS CURRENT MONTH)
#       - Dispatched (ORDERS DISPATCHED)
#       - Pending Dispatch (REQUIRES ACTION)
#       - Top Agency / Shipping Line (BY VOLUME)
#     """
#     authentication_classes = [JWTAuthentication]
#     permission_classes = [IsAuthenticated]

#     @extend_schema(
#         parameters=[
#             OpenApiParameter(name='com_key', type=OpenApiTypes.INT, required=False, description="Filter by company key"),
#             OpenApiParameter(name='from_date', type=OpenApiTypes.STR, required=False, description="Start date (YYYY-MM-DD)"),
#             OpenApiParameter(name='to_date', type=OpenApiTypes.STR, required=False, description="End date (YYYY-MM-DD)"),
#         ],
#         responses={
#             200: inline_serializer(
#                 name='AgencyScheduleKPIResponse',
#                 fields={
#                     'total_schedules': serializers.IntegerField(),
#                     'dispatched': serializers.IntegerField(),
#                     'pending_dispatch': serializers.IntegerField(),
#                     'top_agency': serializers.CharField(),
#                     'cards': serializers.ListField()
#                 }
#             )
#         },
#         description="Returns KPI metrics for Agency Schedules: Total Schedules, Dispatched, Pending Dispatch, and Top Agency."
#     )
#     def get(self, request, *args, **kwargs):
#         try:
#             com_key = request.query_params.get('com_key')
#             from_date = request.query_params.get('from_date') or request.query_params.get('from')
#             to_date = request.query_params.get('to_date') or request.query_params.get('to')

#             qs = app_models.TblSchedule.objects.filter(
#                 Q(deleted=False) | Q(deleted__isnull=True)
#             )

#             if com_key:
#                 qs = qs.filter(com_key=com_key)
#             if from_date and to_date:
#                 qs = qs.filter(sh_date__date__range=[from_date, to_date])
#             elif from_date:
#                 qs = qs.filter(sh_date__date__gte=from_date)
#             elif to_date:
#                 qs = qs.filter(sh_date__date__lte=to_date)

#             total_schedules = qs.count()

#             # Dispatched (schedules with linked shipment or marked as dispatched/sh_status=True)
#             dispatched = qs.filter(
#                 Q(shipments__isnull=False, shipments__deleted=False) |
#                 Q(SD_ScheduleID_inTblSchedule__isnull=False) |
#                 Q(sh_status=True)
#             ).distinct().count()

#             # Pending Dispatch
#             pending_dispatch = max(0, total_schedules - dispatched)

#             # Top Agency (Carrier / Vessel name / Supplier / Customer company)
#             top_vessel = app_models.TblShipmentHeader.objects.filter(
#                 s_schedules__in=qs,
#                 deleted=False,
#                 s_mother_vessel__isnull=False
#             ).exclude(
#                 s_mother_vessel=''
#             ).values('s_mother_vessel').annotate(
#                 volume=Count('id')
#             ).order_by('-volume').first()

#             if top_vessel and top_vessel.get('s_mother_vessel'):
#                 top_agency = top_vessel.get('s_mother_vessel')
#             else:
#                 top_supplier_qs = qs.filter(
#                     sh_order_id__so_supplier_id__isnull=False
#                 ).values(
#                     'sh_order_id__so_supplier_id__com_displayname',
#                     'sh_order_id__so_supplier_id__com_name'
#                 ).annotate(
#                     volume=Count('id')
#                 ).order_by('-volume').first()

#                 if top_supplier_qs:
#                     top_agency = top_supplier_qs.get('sh_order_id__so_supplier_id__com_displayname') or top_supplier_qs.get('sh_order_id__so_supplier_id__com_name') or "-"
#                 else:
#                     top_agency = "-"

#             return Response({
#                 "total_schedules": total_schedules,
#                 "dispatched": dispatched,
#                 "pending_dispatch": pending_dispatch,
#                 "top_agency": top_agency,
#                 "cards": [
#                     {"label": "Total Schedules", "value": total_schedules, "subtext": "THIS CURRENT MONTH"},
#                     {"label": "Dispatched", "value": dispatched, "subtext": "ORDERS DISPATCHED"},
#                     {"label": "Pending Dispatch", "value": pending_dispatch, "subtext": "REQUIRES ACTION"},
#                     {"label": "Top Agency", "value": top_agency, "subtext": "BY VOLUME"}
#                 ]
#             }, status=status.HTTP_200_OK)
#         except Exception as e:
#             return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

# ALTERED BY SHAJITHA
# 2026-10-15
# The QA defect occurred because the code mistakenly used 
# sh_status = True (the active record flag) as "Dispatched", 
# returning 4,686 active records instead of actual shipment counts.
# The fix accurately verifies actual shipment links in TblShipmentDetails, 
# ensuring Dispatched and Pending Dispatch reconcile with real dispatch
# operations.

class TblScheduleKPI(APIView):
    """
    API View to fetch KPIs for Agency Schedules.
    Cards:
      - Total Schedules
      - Dispatched (LINKED TO SHIPMENT)
      - Pending Dispatch (AWAITING SHIPMENT)
      - Top Agency / Shipping Line (BY VOLUME)
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(name='com_key', type=OpenApiTypes.INT, required=False, description="Filter by company key"),
            OpenApiParameter(name='from_date', type=OpenApiTypes.STR, required=False, description="Start date (YYYY-MM-DD)"),
            OpenApiParameter(name='to_date', type=OpenApiTypes.STR, required=False, description="End date (YYYY-MM-DD)"),
        ],
        responses={
            200: inline_serializer(
                name='AgencyScheduleKPIResponse',
                fields={
                    'total_schedules': serializers.IntegerField(),
                    'dispatched': serializers.IntegerField(),
                    'pending_dispatch': serializers.IntegerField(),
                    'top_agency': serializers.CharField(),
                    'cards': serializers.ListField()
                }
            )
        },
        description="Returns KPI metrics for Agency Schedules: Total Schedules, Dispatched, Pending Dispatch, and Top Agency."
    )
    def get(self, request, *args, **kwargs):
        try:
            com_key = request.query_params.get('com_key')
            from_date = request.query_params.get('from_date') or request.query_params.get('from')
            to_date = request.query_params.get('to_date') or request.query_params.get('to')

            # 1. Base query for active schedules
            qs = app_models.TblSchedule.objects.filter(
                Q(deleted=False) | Q(deleted__isnull=True)
            )

            if com_key:
                qs = qs.filter(com_key=com_key)
            if from_date and to_date:
                qs = qs.filter(sh_date__date__range=[from_date, to_date])
            elif from_date:
                qs = qs.filter(sh_date__date__gte=from_date)
            elif to_date:
                qs = qs.filter(sh_date__date__lte=to_date)

            total_schedules = qs.count()

            # 2. Find all active shipments for this company
            active_shipments_qs = app_models.TblShipmentHeader.objects.filter(
                Q(deleted=False) | Q(deleted__isnull=True)
            )
            if com_key:
                active_shipments_qs = active_shipments_qs.filter(com_key=com_key)

            active_shipment_ids = list(active_shipments_qs.values_list('id', flat=True))

            # 3. Collect schedule IDs linked to active shipments:
            # (a) Via ManyToMany field (s_schedules)
            m2m_schedule_ids = set(
                app_models.TblSchedule.objects.filter(
                    shipments__in=active_shipments_qs
                ).values_list('id', flat=True)
            )

            # (b) Via TblShipmentDetails (sd_schedule_id)
            detail_schedule_ids = set(
                app_models.TblShipmentDetails.objects.filter(
                    sd_pid__in=active_shipment_ids,
                    sd_schedule_id__isnull=False
                ).values_list('sd_schedule_id_id', flat=True)
            )

            # (c) Via legacy text field (s_schedule_id) on header
            text_schedule_ids = set()
            for raw_val in active_shipments_qs.exclude(s_schedule_id__isnull=True).exclude(s_schedule_id='').values_list('s_schedule_id', flat=True):
                for part in str(raw_val).split(','):
                    part = part.strip()
                    if part.isdigit():
                        text_schedule_ids.add(int(part))

            all_dispatched_ids = m2m_schedule_ids | detail_schedule_ids | text_schedule_ids

            # 4. Accurate Dispatched and Pending counts
            dispatched = qs.filter(id__in=all_dispatched_ids).count()
            pending_dispatch = max(0, total_schedules - dispatched)

            # 5. Top Agency / Vessel / Supplier by volume
            top_vessel = active_shipments_qs.filter(
                s_schedules__in=qs,
                s_mother_vessel__isnull=False
            ).exclude(
                s_mother_vessel=''
            ).values('s_mother_vessel').annotate(
                volume=Count('id')
            ).order_by('-volume').first()

            if top_vessel and top_vessel.get('s_mother_vessel'):
                top_agency = top_vessel.get('s_mother_vessel')
            else:
                top_supplier_qs = qs.filter(
                    sh_order_id__so_supplier_id__isnull=False
                ).values(
                    'sh_order_id__so_supplier_id__com_displayname',
                    'sh_order_id__so_supplier_id__com_name'
                ).annotate(
                    volume=Count('id')
                ).order_by('-volume').first()

                if top_supplier_qs:
                    top_agency = (
                        top_supplier_qs.get('sh_order_id__so_supplier_id__com_displayname') or
                        top_supplier_qs.get('sh_order_id__so_supplier_id__com_name') or "-"
                    )
                else:
                    top_agency = "-"

            period_subtext = "SELECTED PERIOD" if (from_date or to_date) else "TOTAL RECORDS"

            return Response({
                "total_schedules": total_schedules,
                "dispatched": dispatched,
                "pending_dispatch": pending_dispatch,
                "top_agency": top_agency,
                "cards": [
                    {"label": "Total Schedules", "value": total_schedules, "subtext": period_subtext},
                    {"label": "Dispatched", "value": dispatched, "subtext": "LINKED TO SHIPMENT"},
                    {"label": "Pending Dispatch", "value": pending_dispatch, "subtext": "AWAITING SHIPMENT"},
                    {"label": "Top Agency", "value": top_agency, "subtext": "BY VOLUME"}
                ]
            }, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)



class TblShipmentHeaderKPI(APIView):
    """
    API View to fetch KPIs for Agency Shipments.
    Cards:
      - Total Shipments (THIS CURRENT MONTH)
      - Arrived (REACHED DESTINATION)
      - In Transit (ON THE WAY)
      - Top Supplier (BY VOLUME)
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(name='com_key', type=OpenApiTypes.INT, required=False, description="Filter by company key"),
            OpenApiParameter(name='from_date', type=OpenApiTypes.STR, required=False, description="Start date (YYYY-MM-DD)"),
            OpenApiParameter(name='to_date', type=OpenApiTypes.STR, required=False, description="End date (YYYY-MM-DD)"),
        ],
        responses={
            200: inline_serializer(
                name='AgencyShipmentKPIResponse',
                fields={
                    'total_shipments': serializers.IntegerField(),
                    'arrived': serializers.IntegerField(),
                    'in_transit': serializers.IntegerField(),
                    'top_supplier': serializers.CharField(),
                    'cards': serializers.ListField()
                }
            )
        },
        description="Returns KPI metrics for Agency Shipments: Total Shipments, Arrived, In Transit, and Top Supplier."
    )
    def get(self, request, *args, **kwargs):
        try:
            com_key = request.query_params.get('com_key')
            from_date = request.query_params.get('from_date') or request.query_params.get('from')
            to_date = request.query_params.get('to_date') or request.query_params.get('to')

            qs = app_models.TblShipmentHeader.objects.filter(
                Q(deleted=False) | Q(deleted__isnull=True)
            )

            if com_key:
                qs = qs.filter(com_key=com_key)
            if from_date and to_date:
                qs = qs.filter(s_bl_date__date__range=[from_date, to_date])
            elif from_date:
                qs = qs.filter(s_bl_date__date__gte=from_date)
            elif to_date:
                qs = qs.filter(s_bl_date__date__lte=to_date)

            now = timezone.now()
            total_shipments = qs.count()

            # Arrived: Reached destination (s_status=2 or ETA has passed)
            arrived = qs.filter(
                Q(s_status=2) | Q(s_eta__isnull=False, s_eta__lte=now)
            ).count()

            # In Transit: On the way
            in_transit = max(0, total_shipments - arrived)

            # Top Supplier by volume
            top_supplier_qs = qs.filter(
                s_supplier_id__isnull=False
            ).values(
                's_supplier_id__com_displayname',
                's_supplier_id__com_name'
            ).annotate(
                volume=Count('id')
            ).order_by('-volume').first()

            if not top_supplier_qs:
                top_supplier_qs = qs.filter(
                    s_cust_sup__isnull=False
                ).values(
                    's_cust_sup__com_displayname',
                    's_cust_sup__com_name'
                ).annotate(
                    volume=Count('id')
                ).order_by('-volume').first()

            if top_supplier_qs:
                top_supplier = (
                    top_supplier_qs.get('s_supplier_id__com_displayname') or
                    top_supplier_qs.get('s_supplier_id__com_name') or
                    top_supplier_qs.get('s_cust_sup__com_displayname') or
                    top_supplier_qs.get('s_cust_sup__com_name') or
                    "-"
                )
            else:
                top_supplier = "-"

            return Response({
                "total_shipments": total_shipments,
                "arrived": arrived,
                "in_transit": in_transit,
                "top_supplier": top_supplier,
                "cards": [
                    {"label": "Total Shipments", "value": total_shipments, "subtext": "THIS CURRENT MONTH"},
                    {"label": "Arrived", "value": arrived, "subtext": "REACHED DESTINATION"},
                    {"label": "In Transit", "value": in_transit, "subtext": "ON THE WAY"},
                    {"label": "Top Supplier", "value": top_supplier, "subtext": "BY VOLUME"}
                ]
            }, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class TblGeneratedebitnoteKPI(APIView):
    """
    API View to fetch KPIs for Agency Debit Notes.
    Cards:
      - Total Debit Notes (REGISTERED IN SYSTEM)
      - Received (COMMISSIONS MARKED RECEIVED)
      - Pending (AWAITING COMMISSION)
      - Customers (UNIQUE CUSTOMERS FOUND)
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(name='com_key', type=OpenApiTypes.INT, required=False, description="Filter by company key"),
            OpenApiParameter(name='from_date', type=OpenApiTypes.STR, required=False, description="Start date (YYYY-MM-DD)"),
            OpenApiParameter(name='to_date', type=OpenApiTypes.STR, required=False, description="End date (YYYY-MM-DD)"),
        ],
        responses={
            200: inline_serializer(
                name='AgencyDebitNoteKPIResponse',
                fields={
                    'total_debit_notes': serializers.IntegerField(),
                    'received': serializers.IntegerField(),
                    'pending': serializers.IntegerField(),
                    'customers': serializers.IntegerField(),
                    'cards': serializers.ListField()
                }
            )
        },
        description="Returns KPI metrics for Agency Debit Notes: Total Debit Notes, Received, Pending, and Customers."
    )
    def get(self, request, *args, **kwargs):
        try:
            com_key = request.query_params.get('com_key')
            from_date = request.query_params.get('from_date') or request.query_params.get('from')
            to_date = request.query_params.get('to_date') or request.query_params.get('to')

            qs = app_models.TblGeneratedebitnote.objects.filter(
                Q(deleted=False) | Q(deleted__isnull=True)
            )

            if com_key:
                qs = qs.filter(com_key=com_key)
            if from_date and to_date:
                qs = qs.filter(created_date__date__range=[from_date, to_date])
            elif from_date:
                qs = qs.filter(created_date__date__gte=from_date)
            elif to_date:
                qs = qs.filter(created_date__date__lte=to_date)

            total_debit_notes = qs.count()

            # Received: Commissions marked received (s_commission_recieved_status=True or linked to commission received record or dn_status=1)
            received = qs.filter(
                Q(dn_shipment_id__s_commission_recieved_status=True) |
                Q(dn_shipment_id__CR_ShipmentIDinTblShipmentHeader__isnull=False) |
                Q(dn_status=1)
            ).distinct().count()

            # Pending: Awaiting commission
            pending = max(0, total_debit_notes - received)

            # Unique Customers linked to debit notes
            unique_cust_ids = set()
            for note in qs.select_related('dn_shipment_id__s_cust_sup'):
                shipment = note.dn_shipment_id
                if shipment:
                    if shipment.s_cust_sup_id:
                        unique_cust_ids.add(shipment.s_cust_sup_id)
                    for sch in shipment.s_schedules.select_related('sh_order_id__so_cutomer_id'):
                        if sch.sh_order_id and sch.sh_order_id.so_cutomer_id_id:
                            unique_cust_ids.add(sch.sh_order_id.so_cutomer_id_id)

            customers = len(unique_cust_ids)

            return Response({
                "total_debit_notes": total_debit_notes,
                "received": received,
                "pending": pending,
                "customers": customers,
                "cards": [
                    {"label": "Total Debit Notes", "value": total_debit_notes, "subtext": "REGISTERED IN SYSTEM"},
                    {"label": "Received", "value": received, "subtext": "COMMISSIONS MARKED RECEIVED"},
                    {"label": "Pending", "value": pending, "subtext": "AWAITING COMMISSION"},
                    {"label": "Customers", "value": customers, "subtext": "UNIQUE CUSTOMERS FOUND"}
                ]
            }, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


#============================================== Request For Quotation (RFQ) ===============================================#
class TblRfqAgencyCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def _invalidate_cache(self):
        cache.clear()

    @extend_schema(request=app_serializers.TblRfqAgencySerializer, responses={201: app_serializers.TblRfqAgencySerializer})
    def post(self, request, *args, **kwargs):
        serializer = app_serializers.TblRfqAgencySerializer(data=request.data)
        if serializer.is_valid():
            instance = serializer.save()
            self._invalidate_cache()
            from notificationapp.publishers import EventPublisher
            EventPublisher.publish(
                event_type="AGENCY_RFQ_CREATED",
                instance=instance,
                user=request.user
            )
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=False, description="ID of the item")],
        responses={200: app_serializers.TblRfqAgencySerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            if id:
                module = get_object_or_404(
                    app_models.TblRfqAgency.objects.select_related('customer_id', 'supplier_id', 'enquiry_id'),
                    pk=id
                )
                serializer = app_serializers.TblRfqAgencySerializer(module)
                return Response(serializer.data)
            else:
                modules = list(
                    app_models.TblRfqAgency.objects.select_related('customer_id', 'supplier_id', 'enquiry_id')
                    .filter(Q(deleted=False) | Q(deleted__isnull=True))
                    .order_by('-id')[:1000]
                )
                serializer = app_serializers.TblRfqAgencySerializer(modules, many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblRfqAgencySerializer, responses={200: app_serializers.TblRfqAgencySerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblRfqAgency, pk=id)
            serializer = app_serializers.TblRfqAgencySerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                instance = serializer.save()
                self._invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=True, description="ID of the item to delete")],
        responses={200: inline_serializer('DeleteRfqAgencyResponse', fields={'message': serializers.CharField()})}
    )
    def delete(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            module = get_object_or_404(app_models.TblRfqAgency, pk=id)
            module.deleted = True
            module.deleted_date = timezone.now()
            module.deleted_by = request.user
            module.save()
            self._invalidate_cache()
            return Response({"message": f"Agency RFQ record {id} soft deleted successfully"})
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class TblRfqAgencyAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    serializer_class = app_serializers.TblRfqAgencySerializer

    def get_queryset(self):
        return app_models.TblRfqAgency.objects.filter(
            Q(deleted=False) | Q(deleted__isnull=True),
            deleted_date__isnull=True
        ).select_related('customer_id', 'supplier_id', 'enquiry_id').order_by('-id')


class TblRfqAgencySearch(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    serializer_class = app_serializers.TblRfqAgencySerializer

    @extend_schema(
        parameters=[
            OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False, description="Search term across RFQ code, customer, supplier, enquiry, remarks, status"),
            OpenApiParameter(name='q', type=OpenApiTypes.STR, required=False, description="Alias for search term"),
            OpenApiParameter(name='page', type=OpenApiTypes.STR, required=False, description="Page number"),
            OpenApiParameter(name='page_size', type=OpenApiTypes.STR, required=False, description="Page size"),
            OpenApiParameter(name='paginate', type=OpenApiTypes.STR, required=False, description="Paginate results (true/false)")
        ],
        responses={200: app_serializers.TblRfqAgencySerializer(many=True)}
    )
    def get_queryset(self):
        data = getattr(self.request, 'query_params', {}) or {}
        query = (
            data.get('search') or
            data.get('q') or
            data.get('searchQuery') or
            data.get('query') or ''
        ).strip()
        qs = app_models.TblRfqAgency.objects.select_related(
            'customer_id', 'supplier_id', 'enquiry_id', 'customer_offer_id'
        ).filter(Q(deleted=False) | Q(deleted__isnull=True))
        if query:
            qs = qs.filter(
                Q(rfq_code__icontains=query) |
                Q(remarks__icontains=query) |
                Q(status__icontains=query) |
                Q(customer_id__com_name__icontains=query) |
                Q(customer_id__com_displayname__icontains=query) |
                Q(customer_id__com_code__icontains=query) |
                Q(supplier_id__com_name__icontains=query) |
                Q(supplier_id__com_displayname__icontains=query) |
                Q(supplier_id__com_code__icontains=query) |
                Q(enquiry_id__e_code__icontains=query) |
                Q(customer_offer_id__q_code__icontains=query)
            )
        return qs.distinct().order_by('-id')

    def get(self, request, *args, **kwargs):
        try:
            data = get_request_data(request)
            search = (data.get('search') or data.get('q') or data.get('searchQuery') or data.get('query') or '').strip()
            page = data.get('page', '1')
            paginate = is_paginate_enabled(data)

            cache_key = f"tblrfqagency_search_{search}_page_{page}_pag_{paginate}"
            cached_data = cache.get(cache_key)
            if cached_data:
                return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = self.get_queryset()

            if not paginate:
                serialize = self.get_serializer(list(queryset[:1000]), many=True)
                output = JSONRenderer().render(serialize.data)
                cache.set(cache_key, output, 300)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)

            paginated_queryset = self.paginate_queryset(queryset)
            if paginated_queryset is not None:
                serialize = self.get_serializer(paginated_queryset, many=True)
                response = self.get_paginated_response(serialize.data)
                output = JSONRenderer().render(response.data)
                cache.set(cache_key, output, 300)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)

            serialize = self.get_serializer(queryset, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 300)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)


def _build_rfq_agency_filtered_qs(data):
    """Shared filter builder for Agency RFQ filter and CSV export endpoints."""
    from_val = data.get('from', '') or data.get('from_date', '') or data.get('fromDate', '')
    to_val = data.get('to', '') or data.get('to_date', '') or data.get('toDate', '')
    search_query = data.get('search', '') or data.get('searchQuery', '') or data.get('q', '') or data.get('query', '')
    customer_val = data.get('customer', '') or data.get('customer_id', '')
    supplier_val = data.get('supplier', '') or data.get('supplier_id', '')
    status_val = data.get('status', '')
    rfq_code_val = data.get('code', '') or data.get('rfq_code', '')
    enquiry_val = data.get('enquiry', '') or data.get('enquiry_id', '') or data.get('enquiry_ref', '')

    qs = app_models.TblRfqAgency.objects.select_related(
        'customer_id', 'supplier_id', 'enquiry_id'
    ).filter(Q(deleted=False) | Q(deleted__isnull=True)).order_by('-id')

    if from_val and to_val:
        qs = qs.filter(rfq_date__range=[f"{from_val} 00:00:00", f"{to_val} 23:59:59"])
    elif from_val:
        qs = qs.filter(rfq_date__gte=f"{from_val} 00:00:00")
    elif to_val:
        qs = qs.filter(rfq_date__lte=f"{to_val} 23:59:59")

    if customer_val:
        cust_ids = parse_id_list(customer_val)
        if cust_ids:
            qs = qs.filter(customer_id__id__in=cust_ids)
        else:
            val_str = str(customer_val).strip()
            qs = qs.filter(Q(customer_id__com_name__icontains=val_str) | Q(customer_id__com_displayname__icontains=val_str))

    if supplier_val:
        supp_ids = parse_id_list(supplier_val)
        if supp_ids:
            qs = qs.filter(supplier_id__id__in=supp_ids)
        else:
            val_str = str(supplier_val).strip()
            qs = qs.filter(Q(supplier_id__com_name__icontains=val_str) | Q(supplier_id__com_displayname__icontains=val_str))

    if enquiry_val:
        enq_ids = parse_id_list(enquiry_val)
        if enq_ids:
            qs = qs.filter(enquiry_id__id__in=enq_ids)
        else:
            qs = qs.filter(enquiry_id__e_code__icontains=str(enquiry_val).strip())

    if status_val:
        qs = qs.filter(status__iexact=str(status_val).strip())

    if rfq_code_val:
        qs = qs.filter(rfq_code__icontains=str(rfq_code_val).strip())

    if search_query:
        qs = qs.filter(
            Q(rfq_code__icontains=search_query) |
            Q(customer_id__com_name__icontains=search_query) |
            Q(customer_id__com_displayname__icontains=search_query) |
            Q(supplier_id__com_name__icontains=search_query) |
            Q(supplier_id__com_displayname__icontains=search_query) |
            Q(enquiry_id__e_code__icontains=search_query) |
            Q(remarks__icontains=search_query)
        )

    for_dropdown = str(data.get('for_dropdown', '')).lower() in ['true', '1'] or str(data.get('dropdown', '')).lower() in ['true', '1']
    if for_dropdown:
        qs = qs.filter(get_approval_dropdown_q(prefix='enquiry_id__'))

    return qs


class TblRfqAgencyFilter(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblRfqAgency.objects.all()
    serializer_class = app_serializers.TblRfqAgencySerializer

    def post(self, request, *args, **kwargs):
        return self.get(request, *args, **kwargs)

    def get(self, request, *args, **kwargs):
        try:
            data = get_request_data(request)
            page = data.get('page', '1')
            paginate = is_paginate_enabled(data)
            qs = _build_rfq_agency_filtered_qs(data)

            total_count = qs.count()
            page_int = int(page) if str(page).isdigit() else 1
            raw_ps = data.get('page_size', 10)
            page_size = int(raw_ps) if str(raw_ps).isdigit() and int(raw_ps) > 0 else 10
            if paginate:
                start = (page_int - 1) * page_size
                end = start + page_size
                serializer = self.serializer_class(list(qs[start:end]), many=True)
                return Response({
                    "count": total_count,
                    "total_pages": (total_count + page_size - 1) // page_size if total_count > 0 else 1,
                    "current_page": page_int,
                    "results": serializer.data
                })
            else:
                serializer = self.serializer_class(list(qs[:1000]), many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class TblRfqAgencyKPI(APIView):
    """Returns 4 KPI card metrics for Agency RFQ (Total RFQs, Suppliers Contacted, Enquiries, Mails Dispatched)."""
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, *args, **kwargs):
        try:
            from kpiapp.services import StoreRfqKPIService
            from_date = request.query_params.get('from_date') or request.query_params.get('from')
            to_date = request.query_params.get('to_date') or request.query_params.get('to')
            com_key = request.query_params.get('com_key')
            result = StoreRfqKPIService.get_rfq_kpis(
                business_type='agency',
                com_key=com_key,
                from_date=from_date,
                to_date=to_date,
            )
            return Response(result, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class TblRfqAgencyExport(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, *args, **kwargs):
        import csv
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = f'attachment; filename="agency_rfqs_{timezone.now().strftime("%Y%m%d_%H%M%S")}.csv"'
        writer = csv.writer(response)
        writer.writerow(['RFQ Code', 'RFQ Date', 'Customer', 'Supplier', 'Enquiry No', 'Status', 'Mail Sent', 'Remarks'])
        rfqs = _build_rfq_agency_filtered_qs(get_request_data(request))
        for rfq in rfqs:
            writer.writerow([
                rfq.rfq_code or '',
                rfq.rfq_date.strftime('%Y-%m-%d %H:%M') if rfq.rfq_date else '',
                rfq.customer_id.com_name if rfq.customer_id else '',
                rfq.supplier_id.com_name if rfq.supplier_id else '',
                rfq.enquiry_id.e_code if rfq.enquiry_id else '',
                rfq.status or '',
                'Yes' if rfq.is_mail_sent else 'No',
                rfq.remarks or ''
            ])
        return response


class GenerateRfqAgencyView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(request=app_serializers.GenerateRfqAgencySerializer, responses={201: app_serializers.TblRfqAgencySerializer(many=True)})
    def post(self, request, *args, **kwargs):
        serializer = app_serializers.GenerateRfqAgencySerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        enquiry_id = serializer.validated_data['enquiry_id']
        supplier_ids = list(serializer.validated_data.get('supplier_ids') or [])
        contact_ids = list(serializer.validated_data.get('contact_ids') or [])
        custom_recipient_emails = [
            str(e).strip()
            for e in (serializer.validated_data.get('recipient_emails') or [])
            if e and str(e).strip()
        ]
        custom_email_subject = str(serializer.validated_data.get('email_subject') or '').strip()
        remarks = serializer.validated_data.get('remarks', '')

        if contact_ids:
            contact_supplier_ids = list(
                config_models.TblMasterCompanycontacts.objects
                .filter(id__in=contact_ids)
                .values_list('com_id', flat=True)
            )
            for sid in contact_supplier_ids:
                if sid and sid not in supplier_ids:
                    supplier_ids.append(sid)

        if not supplier_ids:
            return Response(
                {"Error": "At least one supplier or contact person must be selected."},
                status=status.HTTP_400_BAD_REQUEST
            )

        enquiry = get_object_or_404(app_models.TblEnquiryheader, pk=enquiry_id)
        if not is_record_eligible_for_dropdown(enquiry):
            return Response(
                {"Error": f"Enquiry {enquiry.e_code or enquiry_id} is not eligible (approval flow pending, rejected, or cancelled)."},
                status=status.HTTP_400_BAD_REQUEST
            )
        customer = enquiry.e_customer_id

        products_data_input = serializer.validated_data.get('products_data', [])
        products_data = []
        if products_data_input and isinstance(products_data_input, list) and len(products_data_input) > 0:
            for item in products_data_input:
                products_data.append({
                    "product_id": item.get('product_id'),
                    "product_code": str(item.get('product_code') or ''),
                    "product_name": str(item.get('product_name') or 'Product Item'),
                    "uom": str(item.get('uom') or 'Mtrs'),
                    "quantity": float(item.get('quantity', 1.0)),
                    "description": str(item.get('description') or '')
                })
        else:
            for d in enquiry.TblEnquiryheaderindetails.select_related('ed_product_id', 'ed_product_id__p_uom').all():
                prod = d.ed_product_id
                prod_name = getattr(prod, 'p_name', None) or getattr(prod, 'p_code', None) or getattr(d, 'ed_product_name', None) or d.ed_description or ""
                prod_code = getattr(prod, 'p_code', '') or ""
                uom_obj = getattr(prod, 'p_uom', None) if prod else None
                uom_val = (getattr(uom_obj, 'uom_name', None) if uom_obj else None) or getattr(d, 'ed_uom', None) or 'Mtrs'
                products_data.append({
                    "product_id": prod.id if prod else None,
                    "product_code": prod_code,
                    "product_name": prod_name,
                    "uom": str(uom_val or 'Mtrs'),
                    "quantity": float(d.ed_quantity) if d.ed_quantity else 1.0,
                    "description": d.ed_description or getattr(prod, 'p_description', '') or ""
                })

        custom_html = serializer.validated_data.get('custom_html', '')
        email_content = serializer.validated_data.get('email_content', {})

        from notificationapp.publishers import EventPublisher
        from notificationapp.models.notification import Notification

        created_rfqs = []
        for supp_id in supplier_ids:
            supp_obj = config_models.TblMasterCompanydetails.objects.filter(id=supp_id).first()
            if not supp_obj:
                continue

            rfq = app_models.TblRfqAgency.objects.create(
                rfq_date=timezone.now(),
                customer_id=customer,
                supplier_id=supp_obj,
                enquiry_id=enquiry,
                products_data=products_data,
                is_mail_sent=False,
                is_rfq_generated=True,
                status='Sent',
                remarks=remarks or f"RFQ generated from Agency Enquiry {enquiry.e_code}",
                created_by=request.user,
                created_date=timezone.now()
            )

            # Send email to supplier / custom recipient emails
            email_sent = False
            try:
                if custom_recipient_emails:
                    supplier_emails = list(dict.fromkeys(custom_recipient_emails))
                else:
                    supplier_emails = []
                    if hasattr(supp_obj, 'com_email') and supp_obj.com_email:
                        supplier_emails.append(supp_obj.com_email.strip())
                    contacts = config_models.TblMasterCompanycontacts.objects.filter(com=supp_obj, email__isnull=False)
                    for c in contacts:
                        if c.email and c.email.strip():
                            supplier_emails.append(c.email.strip())
                    supplier_emails = list(set([e for e in supplier_emails if e]))

                if supplier_emails:
                    from services.system_email_service import send_system_email, build_rfq_email_content
                    supp_name = supp_obj.com_name or supp_obj.com_displayname or "Supplier"
                    subject, plain_body, html_body = build_rfq_email_content(
                        rfq_code=rfq.rfq_code,
                        enquiry_ref=str(enquiry.e_code or enquiry.id),
                        products_data=products_data,
                        remarks=remarks,
                        supplier_name=supp_name,
                        salutation=email_content.get('salutation'),
                        intro_text=email_content.get('intro_text'),
                        guidelines=email_content.get('guidelines'),
                        closing_note=email_content.get('closing_note'),
                        regards_text=email_content.get('regards_text'),
                        signature_team=email_content.get('signature_team'),
                        signature_company=email_content.get('signature_company'),
                        custom_html=custom_html
                    )
                    if custom_email_subject:
                        subject = custom_email_subject

                    success, _ = send_system_email(
                        to_emails=supplier_emails,
                        subject=subject,
                        body=plain_body,
                        html_body=html_body
                    )
                    email_sent = success
            except Exception as mail_err:
                print(f"Mail sending exception for Agency RFQ {rfq.rfq_code}: {mail_err}")

            if email_sent:
                rfq.is_mail_sent = True
                rfq.save()

            # Publish event
            try:
                EventPublisher.publish(
                    event_type="AGENCY_RFQ_CREATED",
                    instance=rfq,
                    user=request.user
                )
            except Exception as ev_err:
                print(f"EventPublisher exception: {ev_err}")

            # In-app notification
            try:
                Notification.objects.create(
                    user=request.user,
                    title=f"Agency RFQ Generated: {rfq.rfq_code}",
                    message=f"RFQ {rfq.rfq_code} generated for supplier {supp_obj.com_name or supp_obj.id} against enquiry {enquiry.e_code}.",
                    notification_type="AGENCY_RFQ_CREATED"
                )
            except Exception as notif_err:
                print(f"Notification creation exception: {notif_err}")

            created_rfqs.append(rfq)

        # Mark is_rfq_generated=True on enquiry
        enquiry.is_rfq_generated = True
        enquiry.save()
        cache.clear()

        res_serializer = app_serializers.TblRfqAgencySerializer(created_rfqs, many=True)
        return Response(res_serializer.data, status=status.HTTP_201_CREATED)


AGENCY_APPROVAL_STAGE_CONFIG = {
    'enquiry': {
        'model': app_models.TblEnquiryheader,
        'code_fields': ['e_code'],
        'event_prefix': 'AGENCY_ENQUIRY',
    },
    'supplier_offer': {
        'model': app_models.TblOffersMaster,
        'code_fields': ['offer_code', 'offer_no'],
        'event_prefix': 'AGENCY_SUPPLIER_OFFER',
    },
    'customer_offer': {
        'model': app_models.TblQuotationheader,
        'code_fields': ['q_code'],
        'event_prefix': 'AGENCY_CUSTOMER_OFFER',
    },
    'order': {
        'model': app_models.TblMasterOrder,
        'code_fields': ['so_code'],
        'event_prefix': 'AGENCY_CUSTOMER_ORDER',
    },
    'customer_order': {
        'model': app_models.TblMasterOrder,
        'code_fields': ['so_code'],
        'event_prefix': 'AGENCY_CUSTOMER_ORDER',
    },
    'schedule': {
        'model': app_models.TblSchedule,
        'code_fields': ['sh_code'],
        'event_prefix': 'AGENCY_SCHEDULE',
    },
    'shipment': {
        'model': app_models.TblShipmentHeader,
        'code_fields': ['s_code'],
        'event_prefix': 'AGENCY_SHIPMENT',
    },
    'debit_note': {
        'model': app_models.TblGeneratedebitnote,
        'code_fields': ['dn_code'],
        'event_prefix': 'AGENCY_DEBIT_NOTE',
    },
    'commission': {
        'model': app_models.TblCommissionrecieve,
        'code_fields': ['cr_code'],
        'event_prefix': 'AGENCY_COMMISION_RECEIVED',
    },
    'payment': {
        'model': app_models.TblCommissionrecieve,
        'code_fields': ['cr_code'],
        'event_prefix': 'AGENCY_COMMISION_RECEIVED',
    },
    'rfq': {
        'model': app_models.TblRfqAgency,
        'code_fields': ['rfq_code'],
        'event_prefix': 'AGENCY_RFQ',
    },
}


class AgencyApprovalStatusAPIView(APIView):
    """
    Inspect the complete approval lifecycle for any Agency document:
    current approval status, multi-round history (Create, Edit, Delete, Reapproval),
    step-by-step approvers, approver comments, configured workflows, and reapproval actions.
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @staticmethod
    def _resolve_target(stage_type, transaction_id):
        cfg = AGENCY_APPROVAL_STAGE_CONFIG.get(stage_type)
        if not cfg:
            return None, None, []

        model = cfg['model']
        code_fields = cfg['code_fields']
        ref = str(transaction_id or '').strip()
        if not ref:
            return cfg, None, []

        code_q = Q()
        for field in code_fields:
            code_q |= Q(**{f"{field}__iexact": ref})

        def _find_in_qs(qs):
            if code_q:
                matched = qs.filter(code_q).order_by('id').first()
                if matched:
                    return matched
            if ref.isdigit():
                return qs.filter(pk=int(ref)).first()
            return None

        record = _find_in_qs(model.objects.exclude(deleted=True))
        if not record:
            record = _find_in_qs(model.objects.all())
        if not record:
            return cfg, None, []

        object_ids = [record.pk]
        if model is app_models.TblSchedule and getattr(record, 'sh_code', None):
            sibling_ids = list(
                app_models.TblSchedule.objects.filter(sh_code=record.sh_code).values_list('id', flat=True)
            )
            if sibling_ids:
                object_ids = sibling_ids

        doc_code = ''
        for field in code_fields:
            val = getattr(record, field, None)
            if val:
                doc_code = str(val)
                break

        return cfg, (record, doc_code or str(record.pk)), object_ids

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name='type',
                type=OpenApiTypes.STR,
                required=False,
                description="Agency stage type: enquiry, supplier_offer, customer_offer, order, schedule, shipment, debit_note, commission, rfq. Defaults to 'enquiry'."
            )
        ],
        responses={
            200: app_serializers.AgencyApprovalStatusResponseSerializer,
            400: app_serializers.TransactionWorkflowErrorResponseSerializer,
            404: app_serializers.TransactionWorkflowErrorResponseSerializer,
        },
        description="Retrieve full approval history (Create, Edit, Delete, Reapproval), approver comments, current status, and active workflows for an Agency record."
    )
    def get(self, request, transaction_id):
        from notificationapp.services.approval_status_service import get_document_approval_status

        stage_type = (request.query_params.get('type') or 'enquiry').strip().lower()
        cfg, resolved, object_ids = self._resolve_target(stage_type, transaction_id)
        if not cfg:
            return Response(
                {"success": False, "message": f"Unsupported stage type '{stage_type}'."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not resolved:
            return Response(
                {"success": False, "message": f"Record '{transaction_id}' not found for '{stage_type}'."},
                status=status.HTTP_404_NOT_FOUND,
            )

        record, doc_code = resolved
        payload = get_document_approval_status(
            model_cls=cfg['model'],
            object_ids=object_ids,
            primary_record=record,
            stage_type=stage_type,
            document_code=doc_code,
            request_user=request.user,
        )
        return Response(payload, status=status.HTTP_200_OK)

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name='type',
                type=OpenApiTypes.STR,
                required=False,
                description="Agency stage type: enquiry, supplier_offer, customer_offer, order, schedule, shipment, debit_note, commission, rfq. Defaults to 'enquiry'."
            )
        ],
        request=app_serializers.AgencyApprovalReapprovalRequestSerializer,
        responses={
            200: app_serializers.AgencyApprovalStatusResponseSerializer,
            400: app_serializers.TransactionWorkflowErrorResponseSerializer,
            404: app_serializers.TransactionWorkflowErrorResponseSerializer,
        },
        description="Trigger a reapproval or delete approval submission for an Agency record and return the updated approval status summary."
    )
    def post(self, request, transaction_id):
        from notificationapp.services.approval_status_service import (
            get_document_approval_status,
            trigger_approval_for_instance,
        )

        stage_type = (request.query_params.get('type') or request.data.get('type') or 'enquiry').strip().lower()
        cfg, resolved, object_ids = self._resolve_target(stage_type, transaction_id)
        if not cfg:
            return Response(
                {"success": False, "message": f"Unsupported stage type '{stage_type}'."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not resolved:
            return Response(
                {"success": False, "message": f"Record '{transaction_id}' not found for '{stage_type}'."},
                status=status.HTTP_404_NOT_FOUND,
            )

        record, doc_code = resolved
        if getattr(record, 'deleted', False):
            return Response(
                {"success": False, "message": "Cannot request approval for an already deleted record."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        action_type = str(request.data.get('action') or 'reapproval').strip().lower()
        comments = str(request.data.get('comments') or '').strip()

        event_code = None
        if action_type == 'delete_approval':
            event_code = f"{cfg['event_prefix']}_DELETED"

        approval_req = trigger_approval_for_instance(
            instance=record,
            user=request.user,
            event_code=event_code,
            force_reapproval=True,
            comments=comments,
        )
        if not approval_req:
            return Response(
                {"success": False, "message": "No active matching approval workflow is configured for this record."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        cache.clear()
        payload = get_document_approval_status(
            model_cls=cfg['model'],
            object_ids=object_ids,
            primary_record=record,
            stage_type=stage_type,
            document_code=doc_code,
            request_user=request.user,
        )
        payload["message"] = (
            "Delete request submitted for approval."
            if action_type == 'delete_approval'
            else "Reapproval request submitted successfully."
        )
        return Response(payload, status=status.HTTP_200_OK)


class AgencyAuditHistoryAPIView(APIView):
    """
    Dedicated Audit History API for Agency transactions.
    Resolves history using autogenerated business code (e.g. 'GOF2021017', 'SUP9373', 'ENQ000054', 'ORD2021029', 'SCH000022')
    or integer PK, returning both parent header logs and child detail item logs.
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(name='type', type=OpenApiTypes.STR, required=False, description="Stage type (e.g. 'supplier_offer', 'enquiry', 'quotation', 'order', 'schedule')"),
        ],
        responses={200: OpenApiTypes.OBJECT}
    )
    def get(self, request, transaction_id):
        from work_managementapp.audit_resolver import resolve_transaction_audit_logs
        from work_managementapp.serializers import AuditLogSerializer

        stage_type = request.query_params.get('type')
        stage_model_map = {
            'enquiry': 'TblEnquiryheader',
            'supplier_offer': 'TblOffersMaster',
            'offer': 'TblOffersMaster',
            'customer_offer': 'TblQuotationheader',
            'quotation': 'TblQuotationheader',
            'customer_order': 'TblMasterOrder',
            'order': 'TblMasterOrder',
            'schedule': 'TblSchedule',
            'shipment': 'TblShipmentHeader',
            'debit_note': 'TblDebitNote',
            'commission': 'TblCommission',
            'rfq': 'TblRfqAgency',
        }
        model_hint = stage_model_map.get(str(stage_type).lower()) if stage_type else None

        logs_qs = resolve_transaction_audit_logs(transaction_id, module_hint='agencyapp', model_hint=model_hint)
        serializer = AuditLogSerializer(logs_qs, many=True)

        return Response({
            "success": True,
            "transaction_id": transaction_id,
            "module": "agencyapp",
            "count": len(serializer.data),
            "results": serializer.data,
        }, status=status.HTTP_200_OK)





