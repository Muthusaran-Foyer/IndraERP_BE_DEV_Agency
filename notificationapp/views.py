from rest_framework.views import APIView
from rest_framework.generics import ListAPIView
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework import status, permissions
from rest_framework.permissions import IsAuthenticated
from rest_framework_simplejwt.authentication import JWTAuthentication
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes
from django.contrib.auth import get_user_model
from django.shortcuts import get_object_or_404
from django.db.models import Q
from django.core.cache import cache
from django.http import HttpResponse
from rest_framework.renderers import JSONRenderer
from .services.document_resolver_service import (
    find_document_by_code,
    resolve_approval_target,
    extract_document_full_data,
    DOCUMENT_CONFIG,
    AUTO_CODE_FIELDS_PRIORITY,
    is_valid_auto_code,
    filter_approval_requests_by_search,
)

from .models.workflow import (
    NotificationEvent,
    NotificationWorkflow,
    NotificationCondition,
    NotificationRecipient,
    NotificationTemplate,
    NotificationLog,
    WorkflowField,
)
from .serializers import (
    NotificationEventSerializer,
    NotificationEventAdditionalSerializer,
    NotificationWorkflowSerializer,
    NotificationWorkflowAdditionalSerializer,
    NotificationConditionSerializer,
    NotificationConditionAdditionalSerializer,
    NotificationRecipientSerializer,
    NotificationRecipientAdditionalSerializer,
    NotificationRecipientBulkSerializer,
    NotificationLogSerializer,
    NotificationLogAdditionalSerializer,
    WorkflowFieldSerializer,
    WorkflowFieldAdditionalSerializer,
    NotificationTemplateSerializer,
    NotificationTemplateAdditionalSerializer,
)

# Helper function to clear cache
def invalidate_cache():
    cache.clear()


# =====================================================================
# WorkflowFieldListAPIView (Original View - Kept for compatibility)
# =====================================================================
class WorkflowFieldListAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: WorkflowFieldSerializer(many=True)},
        description="Returns list of filterable workflow fields for a given NotificationEvent ID."
    )
    def get(self, request, event_id, *args, **kwargs):
        queryset = (
            WorkflowField.objects
            .filter(event_id=event_id, is_active=True)
            .order_by('id')
        )
        serializer = WorkflowFieldSerializer(queryset, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)


# =====================================================================
# EventTemplateListAPIView
# =====================================================================
class EventTemplateListAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: NotificationTemplateSerializer(many=True)},
        description="Returns list of notification templates configured for a given NotificationEvent ID."
    )
    def get(self, request, event_id, *args, **kwargs):
        queryset = (
            NotificationTemplate.objects
            .filter(workflow__event_id=event_id)
            .select_related('workflow', 'workflow__event')
            .order_by('-id')
        )
        serializer = NotificationTemplateSerializer(queryset, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)


# =====================================================================
# 1. NotificationEvent APIs
# =====================================================================
class NotificationEventCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(request=NotificationEventSerializer, responses={201: NotificationEventSerializer})
    def post(self, request, *args, **kwargs):
        serializer = NotificationEventSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            invalidate_cache()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.INT, required=False, description="ID of NotificationEvent")],
        responses={200: NotificationEventSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            if id:
                instance = get_object_or_404(NotificationEvent, pk=id, app_name='agencyapp')
                serializer = NotificationEventSerializer(instance)
                return Response(serializer.data)
            else:
                instances = list(NotificationEvent.objects.filter(app_name='agencyapp').order_by('id')[:1000])
                serializer = NotificationEventSerializer(instances, many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=NotificationEventSerializer, responses={200: NotificationEventSerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id')
            instance = get_object_or_404(NotificationEvent, pk=id)
            serializer = NotificationEventSerializer(instance=instance, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=NotificationEventSerializer, responses={200: NotificationEventSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            id = request.data.get('id')
            instance = get_object_or_404(NotificationEvent, pk=id)
            serializer = NotificationEventSerializer(instance=instance, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=417)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.INT, required=True, description="ID of NotificationEvent")],
        responses={200: OpenApiTypes.OBJECT}
    )
    def delete(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            instance = get_object_or_404(NotificationEvent, pk=id)
            instance.delete()
            invalidate_cache()
            return Response({"message": "Deleted successfully"}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class NotificationEventAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = NotificationEvent.objects.filter(app_name='agencyapp').order_by('-id')
    serializer_class = NotificationEventAdditionalSerializer

    @extend_schema(responses={200: NotificationEventAdditionalSerializer(many=True)})
    def get(self, request, *args, **kwargs):
        try:
            page = request.query_params.get('page', '1')
            cache_key = f"notificationevent_additional_page_{page}"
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

class NotificationEventSearch(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = NotificationEvent.objects.filter(app_name='agencyapp')
    serializer_class = NotificationEventSerializer

    @extend_schema(
        parameters=[OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False)],
        responses={200: NotificationEventSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = data.get('search', '')
            page = data.get('page', '1')
            cache_key = f"notificationevent_search_{search}_page_{page}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = NotificationEvent.objects.filter(app_name='agencyapp').filter(
                Q(event_code__icontains=search) |
                Q(event_name__icontains=search) |
                Q(app_name__icontains=search) |
                Q(model_name__icontains=search)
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


# =====================================================================
# 2. NotificationWorkflow APIs
# =====================================================================
class NotificationWorkflowCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(request=NotificationWorkflowSerializer, responses={201: NotificationWorkflowSerializer})
    def post(self, request, *args, **kwargs):
        serializer = NotificationWorkflowSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            invalidate_cache()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[
            OpenApiParameter(name='id', type=OpenApiTypes.INT, required=False, description="ID of NotificationWorkflow"),
            OpenApiParameter(name='workflow_type', type=OpenApiTypes.STR, required=False, enum=['NOTIFICATION', 'APPROVAL'], description="Filter by workflow_type ('NOTIFICATION' or 'APPROVAL')"),
        ],
        responses={200: NotificationWorkflowSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            workflow_type = request.query_params.get('workflow_type', '').strip()
            if id:
                instance = get_object_or_404(NotificationWorkflow.objects.select_related('event'), pk=id)
                serializer = NotificationWorkflowAdditionalSerializer(instance)
                return Response(serializer.data)
            else:
                qs = NotificationWorkflow.objects.all().order_by('-id')
                if workflow_type:
                    types = [t.strip().upper() for t in workflow_type.split(',') if t.strip()]
                    qs = qs.filter(workflow_type__in=types)
                instances = list(qs[:1000])
                serializer = NotificationWorkflowSerializer(instances, many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=NotificationWorkflowSerializer, responses={200: NotificationWorkflowSerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id')
            instance = get_object_or_404(NotificationWorkflow, pk=id)
            serializer = NotificationWorkflowSerializer(instance=instance, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=NotificationWorkflowSerializer, responses={200: NotificationWorkflowSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            id = request.data.get('id')
            instance = get_object_or_404(NotificationWorkflow, pk=id)
            serializer = NotificationWorkflowSerializer(instance=instance, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=417)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.INT, required=True, description="ID of NotificationWorkflow")],
        responses={200: OpenApiTypes.OBJECT}
    )
    def delete(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            instance = get_object_or_404(NotificationWorkflow, pk=id)
            instance.delete()
            invalidate_cache()
            return Response({"message": "Deleted successfully"}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class NotificationWorkflowAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = NotificationWorkflow.objects.select_related('event').all().order_by('-id')
    serializer_class = NotificationWorkflowAdditionalSerializer

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name='workflow_type',
                type=OpenApiTypes.STR,
                required=False,
                enum=['NOTIFICATION', 'APPROVAL'],
                description="Filter by workflow_type ('NOTIFICATION' or 'APPROVAL')"
            ),
            OpenApiParameter(
                name='page',
                type=OpenApiTypes.STR,
                required=False,
                description="Page number for pagination"
            )
        ],
        responses={200: NotificationWorkflowAdditionalSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            workflow_type = request.query_params.get('workflow_type', '').strip()
            page = request.query_params.get('page', '1')
            
            wt_clean = workflow_type.upper()
            cache_key = f"notificationworkflow_additional_wt_{wt_clean}_page_{page}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = self.get_queryset()
            if workflow_type:
                types_upper = [t.strip().upper() for t in workflow_type.split(',') if t.strip()]
                types_lower = [t.strip().lower() for t in workflow_type.split(',') if t.strip()]
                queryset = queryset.filter(Q(workflow_type__in=types_upper) | Q(workflow_type__in=types_lower))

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

class NotificationWorkflowSearch(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = NotificationWorkflow.objects.all()
    serializer_class = NotificationWorkflowSerializer

    @extend_schema(
        parameters=[
            OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='workflow_type', type=OpenApiTypes.STR, required=False, enum=['NOTIFICATION', 'APPROVAL']),
            OpenApiParameter(name='page', type=OpenApiTypes.STR, required=False),
        ],
        responses={200: NotificationWorkflowSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = data.get('search', '')
            workflow_type = data.get('workflow_type', '').strip()
            page = data.get('page', '1')
            cache_key = f"notificationworkflow_search_{search}_wt_{workflow_type}_page_{page}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = NotificationWorkflow.objects.all()
            if search:
                queryset = queryset.filter(
                    Q(workflow_name__icontains=search) |
                    Q(event__event_name__icontains=search) |
                    Q(event__event_code__icontains=search)
                )

            if workflow_type:
                types = [t.strip().upper() for t in workflow_type.split(',') if t.strip()]
                queryset = queryset.filter(workflow_type__in=types)

            queryset = queryset.distinct().order_by('-id')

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


# =====================================================================
# 3. NotificationCondition APIs
# =====================================================================
class NotificationConditionCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(request=NotificationConditionSerializer, responses={201: NotificationConditionSerializer})
    def post(self, request, *args, **kwargs):
        serializer = NotificationConditionSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            invalidate_cache()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[
            OpenApiParameter(name='id', type=OpenApiTypes.INT, required=False, description="ID of NotificationCondition"),
            OpenApiParameter(name='workflow', type=OpenApiTypes.INT, required=False, description="Filter conditions by workflow ID"),
        ],
        responses={200: NotificationConditionSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            workflow_id = request.query_params.get('workflow') or request.query_params.get('workflow_id')
            if id:
                instance = get_object_or_404(NotificationCondition, pk=id)
                serializer = NotificationConditionSerializer(instance)
                return Response(serializer.data)
            elif workflow_id:
                instances = list(NotificationCondition.objects.filter(workflow_id=workflow_id).order_by('display_order'))
                serializer = NotificationConditionSerializer(instances, many=True)
                return Response(serializer.data)
            else:
                limit = int(request.query_params.get('page_size', 100))
                instances = list(NotificationCondition.objects.all().order_by('-id')[:limit])
                serializer = NotificationConditionSerializer(instances, many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=NotificationConditionSerializer, responses={200: NotificationConditionSerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id')
            instance = get_object_or_404(NotificationCondition, pk=id)
            serializer = NotificationConditionSerializer(instance=instance, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=NotificationConditionSerializer, responses={200: NotificationConditionSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            id = request.data.get('id')
            instance = get_object_or_404(NotificationCondition, pk=id)
            serializer = NotificationConditionSerializer(instance=instance, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=417)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.INT, required=True, description="ID of NotificationCondition")],
        responses={200: OpenApiTypes.OBJECT}
    )
    def delete(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            instance = get_object_or_404(NotificationCondition, pk=id)
            instance.delete()
            invalidate_cache()
            return Response({"message": "Deleted successfully"}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class NotificationConditionAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = NotificationCondition.objects.all().order_by('-id')
    serializer_class = NotificationConditionAdditionalSerializer

    @extend_schema(responses={200: NotificationConditionAdditionalSerializer(many=True)})
    def get(self, request, *args, **kwargs):
        try:
            page = request.query_params.get('page', '1')
            cache_key = f"notificationcondition_additional_page_{page}"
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

class NotificationConditionSearch(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = NotificationCondition.objects.all()
    serializer_class = NotificationConditionSerializer

    @extend_schema(
        parameters=[OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False)],
        responses={200: NotificationConditionSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = data.get('search', '')
            page = data.get('page', '1')
            cache_key = f"notificationcondition_search_{search}_page_{page}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = NotificationCondition.objects.filter(
                Q(field_name__icontains=search) |
                Q(operator__icontains=search) |
                Q(value__icontains=search) |
                Q(workflow__workflow_name__icontains=search)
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


# =====================================================================
# 4. NotificationRecipient APIs
# =====================================================================
class NotificationRecipientCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(request=NotificationRecipientSerializer, responses={201: NotificationRecipientSerializer})
    def post(self, request, *args, **kwargs):
        serializer = NotificationRecipientSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            invalidate_cache()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[
            OpenApiParameter(name='id', type=OpenApiTypes.INT, required=False, description="ID of NotificationRecipient"),
            OpenApiParameter(name='workflow', type=OpenApiTypes.INT, required=False, description="Filter recipients by workflow ID"),
        ],
        responses={200: NotificationRecipientAdditionalSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            workflow_id = request.query_params.get('workflow') or request.query_params.get('workflow_id')
            if id:
                instance = get_object_or_404(NotificationRecipient.objects.select_related('user', 'workflow'), pk=id)
                serializer = NotificationRecipientAdditionalSerializer(instance)
                return Response(serializer.data)
            elif workflow_id:
                instances = list(NotificationRecipient.objects.filter(workflow_id=workflow_id).select_related('user', 'workflow').order_by('step_number'))
                serializer = NotificationRecipientAdditionalSerializer(instances, many=True)
                return Response(serializer.data)
            else:
                limit = int(request.query_params.get('page_size', 100))
                instances = list(NotificationRecipient.objects.all().select_related('user', 'workflow').order_by('-id')[:limit])
                serializer = NotificationRecipientAdditionalSerializer(instances, many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=NotificationRecipientSerializer, responses={200: NotificationRecipientSerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id')
            instance = get_object_or_404(NotificationRecipient, pk=id)
            serializer = NotificationRecipientSerializer(instance=instance, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=NotificationRecipientSerializer, responses={200: NotificationRecipientSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            id = request.data.get('id')
            instance = get_object_or_404(NotificationRecipient, pk=id)
            serializer = NotificationRecipientSerializer(instance=instance, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=417)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.INT, required=True, description="ID of NotificationRecipient")],
        responses={200: OpenApiTypes.OBJECT}
    )
    def delete(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            instance = get_object_or_404(NotificationRecipient, pk=id)
            instance.delete()
            invalidate_cache()
            return Response({"message": "Deleted successfully"}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class NotificationRecipientAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = NotificationRecipient.objects.all().order_by('-id')
    serializer_class = NotificationRecipientAdditionalSerializer

    @extend_schema(responses={200: NotificationRecipientAdditionalSerializer(many=True)})
    def get(self, request, *args, **kwargs):
        try:
            page = request.query_params.get('page', '1')
            cache_key = f"notificationrecipient_additional_page_{page}"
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

class NotificationRecipientSearch(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = NotificationRecipient.objects.all()
    serializer_class = NotificationRecipientSerializer

    @extend_schema(
        parameters=[OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False)],
        responses={200: NotificationRecipientSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = data.get('search', '')
            page = data.get('page', '1')
            cache_key = f"notificationrecipient_search_{search}_page_{page}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = NotificationRecipient.objects.filter(
                Q(recipient_type__icontains=search) |
                Q(user__username__icontains=search) |
                Q(user__email__icontains=search) |
                Q(workflow__workflow_name__icontains=search)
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


class NotificationRecipientBulkAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=NotificationRecipientBulkSerializer,
        responses={201: NotificationRecipientSerializer(many=True)},
        description="Bulk create NotificationRecipient entries. Supports sending TO, CC, BCC recipient email lists or user IDs in a single payload."
    )
    def post(self, request, *args, **kwargs):
        try:
            # Handle list payload format directly: [{'workflow': 1, 'user': 2, 'recipient_type': 'TO'}, ...]
            if isinstance(request.data, list):
                payload_list = request.data
                created_recipients = []
                for item in payload_list:
                    serializer = NotificationRecipientSerializer(data=item)
                    if serializer.is_valid():
                        created_recipients.append(serializer.save())
                    else:
                        return Response({"Error": serializer.errors, "item": item}, status=status.HTTP_400_BAD_REQUEST)
                invalidate_cache()
                return Response(NotificationRecipientSerializer(created_recipients, many=True).data, status=status.HTTP_201_CREATED)

            # Object payload format
            bulk_serializer = NotificationRecipientBulkSerializer(data=request.data)
            if not bulk_serializer.is_valid():
                return Response(bulk_serializer.errors, status=status.HTTP_400_BAD_REQUEST)

            data = bulk_serializer.validated_data
            workflow_id = data.get('workflow')
            to_recipients = data.get('to_recipients', [])
            cc_recipients = data.get('cc_recipients', [])
            bcc_recipients = data.get('bcc_recipients', [])
            recipients_list = data.get('recipients', [])
            default_step = data.get('step_number', 1)
            default_is_active = data.get('is_active', True)
            replace_existing = data.get('replace_existing', False)

            workflow = None
            if workflow_id:
                workflow = get_object_or_404(NotificationWorkflow, pk=workflow_id)

            if replace_existing and workflow:
                NotificationRecipient.objects.filter(workflow=workflow).delete()

            User = get_user_model()
            recipient_instances = []
            unresolved = []

            def resolve_user(val):
                if not val:
                    return None
                if isinstance(val, User):
                    return val
                val_str = str(val).strip()
                if val_str.isdigit():
                    u = User.objects.filter(pk=int(val_str)).first()
                    if u:
                        return u
                u = User.objects.filter(Q(email__iexact=val_str) | Q(username__iexact=val_str)).first()
                return u

            # Process explicit recipient lists: to_recipients, cc_recipients, bcc_recipients
            grouped_recipients = [
                ('TO', to_recipients),
                ('CC', cc_recipients),
                ('BCC', bcc_recipients)
            ]

            for r_type, target_list in grouped_recipients:
                for item in target_list:
                    user_obj = resolve_user(item)
                    if not user_obj:
                        unresolved.append(f"{r_type}: {item}")
                        continue
                    if not workflow:
                        return Response({"Error": "workflow is required when using to_recipients/cc_recipients/bcc_recipients"}, status=status.HTTP_400_BAD_REQUEST)
                    recipient_instances.append(
                        NotificationRecipient(
                            workflow=workflow,
                            user=user_obj,
                            recipient_type=r_type,
                            step_number=default_step,
                            is_active=default_is_active
                        )
                    )

            # Process custom recipients array if provided
            for item in recipients_list:
                item_wf_id = item.get('workflow', workflow_id)
                if not item_wf_id:
                    return Response({"Error": "workflow is required for recipient item", "item": item}, status=status.HTTP_400_BAD_REQUEST)
                
                item_wf = workflow if (workflow and item_wf_id == workflow.id) else get_object_or_404(NotificationWorkflow, pk=item_wf_id)
                user_val = item.get('user')
                user_obj = resolve_user(user_val) if user_val else None
                
                if user_val and not user_obj:
                    unresolved.append(f"Item User: {user_val}")
                    continue

                r_type = str(item.get('recipient_type', 'TO')).upper()
                step_num = item.get('step_number', default_step)
                active = item.get('is_active', default_is_active)

                recipient_instances.append(
                    NotificationRecipient(
                        workflow=item_wf,
                        user=user_obj,
                        recipient_type=r_type,
                        step_number=step_num,
                        is_active=active
                    )
                )

            if unresolved and not recipient_instances:
                return Response(
                    {"Error": "Could not resolve users for recipients", "unresolved": unresolved},
                    status=status.HTTP_400_BAD_REQUEST
                )

            created = NotificationRecipient.objects.bulk_create(recipient_instances)
            invalidate_cache()

            res_serializer = NotificationRecipientSerializer(created, many=True)
            response_data = {
                "message": f"Successfully created {len(created)} NotificationRecipient record(s).",
                "data": res_serializer.data
            }
            if unresolved:
                response_data["unresolved_warning"] = unresolved

            return Response(response_data, status=status.HTTP_201_CREATED)

        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


# =====================================================================
# 5. NotificationLog APIs
# =====================================================================
class NotificationLogCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(request=NotificationLogSerializer, responses={201: NotificationLogSerializer})
    def post(self, request, *args, **kwargs):
        serializer = NotificationLogSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            invalidate_cache()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.INT, required=False, description="ID of NotificationLog")],
        responses={200: NotificationLogSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            if id:
                instance = get_object_or_404(NotificationLog, pk=id)
                serializer = NotificationLogSerializer(instance)
                return Response(serializer.data)
            else:
                workflow_type = (request.query_params.get('workflow_type') or request.query_params.get('type') or '').strip().upper()
                queryset = NotificationLog.objects.all().order_by('-id')
                if workflow_type == 'APPROVAL':
                    queryset = queryset.filter(
                        Q(workflow__workflow_type='APPROVAL') |
                        Q(subject__icontains='Approval Required')
                    )
                elif workflow_type == 'NOTIFICATION':
                    queryset = queryset.filter(
                        Q(workflow__workflow_type='NOTIFICATION') |
                        (Q(workflow__isnull=True) & ~Q(subject__icontains='Approval Required'))
                    ).exclude(
                        Q(workflow__workflow_type='APPROVAL') |
                        Q(subject__icontains='Approval Required')
                    )
                instances = list(queryset[:1000])
                serializer = NotificationLogSerializer(instances, many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=NotificationLogSerializer, responses={200: NotificationLogSerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id')
            instance = get_object_or_404(NotificationLog, pk=id)
            serializer = NotificationLogSerializer(instance=instance, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=NotificationLogSerializer, responses={200: NotificationLogSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            id = request.data.get('id')
            instance = get_object_or_404(NotificationLog, pk=id)
            serializer = NotificationLogSerializer(instance=instance, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=417)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.INT, required=True, description="ID of NotificationLog")],
        responses={200: OpenApiTypes.OBJECT}
    )
    def delete(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            instance = get_object_or_404(NotificationLog, pk=id)
            instance.delete()
            invalidate_cache()
            return Response({"message": "Deleted successfully"}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class NotificationLogAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = NotificationLog.objects.all().order_by('-id')
    serializer_class = NotificationLogAdditionalSerializer

    @extend_schema(responses={200: NotificationLogAdditionalSerializer(many=True)})
    def get(self, request, *args, **kwargs):
        try:
            search = request.query_params.get('search', '').strip()
            page = request.query_params.get('page', '1')
            page_size = request.query_params.get('page_size', '10')
            workflow_type = (request.query_params.get('workflow_type') or request.query_params.get('type') or '').strip().upper()

            cache_key = f"notificationlog_additional_type_{workflow_type}_search_{search}_page_{page}_size_{page_size}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = self.get_queryset()

            if workflow_type == 'APPROVAL':
                queryset = queryset.filter(
                    Q(workflow__workflow_type='APPROVAL') |
                    Q(subject__icontains='Approval Required')
                )
            elif workflow_type == 'NOTIFICATION':
                queryset = queryset.filter(
                    Q(workflow__workflow_type='NOTIFICATION') |
                    (Q(workflow__isnull=True) & ~Q(subject__icontains='Approval Required'))
                ).exclude(
                    Q(workflow__workflow_type='APPROVAL') |
                    Q(subject__icontains='Approval Required')
                )

            if search:
                queryset = queryset.filter(
                    Q(log_code__icontains=search) |
                    Q(recipient__icontains=search) |
                    Q(subject__icontains=search) |
                    Q(status__icontains=search) |
                    Q(error_message__icontains=search) |
                    Q(workflow__workflow_name__icontains=search)
                )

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

class NotificationLogSearch(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = NotificationLog.objects.all()
    serializer_class = NotificationLogSerializer

    @extend_schema(
        parameters=[OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False)],
        responses={200: NotificationLogSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = data.get('search', '').strip()
            page = data.get('page', '1')
            page_size = data.get('page_size', '10')
            workflow_type = (data.get('workflow_type') or data.get('type') or '').strip().upper()
            cache_key = f"notificationlog_search_type_{workflow_type}_search_{search}_page_{page}_size_{page_size}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = NotificationLog.objects.all().distinct().order_by('-id')

            if workflow_type == 'APPROVAL':
                queryset = queryset.filter(
                    Q(workflow__workflow_type='APPROVAL') |
                    Q(subject__icontains='Approval Required')
                )
            elif workflow_type == 'NOTIFICATION':
                queryset = queryset.filter(
                    Q(workflow__workflow_type='NOTIFICATION') |
                    (Q(workflow__isnull=True) & ~Q(subject__icontains='Approval Required'))
                ).exclude(
                    Q(workflow__workflow_type='APPROVAL') |
                    Q(subject__icontains='Approval Required')
                )

            if search:
                queryset = queryset.filter(
                    Q(log_code__icontains=search) |
                    Q(recipient__icontains=search) |
                    Q(subject__icontains=search) |
                    Q(status__icontains=search) |
                    Q(error_message__icontains=search) |
                    Q(workflow__workflow_name__icontains=search)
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


# =====================================================================
# 6. WorkflowField APIs
# =====================================================================
class WorkflowFieldCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(request=WorkflowFieldSerializer, responses={201: WorkflowFieldSerializer})
    def post(self, request, *args, **kwargs):
        serializer = WorkflowFieldSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            invalidate_cache()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.INT, required=False, description="ID of WorkflowField")],
        responses={200: WorkflowFieldSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            if id:
                instance = get_object_or_404(WorkflowField, pk=id)
                serializer = WorkflowFieldSerializer(instance)
                return Response(serializer.data)
            else:
                instances = list(WorkflowField.objects.all().order_by('-id')[:1000])
                serializer = WorkflowFieldSerializer(instances, many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=WorkflowFieldSerializer, responses={200: WorkflowFieldSerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id')
            instance = get_object_or_404(WorkflowField, pk=id)
            serializer = WorkflowFieldSerializer(instance=instance, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=WorkflowFieldSerializer, responses={200: WorkflowFieldSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            id = request.data.get('id')
            instance = get_object_or_404(WorkflowField, pk=id)
            serializer = WorkflowFieldSerializer(instance=instance, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=417)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.INT, required=True, description="ID of WorkflowField")],
        responses={200: OpenApiTypes.OBJECT}
    )
    def delete(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            instance = get_object_or_404(WorkflowField, pk=id)
            instance.delete()
            invalidate_cache()
            return Response({"message": "Deleted successfully"}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class WorkflowFieldAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = WorkflowField.objects.all().order_by('-id')
    serializer_class = WorkflowFieldAdditionalSerializer

    @extend_schema(responses={200: WorkflowFieldAdditionalSerializer(many=True)})
    def get(self, request, *args, **kwargs):
        try:
            page = request.query_params.get('page', '1')
            cache_key = f"workflowfield_additional_page_{page}"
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

class WorkflowFieldSearch(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = WorkflowField.objects.all()
    serializer_class = WorkflowFieldSerializer

    @extend_schema(
        parameters=[OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False)],
        responses={200: WorkflowFieldSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = data.get('search', '')
            page = data.get('page', '1')
            cache_key = f"workflowfield_search_{search}_page_{page}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = WorkflowField.objects.filter(
                Q(field_name__icontains=search) |
                Q(display_name__icontains=search) |
                Q(field_type__icontains=search) |
                Q(event__event_name__icontains=search) |
                Q(event__event_code__icontains=search)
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


# =====================================================================
# 7. NotificationTemplate APIs
# =====================================================================
class NotificationTemplateCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(request=NotificationTemplateSerializer, responses={201: NotificationTemplateSerializer})
    def post(self, request, *args, **kwargs):
        try:
            data = request.data.copy() if hasattr(request.data, 'copy') else dict(request.data)

            # 1. Support linking an existing template by ID: { "workflow": 56, "template": 13 } or { "template_id": 13 }
            template_id = data.pop('template', None) or data.pop('template_id', None)
            if template_id:
                source_template = NotificationTemplate.objects.filter(pk=template_id).first()
                if source_template:
                    if not data.get('subject'):
                        data['subject'] = source_template.subject
                    if not data.get('template_file'):
                        data['template_file'] = source_template.template_file
                    if 'html_enabled' not in data:
                        data['html_enabled'] = source_template.html_enabled
                else:
                    if not data.get('subject') or not data.get('template_file'):
                        return Response(
                            {"template": [f"Template with ID {template_id} does not exist."]},
                            status=status.HTTP_400_BAD_REQUEST
                        )

            # 2. Check if a template already exists for this workflow (due to OneToOne constraint)
            workflow_id = data.get('workflow')
            existing_template = None
            if workflow_id:
                existing_template = NotificationTemplate.objects.filter(workflow_id=workflow_id).first()

            if existing_template:
                serializer = NotificationTemplateSerializer(instance=existing_template, data=data, partial=True)
                if serializer.is_valid():
                    serializer.save()
                    invalidate_cache()
                    return Response(serializer.data, status=status.HTTP_200_OK)
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
            else:
                serializer = NotificationTemplateSerializer(data=data)
                if serializer.is_valid():
                    serializer.save()
                    invalidate_cache()
                    return Response(serializer.data, status=status.HTTP_201_CREATED)
                return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[
            OpenApiParameter(name='id', type=OpenApiTypes.INT, required=False, description="ID of NotificationTemplate"),
            OpenApiParameter(name='workflow', type=OpenApiTypes.INT, required=False, description="Filter templates by workflow ID"),
        ],
        responses={200: NotificationTemplateSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            workflow_id = request.query_params.get('workflow') or request.query_params.get('workflow_id')
            if id:
                instance = get_object_or_404(
                    NotificationTemplate.objects.select_related('workflow', 'workflow__event'),
                    pk=id
                )
                serializer = NotificationTemplateSerializer(instance)
                return Response(serializer.data)
            elif workflow_id:
                instances = list(NotificationTemplate.objects.filter(workflow_id=workflow_id))
                serializer = NotificationTemplateSerializer(instances, many=True)
                return Response(serializer.data)
            else:
                limit = int(request.query_params.get('page_size', 100))
                instances = list(NotificationTemplate.objects.all().order_by('-id')[:limit])
                serializer = NotificationTemplateSerializer(instances, many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=NotificationTemplateSerializer, responses={200: NotificationTemplateSerializer})
    def put(self, request, *args, **kwargs):
        try:
            data = request.data.copy() if hasattr(request.data, 'copy') else dict(request.data)
            template_id = data.pop('template', None) or data.pop('template_id', None)
            if template_id:
                source_template = NotificationTemplate.objects.filter(pk=template_id).first()
                if source_template:
                    if not data.get('subject'):
                        data['subject'] = source_template.subject
                    if not data.get('template_file'):
                        data['template_file'] = source_template.template_file
                    if 'html_enabled' not in data:
                        data['html_enabled'] = source_template.html_enabled

            id = data.get('id')
            if id:
                instance = get_object_or_404(NotificationTemplate, pk=id)
            elif data.get('workflow'):
                instance = NotificationTemplate.objects.filter(workflow_id=data.get('workflow')).first()
                if not instance:
                    serializer = NotificationTemplateSerializer(data=data)
                    if serializer.is_valid():
                        serializer.save()
                        invalidate_cache()
                        return Response(serializer.data, status=status.HTTP_201_CREATED)
                    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
            else:
                return Response({"Error": "id or workflow is required"}, status=status.HTTP_400_BAD_REQUEST)

            serializer = NotificationTemplateSerializer(instance=instance, data=data, partial=True)
            if serializer.is_valid():
                serializer.save()
                invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=NotificationTemplateSerializer, responses={200: NotificationTemplateSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            data = request.data.copy() if hasattr(request.data, 'copy') else dict(request.data)
            template_id = data.pop('template', None) or data.pop('template_id', None)
            if template_id:
                source_template = NotificationTemplate.objects.filter(pk=template_id).first()
                if source_template:
                    if not data.get('subject'):
                        data['subject'] = source_template.subject
                    if not data.get('template_file'):
                        data['template_file'] = source_template.template_file
                    if 'html_enabled' not in data:
                        data['html_enabled'] = source_template.html_enabled

            id = data.get('id')
            if id:
                instance = get_object_or_404(NotificationTemplate, pk=id)
            elif data.get('workflow'):
                instance = NotificationTemplate.objects.filter(workflow_id=data.get('workflow')).first()
                if not instance:
                    serializer = NotificationTemplateSerializer(data=data)
                    if serializer.is_valid():
                        serializer.save()
                        invalidate_cache()
                        return Response(serializer.data, status=status.HTTP_201_CREATED)
                    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
            else:
                return Response({"Error": "id or workflow is required"}, status=status.HTTP_400_BAD_REQUEST)

            serializer = NotificationTemplateSerializer(instance=instance, data=data, partial=True)
            if serializer.is_valid():
                serializer.save()
                invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=417)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.INT, required=True, description="ID of NotificationTemplate")],
        responses={200: OpenApiTypes.OBJECT}
    )
    def delete(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            instance = get_object_or_404(NotificationTemplate, pk=id)
            instance.delete()
            invalidate_cache()
            return Response({"message": "Deleted successfully"}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class NotificationTemplateAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    serializer_class = NotificationTemplateAdditionalSerializer

    def get_queryset(self):
        qs = NotificationTemplate.objects.select_related('workflow', 'workflow__event').all().order_by('-id')
        event_id = self.request.query_params.get('event_id')
        workflow_id = self.request.query_params.get('workflow_id')
        if event_id:
            qs = qs.filter(workflow__event_id=event_id)
        if workflow_id:
            qs = qs.filter(workflow_id=workflow_id)
        return qs

    @extend_schema(
        parameters=[
            OpenApiParameter(name='event_id', type=OpenApiTypes.INT, required=False, description="Filter templates by NotificationEvent ID"),
            OpenApiParameter(name='workflow_id', type=OpenApiTypes.INT, required=False, description="Filter templates by NotificationWorkflow ID"),
            OpenApiParameter(name='page', type=OpenApiTypes.STR, required=False, description="Page number for pagination"),
        ],
        responses={200: NotificationTemplateAdditionalSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            event_id = request.query_params.get('event_id', '')
            workflow_id = request.query_params.get('workflow_id', '')
            page = request.query_params.get('page', '1')
            cache_key = f"notificationtemplate_additional_ev_{event_id}_wf_{workflow_id}_page_{page}"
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

class NotificationTemplateSearch(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = NotificationTemplate.objects.all()
    serializer_class = NotificationTemplateSerializer

    @extend_schema(
        parameters=[OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False)],
        responses={200: NotificationTemplateSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = data.get('search', '')
            page = data.get('page', '1')
            cache_key = f"notificationtemplate_search_{search}_page_{page}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = NotificationTemplate.objects.filter(
                Q(subject__icontains=search) |
                Q(template_file__icontains=search) |
                Q(workflow__workflow_name__icontains=search)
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

from django.db import models
from .models.approval import ApprovalRequest, ApprovalHistory
from .serializers import (
    ApprovalRequestSerializer,
    ApprovalRequestAdditionalSerializer,
    ApprovalHistorySerializer,
    ApprovalHistoryAdditionalSerializer
)

class ApprovalRequestPagination(PageNumberPagination):
    page_size = 10
    page_size_query_param = 'page_size'
    max_page_size = 100

    def get_page_size(self, request):
        for param in ('page_size', 'limit', 'per_page'):
            if param in request.query_params:
                try:
                    val = int(request.query_params[param])
                    if val > 0:
                        return min(val, self.max_page_size)
                except (ValueError, TypeError):
                    pass
        return self.page_size

    def get_paginated_response(self, data):
        return Response({
            'count': self.page.paginator.count,
            'total_pages': self.page.paginator.num_pages,
            'current_page': self.page.number,
            'page_size': self.get_page_size(self.request),
            'next': self.get_next_link(),
            'previous': self.get_previous_link(),
            'results': data
        })


class ApprovalRequestListAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    pagination_class = ApprovalRequestPagination

    @extend_schema(
        parameters=[
            OpenApiParameter('status', str, description="Filter by status (PENDING, APPROVED, REJECTED, ALL)"),
            OpenApiParameter('search', str, description="Search term across document code, workflow name, initiator, status"),
            OpenApiParameter('view_all', str, description="Superuser flag to view all approvals"),
            OpenApiParameter('id', int, description="Single approval request ID"),
            OpenApiParameter('page', int, description="Page number for pagination (default: 1)"),
            OpenApiParameter('page_size', int, description="Number of results per page (default: 10, max: 100)"),
            OpenApiParameter('paginate', str, description="Set to 'false' to disable pagination and return unpaginated list"),
        ],
        responses={200: ApprovalRequestAdditionalSerializer(many=True)},
        description="Get paginated list of approval requests or single approval request by ?id=."
    )
    def get(self, request, *args, **kwargs):
        user = request.user
        req_id = request.query_params.get('id')
        if req_id:
            approval_request = get_object_or_404(ApprovalRequest, pk=req_id)
            serializer = ApprovalRequestAdditionalSerializer(approval_request, context={'request': request})
            return Response(serializer.data, status=status.HTTP_200_OK)

        status_filter = request.query_params.get('status', 'PENDING')
        search_query = request.query_params.get('search') or request.query_params.get('q') or ''
        qs = ApprovalRequest.objects.all().distinct().order_by('-created_at')

        if status_filter and status_filter != 'ALL':
            qs = qs.filter(status=status_filter)

        if status_filter == 'PENDING':
            # Strictly restrict so only the designated approver for the CURRENT level/step sees the pending approval.
            # Superusers can pass view_all=true query parameter to inspect all pending approvals across the organization.
            if not (user.is_superuser and request.query_params.get('view_all') == 'true'):
                qs = qs.filter(
                    workflow__recipients__user=user,
                    workflow__recipients__is_active=True,
                    workflow__recipients__step_number=models.F('current_step')
                ).distinct()
        else:
            # For non-PENDING status (e.g. ALL, APPROVED, REJECTED):
            # Non-superusers see records for workflows they are assigned as approvers
            if not user.is_superuser:
                qs = qs.filter(
                    workflow__recipients__user=user,
                    workflow__recipients__is_active=True
                ).distinct()

        if search_query:
            qs = filter_approval_requests_by_search(qs, search_query)

        # Allow explicit opt-out of pagination via ?paginate=false or ?all=true
        paginate_param = request.query_params.get('paginate') or request.query_params.get('pagination')
        if (
            (paginate_param is not None and str(paginate_param).strip().lower() in ['false', '0', 'no']) or
            request.query_params.get('page_size') == 'all' or
            request.query_params.get('all') == 'true'
        ):
            serializer = ApprovalRequestAdditionalSerializer(qs, many=True, context={'request': request})
            return Response(serializer.data, status=status.HTTP_200_OK)

        paginator = self.pagination_class()
        page = paginator.paginate_queryset(qs, request)
        if page is not None:
            serializer = ApprovalRequestAdditionalSerializer(page, many=True, context={'request': request})
            return paginator.get_paginated_response(serializer.data)

        serializer = ApprovalRequestAdditionalSerializer(qs, many=True, context={'request': request})
        return Response(serializer.data, status=status.HTTP_200_OK)


class ApprovalRequestSearchAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    pagination_class = ApprovalRequestPagination

    @extend_schema(
        parameters=[
            OpenApiParameter('search', str, description="Search term across document code, workflow name, initiator, status, or request ID"),
            OpenApiParameter('status', str, description="Filter by status (PENDING, APPROVED, REJECTED, ALL)"),
            OpenApiParameter('view_all', str, description="Superuser flag to view all pending approvals"),
            OpenApiParameter('page', int, description="Page number for pagination (default: 1)"),
            OpenApiParameter('page_size', int, description="Number of results per page (default: 10, max: 100)"),
            OpenApiParameter('paginate', str, description="Set to 'false' to disable pagination and return unpaginated list"),
        ],
        responses={200: ApprovalRequestAdditionalSerializer(many=True)},
        description="Search approval requests across document numbers, workflows, initiators, and statuses with pagination."
    )
    def get(self, request, *args, **kwargs):
        user = request.user
        status_filter = request.query_params.get('status', 'PENDING')
        search_term = request.query_params.get('search') or request.query_params.get('q') or ''

        qs = ApprovalRequest.objects.all().distinct().order_by('-created_at')

        if status_filter and status_filter != 'ALL':
            qs = qs.filter(status=status_filter)

        if status_filter == 'PENDING':
            if not (user.is_superuser and request.query_params.get('view_all') == 'true'):
                qs = qs.filter(
                    workflow__recipients__user=user,
                    workflow__recipients__is_active=True,
                    workflow__recipients__step_number=models.F('current_step')
                ).distinct()
        else:
            if not user.is_superuser:
                qs = qs.filter(
                    workflow__recipients__user=user,
                    workflow__recipients__is_active=True
                ).distinct()

        if search_term:
            qs = filter_approval_requests_by_search(qs, search_term)

        paginate_param = request.query_params.get('paginate') or request.query_params.get('pagination')
        if (
            (paginate_param is not None and str(paginate_param).strip().lower() in ['false', '0', 'no']) or
            request.query_params.get('page_size') == 'all' or
            request.query_params.get('all') == 'true'
        ):
            serializer = ApprovalRequestAdditionalSerializer(qs, many=True, context={'request': request})
            return Response(serializer.data, status=status.HTTP_200_OK)

        paginator = self.pagination_class()
        page = paginator.paginate_queryset(qs, request)
        if page is not None:
            serializer = ApprovalRequestAdditionalSerializer(page, many=True, context={'request': request})
            return paginator.get_paginated_response(serializer.data)

        serializer = ApprovalRequestAdditionalSerializer(qs, many=True, context={'request': request})
        return Response(serializer.data, status=status.HTTP_200_OK)



class ApprovalDocumentDetailAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter('code', str, description="Document Auto Generated Code (e.g. GIW000006, DES2021006, etc.)"),
            OpenApiParameter('request_id', int, description="Approval Request ID"),
            OpenApiParameter('id', int, description="Approval Request ID or Object ID"),
        ],
        description="Fetch complete document details by Auto Generated Code or Approval Request ID across all modules."
    )
    def get(self, request, *args, **kwargs):
        code = request.query_params.get('code')
        req_id = request.query_params.get('request_id') or request.query_params.get('id')

        target = None
        doc_type = None
        approval_req = None

        if req_id:
            try:
                approval_req = ApprovalRequest.objects.filter(pk=req_id).first()
                if approval_req:
                    target = resolve_approval_target(approval_req)
                    if approval_req.workflow and approval_req.workflow.workflow_name:
                        doc_type = approval_req.workflow.workflow_name
            except Exception as e:
                logger.debug(f"Error fetching approval request {req_id}: {e}")

        if not target and code:
            target, cfg, doc_type = find_document_by_code(code)

        if not target and req_id:
            from django.apps import apps
            for cfg in DOCUMENT_CONFIG:
                try:
                    ModelClass = apps.get_model(cfg['app'], cfg['model'])
                    if ModelClass:
                        candidate = ModelClass.objects.filter(id=req_id).first()
                        if candidate:
                            target = candidate
                            doc_type = cfg['doc_type']
                            break
                except Exception:
                    continue

        if not target:
            return Response(
                {"error": f"Document not found for code='{code}' and request_id='{req_id}'"},
                status=status.HTTP_404_NOT_FOUND
            )

        data = extract_document_full_data(target, approval_request=approval_req)
        response_data = {
            "success": True,
            "document_no": data.get('auto_code') or data.get('document_no'),
            "auto_code": data.get('auto_code') or data.get('document_no'),
            "document_type": doc_type or (approval_req.workflow.workflow_name if approval_req and approval_req.workflow else target.__class__.__name__),
            "model_name": target.__class__.__name__,
            "app_name": target._meta.app_label,
            "document": data,
            **data
        }
        return Response(response_data, status=status.HTTP_200_OK)


class ApprovalRequestActionAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=OpenApiTypes.OBJECT,
        responses={200: OpenApiTypes.OBJECT},
        description="Approve or Reject a pending approval request."
    )
    def post(self, request, *args, **kwargs):
        request_id = request.data.get('request_id') or request.data.get('id')
        action = request.data.get('action')
        comments = request.data.get('comments', '')

        if not request_id or not action:
            return Response({"Error": "request_id and action are required."}, status=status.HTTP_400_BAD_REQUEST)
        
        if action not in ('APPROVED', 'REJECTED'):
            return Response({"Error": "action must be either APPROVED or REJECTED."}, status=status.HTTP_400_BAD_REQUEST)

        approval_request = get_object_or_404(ApprovalRequest, pk=request_id)

        if approval_request.status != 'PENDING':
            return Response({"Error": f"Approval request is not pending (status: {approval_request.status})."}, status=status.HTTP_400_BAD_REQUEST)

        # Restrict strictly: only the designated approver for the current level/step is authorized to approve
        is_approver = approval_request.workflow.recipients.filter(
            user=request.user,
            step_number=approval_request.current_step,
            is_active=True
        ).exists()

        if not is_approver:
            current_approvers = list(approval_request.workflow.recipients.filter(
                step_number=approval_request.current_step,
                is_active=True
            ).values_list('user__username', flat=True))
            approver_str = ", ".join(current_approvers) if current_approvers else f"Level {approval_request.current_step} approver"
            return Response(
                {"Error": f"Only the designated Level {approval_request.current_step} approver ({approver_str}) is authorized to approve or reject this request at this stage."},
                status=status.HTTP_403_FORBIDDEN
            )

        associated_ids = request.data.get('associated_request_ids')
        self.process_approval_action(approval_request, request.user, action, comments, associated_request_ids=associated_ids)
        return Response({"message": f"Approval request successfully {action.lower()}."}, status=status.HTTP_200_OK)

    def process_approval_action(self, approval_request, user, action, comments, associated_request_ids=None):
        from django.db import transaction
        from django.apps import apps
        from notificationapp.services.notification_service import NotificationService

        with transaction.atomic():
            workflow = approval_request.workflow
            if hasattr(approval_request, 'content_object') and approval_request.content_object:
                target_record = approval_request.content_object
            else:
                ModelClass = apps.get_model(workflow.event.app_name, workflow.event.model_name)
                target_record = ModelClass.objects.get(pk=approval_request.object_id)

            # Discover Auto Generated Code to find and group all associated line items & sibling approval requests
            doc_auto_code = None
            code_field = None
            for f in AUTO_CODE_FIELDS_PRIORITY:
                if hasattr(target_record, f):
                    val = getattr(target_record, f)
                    if is_valid_auto_code(val):
                        doc_auto_code = str(val).strip()
                        code_field = f
                        break

            sibling_records = [target_record]
            sibling_requests = [approval_request]
            if doc_auto_code and code_field:
                ModelClass = target_record.__class__
                sibling_records = list(ModelClass.objects.filter(**{code_field: doc_auto_code}))
                sibling_ids = [r.pk for r in sibling_records if hasattr(r, 'pk')]
                if sibling_ids:
                    sibling_requests = list(ApprovalRequest.objects.filter(
                        workflow=workflow,
                        content_type=approval_request.content_type,
                        object_id__in=sibling_ids
                    ).distinct())
                    if approval_request not in sibling_requests:
                        sibling_requests.append(approval_request)

            if associated_request_ids and isinstance(associated_request_ids, list):
                extra_reqs = list(ApprovalRequest.objects.filter(pk__in=associated_request_ids))
                for er in extra_reqs:
                    if er not in sibling_requests:
                        sibling_requests.append(er)

            if action == 'REJECTED':
                for req in sibling_requests:
                    req.status = 'REJECTED'
                    req.save(update_fields=['status'])
                    ApprovalHistory.objects.get_or_create(
                        request=req,
                        approver=user,
                        step_number=req.current_step,
                        action='REJECTED',
                        defaults={'comments': comments}
                    )

                for rec in sibling_records:
                    if hasattr(rec, 'approvalstatus'):
                        rec.approvalstatus = 'REJECTED'
                        rec.save(update_fields=['approvalstatus'])
                    if hasattr(rec, 'status'):
                        rec.status = 'Rejected'
                        rec.save(update_fields=['status'])
                    if hasattr(rec, 'audit_status'):
                        rec.audit_status = 'Rejected'
                        rec.save(update_fields=['audit_status'])
                    from notificationapp.services.approval_status_service import sync_related_schedule_approval
                    sync_related_schedule_approval(rec, approval_status='REJECTED')
                invalidate_cache()

                # Dispatch WebSocket and in-app notification to initiator and workflow approvers
                try:
                    from channels.layers import get_channel_layer
                    from asgiref.sync import async_to_sync
                    from notificationapp.models import Notification
                    from django.utils import timezone

                    channel_layer = get_channel_layer()
                    doc_no = None
                    for doc_field in AUTO_CODE_FIELDS_PRIORITY:
                        if hasattr(target_record, doc_field):
                            val = getattr(target_record, doc_field)
                            if is_valid_auto_code(val):
                                doc_no = str(val).strip()
                                break
                    if not doc_no:
                        doc_no = f"Document #{approval_request.object_id}"

                    approver_display = user.get_full_name() or getattr(user, 'display_name', None) or user.username
                    subject = f"Approval Rejected: {doc_no}"
                    msg = f"{doc_no} was rejected by {approver_display} at step {approval_request.current_step}."
                    if comments:
                        msg += f" Reason: {comments}"

                    notify_users = set()
                    for user_field in ['created_by', 'user', 'requested_by', 'author']:
                        if hasattr(target_record, user_field):
                            u = getattr(target_record, user_field)
                            if u and hasattr(u, 'id'):
                                notify_users.add(u)
                            break
                    for r in workflow.recipients.filter(is_active=True).select_related('user'):
                        if r.user:
                            notify_users.add(r.user)

                    tenant_id = getattr(target_record, 'com_key', getattr(target_record, 'tenant_id', None))
                    now_iso = timezone.now().isoformat()
                    for nu in notify_users:
                        db_notif = Notification.objects.create(
                            tenant_id=int(tenant_id) if tenant_id else None,
                            user=nu,
                            title=subject,
                            message=msg,
                            notification_type="APPROVAL_REJECTED"
                        )
                        if channel_layer:
                            async_to_sync(channel_layer.group_send)(
                                f"user_{nu.id}",
                                {
                                    "type": "send_notification",
                                    "notification_id": db_notif.id,
                                    "id": db_notif.id,
                                    "title": subject,
                                    "message": msg,
                                    "notification_type": "APPROVAL_REJECTED",
                                    "created_at": now_iso,
                                    "data": {"approval_request_id": approval_request.id, "status": "REJECTED"}
                                }
                            )
                except Exception as notify_err:
                    import logging
                    logging.getLogger(__name__).error(f"Failed broadcasting approval rejection: {notify_err}")
            
            elif action == 'APPROVED':
                next_steps = workflow.recipients.filter(
                    is_active=True,
                    step_number__gt=approval_request.current_step
                ).order_by('step_number')

                if next_steps.exists():
                    next_step = next_steps.first().step_number
                    for req in sibling_requests:
                        req.current_step = next_step
                        req.save(update_fields=['current_step'])
                        ApprovalHistory.objects.get_or_create(
                            request=req,
                            approver=user,
                            step_number=approval_request.current_step,
                            action='APPROVED',
                            defaults={'comments': comments}
                        )

                    data = {}
                    for field in target_record._meta.fields:
                        val = getattr(target_record, field.name)
                        if hasattr(val, 'pk'):
                            data[field.name] = val.pk
                        else:
                            data[field.name] = val
                    data['id'] = target_record.pk
                    if hasattr(target_record, 'com_key'):
                        data['tenant_id'] = int(target_record.com_key) if target_record.com_key else None
                    elif hasattr(target_record, 'tenant_id'):
                        data['tenant_id'] = int(target_record.tenant_id) if target_record.tenant_id else None

                    service = NotificationService()
                    service._send_approval_notifications(approval_request, data)
                else:
                    for req in sibling_requests:
                        req.status = 'APPROVED'
                        req.save(update_fields=['status'])
                        ApprovalHistory.objects.get_or_create(
                            request=req,
                            approver=user,
                            step_number=approval_request.current_step,
                            action='APPROVED',
                            defaults={'comments': comments}
                        )

                    event_code_upper = str(getattr(getattr(workflow, 'event', None), 'event_code', '') or '').upper().strip()
                    is_delete_approval = event_code_upper.endswith('_DELETED')

                    for rec in sibling_records:
                        if hasattr(rec, 'approvalstatus'):
                            rec.approvalstatus = 'APPROVED'
                            rec.save(update_fields=['approvalstatus'])
                        from notificationapp.services.approval_status_service import sync_related_schedule_approval
                        sync_related_schedule_approval(rec, approval_status='APPROVED')

                    if is_delete_approval:
                        from django.utils import timezone
                        if hasattr(target_record, 'deleted'):
                            now_ts = timezone.now()
                            target_record.deleted = True
                            update_fields = ['deleted']
                            if hasattr(target_record, 'deleted_date'):
                                target_record.deleted_date = now_ts
                                update_fields.append('deleted_date')
                            if hasattr(target_record, 'deleted_by'):
                                target_record.deleted_by = user
                                update_fields.append('deleted_by')
                            target_record.save(update_fields=update_fields)
                            from notificationapp.services.approval_status_service import sync_related_schedule_approval
                            sync_related_schedule_approval(
                                target_record,
                                deleted=True,
                                deleted_date=now_ts,
                                deleted_by=user,
                            )
                        else:
                            target_record.delete()

                    target_model_name = getattr(target_record._meta, 'model_name', '').lower()

                    if not is_delete_approval:
                        pass

                    invalidate_cache()

                    # Dispatch WebSocket and in-app notification to initiator and workflow approvers on final approval
                    try:
                        from channels.layers import get_channel_layer
                        from asgiref.sync import async_to_sync
                        from notificationapp.models import Notification
                        from django.utils import timezone

                        channel_layer = get_channel_layer()
                        doc_no = None
                        for doc_field in AUTO_CODE_FIELDS_PRIORITY:
                            if hasattr(target_record, doc_field):
                                val = getattr(target_record, doc_field)
                                if is_valid_auto_code(val):
                                    doc_no = str(val).strip()
                                    break
                        if not doc_no:
                            doc_no = f"Document #{approval_request.object_id}"

                        approver_display = user.get_full_name() or getattr(user, 'display_name', None) or user.username
                        subject = f"Approval Completed: {doc_no}"
                        msg = f"{doc_no} has been fully approved by all levels (final approval by {approver_display})."

                        notify_users = set()
                        for user_field in ['created_by', 'user', 'requested_by', 'author']:
                            if hasattr(target_record, user_field):
                                u = getattr(target_record, user_field)
                                if u and hasattr(u, 'id'):
                                    notify_users.add(u)
                                break
                        for r in workflow.recipients.filter(is_active=True).select_related('user'):
                            if r.user:
                                notify_users.add(r.user)

                        tenant_id = getattr(target_record, 'com_key', getattr(target_record, 'tenant_id', None))
                        now_iso = timezone.now().isoformat()
                        for nu in notify_users:
                            db_notif = Notification.objects.create(
                                tenant_id=int(tenant_id) if tenant_id else None,
                                user=nu,
                                title=subject,
                                message=msg,
                                notification_type="APPROVAL_APPROVED"
                            )
                            if channel_layer:
                                async_to_sync(channel_layer.group_send)(
                                    f"user_{nu.id}",
                                    {
                                        "type": "send_notification",
                                        "notification_id": db_notif.id,
                                        "id": db_notif.id,
                                        "title": subject,
                                        "message": msg,
                                        "notification_type": "APPROVAL_APPROVED",
                                        "created_at": now_iso,
                                        "data": {"approval_request_id": approval_request.id, "status": "APPROVED"}
                                    }
                                )
                    except Exception as notify_err:
                        import logging
                        logging.getLogger(__name__).error(f"Failed broadcasting approval completion: {notify_err}")



def _render_secure_approval_page(
    approval_request,
    status_type: str,
    headline: str,
    description: str,
    setup=None,
    allow_interactive_action: bool = False,
    extra_details: dict = None
) -> HttpResponse:
    """
    Renders a responsive, branded HTML page for approvers who click email links in a browser.
    """
    from datetime import datetime
    company_name = (setup.company_name if (setup and setup.company_name) else "Indra ERP")
    base_url = (setup.system_base_url if (setup and setup.system_base_url) else "http://localhost:8000").rstrip('/')
    
    badge_colors = {
        'APPROVED': ('#10b981', '#ecfdf5', '#065f46', 'Approved'),
        'REJECTED': ('#ef4444', '#fef2f2', '#991b1b', 'Rejected'),
        'PENDING': ('#3b82f6', '#eff6ff', '#1e40af', 'Pending Action'),
        'EXPIRED': ('#f59e0b', '#fffbeb', '#92400e', 'Link Expired'),
        'DISABLED': ('#64748b', '#f8fafc', '#334155', 'Disabled'),
        'ERROR': ('#ef4444', '#fef2f2', '#991b1b', 'Error')
    }
    theme_color, bg_color, text_color, badge_label = badge_colors.get(status_type, ('#3b82f6', '#eff6ff', '#1e40af', status_type))

    doc_ref = "N/A"
    workflow_name = "System Workflow"
    step_num = 1
    if approval_request:
        step_num = approval_request.current_step
        workflow_name = approval_request.workflow.workflow_name if approval_request.workflow else "Workflow"
        target_obj = approval_request.content_object
        if target_obj:
            for f in ['e_code', 'q_code', 'so_code', 's_code', 'sh_code', 'document_no', 'doc_no', 'code', 'ref_no', 'id']:
                if hasattr(target_obj, f):
                    val = getattr(target_obj, f)
                    if val:
                        doc_ref = str(val)
                        break
        if doc_ref == "N/A":
            doc_ref = f"Record #{approval_request.object_id}"

    interactive_form_html = ""
    if allow_interactive_action and approval_request and approval_request.status == 'PENDING':
        interactive_form_html = f"""
        <form method="POST" action="/api/approval-request/secure-action/" style="margin-top: 24px; padding-top: 20px; border-top: 1px solid #e2e8f0;">
            <input type="hidden" name="token" value="{approval_request.secure_token}">
            <div style="margin-bottom: 16px; text-align: left;">
                <label style="display: block; font-size: 12px; font-weight: 700; color: #475569; text-transform: uppercase; margin-bottom: 6px; letter-spacing: 0.5px;">Optional Approver Remarks / Comments</label>
                <textarea name="comments" rows="3" placeholder="Enter reason or comments for this decision..." style="width: 100%; box-sizing: border-box; padding: 10px 12px; border: 1px solid #cbd5e1; border-radius: 8px; font-size: 13px; font-family: inherit; resize: vertical;"></textarea>
            </div>
            <div style="display: flex; gap: 12px; justify-content: center; flex-wrap: wrap;">
                <button type="submit" name="action" value="APPROVED" style="background-color: #10b981; color: #ffffff; padding: 12px 30px; border: none; border-radius: 8px; font-weight: 700; font-size: 14px; cursor: pointer; transition: background 0.15s ease;">
                    &check; Confirm Approval
                </button>
                <button type="submit" name="action" value="REJECTED" style="background-color: #ef4444; color: #ffffff; padding: 12px 30px; border: none; border-radius: 8px; font-weight: 700; font-size: 14px; cursor: pointer; transition: background 0.15s ease;">
                    &times; Reject Request
                </button>
            </div>
        </form>
        """

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{headline} - {company_name}</title>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; background-color: #0f172a; margin: 0; padding: 40px 16px; min-height: 100vh; box-sizing: border-box; display: flex; align-items: center; justify-content: center; }}
        .card {{ background: #ffffff; border-radius: 16px; max-width: 560px; width: 100%; box-shadow: 0 20px 40px rgba(0,0,0,0.25); overflow: hidden; text-align: center; }}
        .header {{ background: linear-gradient(135deg, #1e293b, #0f172a); color: #ffffff; padding: 24px 30px; }}
        .body {{ padding: 32px 30px; }}
        .badge {{ display: inline-block; padding: 4px 12px; border-radius: 9999px; font-size: 11px; font-weight: 800; text-transform: uppercase; letter-spacing: 0.7px; background-color: {bg_color}; color: {text_color}; border: 1px solid {theme_color}40; margin-bottom: 12px; }}
        .icon-circle {{ width: 64px; height: 64px; border-radius: 50%; background-color: {bg_color}; color: {theme_color}; display: inline-flex; align-items: center; justify-content: center; font-size: 32px; font-weight: bold; margin-bottom: 16px; }}
        .details-table {{ width: 100%; border-collapse: collapse; margin: 20px 0; font-size: 13px; text-align: left; background: #f8fafc; border-radius: 10px; overflow: hidden; border: 1px solid #e2e8f0; }}
        .details-table td {{ padding: 10px 14px; border-bottom: 1px solid #e2e8f0; }}
        .details-table tr:last-child td {{ border-bottom: none; }}
        .details-label {{ color: #64748b; font-weight: 600; width: 38%; }}
        .details-value {{ color: #0f172a; font-weight: 700; }}
        .btn-portal {{ display: inline-block; margin-top: 18px; padding: 10px 22px; background: #f1f5f9; color: #334155; font-size: 13px; font-weight: 700; text-decoration: none; border-radius: 8px; border: 1px solid #cbd5e1; }}
        .btn-portal:hover {{ background: #e2e8f0; }}
    </style>
</head>
<body>
    <div class="card">
        <div class="header">
            <div style="font-size: 11px; text-transform: uppercase; letter-spacing: 1.5px; opacity: 0.7; margin-bottom: 4px;">Indra ERP Secure Gateway</div>
            <h1 style="margin: 0; font-size: 20px; font-weight: 800;">{company_name}</h1>
        </div>
        <div class="body">
            <div class="icon-circle">
                {'&check;' if status_type == 'APPROVED' else ('&times;' if status_type == 'REJECTED' else ('&#9679;' if status_type == 'PENDING' else '&#33;'))}
            </div>
            <div>
                <span class="badge">{badge_label}</span>
            </div>
            <h2 style="margin: 0 0 8px 0; font-size: 22px; color: #0f172a; font-weight: 800;">{headline}</h2>
            <p style="margin: 0; font-size: 14px; color: #475569; line-height: 1.5;">{description}</p>
            
            <table class="details-table">
                <tr>
                    <td class="details-label">Document Reference</td>
                    <td class="details-value">{doc_ref}</td>
                </tr>
                <tr>
                    <td class="details-label">Workflow Event</td>
                    <td class="details-value">{workflow_name}</td>
                </tr>
                <tr>
                    <td class="details-label">Approval Stage</td>
                    <td class="details-value">Step {step_num}</td>
                </tr>
                <tr>
                    <td class="details-label">Current Status</td>
                    <td class="details-value" style="color: {theme_color};">{badge_label}</td>
                </tr>
            </table>

            {interactive_form_html}

            <div style="margin-top: 24px; text-align: center;">
                <a href="{base_url}" class="btn-portal">&larr; Return to Indra ERP Portal</a>
            </div>
        </div>
        <div style="background: #f8fafc; padding: 14px 24px; border-top: 1px solid #e2e8f0; font-size: 11px; color: #94a3b8;">
            Authenticated via Single-Use Secure Token &bull; {company_name} System Setup Email Authority
        </div>
    </div>
</body>
</html>"""
    return HttpResponse(html, content_type='text/html', status=200 if status_type in ('APPROVED', 'REJECTED', 'PENDING') else 400)


class ApprovalRequestSecureActionAPIView(APIView):
    authentication_classes = []
    permission_classes = []

    @extend_schema(
        parameters=[
            OpenApiParameter(name='token', type=OpenApiTypes.STR, required=True, description="Secure token"),
            OpenApiParameter(name='action', type=OpenApiTypes.STR, required=False, description="APPROVED or REJECTED (optional, if omitted returns details)"),
            OpenApiParameter(name='comments', type=OpenApiTypes.STR, required=False, description="Comments")
        ],
        responses={200: OpenApiTypes.OBJECT},
        description="Action (Approve/Reject) or view a pending approval request via secure UUID token link directly from email."
    )
    def get(self, request, *args, **kwargs):
        token = request.query_params.get('token')
        action = request.query_params.get('action')
        comments = request.query_params.get('comments', '')

        accept_header = request.headers.get('Accept', '') or request.META.get('HTTP_ACCEPT', '')
        is_browser = ('text/html' in accept_header) and not ('application/json' in accept_header and accept_header.index('application/json') < accept_header.index('text/html'))

        from adminapp.models import TblSystemsetup
        setup = TblSystemsetup.objects.first()

        if not token:
            if is_browser:
                return _render_secure_approval_page(None, 'ERROR', 'Invalid Request', 'Missing required secure token parameter.', setup=setup)
            return Response({"Error": "token query parameter is required."}, status=status.HTTP_400_BAD_REQUEST)

        # 1. Fetch approval request
        try:
            approval_request = ApprovalRequest.objects.select_related('workflow').get(secure_token=token)
        except ApprovalRequest.DoesNotExist:
            if is_browser:
                return _render_secure_approval_page(None, 'ERROR', 'Approval Request Not Found', 'The requested approval link is invalid or no longer exists in the system.', setup=setup)
            return Response({"Error": "Approval request not found for the provided token."}, status=status.HTTP_404_NOT_FOUND)

        # 2. Check global setting: Is Email-Based Approval allowed?
        if setup and setup.email_approval_enabled is False:
            msg = "Email-based direct approval has been deactivated in System Setup. Please log into the ERP portal to action this request."
            if is_browser:
                return _render_secure_approval_page(approval_request, 'DISABLED', 'Email Approvals Disabled', msg, setup=setup)
            return Response({"Error": msg}, status=status.HTTP_403_FORBIDDEN)

        # 3. Check Token Expiry
        expiry_days = (setup.approval_token_expiry_days if (setup and setup.approval_token_expiry_days) else 7)
        from django.utils import timezone
        from datetime import timedelta
        if approval_request.created_at and (timezone.now() - approval_request.created_at) > timedelta(days=expiry_days):
            msg = f"This approval link has expired (token validity is configured for {expiry_days} days in System Setup)."
            if is_browser:
                return _render_secure_approval_page(approval_request, 'EXPIRED', 'Approval Link Expired', msg, setup=setup)
            return Response({"Error": msg}, status=status.HTTP_400_BAD_REQUEST)

        # 4. If request is not pending: inform user
        if approval_request.status != 'PENDING':
            msg = f"This approval request was already processed and marked as {approval_request.status}."
            if is_browser:
                return _render_secure_approval_page(approval_request, approval_request.status, f"Already {approval_request.status}", msg, setup=setup)
            return Response({"Error": f"Approval request is not pending (status: {approval_request.status})."}, status=status.HTTP_400_BAD_REQUEST)

        # 5. If no action provided: display interactive review page or JSON data
        if not action:
            if is_browser:
                return _render_secure_approval_page(
                    approval_request,
                    'PENDING',
                    'Pending Approval Review',
                    'Please review the document details below and select your decision.',
                    setup=setup,
                    allow_interactive_action=True
                )
            serializer = ApprovalRequestAdditionalSerializer(approval_request)
            return Response(serializer.data, status=status.HTTP_200_OK)

        # 6. Validate action
        action_upper = action.upper().strip()
        if action_upper not in ('APPROVED', 'REJECTED'):
            if is_browser:
                return _render_secure_approval_page(approval_request, 'ERROR', 'Invalid Action', 'Action must be either APPROVED or REJECTED.', setup=setup)
            return Response({"Error": "action must be either APPROVED or REJECTED."}, status=status.HTTP_400_BAD_REQUEST)

        # 7. Identify approver for current step
        first_approver = approval_request.workflow.recipients.filter(
            step_number=approval_request.current_step,
            is_active=True
        ).first()

        approver_user = first_approver.user if first_approver else None
        if not approver_user:
            msg = f"No configured approver found for workflow '{approval_request.workflow.workflow_name}' at Step {approval_request.current_step}."
            if is_browser:
                return _render_secure_approval_page(approval_request, 'ERROR', 'No Approver Configured', msg, setup=setup)
            return Response({"Error": msg}, status=status.HTTP_400_BAD_REQUEST)

        # 8. Process approval action
        action_view = ApprovalRequestActionAPIView()
        action_view.process_approval_action(approval_request, approver_user, action_upper, comments)

        if is_browser:
            headline = "Approval Successfully Confirmed" if action_upper == 'APPROVED' else "Request Successfully Rejected"
            desc = (
                f"Your decision to {action_upper.lower()} this request has been recorded. "
                f"Document workflow progression and notifications have been updated."
            )
            return _render_secure_approval_page(approval_request, action_upper, headline, desc, setup=setup)

        return Response({"message": f"Approval request successfully {action_upper.lower()} via secure link."}, status=status.HTTP_200_OK)

    def post(self, request, *args, **kwargs):
        token = request.data.get('token') or request.query_params.get('token')
        action = request.data.get('action') or request.query_params.get('action')
        comments = request.data.get('comments', '') or request.query_params.get('comments', '')
        
        request.query_params = request.query_params.copy()
        request.query_params['token'] = token
        request.query_params['action'] = action
        request.query_params['comments'] = comments
        return self.get(request, *args, **kwargs)



# ----------------- Reminder API Views -----------------

from django.contrib.auth import get_user_model
from .models.reminder import Reminder
from .models.reminder_audit import ReminderAuditLog
from .services.reminder_service import ReminderService
from .serializers import (
    ReminderSerializer,
    ReminderCreateSerializer,
    ReminderAuditLogSerializer,
)

User = get_user_model()

class ReminderListCreateAPIView(APIView):
    """
    API View to list scheduled reminders or create a new scheduled reminder.
    """
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(
        summary="List scheduled reminders",
        parameters=[
            OpenApiParameter('status', OpenApiTypes.STR, description="Filter by status (PENDING, DISPATCHED, COMPLETED, CANCELLED, FAILED)"),
            OpenApiParameter('module_name', OpenApiTypes.STR, description="Filter by module_name"),
            OpenApiParameter('target_user_id', OpenApiTypes.INT, description="Filter by target_user_id"),
        ],
        responses={200: ReminderSerializer(many=True)}
    )
    def get(self, request):
        qs = Reminder.objects.select_related('target_user', 'created_by').prefetch_related('audit_logs').all()
        
        status_param = request.query_params.get('status')
        if status_param:
            qs = qs.filter(status=status_param.upper())
            
        module_param = request.query_params.get('module_name')
        if module_param:
            qs = qs.filter(module_name=module_param)
            
        target_user_id = request.query_params.get('target_user_id')
        if target_user_id:
            qs = qs.filter(target_user_id=target_user_id)
        elif not request.user.is_staff:
            qs = qs.filter(target_user=request.user)

        serializer = ReminderSerializer(qs, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    @extend_schema(
        summary="Create a scheduled reminder",
        request=ReminderCreateSerializer,
        responses={201: ReminderSerializer}
    )
    def post(self, request):
        serializer = ReminderCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        target_user = get_object_or_404(User, id=data['target_user_id'])
        
        reminder = ReminderService.create_reminder(
            title=data['title'],
            description=data.get('description', ''),
            scheduled_at=data['scheduled_at'],
            target_user=target_user,
            created_by=request.user,
            module_name=data.get('module_name', 'general'),
            delivery_channel=data.get('delivery_channel', 'ALL'),
            extra_data=data.get('extra_data', {})
        )

        out_serializer = ReminderSerializer(reminder)
        return Response(out_serializer.data, status=status.HTTP_201_CREATED)


class ReminderDetailAPIView(APIView):
    """
    API View to retrieve or update/reschedule a specific reminder.
    """
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(summary="Retrieve reminder details", responses={200: ReminderSerializer})
    def get(self, request, pk):
        reminder = get_object_or_404(Reminder, pk=pk)
        serializer = ReminderSerializer(reminder)
        return Response(serializer.data, status=status.HTTP_200_OK)

    @extend_schema(summary="Update / Reschedule reminder", responses={200: ReminderSerializer})
    def patch(self, request, pk):
        reminder = get_object_or_404(Reminder, pk=pk)
        
        new_scheduled_at = request.data.get('scheduled_at')
        if new_scheduled_at:
            from django.utils.dateparse import parse_datetime
            new_scheduled_at = parse_datetime(new_scheduled_at)

        try:
            updated_reminder = ReminderService.update_reminder(
                reminder_id=reminder.id,
                new_scheduled_at=new_scheduled_at,
                new_title=request.data.get('title'),
                new_description=request.data.get('description'),
                user=request.user
            )
            return Response(ReminderSerializer(updated_reminder).data, status=status.HTTP_200_OK)
        except ValueError as ve:
            return Response({"error": str(ve)}, status=status.HTTP_400_BAD_REQUEST)


class ReminderCancelAPIView(APIView):
    """
    API View to cancel a pending reminder.
    """
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(summary="Cancel a scheduled reminder")
    def post(self, request, pk):
        reason = request.data.get('reason', '')
        success = ReminderService.cancel_reminder(reminder_id=pk, user=request.user, reason=reason)
        if success:
            return Response({"message": f"Reminder #{pk} successfully cancelled."}, status=status.HTTP_200_OK)
        return Response({"error": f"Failed to cancel reminder #{pk}."}, status=status.HTTP_400_BAD_REQUEST)


class ReminderAuditLogAPIView(APIView):
    """
    API View to view audit log trail for a reminder.
    """
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(summary="Fetch audit logs for a reminder", responses={200: ReminderAuditLogSerializer(many=True)})
    def get(self, request, pk):
        logs = ReminderAuditLog.objects.filter(reminder_id=pk).select_related('performed_by').all()
        serializer = ReminderAuditLogSerializer(logs, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)


# =====================================================================
# 10. User Real-Time In-App Notifications
# =====================================================================
from .models.notification import Notification
from .serializers import NotificationModelSerializer

class UserNotificationListAPIView(APIView):
    """
    API View to list recent real-time system notifications for the authenticated user.
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="List user notifications", responses={200: NotificationModelSerializer(many=True)})
    def get(self, request):
        try:
            limit = int(request.query_params.get('limit', 50))
            notifications = Notification.objects.filter(user=request.user).order_by('-created_at')[:limit]
            serializer = NotificationModelSerializer(notifications, many=True)
            unread_count = Notification.objects.filter(user=request.user, is_read=False).count()
            return Response({
                "notifications": serializer.data,
                "unread_count": unread_count
            }, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class NotificationMarkAllReadAPIView(APIView):
    """
    API View to mark all unread notifications as read for the authenticated user.
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Mark all user notifications as read")
    def post(self, request):
        try:
            updated_count = Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
            return Response({"message": f"{updated_count} notifications marked as read.", "unread_count": 0}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class NotificationMarkReadAPIView(APIView):
    """
    API View to mark a specific notification as read.
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Mark a specific notification as read")
    def patch(self, request, pk):
        try:
            notification = get_object_or_404(Notification, pk=pk, user=request.user)
            notification.is_read = True
            notification.save(update_fields=['is_read'])
            unread_count = Notification.objects.filter(user=request.user, is_read=False).count()
            return Response({"message": "Notification marked as read.", "unread_count": unread_count}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class NotificationClearAPIView(APIView):
    """
    API View to delete/clear all notifications for the authenticated user.
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Clear all notifications for user")
    def delete(self, request):
        try:
            Notification.objects.filter(user=request.user).delete()
            return Response({"message": "All notifications cleared.", "unread_count": 0}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class BaseDocumentApprovalStatusAPIView(APIView):
    """
    Shared API view for querying full multi-round approval status (Create, Edit,
    Delete, Reapproval), approver comments, and triggering reapproval or delete approval
    across Agency, Trading, and Store modules.

    Subclasses set `module_label`, `stage_config`, and optionally `schedule_models`
    and `default_stage_type`.
    """

    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    module_label = "Document"
    stage_config = {}
    schedule_models = ()
    default_stage_type = "enquiry"

    @classmethod
    def _resolve_target(cls, stage_type, transaction_id):
        cfg = cls.stage_config.get(stage_type)
        if not cfg:
            return None, None, []

        model = cfg["model"]
        code_fields = cfg.get("code_fields", [])
        ref = str(transaction_id or "").strip()
        if not ref:
            return cfg, None, []

        code_q = Q()
        for field in code_fields:
            code_q |= Q(**{f"{field}__iexact": ref})

        def _find_in_qs(qs):
            if code_q:
                matched = qs.filter(code_q).order_by("id").first()
                if matched:
                    return matched
            if ref.isdigit():
                return qs.filter(pk=int(ref)).first()
            return None

        base_qs = model.objects.exclude(deleted=True) if hasattr(model, "deleted") else model.objects.all()
        record = _find_in_qs(base_qs)
        if not record:
            record = _find_in_qs(model.objects.all())
        if not record:
            return cfg, None, []

        object_ids = [record.pk]
        if cls.schedule_models and isinstance(record, cls.schedule_models) and getattr(record, "sh_code", None):
            sibling_ids = list(
                model.objects.filter(sh_code=record.sh_code).values_list("id", flat=True)
            )
            if sibling_ids:
                object_ids = sibling_ids

        doc_code = ""
        for field in code_fields:
            val = getattr(record, field, None)
            if val:
                doc_code = str(val)
                break

        return cfg, (record, doc_code or str(record.pk)), object_ids

    @staticmethod
    def _get_serializers():
        from .serializers import (
            DocumentApprovalErrorResponseSerializer,
            DocumentApprovalReapprovalRequestSerializer,
            DocumentApprovalStatusResponseSerializer,
        )
        return (
            DocumentApprovalStatusResponseSerializer,
            DocumentApprovalReapprovalRequestSerializer,
            DocumentApprovalErrorResponseSerializer,
        )

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name="type",
                type=OpenApiTypes.STR,
                required=False,
                description="Document stage type key (e.g. enquiry, supplier_offer, customer_offer, order, schedule, shipment). Defaults to 'enquiry'.",
            )
        ],
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT, 404: OpenApiTypes.OBJECT},
        description="Retrieve full approval history (Create, Edit, Delete, Reapproval), approver comments, current status, and active workflows for a document.",
    )
    def get(self, request, transaction_id):
        from notificationapp.services.approval_status_service import get_document_approval_status

        stage_type = (request.query_params.get("type") or self.default_stage_type).strip().lower()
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
            model_cls=cfg["model"],
            object_ids=object_ids,
            primary_record=record,
            stage_type=stage_type,
            document_code=doc_code,
            request_user=request.user,
            event_prefix=cfg.get("event_prefix"),
        )
        return Response(payload, status=status.HTTP_200_OK)

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name="type",
                type=OpenApiTypes.STR,
                required=False,
                description="Document stage type key. Defaults to 'enquiry'.",
            )
        ],
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT, 404: OpenApiTypes.OBJECT},
        description="Trigger a reapproval or delete approval submission for a document and return the updated approval status summary.",
    )
    def post(self, request, transaction_id):
        from notificationapp.services.approval_status_service import (
            get_document_approval_status,
            trigger_approval_for_instance,
        )

        stage_type = (
            request.query_params.get("type")
            or request.data.get("type")
            or self.default_stage_type
        ).strip().lower()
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
        if getattr(record, "deleted", False):
            return Response(
                {"success": False, "message": "Cannot request approval for an already deleted record."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        action_type = str(request.data.get("action") or "reapproval").strip().lower()
        comments = str(request.data.get("comments") or "").strip()

        event_code = None
        if action_type == "delete_approval":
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
            model_cls=cfg["model"],
            object_ids=object_ids,
            primary_record=record,
            stage_type=stage_type,
            document_code=doc_code,
            request_user=request.user,
            event_prefix=cfg.get("event_prefix"),
        )
        payload["message"] = (
            "Delete request submitted for approval."
            if action_type == "delete_approval"
            else "Reapproval request submitted successfully."
        )
        return Response(payload, status=status.HTTP_200_OK)



