from rest_framework.views import APIView
from rest_framework.generics import ListAPIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework.renderers import JSONRenderer
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes
from django.shortcuts import get_object_or_404
from django.http import HttpResponse
from django.db.models import Q
from django.core.cache import cache
from django.utils import timezone
import csv
from . import models as app_models
from . import serializers as app_serializers
from mediaapp.models import MediaAsset
from mediaapp.serializers import MediaListSerializer


def safe_invalidate_cache(patterns=None):
    """
    Safely invalidates Redis cache keys matching pattern(s), or clears cache if no pattern is specified.
    Catches and suppresses exceptions so Redis errors never cause HTTP 500 errors during CRUD operations.
    """
    try:
        if patterns:
            if isinstance(patterns, str):
                patterns = [patterns]
            if hasattr(cache, 'delete_pattern'):
                for pattern in patterns:
                    clean = pattern.lstrip("*:").lstrip("*")
                    cache.delete_pattern(f"*{clean}")
            else:
                cache.clear()
        else:
            cache.clear()
    except Exception:
        pass



#===================TblMasterUom Model API's===============================#
class TblMasterUomCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated] 

    def _invalidate_cache(self):
        cache.clear()

    @extend_schema(request=app_serializers.TblMasterUomSerializer, responses={201: app_serializers.TblMasterUomSerializer})
    def post(self, request, *args, **kwargs):
        serializer = app_serializers.TblMasterUomSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            self._invalidate_cache()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=False, description="ID of the item")],
        responses={200: app_serializers.TblMasterUomSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            if id:
                module = get_object_or_404(app_models.TblMasterUom, pk=id)
                serializer = app_serializers.TblMasterUomSerializer(module)
                return Response(serializer.data)
            else:
                modules = list(app_models.TblMasterUom.objects.all().order_by('-id')[:1000])
                serializer = app_serializers.TblMasterUomSerializer(modules, many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblMasterUomSerializer, responses={200: app_serializers.TblMasterUomSerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblMasterUom, pk=id)
            serializer = app_serializers.TblMasterUomSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                self._invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblMasterUomSerializer, responses={200: app_serializers.TblMasterUomSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblMasterUom, pk=id)
            serializer = app_serializers.TblMasterUomSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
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
            module = get_object_or_404(app_models.TblMasterUom, pk=id)
            module.delete()
            self._invalidate_cache()
            return Response({"message": "Deleted successfully"}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class TblMasterUomAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblMasterUom.objects.select_related('created_by', 'last_updated_by', 'deleted_by').all().order_by('-id')
    serializer_class = app_serializers.TblMasterUomAdditionalSerializer

    @extend_schema(
        responses={200: app_serializers.TblMasterUomAdditionalSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            page = request.query_params.get('page', '1')
            cache_key = f"tblmasteruom_additional_page_{page}"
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

class TblMasterUomSearch(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblMasterUom.objects.all()
    serializer_class = app_serializers.TblMasterUomSerializer
    serializer_class = app_serializers.TblMasterUomSerializer
    queryset = app_models.TblMasterUom.objects.all()
    serializer_class = app_serializers.TblMasterUomSerializer
    @extend_schema(
        parameters=[OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False)],
        responses={200: app_serializers.TblMasterUomSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = data.get('search', '')
            cache_key = f"tblmasteruom_search_{search}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            module = list(app_models.TblMasterUom.objects.filter(Q(uom_name__icontains=search) | Q(machine_name__icontains=search) | Q(ipaddress__icontains=search)).order_by('-id')[:1000])
            serialize = app_serializers.TblMasterUomSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblMasterUomFilter(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblMasterUom.objects.all()
    serializer_class = app_serializers.TblMasterUomSerializer
    serializer_class = app_serializers.TblMasterUomSerializer
    queryset = app_models.TblMasterUom.objects.all()
    serializer_class = app_serializers.TblMasterUomSerializer
    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False)
        ],
        responses={200: app_serializers.TblMasterUomSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            from_val = data.get('from', '')
            to_val = data.get('to', '')
            cache_key = f"tblmasteruom_filter_{from_val}_{to_val}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblMasterUom.objects.all().order_by('-id')
            if from_val and to_val: qs = qs.filter(Q(created_date__range=[from_val, to_val]))
            module = list(qs[:1000])
            serialize = app_serializers.TblMasterUomSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)


#===================TblSalesOrganization Model API's===============================#
class TblSalesOrganizationCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated] 

    def _invalidate_cache(self):
        cache.clear()

    @extend_schema(request=app_serializers.TblSalesOrganizationSerializer, responses={201: app_serializers.TblSalesOrganizationSerializer})
    def post(self, request, *args, **kwargs):
        serializer = app_serializers.TblSalesOrganizationSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            self._invalidate_cache()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=False, description="ID of the item")],
        responses={200: app_serializers.TblSalesOrganizationSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            if id:
                module = get_object_or_404(app_models.TblSalesOrganization.objects.select_related('created_by', 'last_updated_by', 'deleted_by'), pk=id)
                serializer = app_serializers.TblSalesOrganizationSerializer(module)
                return Response(serializer.data)
            else:
                modules = list(app_models.TblSalesOrganization.objects.select_related('created_by', 'last_updated_by', 'deleted_by').all().order_by('-id')[:1000])
                serializer = app_serializers.TblSalesOrganizationSerializer(modules, many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblSalesOrganizationSerializer, responses={200: app_serializers.TblSalesOrganizationSerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id')
            payload = request.data.get('data', request.data)
            module = get_object_or_404(app_models.TblSalesOrganization, pk=id)
            serializer = app_serializers.TblSalesOrganizationSerializer(instance=module, data=payload, partial=True)
            if serializer.is_valid():
                serializer.save()
                self._invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblSalesOrganizationSerializer, responses={200: app_serializers.TblSalesOrganizationSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            id = request.data.get('id')
            payload = request.data.get('data', request.data)
            module = get_object_or_404(app_models.TblSalesOrganization, pk=id)
            serializer = app_serializers.TblSalesOrganizationSerializer(instance=module, data=payload, partial=True)
            if serializer.is_valid():
                serializer.save()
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
            module = get_object_or_404(app_models.TblSalesOrganization, pk=id)
            module.delete()
            self._invalidate_cache()
            return Response({"message": "Deleted successfully"}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class TblSalesOrganizationAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblSalesOrganization.objects.select_related('created_by', 'last_updated_by', 'deleted_by').all().order_by('-id')
    serializer_class = app_serializers.TblSalesOrganizationAdditionalSerializer

    @extend_schema(
        responses={200: app_serializers.TblSalesOrganizationAdditionalSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            page = request.query_params.get('page', '1')
            cache_key = f"tblsalesorganization_additional_page_{page}"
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

class TblSalesOrganizationNameDropdown(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(name='user_id', description='Filter by User ID', required=False, type=str),
            OpenApiParameter(name='user_module', description='Filter by User Module', required=False, type=str),
        ],
        responses={200: OpenApiTypes.OBJECT}
    )
    def get(self, request, *args, **kwargs):
        try:
            user_id = request.query_params.get('user_id')
            user_module = request.query_params.get('user_module')
            
            queryset = app_models.TblSalesOrganization.objects.all().order_by('-id')
            
            if user_module:
                org_type_ids = []
                for ot in user_module.split(','):
                    ot = ot.strip().lower()
                    if 'agency' in ot:
                        org_type_ids.append(1)
                    elif 'trade' in ot or 'trading' in ot:
                        org_type_ids.append(2)
                    elif 'store' in ot:
                        org_type_ids.append(3)
                    elif ot.isdigit():
                        org_type_ids.append(int(ot))
                if org_type_ids:
                    queryset = queryset.filter(org_type__in=org_type_ids)
                
            org_list = []
            for org in queryset:
                if user_id:
                    if org.org_employee_ids:
                        emp_ids = [emp.strip() for emp in str(org.org_employee_ids).split(',') if emp.strip()]
                        if str(user_id) in emp_ids:
                            org_list.append({"id": org.id, "org_name": org.org_name})
                else:
                    org_list.append({"id": org.id, "org_name": org.org_name})

            return Response(org_list, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
            
class TblSalesOrganizationSearch(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblSalesOrganization.objects.all()
    serializer_class = app_serializers.TblSalesOrganizationSerializer
    serializer_class = app_serializers.TblSalesOrganizationSerializer
    queryset = app_models.TblSalesOrganization.objects.all()
    serializer_class = app_serializers.TblSalesOrganizationSerializer
    @extend_schema(
        parameters=[OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False)],
        responses={200: app_serializers.TblSalesOrganizationSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = data.get('search', '')
            cache_key = f"tblsalesorganization_search_{search}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            module = list(app_models.TblSalesOrganization.objects.filter(Q(org_code__icontains=search) | Q(org_name__icontains=search) | Q(org_employee_ids__icontains=search)).order_by('-id')[:1000])
            serialize = app_serializers.TblSalesOrganizationSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblSalesOrganizationFilter(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblSalesOrganization.objects.all()
    serializer_class = app_serializers.TblSalesOrganizationSerializer
    serializer_class = app_serializers.TblSalesOrganizationSerializer
    queryset = app_models.TblSalesOrganization.objects.all()
    serializer_class = app_serializers.TblSalesOrganizationSerializer
    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False)
        ],
        responses={200: app_serializers.TblSalesOrganizationSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            from_val = data.get('from', '')
            to_val = data.get('to', '')
            cache_key = f"tblsalesorganization_filter_{from_val}_{to_val}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblSalesOrganization.objects.all().order_by('-id')
            if from_val and to_val: qs = qs.filter(Q(created_date__range=[from_val, to_val]))
            module = list(qs[:1000])
            serialize = app_serializers.TblSalesOrganizationSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

#===================TblSalesTarget Model API's===============================#
class TblSalesTargetCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated] 

    def _invalidate_cache(self):
        cache.clear()

    @extend_schema(request=app_serializers.TblSalesTargetSerializer, responses={201: app_serializers.TblSalesTargetSerializer})
    def post(self, request, *args, **kwargs):
        serializer = app_serializers.TblSalesTargetSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            self._invalidate_cache()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=False, description="ID of the item")],
        responses={200: app_serializers.TblSalesTargetSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            if id:
                module = get_object_or_404(app_models.TblSalesTarget, pk=id)
                serializer = app_serializers.TblSalesTargetSerializer(module)
                return Response(serializer.data)
            else:
                modules = list(app_models.TblSalesTarget.objects.all().order_by('-id')[:1000])
                serializer = app_serializers.TblSalesTargetSerializer(modules, many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblSalesTargetSerializer, responses={200: app_serializers.TblSalesTargetSerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblSalesTarget, pk=id)
            serializer = app_serializers.TblSalesTargetSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                self._invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblSalesTargetSerializer, responses={200: app_serializers.TblSalesTargetSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblSalesTarget, pk=id)
            serializer = app_serializers.TblSalesTargetSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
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
            module = get_object_or_404(app_models.TblSalesTarget, pk=id)
            module.delete()
            self._invalidate_cache()
            return Response({"message": "Deleted successfully"}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class TblSalesTargetAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblSalesTarget.objects.select_related('created_by', 'last_updated_by', 'deleted_by').all().order_by('-id')
    serializer_class = app_serializers.TblSalesTargetAdditionalSerializer

    @extend_schema(
        responses={200: app_serializers.TblSalesTargetAdditionalSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            page = request.query_params.get('page', '1')
            cache_key = f"tblsalestarget_additional_page_{page}"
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

class TblSalesTargetSearch(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblSalesTarget.objects.all()
    serializer_class = app_serializers.TblSalesTargetSerializer
    serializer_class = app_serializers.TblSalesTargetSerializer
    queryset = app_models.TblSalesTarget.objects.all()
    serializer_class = app_serializers.TblSalesTargetSerializer
    @extend_schema(
        parameters=[OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False)],
        responses={200: app_serializers.TblSalesTargetSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = data.get('search', '')
            cache_key = f"tblsalestarget_search_{search}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            module = list(app_models.TblSalesTarget.objects.filter(Q(financial_year__icontains=search)).order_by('-id')[:1000])
            serialize = app_serializers.TblSalesTargetSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblSalesTargetFilter(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblSalesTarget.objects.all()
    serializer_class = app_serializers.TblSalesTargetSerializer
    serializer_class = app_serializers.TblSalesTargetSerializer
    queryset = app_models.TblSalesTarget.objects.all()
    serializer_class = app_serializers.TblSalesTargetSerializer
    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False)
        ],
        responses={200: app_serializers.TblSalesTargetSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            from_val = data.get('from', '')
            to_val = data.get('to', '')
            cache_key = f"tblsalestarget_filter_{from_val}_{to_val}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblSalesTarget.objects.all().order_by('-id')
            if from_val and to_val: qs = qs.filter(Q(created_date__range=[from_val, to_val]))
            module = list(qs[:1000])
            serialize = app_serializers.TblSalesTargetSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

#===================TblMasterCompanydetails Model API's===============================#
class TblMasterCompanydetailsCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated] 

    def _invalidate_cache(self):
        cache.clear()

    @extend_schema(request=app_serializers.TblMasterCompanydetailsSerializer, responses={201: app_serializers.TblMasterCompanydetailsSerializer})
    def post(self, request, *args, **kwargs):
        serializer = app_serializers.TblMasterCompanydetailsSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            self._invalidate_cache()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=False, description="ID of the item")],
        responses={200: app_serializers.TblMasterCompanydetailsSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            if id:
                module = get_object_or_404(app_models.TblMasterCompanydetails, pk=id)
                serializer = app_serializers.TblMasterCompanydetailsSerializer(module)
                return Response(serializer.data)
            else:
                modules = list(app_models.TblMasterCompanydetails.objects.all().order_by('-id')[:1000])
                serializer = app_serializers.TblMasterCompanydetailsSerializer(modules, many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblMasterCompanydetailsSerializer, responses={200: app_serializers.TblMasterCompanydetailsSerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblMasterCompanydetails, pk=id)
            serializer = app_serializers.TblMasterCompanydetailsSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                self._invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblMasterCompanydetailsSerializer, responses={200: app_serializers.TblMasterCompanydetailsSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblMasterCompanydetails, pk=id)
            serializer = app_serializers.TblMasterCompanydetailsSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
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
            module = get_object_or_404(app_models.TblMasterCompanydetails, pk=id)
            module.delete()
            self._invalidate_cache()
            return Response({"message": "Deleted successfully"}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class TblMasterCompanydetailsAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblMasterCompanydetails.objects.select_related('created_by', 'last_updated_by', 'deleted_by').all().order_by('-id')
    serializer_class = app_serializers.TblMasterCompanydetailsAdditionalSerializer

    @extend_schema(
        parameters=[
            OpenApiParameter(name='page', type=OpenApiTypes.STR, required=False, description="Page number for pagination"),
            OpenApiParameter(name='cust_supp', type=OpenApiTypes.STR, required=False, description="Filter by account type: 0=Customer, 1=Supplier, 2=Both"),
        ],
        responses={200: app_serializers.TblMasterCompanydetailsAdditionalSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            page = request.query_params.get('page', '1')
            page_size = request.query_params.get('page_size', '10')
            cust_supp = str(request.query_params.get('cust_supp', '') or '').strip()
            cache_key = f"tblmastercompanydetails_additional_page_{page}_ps_{page_size}_type_{cust_supp or 'all'}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            queryset = self.get_queryset()
            if cust_supp in ('0', '1', '2'):
                queryset = queryset.filter(cust_supp=int(cust_supp))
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

class TblMasterCompanydetailsSearch(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblMasterCompanydetails.objects.all()
    serializer_class = app_serializers.TblMasterCompanydetailsSerializer
    serializer_class = app_serializers.TblMasterCompanydetailsSerializer
    queryset = app_models.TblMasterCompanydetails.objects.all()
    serializer_class = app_serializers.TblMasterCompanydetailsSerializer
    @extend_schema(
        parameters=[
            OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='cust_supp', type=OpenApiTypes.STR, required=False, description="Filter by account type: 0=Customer, 1=Supplier, 2=Both"),
            OpenApiParameter(name='page', type=OpenApiTypes.STR, required=False),
        ],
        responses={200: app_serializers.TblMasterCompanydetailsSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = data.get('search', '')
            cust_supp = str(data.get('cust_supp', '') or '').strip()
            page = data.get('page', '1')
            page_size = data.get('page_size', '10')
            cache_key = f"tblmastercompanydetails_search_{search}_type_{cust_supp or 'all'}_page_{page}_ps_{page_size}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblMasterCompanydetails.objects.filter(
                Q(com_name__icontains=search)
                | Q(com_displayname__icontains=search)
                | Q(com_code__icontains=search)
                | Q(com_email__icontains=search)
                | Q(com_street__icontains=search)
            ).order_by('-id')
            if cust_supp in ('0', '1', '2'):
                qs = qs.filter(cust_supp=int(cust_supp))

            paginated_qs = self.paginate_queryset(qs)
            if paginated_qs is not None:
                serialize = app_serializers.TblMasterCompanydetailsSerializer(paginated_qs, many=True)
                response = self.get_paginated_response(serialize.data)
                output = JSONRenderer().render(response.data)
                cache.set(cache_key, output, 3600)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)

            module = list(qs[:1000])
            serialize = app_serializers.TblMasterCompanydetailsSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblMasterCompanydetailsFilter(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblMasterCompanydetails.objects.all()
    serializer_class = app_serializers.TblMasterCompanydetailsSerializer
    serializer_class = app_serializers.TblMasterCompanydetailsSerializer
    queryset = app_models.TblMasterCompanydetails.objects.all()
    serializer_class = app_serializers.TblMasterCompanydetailsSerializer
    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False)
        ],
        responses={200: app_serializers.TblMasterCompanydetailsSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            from_val = data.get('from', '')
            to_val = data.get('to', '')
            cust_supp = str(data.get('cust_supp', '') or '').strip()
            cache_key = f"tblmastercompanydetails_filter_{from_val}_{to_val}_type_{cust_supp or 'all'}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblMasterCompanydetails.objects.all().order_by('-id')
            if from_val and to_val: qs = qs.filter(Q(created_date__range=[from_val, to_val]))
            if cust_supp in ('0', '1', '2'):
                qs = qs.filter(cust_supp=int(cust_supp))
            module = list(qs[:1000])
            serialize = app_serializers.TblMasterCompanydetailsSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)


#===================TblMasterCompanydetails Export CSV API===============================#
class TblMasterCompanydetailsExport(APIView):
    """
    Exports TblMasterCompanydetails as CSV format with UTF-8 BOM.
    Excludes internal fields like machine_name, ipaddress.
    Supports query parameters and POST body for filtering:
      - search: filters com_name, com_displayname, com_code, tax_no, com_email
      - cust_supp / type: filter by account type (0=Customer, 1=Supplier, 2=Customer & Supplier)
      - country: filter by com_country
      - from / to / from_date / to_date: filter by created_date
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False, description="Search term to filter export"),
            OpenApiParameter(name='cust_supp', type=OpenApiTypes.STR, required=False, description="Filter by account type: 0=Customer, 1=Supplier, 2=Customer & Supplier"),
            OpenApiParameter(name='country', type=OpenApiTypes.STR, required=False, description="Filter by country"),
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False, description="Start date (YYYY-MM-DD)"),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False, description="End date (YYYY-MM-DD)"),
        ],
        responses={200: OpenApiTypes.BINARY},
        description="Exports company details/accounts as CSV file with UTF-8 BOM."
    )
    def get(self, request, *args, **kwargs):
        return self._export_csv(request)

    def post(self, request, *args, **kwargs):
        return self._export_csv(request)

    def _export(self, request):
        return self._export_csv(request)

    def _export_csv(self, request):
        try:
            data = request.data if request.method == 'POST' else request.query_params
            search = str(data.get('search', '') or '').strip()

            qs = app_models.TblMasterCompanydetails.objects.filter(
                Q(deleted=False) | Q(deleted__isnull=True)
            )

            if search:
                qs = qs.filter(
                    Q(com_code__icontains=search) |
                    Q(com_name__icontains=search) |
                    Q(com_displayname__icontains=search) |
                    Q(tax_no__icontains=search) |
                    Q(com_email__icontains=search) |
                    Q(com_city__icontains=search) |
                    Q(com_country__icontains=search)
                )

            cust_supp_val = data.get('cust_supp') or data.get('type')
            if cust_supp_val is not None and str(cust_supp_val).lower() not in ['all', 'none', '']:
                s_cs = str(cust_supp_val).strip().lower()
                if s_cs in ['0', 'customer']:
                    qs = qs.filter(cust_supp=0)
                elif s_cs in ['1', 'supplier']:
                    qs = qs.filter(cust_supp=1)
                elif s_cs in ['2', 'customer & supplier', 'customer and supplier', 'both']:
                    qs = qs.filter(cust_supp=2)
                elif s_cs.isdigit():
                    qs = qs.filter(cust_supp=int(s_cs))

            country_val = data.get('country')
            if country_val:
                qs = qs.filter(com_country__icontains=str(country_val).strip())

            from_val = data.get('from') or data.get('from_date') or data.get('start_date')
            to_val = data.get('to') or data.get('to_date') or data.get('end_date')
            if from_val:
                qs = qs.filter(created_date__gte=from_val)
            if to_val:
                qs = qs.filter(created_date__lte=to_val)

            qs = qs.order_by('-id')

            response = HttpResponse(content_type='text/csv; charset=utf-8')
            filename = f"companies_{timezone.now().strftime('%Y%m%d_%H%M%S')}.csv"
            response['Content-Disposition'] = f'attachment; filename="{filename}"'
            response['Access-Control-Expose-Headers'] = 'Content-Disposition'

            # UTF-8 BOM
            response.write('\ufeff')

            writer = csv.writer(response, quoting=csv.QUOTE_MINIMAL, lineterminator='\r\n')
            writer.writerow([
                "Company Code",
                "Company Name",
                "Display Name",
                "Account Type",
                "Tax No",
                "UST ID",
                "Email",
                "Phone",
                "Mobile",
                "Fax",
                "Website",
                "Street",
                "City",
                "State",
                "Zip Code",
                "Country",
                "Credit Days",
                "Remarks",
                "Created Date",
            ])

            for com in qs.iterator(chunk_size=1000):
                account_type = "Other"
                if com.cust_supp == 0:
                    account_type = "Customer"
                elif com.cust_supp == 1:
                    account_type = "Supplier"
                elif com.cust_supp == 2:
                    account_type = "Customer & Supplier"

                writer.writerow([
                    com.com_code or "-",
                    com.com_name or "-",
                    com.com_displayname or com.com_name or "-",
                    account_type,
                    com.tax_no or "-",
                    com.com_ustid or "-",
                    com.com_email or "-",
                    com.com_phone or "-",
                    com.com_mobile or "-",
                    com.com_fax or "-",
                    com.com_web or "-",
                    com.com_street or "",
                    com.com_city or "",
                    com.com_state or "",
                    com.com_zip or "",
                    com.com_country or "",
                    str(com.com_credit_days) if com.com_credit_days is not None else "-",
                    com.com_remarks or "",
                    com.created_date.strftime("%Y-%m-%d %H:%M:%S") if com.created_date else "-",
                ])

            return response
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

#===================TblMasterCompanycontacts Model API's===============================#
class TblMasterCompanycontactsCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated] 

    def _invalidate_cache(self):
        cache.clear()

    @extend_schema(request=app_serializers.TblMasterCompanycontactsSerializer, responses={201: app_serializers.TblMasterCompanycontactsSerializer})
    def post(self, request, *args, **kwargs):
        serializer = app_serializers.TblMasterCompanycontactsSerializer(data=request.data)
        if serializer.is_valid():
            x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
            ip = x_forwarded_for.split(',')[0].strip() if x_forwarded_for else request.META.get('REMOTE_ADDR')
            serializer.save(
                created_by=request.user if request.user.is_authenticated else None,
                created_date=timezone.now(),
                ipaddress=ip or serializer.validated_data.get('ipaddress')
            )
            self._invalidate_cache()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[
            OpenApiParameter(name='id', type=OpenApiTypes.STR, required=False, description="ID of the item"),
            OpenApiParameter(name='com', type=OpenApiTypes.STR, required=False, description="Company details ID to filter by")
        ],
        responses={200: app_serializers.TblMasterCompanycontactsSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            com = request.query_params.get('com')
            if id:
                module = get_object_or_404(app_models.TblMasterCompanycontacts, pk=id)
                serializer = app_serializers.TblMasterCompanycontactsSerializer(module)
                return Response(serializer.data)
            elif com:
                modules = list(app_models.TblMasterCompanycontacts.objects.filter(com_id=com).order_by('-id'))
                serializer = app_serializers.TblMasterCompanycontactsSerializer(modules, many=True)
                return Response(serializer.data)
            else:
                modules = list(app_models.TblMasterCompanycontacts.objects.all().order_by('-id')[:1000])
                serializer = app_serializers.TblMasterCompanycontactsSerializer(modules, many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblMasterCompanycontactsSerializer, responses={200: app_serializers.TblMasterCompanycontactsSerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblMasterCompanycontacts, pk=id)
            serializer = app_serializers.TblMasterCompanycontactsSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save(
                    last_updated_by=request.user if request.user.is_authenticated else None,
                    last_updated_date=timezone.now()
                )
                self._invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblMasterCompanycontactsSerializer, responses={200: app_serializers.TblMasterCompanycontactsSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblMasterCompanycontacts, pk=id)
            serializer = app_serializers.TblMasterCompanycontactsSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save(
                    last_updated_by=request.user if request.user.is_authenticated else None,
                    last_updated_date=timezone.now()
                )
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
            module = get_object_or_404(app_models.TblMasterCompanycontacts, pk=id)
            module.delete()
            self._invalidate_cache()
            return Response({"message": "Deleted successfully"}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class TblMasterCompanycontactsAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblMasterCompanycontacts.objects.select_related('com', 'created_by', 'last_updated_by', 'deleted_by').all().order_by('-id')
    serializer_class = app_serializers.TblMasterCompanycontactsAdditionalSerializer

    @extend_schema(
        responses={200: app_serializers.TblMasterCompanycontactsAdditionalSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            page = request.query_params.get('page', '1')
            cache_key = f"tblmastercompanycontacts_additional_page_{page}"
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

class TblMasterCompanycontactsSearch(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblMasterCompanycontacts.objects.select_related('com', 'created_by').all()
    serializer_class = app_serializers.TblMasterCompanycontactsAdditionalSerializer

    @extend_schema(
        parameters=[OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False)],
        responses={200: app_serializers.TblMasterCompanycontactsAdditionalSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = data.get('search', '').strip()
            cache_key = f"tblmastercompanycontacts_search_{search}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblMasterCompanycontacts.objects.filter(deleted=False).select_related('com', 'created_by')
            if search:
                qs = qs.filter(
                    Q(title__icontains=search) |
                    Q(first_name__icontains=search) |
                    Q(last_name__icontains=search) |
                    Q(email__icontains=search) |
                    Q(job_title__icontains=search) |
                    Q(phone__icontains=search) |
                    Q(mobile__icontains=search) |
                    Q(com__com_name__icontains=search) |
                    Q(com__com_displayname__icontains=search)
                )
            module = list(qs.order_by('-id')[:1000])
            serialize = app_serializers.TblMasterCompanycontactsAdditionalSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblMasterCompanycontactsFilter(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblMasterCompanycontacts.objects.select_related('com').all()
    serializer_class = app_serializers.TblMasterCompanycontactsSerializer

    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False, description="Start date (created_date)"),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False, description="End date (created_date)"),
            OpenApiParameter(name='com_id', type=OpenApiTypes.STR, required=False, description="Comma-separated company IDs"),
            OpenApiParameter(name='com_ids', type=OpenApiTypes.STR, required=False, description="Comma-separated company IDs"),
            OpenApiParameter(name='first_name', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='last_name', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='job_title', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='phone', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='mobile', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='email', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='com_key', type=OpenApiTypes.STR, required=False),
        ],
        responses={200: app_serializers.TblMasterCompanycontactsSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            from_val = data.get('from', '')
            to_val = data.get('to', '')
            com_ids = data.get('com_ids', '') or data.get('com_id', '')
            first_name = data.get('first_name', '')
            last_name = data.get('last_name', '')
            job_title = data.get('job_title', '')
            phone = data.get('phone', '')
            mobile = data.get('mobile', '')
            email = data.get('email', '')
            com_key_val = data.get('com_key', '')

            import hashlib
            query_hash = hashlib.md5(str(dict(data)).encode()).hexdigest()
            cache_key = f"tblmastercompanycontacts_filter_{query_hash}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblMasterCompanycontacts.objects.select_related('com').all().order_by('-id')
            if from_val and to_val: 
                qs = qs.filter(created_date__range=[from_val, to_val])
            elif from_val:
                qs = qs.filter(created_date__gte=from_val)
            elif to_val:
                qs = qs.filter(created_date__lte=to_val)

            if com_ids:
                com_id_list = [int(x.strip()) for x in com_ids.split(',') if x.strip().isdigit()]
                if com_id_list:
                    qs = qs.filter(com_id__in=com_id_list)

            if first_name:
                qs = qs.filter(first_name__icontains=first_name)
            if last_name:
                qs = qs.filter(last_name__icontains=last_name)
            if job_title:
                qs = qs.filter(job_title__icontains=job_title)
            if phone:
                qs = qs.filter(Q(phone__icontains=phone) | Q(mobile__icontains=phone))
            if mobile:
                qs = qs.filter(mobile__icontains=mobile)
            if email:
                qs = qs.filter(email__icontains=email)
            if com_key_val:
                qs = qs.filter(com_key=com_key_val)

            module = list(qs[:1000])
            serialize = app_serializers.TblMasterCompanycontactsSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

#===================TblMasterCompanycontacts KPI API===============================#
class TblMasterCompanycontactsKPI(APIView):
    """
    KPI summary for TblMasterCompanycontacts.
    Returns:
      - total_contacts       : Total active contacts (deleted != True)
      - linked_companies     : Unique business companies linked to contacts
      - customer_contacts    : Contacts affiliated with customer accounts (cust_supp in [0, 2])
      - supplier_contacts    : Contacts affiliated with supplier accounts (cust_supp in [1, 2])
    Optional query params:
      - com_id   : Filter KPIs for a specific company ID
      - from     : Start date filter on created_date (YYYY-MM-DD)
      - to       : End date filter on created_date (YYYY-MM-DD)
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(name='com_id', type=OpenApiTypes.INT, required=False, description="Filter KPIs by company ID"),
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False, description="Start date filter on created_date (YYYY-MM-DD)"),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False, description="End date filter on created_date (YYYY-MM-DD)"),
        ],
        responses={200: OpenApiTypes.OBJECT},
        description="Returns KPI metrics for TblMasterCompanycontacts: total contacts, linked companies, customer contacts, and supplier contacts."
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            com_id = data.get('com_id', '')
            from_val = data.get('from', '')
            to_val = data.get('to', '')

            qs = app_models.TblMasterCompanycontacts.objects.filter(
                Q(deleted=False) | Q(deleted__isnull=True)
            )

            if com_id and str(com_id).isdigit():
                qs = qs.filter(com_id=int(com_id))

            if from_val and to_val:
                qs = qs.filter(created_date__range=[from_val, to_val])
            elif from_val:
                qs = qs.filter(created_date__gte=from_val)
            elif to_val:
                qs = qs.filter(created_date__lte=to_val)

            total_contacts = qs.count()
            linked_companies = qs.filter(com__isnull=False).values('com_id').distinct().count()
            customer_contacts = qs.filter(com__cust_supp__in=[0, 2]).count()
            supplier_contacts = qs.filter(com__cust_supp__in=[1, 2]).count()

            return Response({
                'total_contacts': total_contacts,
                'linked_companies': linked_companies,
                'customer_contacts': customer_contacts,
                'supplier_contacts': supplier_contacts,
            }, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


#===================TblMasterCompanycontacts Export CSV API===============================#
class TblMasterCompanycontactsExport(APIView):
    """
    Exports TblMasterCompanycontacts as CSV format with UTF-8 BOM.
    Excludes machine_name and ipaddress.
    Accepts search, company ID, and date range query parameters or POST body.
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False, description="Search term to filter export"),
            OpenApiParameter(name='com', type=OpenApiTypes.STR, required=False, description="Filter by company ID"),
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False, description="Start date (YYYY-MM-DD)"),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False, description="End date (YYYY-MM-DD)"),
        ],
        responses={200: OpenApiTypes.BINARY},
        description="Exports active contacts as CSV file without machine_name or ipaddress."
    )
    def get(self, request, *args, **kwargs):
        return self._export_csv(request)

    def post(self, request, *args, **kwargs):
        return self._export_csv(request)

    def _export(self, request):
        return self._export_csv(request)

    def _export_csv(self, request):
        try:
            data = request.data if request.method == 'POST' else request.query_params
            search = str(data.get('search', '') or '').strip()

            qs = app_models.TblMasterCompanycontacts.objects.select_related('com').filter(
                Q(deleted=False) | Q(deleted__isnull=True)
            )

            if search:
                qs = qs.filter(
                    Q(first_name__icontains=search) |
                    Q(last_name__icontains=search) |
                    Q(job_title__icontains=search) |
                    Q(email__icontains=search) |
                    Q(phone__icontains=search) |
                    Q(mobile__icontains=search) |
                    Q(fax__icontains=search) |
                    Q(remarks__icontains=search) |
                    Q(com__com_name__icontains=search) |
                    Q(com__com_displayname__icontains=search)
                )

            com_val = data.get('com') or data.get('com_id') or data.get('company_id')
            if com_val and str(com_val).strip().isdigit():
                qs = qs.filter(com_id=int(com_val))

            from_val = data.get('from') or data.get('from_date') or data.get('start_date')
            to_val = data.get('to') or data.get('to_date') or data.get('end_date')
            if from_val:
                qs = qs.filter(created_date__gte=from_val)
            if to_val:
                qs = qs.filter(created_date__lte=to_val)

            qs = qs.order_by('-id')

            response = HttpResponse(content_type='text/csv; charset=utf-8')
            filename = f"contacts_{timezone.now().strftime('%Y%m%d_%H%M%S')}.csv"
            response['Content-Disposition'] = f'attachment; filename="{filename}"'
            response['Access-Control-Expose-Headers'] = 'Content-Disposition'

            # Write UTF-8 BOM for Microsoft Excel compatibility
            response.write('\ufeff')

            writer = csv.writer(response, quoting=csv.QUOTE_MINIMAL, lineterminator='\r\n')
            writer.writerow([
                "Title",
                "First Name",
                "Last Name",
                "Full Name",
                "Job Title",
                "Company Name",
                "Company Code",
                "Account Type",
                "Email",
                "Phone",
                "Mobile",
                "Fax",
                "Remarks",
                "Created Date",
            ])

            for contact in qs.iterator(chunk_size=1000):
                title_val = contact.title or ""
                if title_val == "0":
                    title_val = "Mr."
                elif title_val == "1":
                    title_val = "Ms."
                elif title_val == "2":
                    title_val = "Mrs."
                elif title_val == "3":
                    title_val = "Dr."

                full_name = f"{title_val} {contact.first_name or ''} {contact.last_name or ''}".strip()
                if not full_name:
                    full_name = contact.first_name or contact.last_name or "-"

                company = contact.com
                company_name = ""
                company_code = ""
                account_type = "Unspecified"
                if company:
                    company_name = company.com_displayname or company.com_name or ""
                    company_code = company.com_code or ""
                    if company.cust_supp == 0:
                        account_type = "Customer"
                    elif company.cust_supp == 1:
                        account_type = "Supplier"
                    elif company.cust_supp == 2:
                        account_type = "Customer & Supplier"

                created_date_str = ""
                if contact.created_date:
                    created_date_str = contact.created_date.strftime("%Y-%m-%d %H:%M:%S")

                writer.writerow([
                    title_val,
                    contact.first_name or "",
                    contact.last_name or "",
                    full_name,
                    contact.job_title or "",
                    company_name,
                    company_code,
                    account_type,
                    contact.email or "",
                    contact.phone or "",
                    contact.mobile or "",
                    contact.fax or "",
                    contact.remarks or "",
                    created_date_str,
                ])

            return response
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


#===================TblMasterCompanybank Model API's===============================
#
class TblMasterCompanybankCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated] 

    def _invalidate_cache(self):
        cache.clear()

    @extend_schema(request=app_serializers.TblMasterCompanybankSerializer, responses={201: app_serializers.TblMasterCompanybankSerializer})
    def post(self, request, *args, **kwargs):
        serializer = app_serializers.TblMasterCompanybankSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            self._invalidate_cache()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[
            OpenApiParameter(name='id', type=OpenApiTypes.STR, required=False, description="ID of the item"),
            OpenApiParameter(name='b_pid', type=OpenApiTypes.STR, required=False, description="Company details ID to filter by")
        ],
        responses={200: app_serializers.TblMasterCompanybankSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            b_pid = request.query_params.get('b_pid')
            if id:
                module = get_object_or_404(app_models.TblMasterCompanybank, pk=id)
                serializer = app_serializers.TblMasterCompanybankSerializer(module)
                return Response(serializer.data)
            elif b_pid:
                modules = list(app_models.TblMasterCompanybank.objects.filter(b_pid_id=b_pid).order_by('-id'))
                serializer = app_serializers.TblMasterCompanybankSerializer(modules, many=True)
                return Response(serializer.data)
            else:
                modules = list(app_models.TblMasterCompanybank.objects.all().order_by('-id')[:1000])
                serializer = app_serializers.TblMasterCompanybankSerializer(modules, many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblMasterCompanybankSerializer, responses={200: app_serializers.TblMasterCompanybankSerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblMasterCompanybank, pk=id)
            serializer = app_serializers.TblMasterCompanybankSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                self._invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblMasterCompanybankSerializer, responses={200: app_serializers.TblMasterCompanybankSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblMasterCompanybank, pk=id)
            serializer = app_serializers.TblMasterCompanybankSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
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
            module = get_object_or_404(app_models.TblMasterCompanybank, pk=id)
            module.delete()
            self._invalidate_cache()
            return Response({"message": "Deleted successfully"}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class TblMasterCompanybankAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblMasterCompanybank.objects.select_related('b_pid', 'created_by', 'last_updated_by', 'deleted_by').all().order_by('-id')
    serializer_class = app_serializers.TblMasterCompanybankAdditionalSerializer

    @extend_schema(
        responses={200: app_serializers.TblMasterCompanybankAdditionalSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            page = request.query_params.get('page', '1')
            cache_key = f"tblmastercompanybank_additional_page_{page}"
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
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblMasterCompanybankSearch(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblMasterCompanybank.objects.all()
    serializer_class = app_serializers.TblMasterCompanybankSerializer
    serializer_class = app_serializers.TblMasterCompanybankSerializer
    queryset = app_models.TblMasterCompanybank.objects.all()
    serializer_class = app_serializers.TblMasterCompanybankSerializer
    @extend_schema(
        parameters=[OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False)],
        responses={200: app_serializers.TblMasterCompanybankSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = data.get('search', '')
            cache_key = f"tblmastercompanybank_search_{search}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            module = list(app_models.TblMasterCompanybank.objects.filter(Q(b_name__icontains=search) | Q(address__icontains=search) | Q(b_account_no__icontains=search)).order_by('-id')[:1000])
            serialize = app_serializers.TblMasterCompanybankSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblMasterCompanybankFilter(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblMasterCompanybank.objects.all()
    serializer_class = app_serializers.TblMasterCompanybankSerializer
    serializer_class = app_serializers.TblMasterCompanybankSerializer
    queryset = app_models.TblMasterCompanybank.objects.all()
    serializer_class = app_serializers.TblMasterCompanybankSerializer
    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False)
        ],
        responses={200: app_serializers.TblMasterCompanybankSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            from_val = data.get('from', '')
            to_val = data.get('to', '')
            cache_key = f"tblmastercompanybank_filter_{from_val}_{to_val}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblMasterCompanybank.objects.all().order_by('-id')
            if from_val and to_val: qs = qs.filter(Q(created_date__range=[from_val, to_val]))
            module = list(qs[:1000])
            serialize = app_serializers.TblMasterCompanybankSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

#===================TblMasterComm Model API's===============================#
class TblMasterCommCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated] 

    def _invalidate_cache(self):
        cache.clear()

    @extend_schema(request=app_serializers.TblMasterCommSerializer, responses={201: app_serializers.TblMasterCommSerializer})
    def post(self, request, *args, **kwargs):
        serializer = app_serializers.TblMasterCommSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            self._invalidate_cache()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[
            OpenApiParameter(name='id', type=OpenApiTypes.STR, required=False, description="ID of the item"),
            OpenApiParameter(name='com', type=OpenApiTypes.STR, required=False, description="Company details ID to filter by")
        ],
        responses={200: app_serializers.TblMasterCommSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            com = request.query_params.get('com')
            if id:
                module = get_object_or_404(app_models.TblMasterComm, pk=id)
                serializer = app_serializers.TblMasterCommSerializer(module)
                return Response(serializer.data)
            elif com:
                modules = list(app_models.TblMasterComm.objects.filter(com_id=com).order_by('-id'))
                serializer = app_serializers.TblMasterCommSerializer(modules, many=True)
                return Response(serializer.data)
            else:
                modules = list(app_models.TblMasterComm.objects.all().order_by('-id')[:1000])
                serializer = app_serializers.TblMasterCommSerializer(modules, many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblMasterCommSerializer, responses={200: app_serializers.TblMasterCommSerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblMasterComm, pk=id)
            serializer = app_serializers.TblMasterCommSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                self._invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblMasterCommSerializer, responses={200: app_serializers.TblMasterCommSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblMasterComm, pk=id)
            serializer = app_serializers.TblMasterCommSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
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
            module = get_object_or_404(app_models.TblMasterComm, pk=id)
            module.delete()
            self._invalidate_cache()
            return Response({"message": "Deleted successfully"}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class TblMasterCommAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblMasterComm.objects.select_related('com', 'created_by', 'last_updated_by', 'deleted_by').all().order_by('-id')
    serializer_class = app_serializers.TblMasterCommAdditionalSerializer

    @extend_schema(
        responses={200: app_serializers.TblMasterCommAdditionalSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            page = request.query_params.get('page', '1')
            cache_key = f"tblmastercomm_additional_page_{page}"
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

class TblMasterCommSearch(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblMasterComm.objects.all()
    serializer_class = app_serializers.TblMasterCommSerializer
    serializer_class = app_serializers.TblMasterCommSerializer
    queryset = app_models.TblMasterComm.objects.all()
    serializer_class = app_serializers.TblMasterCommSerializer
    @extend_schema(
        parameters=[OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False)],
        responses={200: app_serializers.TblMasterCommSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = data.get('search', '')
            cache_key = f"tblmastercomm_search_{search}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            module = list(app_models.TblMasterComm.objects.filter(Q(communication__icontains=search) | Q(machine_name__icontains=search) | Q(ipaddress__icontains=search)).order_by('-id')[:1000])
            serialize = app_serializers.TblMasterCommSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblMasterCommFilter(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblMasterComm.objects.all()
    serializer_class = app_serializers.TblMasterCommSerializer
    serializer_class = app_serializers.TblMasterCommSerializer
    queryset = app_models.TblMasterComm.objects.all()
    serializer_class = app_serializers.TblMasterCommSerializer
    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False)
        ],
        responses={200: app_serializers.TblMasterCommSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            from_val = data.get('from', '')
            to_val = data.get('to', '')
            cache_key = f"tblmastercomm_filter_{from_val}_{to_val}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblMasterComm.objects.all().order_by('-id')
            if from_val and to_val: qs = qs.filter(Q(comm_date__range=[from_val, to_val]))
            module = list(qs[:1000])
            serialize = app_serializers.TblMasterCommSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

#===================TblProductCategory Model API's===============================#
class TblProductCategoryCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated] 

    def _invalidate_cache(self):
        safe_invalidate_cache(["*:tblproductcategory_*"])

    @extend_schema(request=app_serializers.TblProductCategorySerializer, responses={201: app_serializers.TblProductCategorySerializer})
    def post(self, request, *args, **kwargs):
        serializer = app_serializers.TblProductCategorySerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            self._invalidate_cache()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=False, description="ID of the item")],
        responses={200: app_serializers.TblProductCategorySerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            if id:
                module = get_object_or_404(app_models.TblProductCategory, pk=id)
                serializer = app_serializers.TblProductCategorySerializer(module)
                return Response(serializer.data)
            else:
                modules = list(app_models.TblProductCategory.objects.all().order_by('-id')[:1000])
                serializer = app_serializers.TblProductCategorySerializer(modules, many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblProductCategorySerializer, responses={200: app_serializers.TblProductCategorySerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblProductCategory, pk=id)
            serializer = app_serializers.TblProductCategorySerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                self._invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblProductCategorySerializer, responses={200: app_serializers.TblProductCategorySerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblProductCategory, pk=id)
            serializer = app_serializers.TblProductCategorySerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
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
            module = get_object_or_404(app_models.TblProductCategory, pk=id)
            module.delete()
            self._invalidate_cache()
            return Response({"message": "Deleted successfully"}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class TblProductCategoryAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblProductCategory.objects.select_related('created_by', 'last_updated_by', 'deleted_by').all().order_by('-id')
    serializer_class = app_serializers.TblProductCategoryAdditionalSerializer

    @extend_schema(
        responses={200: app_serializers.TblProductCategoryAdditionalSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            page = request.query_params.get('page', '1')
            cache_key = f"tblproductcategory_additional_page_{page}"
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

class TblProductCategorySearch(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblProductCategory.objects.all()
    serializer_class = app_serializers.TblProductCategorySerializer
    serializer_class = app_serializers.TblProductCategorySerializer
    queryset = app_models.TblProductCategory.objects.all()
    serializer_class = app_serializers.TblProductCategorySerializer
    @extend_schema(
        parameters=[OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False)],
        responses={200: app_serializers.TblProductCategorySerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = data.get('search', '')
            cache_key = f"tblproductcategory_search_{search}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            module = list(app_models.TblProductCategory.objects.filter(Q(pg_code__icontains=search) | Q(pg_name__icontains=search) | Q(pg_initial__icontains=search)).order_by('-id')[:1000])
            serialize = app_serializers.TblProductCategorySerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblProductCategoryFilter(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblProductCategory.objects.all()
    serializer_class = app_serializers.TblProductCategorySerializer
    serializer_class = app_serializers.TblProductCategorySerializer
    queryset = app_models.TblProductCategory.objects.all()
    serializer_class = app_serializers.TblProductCategorySerializer
    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False)
        ],
        responses={200: app_serializers.TblProductCategorySerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            from_val = data.get('from', '')
            to_val = data.get('to', '')
            cache_key = f"tblproductcategory_filter_{from_val}_{to_val}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblProductCategory.objects.all().order_by('-id')
            if from_val and to_val: qs = qs.filter(Q(created_date__range=[from_val, to_val]))
            module = list(qs[:1000])
            serialize = app_serializers.TblProductCategorySerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

#===================TblProductgroup Model API's===============================#
class TblProductgroupCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated] 

    def _invalidate_cache(self):
        safe_invalidate_cache(["*:tblproductgroup_*", "*:tblproductcategory_*"])

    @extend_schema(request=app_serializers.TblProductgroupSerializer, responses={201: app_serializers.TblProductgroupSerializer})
    def post(self, request, *args, **kwargs):
        serializer = app_serializers.TblProductgroupSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            self._invalidate_cache()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=False, description="ID of the item")],
        responses={200: app_serializers.TblProductgroupSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            if id:
                module = get_object_or_404(app_models.TblProductgroup, pk=id)
                serializer = app_serializers.TblProductgroupSerializer(module)
                return Response(serializer.data)
            else:
                modules = list(app_models.TblProductgroup.objects.all().order_by('-id')[:1000])
                serializer = app_serializers.TblProductgroupSerializer(modules, many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblProductgroupSerializer, responses={200: app_serializers.TblProductgroupSerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblProductgroup, pk=id)
            serializer = app_serializers.TblProductgroupSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                self._invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblProductgroupSerializer, responses={200: app_serializers.TblProductgroupSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblProductgroup, pk=id)
            serializer = app_serializers.TblProductgroupSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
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
            module = get_object_or_404(app_models.TblProductgroup, pk=id)
            module.delete()
            self._invalidate_cache()
            return Response({"message": "Deleted successfully"}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class TblProductgroupAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblProductgroup.objects.select_related('pg_parent_id', 'created_by', 'last_updated_by', 'deleted_by').all().order_by('-id')
    serializer_class = app_serializers.TblProductgroupAdditionalSerializer

    @extend_schema(
        responses={200: app_serializers.TblProductgroupAdditionalSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            page = request.query_params.get('page', '1')
            cache_key = f"tblproductgroup_additional_page_{page}"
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

class TblProductgroupSearch(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblProductgroup.objects.all()
    serializer_class = app_serializers.TblProductgroupSerializer
    serializer_class = app_serializers.TblProductgroupSerializer
    queryset = app_models.TblProductgroup.objects.all()
    serializer_class = app_serializers.TblProductgroupSerializer
    @extend_schema(
        parameters=[OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False)],
        responses={200: app_serializers.TblProductgroupSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = data.get('search', '')
            cache_key = f"tblproductgroup_search_{search}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            module = list(app_models.TblProductgroup.objects.filter(Q(pg_code__icontains=search) | Q(pg_name__icontains=search) | Q(pg_initial__icontains=search)).order_by('-id')[:1000])
            serialize = app_serializers.TblProductgroupSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblProductgroupFilter(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblProductgroup.objects.all()
    serializer_class = app_serializers.TblProductgroupSerializer
    serializer_class = app_serializers.TblProductgroupSerializer
    queryset = app_models.TblProductgroup.objects.all()
    serializer_class = app_serializers.TblProductgroupSerializer
    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False)
        ],
        responses={200: app_serializers.TblProductgroupSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            from_val = data.get('from', '')
            to_val = data.get('to', '')
            cache_key = f"tblproductgroup_filter_{from_val}_{to_val}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblProductgroup.objects.all().order_by('-id')
            if from_val and to_val: qs = qs.filter(Q(created_date__range=[from_val, to_val]))
            module = list(qs[:1000])
            serialize = app_serializers.TblProductgroupSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

#===================TblProductMaster Model API's===============================#
class TblProductMasterCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated] 

    def _invalidate_cache(self):
        safe_invalidate_cache(["*:tblproductmaster_*", "*:tblproductgroup_*", "*:tblproductcategory_*"])

    @extend_schema(request=app_serializers.TblProductMasterSerializer, responses={201: app_serializers.TblProductMasterSerializer})
    def post(self, request, *args, **kwargs):
        serializer = app_serializers.TblProductMasterSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            self._invalidate_cache()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=False, description="ID of the item")],
        responses={200: app_serializers.TblProductMasterSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            if id:
                module = get_object_or_404(app_models.TblProductMaster, pk=id)
                serializer = app_serializers.TblProductMasterSerializer(module)
                return Response(serializer.data)
            else:
                modules = list(app_models.TblProductMaster.objects.all().order_by('-id')[:1000])
                serializer = app_serializers.TblProductMasterSerializer(modules, many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblProductMasterSerializer, responses={200: app_serializers.TblProductMasterSerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblProductMaster, pk=id)
            serializer = app_serializers.TblProductMasterSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                self._invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblProductMasterSerializer, responses={200: app_serializers.TblProductMasterSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblProductMaster, pk=id)
            serializer = app_serializers.TblProductMasterSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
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
            module = get_object_or_404(app_models.TblProductMaster, pk=id)
            module.delete()
            self._invalidate_cache()
            return Response({"message": "Deleted successfully"}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class TblProductMasterAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblProductMaster.objects.select_related('p_category_id', 'p_subcategory_id', 'p_uom', 'created_by', 'last_updated_by', 'deleted_by').all().order_by('-id')
    serializer_class = app_serializers.TblProductMasterAdditionalSerializer

    @extend_schema(
        responses={200: app_serializers.TblProductMasterAdditionalSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            page = request.query_params.get('page', '1')
            cache_key = f"tblproductmaster_additional_page_{page}"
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

class TblProductMasterSearch(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblProductMaster.objects.all()
    serializer_class = app_serializers.TblProductMasterSerializer
    serializer_class = app_serializers.TblProductMasterSerializer
    queryset = app_models.TblProductMaster.objects.all()
    serializer_class = app_serializers.TblProductMasterSerializer
    @extend_schema(
        parameters=[OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False)],
        responses={200: app_serializers.TblProductMasterSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = data.get('search', '')
            cache_key = f"tblproductmaster_search_{search}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            module = list(app_models.TblProductMaster.objects.filter(Q(p_code__icontains=search) | Q(p_article_no__icontains=search) | Q(p_name__icontains=search)).order_by('-id')[:1000])
            serialize = app_serializers.TblProductMasterSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblProductMasterFilter(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblProductMaster.objects.all()
    serializer_class = app_serializers.TblProductMasterSerializer
    serializer_class = app_serializers.TblProductMasterSerializer
    queryset = app_models.TblProductMaster.objects.all()
    serializer_class = app_serializers.TblProductMasterSerializer
    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False)
        ],
        responses={200: app_serializers.TblProductMasterSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            from_val = data.get('from', '')
            to_val = data.get('to', '')
            cache_key = f"tblproductmaster_filter_{from_val}_{to_val}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblProductMaster.objects.all().order_by('-id')
            if from_val and to_val: qs = qs.filter(Q(created_date__range=[from_val, to_val]))
            module = list(qs[:1000])
            serialize = app_serializers.TblProductMasterSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)


class TblProductMasterExport(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False, description="Search across code, name, short name, article no, description"),
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False, description="Start date (YYYY-MM-DD)"),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False, description="End date (YYYY-MM-DD)"),
            OpenApiParameter(name='category', type=OpenApiTypes.STR, required=False, description="Category ID or Name"),
            OpenApiParameter(name='subcategory', type=OpenApiTypes.STR, required=False, description="Subcategory ID or Name"),
            OpenApiParameter(name='is_stock', type=OpenApiTypes.STR, required=False, description="Stock filter (true/false)"),
        ],
        responses={200: OpenApiTypes.BINARY}
    )
    def post(self, request, *args, **kwargs):
        return self._export(request)

    def get(self, request, *args, **kwargs):
        return self._export(request)

    def _export(self, request):
        try:
            import csv
            import io
            params = {}
            if hasattr(request, 'query_params') and request.query_params:
                params.update(request.query_params.dict() if hasattr(request.query_params, 'dict') else dict(request.query_params))
            if hasattr(request, 'data') and isinstance(request.data, dict) and request.data:
                params.update(request.data)

            search = str(params.get('search', '') or '').strip()
            from_date = params.get('from') or params.get('from_date') or params.get('start_date')
            to_date = params.get('to') or params.get('to_date') or params.get('end_date')
            category = params.get('category') or params.get('category_id') or params.get('p_category_id')
            subcategory = params.get('subcategory') or params.get('subcategory_id') or params.get('p_subcategory_id')
            is_stock = params.get('is_stock')

            qs = app_models.TblProductMaster.objects.select_related(
                'p_category_id', 'p_subcategory_id', 'p_uom', 'created_by'
            ).filter(deleted=False).order_by('-id')

            if search:
                qs = qs.filter(
                    Q(p_code__icontains=search) |
                    Q(p_name__icontains=search) |
                    Q(p_short_name__icontains=search) |
                    Q(p_article_no__icontains=search) |
                    Q(p_description__icontains=search)
                )

            if from_date and to_date:
                qs = qs.filter(created_date__range=[from_date, to_date])
            elif from_date:
                qs = qs.filter(created_date__gte=from_date)
            elif to_date:
                qs = qs.filter(created_date__lte=to_date)

            if category:
                if str(category).isdigit():
                    qs = qs.filter(p_category_id__id=int(category))
                else:
                    qs = qs.filter(Q(p_category_id__cat_name__icontains=str(category).strip()) | Q(p_category_id__pg_name__icontains=str(category).strip()))

            if subcategory:
                if str(subcategory).isdigit():
                    qs = qs.filter(p_subcategory_id__id=int(subcategory))
                else:
                    qs = qs.filter(p_subcategory_id__pg_name__icontains=str(subcategory).strip())

            if is_stock is not None and str(is_stock).strip() != '':
                stock_str = str(is_stock).strip().lower()
                if stock_str in ['true', '1', 'yes']:
                    qs = qs.filter(p_is_stock=True)
                elif stock_str in ['false', '0', 'no']:
                    qs = qs.filter(p_is_stock=False)

            stream = io.StringIO()
            stream.write('\ufeff')
            writer = csv.writer(stream)
            writer.writerow([
                'Product Code', 'Article No', 'Product Name', 'Short Name',
                'Category', 'Sub Category', 'UOM', 'Packing Quantity',
                'Packing Quantity UOM', 'Is Stock', 'ROL', 'MSL',
                'Description', 'Remark 1', 'Remark 2', 'Remark 3',
                'Created Date', 'Created By'
            ])

            for p in qs:
                cat_name = (p.p_category_id.cat_name or p.p_category_id.pg_name) if p.p_category_id else ''
                subcat_name = p.p_subcategory_id.pg_name if p.p_subcategory_id else ''
                uom_name = p.p_uom.uom_name if p.p_uom else ''
                created_by_name = getattr(p.created_by, 'username', '') if p.created_by else ''
                created_date_str = p.created_date.strftime('%Y-%m-%d %H:%M:%S') if p.created_date else ''

                writer.writerow([
                    p.p_code or '',
                    p.p_article_no or '',
                    p.p_name or '',
                    p.p_short_name or '',
                    cat_name,
                    subcat_name,
                    uom_name,
                    p.p_packing_quantity if p.p_packing_quantity is not None else '',
                    p.p_packing_quantity_uom or '',
                    'Yes' if p.p_is_stock else 'No',
                    p.p_rol if p.p_rol is not None else '',
                    p.p_msl if p.p_msl is not None else '',
                    p.p_description or '',
                    p.p_remark1 or '',
                    p.p_remark2 or '',
                    p.p_remark3 or '',
                    created_date_str,
                    created_by_name,
                ])

            filename = f"products_export_{timezone.now().strftime('%Y%m%d_%H%M%S')}.csv"
            response = HttpResponse(stream.getvalue(), content_type='text/csv; charset=utf-8')
            response['Content-Disposition'] = f'attachment; filename="{filename}"'
            return response
        except Exception as e:
            return HttpResponse(JSONRenderer().render({"Error": str(e)}), content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

#===================TblPaymentTerms Model API's===============================#
class TblPaymentTermsCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated] 

    def _invalidate_cache(self):
        cache.clear()

    @extend_schema(request=app_serializers.TblPaymentTermsSerializer, responses={201: app_serializers.TblPaymentTermsSerializer})
    def post(self, request, *args, **kwargs):
        serializer = app_serializers.TblPaymentTermsSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            self._invalidate_cache()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=False, description="ID of the item")],
        responses={200: app_serializers.TblPaymentTermsSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            if id:
                module = get_object_or_404(app_models.TblPaymentTerms, pk=id)
                serializer = app_serializers.TblPaymentTermsSerializer(module)
                return Response(serializer.data)
            else:
                modules = list(app_models.TblPaymentTerms.objects.all().order_by('-id')[:1000])
                serializer = app_serializers.TblPaymentTermsSerializer(modules, many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblPaymentTermsSerializer, responses={200: app_serializers.TblPaymentTermsSerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblPaymentTerms, pk=id)
            serializer = app_serializers.TblPaymentTermsSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                self._invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblPaymentTermsSerializer, responses={200: app_serializers.TblPaymentTermsSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblPaymentTerms, pk=id)
            serializer = app_serializers.TblPaymentTermsSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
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
            module = get_object_or_404(app_models.TblPaymentTerms, pk=id)
            module.delete()
            self._invalidate_cache()
            return Response({"message": "Deleted successfully"}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class TblPaymentTermsAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblPaymentTerms.objects.select_related('created_by', 'last_updated_by').all().order_by('-id')
    serializer_class = app_serializers.TblPaymentTermsAdditionalSerializer

    @extend_schema(
        responses={200: app_serializers.TblPaymentTermsAdditionalSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            page = request.query_params.get('page', '1')
            cache_key = f"tblpaymentterms_additional_page_{page}"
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

class TblPaymentTermsSearch(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblPaymentTerms.objects.all()
    serializer_class = app_serializers.TblPaymentTermsSerializer
    serializer_class = app_serializers.TblPaymentTermsSerializer
    queryset = app_models.TblPaymentTerms.objects.all()
    serializer_class = app_serializers.TblPaymentTermsSerializer
    @extend_schema(
        parameters=[OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False)],
        responses={200: app_serializers.TblPaymentTermsSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = data.get('search', '')
            cache_key = f"tblpaymentterms_search_{search}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            module = list(app_models.TblPaymentTerms.objects.filter(Q(pt_code__icontains=search) | Q(pt_name__icontains=search) | Q(pt_discount_type__icontains=search)).order_by('-id')[:1000])
            serialize = app_serializers.TblPaymentTermsSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblPaymentTermsFilter(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblPaymentTerms.objects.all()
    serializer_class = app_serializers.TblPaymentTermsSerializer
    serializer_class = app_serializers.TblPaymentTermsSerializer
    queryset = app_models.TblPaymentTerms.objects.all()
    serializer_class = app_serializers.TblPaymentTermsSerializer
    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False)
        ],
        responses={200: app_serializers.TblPaymentTermsSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            from_val = data.get('from', '')
            to_val = data.get('to', '')
            cache_key = f"tblpaymentterms_filter_{from_val}_{to_val}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblPaymentTerms.objects.all().order_by('-id')
            if from_val and to_val: qs = qs.filter(Q(created_date__range=[from_val, to_val]))
            module = list(qs[:1000])
            serialize = app_serializers.TblPaymentTermsSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

#===================TblStoremaster Model API's===============================#
class TblStoremasterCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated] 

    def _invalidate_cache(self):
        cache.clear()

    @extend_schema(request=app_serializers.TblStoremasterSerializer, responses={201: app_serializers.TblStoremasterSerializer})
    def post(self, request, *args, **kwargs):
        serializer = app_serializers.TblStoremasterSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            self._invalidate_cache()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=False, description="ID of the item")],
        responses={200: app_serializers.TblStoremasterSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            if id:
                module = get_object_or_404(
                    app_models.TblStoremaster.objects.select_related(
                        'sm_store_user', 'sm_entered_by', 'sm_updated_by'
                    ).prefetch_related(
                        'SD_SM_IDinTblStoredetails__sd_itemcode__p_category_id',
                        'SD_SM_IDinTblStoredetails__sd_itemcode__p_subcategory_id',
                        'SD_SM_IDinTblStoredetails__sd_itemcode__p_uom'
                    ),
                    pk=id
                )
                serializer = app_serializers.TblStoremasterSerializer(module)
                return Response(serializer.data)
            else:
                modules = list(
                    app_models.TblStoremaster.objects.select_related(
                        'sm_store_user', 'sm_entered_by', 'sm_updated_by'
                    ).prefetch_related(
                        'SD_SM_IDinTblStoredetails__sd_itemcode__p_category_id',
                        'SD_SM_IDinTblStoredetails__sd_itemcode__p_subcategory_id',
                        'SD_SM_IDinTblStoredetails__sd_itemcode__p_uom'
                    ).all().order_by('-id')[:1000]
                )
                serializer = app_serializers.TblStoremasterSerializer(modules, many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblStoremasterSerializer, responses={200: app_serializers.TblStoremasterSerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblStoremaster, pk=id)
            serializer = app_serializers.TblStoremasterSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                self._invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblStoremasterSerializer, responses={200: app_serializers.TblStoremasterSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblStoremaster, pk=id)
            serializer = app_serializers.TblStoremasterSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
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
            module = get_object_or_404(app_models.TblStoremaster, pk=id)
            module.delete()
            self._invalidate_cache()
            return Response({"message": "Deleted successfully"}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class TblStoremasterAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblStoremaster.objects.select_related('sm_store_user', 'sm_entered_by', 'sm_updated_by').prefetch_related('SD_SM_IDinTblStoredetails__sd_itemcode__p_category_id', 'SD_SM_IDinTblStoredetails__sd_itemcode__p_subcategory_id', 'SD_SM_IDinTblStoredetails__sd_itemcode__p_uom').all().order_by('-id')
    serializer_class = app_serializers.TblStoremasterAdditionalSerializer

    @extend_schema(
        responses={200: app_serializers.TblStoremasterAdditionalSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            page = request.query_params.get('page', '1')
            cache_key = f"tblstoremaster_additional_page_{page}"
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

class TblStoremasterSearch(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblStoremaster.objects.all()
    serializer_class = app_serializers.TblStoremasterSerializer
    serializer_class = app_serializers.TblStoremasterSerializer
    queryset = app_models.TblStoremaster.objects.all()
    serializer_class = app_serializers.TblStoremasterSerializer
    @extend_schema(
        parameters=[OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False)],
        responses={200: app_serializers.TblStoremasterSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = data.get('search', '')
            cache_key = f"tblstoremaster_search_{search}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            module = list(app_models.TblStoremaster.objects.filter(Q(sm_code__icontains=search) | Q(sm_name__icontains=search) | Q(sm_addressline1__icontains=search)).order_by('-id')[:1000])
            serialize = app_serializers.TblStoremasterSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblStoremasterFilter(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblStoremaster.objects.all()
    serializer_class = app_serializers.TblStoremasterSerializer
    serializer_class = app_serializers.TblStoremasterSerializer
    queryset = app_models.TblStoremaster.objects.all()
    serializer_class = app_serializers.TblStoremasterSerializer
    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False)
        ],
        responses={200: app_serializers.TblStoremasterSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            from_val = data.get('from', '')
            to_val = data.get('to', '')
            cache_key = f"tblstoremaster_filter_{from_val}_{to_val}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblStoremaster.objects.all().order_by('-id')
            if from_val and to_val: qs = qs.filter(Q(sm_entered_date__range=[from_val, to_val]))
            module = list(qs[:1000])
            serialize = app_serializers.TblStoremasterSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

#===================TblStoredetails Model API's===============================#
class TblStoredetailsCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated] 

    def _invalidate_cache(self):
        cache.clear()

    @extend_schema(request=app_serializers.TblStoredetailsSerializer, responses={201: app_serializers.TblStoredetailsSerializer})
    def post(self, request, *args, **kwargs):
        serializer = app_serializers.TblStoredetailsSerializer(data=request.data)
        if serializer.is_valid():
            instance = serializer.save()
            self._invalidate_cache()
            return Response(app_serializers.TblStoredetailsSerializer(instance).data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[
            OpenApiParameter(name='id', type=OpenApiTypes.STR, required=False, description="ID of the item"),
            OpenApiParameter(name='store_id', type=OpenApiTypes.INT, required=False, description="Filter by Store Master ID"),
            OpenApiParameter(name='product_id', type=OpenApiTypes.INT, required=False, description="Filter by Product ID"),
        ],
        responses={200: app_serializers.TblStoredetailsSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            store_id = request.query_params.get('store_id') or request.query_params.get('sd_sm_id')
            product_id = request.query_params.get('product_id') or request.query_params.get('sd_itemcode')

            if id:
                module = get_object_or_404(
                    app_models.TblStoredetails.objects.select_related(
                        'sd_sm_id',
                        'sd_itemcode__p_category_id',
                        'sd_itemcode__p_subcategory_id',
                        'sd_itemcode__p_uom'
                    ),
                    pk=id
                )
                serializer = app_serializers.TblStoredetailsSerializer(module)
                return Response(serializer.data)
            else:
                qs = app_models.TblStoredetails.objects.select_related(
                    'sd_sm_id',
                    'sd_itemcode__p_category_id',
                    'sd_itemcode__p_subcategory_id',
                    'sd_itemcode__p_uom'
                ).all().order_by('-id')

                if store_id:
                    qs = qs.filter(sd_sm_id_id=store_id)
                if product_id:
                    qs = qs.filter(sd_itemcode_id=product_id)

                modules = list(qs[:1000])
                serializer = app_serializers.TblStoredetailsSerializer(modules, many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblStoredetailsSerializer, responses={200: app_serializers.TblStoredetailsSerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id') or request.query_params.get('id')
            if not id:
                return Response({"Error": "Field 'id' is required for update."}, status=status.HTTP_400_BAD_REQUEST)
            module = get_object_or_404(app_models.TblStoredetails, pk=id)
            serializer = app_serializers.TblStoredetailsSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                instance = serializer.save()
                self._invalidate_cache()
                return Response(app_serializers.TblStoredetailsSerializer(instance).data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblStoredetailsSerializer, responses={200: app_serializers.TblStoredetailsSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            id = request.data.get('id') or request.query_params.get('id')
            if not id:
                return Response({"Error": "Field 'id' is required for update."}, status=status.HTTP_400_BAD_REQUEST)
            module = get_object_or_404(app_models.TblStoredetails, pk=id)
            serializer = app_serializers.TblStoredetailsSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                instance = serializer.save()
                self._invalidate_cache()
                return Response(app_serializers.TblStoredetailsSerializer(instance).data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=True, description="ID of the item")],
        responses={200: OpenApiTypes.OBJECT}
    )
    def delete(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            module = get_object_or_404(app_models.TblStoredetails, pk=id)
            module.delete()
            self._invalidate_cache()
            return Response({"message": "Deleted successfully"}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class TblStoredetailsAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblStoredetails.objects.select_related('sd_sm_id', 'sd_itemcode').all().order_by('-id')
    serializer_class = app_serializers.TblStoredetailsAdditionalSerializer

    @extend_schema(
        responses={200: app_serializers.TblStoredetailsAdditionalSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            page = request.query_params.get('page', '1')
            cache_key = f"tblstoredetails_additional_page_{page}"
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

class TblStoredetailsSearch(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblStoredetails.objects.all()
    serializer_class = app_serializers.TblStoredetailsSerializer
    serializer_class = app_serializers.TblStoredetailsSerializer
    queryset = app_models.TblStoredetails.objects.all()
    serializer_class = app_serializers.TblStoredetailsSerializer
    @extend_schema(
        parameters=[OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False)],
        responses={200: app_serializers.TblStoredetailsSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = data.get('search', '')
            cache_key = f"tblstoredetails_search_{search}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            module = list(app_models.TblStoredetails.objects.filter(Q(sd_item_description__icontains=search) | Q(sd_uom__icontains=search)).order_by('-id')[:1000])
            serialize = app_serializers.TblStoredetailsSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblStoredetailsFilter(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblStoredetails.objects.all()
    serializer_class = app_serializers.TblStoredetailsSerializer
    serializer_class = app_serializers.TblStoredetailsSerializer
    queryset = app_models.TblStoredetails.objects.all()
    serializer_class = app_serializers.TblStoredetailsSerializer
    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False)
        ],
        responses={200: app_serializers.TblStoredetailsSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            from_val = data.get('from', '')
            to_val = data.get('to', '')
            cache_key = f"tblstoredetails_filter_{from_val}_{to_val}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblStoredetails.objects.all().order_by('-id')
            if from_val and to_val: qs = qs.filter(Q(pk__range=[from_val, to_val]))
            module = list(qs[:1000])
            serialize = app_serializers.TblStoredetailsSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

#===================TblProductcatalogMaster Model API's===============================#
class TblProductcatalogMasterCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated] 

    def _invalidate_cache(self):
        cache.clear()

    @extend_schema(request=app_serializers.TblProductcatalogMasterSerializer, responses={201: app_serializers.TblProductcatalogMasterSerializer})
    def post(self, request, *args, **kwargs):
        serializer = app_serializers.TblProductcatalogMasterSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            self._invalidate_cache()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=False, description="ID of the item")],
        responses={200: app_serializers.TblProductcatalogMasterSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            if id:
                module = get_object_or_404(app_models.TblProductcatalogMaster, pk=id)
                serializer = app_serializers.TblProductcatalogMasterSerializer(module)
                return Response(serializer.data)
            else:
                modules = list(app_models.TblProductcatalogMaster.objects.all().order_by('-id')[:1000])
                serializer = app_serializers.TblProductcatalogMasterSerializer(modules, many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblProductcatalogMasterSerializer, responses={200: app_serializers.TblProductcatalogMasterSerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblProductcatalogMaster, pk=id)
            serializer = app_serializers.TblProductcatalogMasterSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                self._invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblProductcatalogMasterSerializer, responses={200: app_serializers.TblProductcatalogMasterSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblProductcatalogMaster, pk=id)
            serializer = app_serializers.TblProductcatalogMasterSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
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
            module = get_object_or_404(app_models.TblProductcatalogMaster, pk=id)
            module.delete()
            self._invalidate_cache()
            return Response({"message": "Deleted successfully"}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class TblProductcatalogMasterAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblProductcatalogMaster.objects.select_related('created_by', 'last_updated_by', 'deleted_by').all().order_by('-id')
    serializer_class = app_serializers.TblProductcatalogMasterAdditionalSerializer

    @extend_schema(
        responses={200: app_serializers.TblProductcatalogMasterAdditionalSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            page = request.query_params.get('page', '1')
            cache_key = f"tblproductcatalogmaster_additional_page_{page}"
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

class TblProductcatalogMasterSearch(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblProductcatalogMaster.objects.all()
    serializer_class = app_serializers.TblProductcatalogMasterSerializer
    serializer_class = app_serializers.TblProductcatalogMasterSerializer
    queryset = app_models.TblProductcatalogMaster.objects.all()
    serializer_class = app_serializers.TblProductcatalogMasterSerializer
    @extend_schema(
        parameters=[OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False)],
        responses={200: app_serializers.TblProductcatalogMasterSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = data.get('search', '')
            cache_key = f"tblproductcatalogmaster_search_{search}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            module = list(app_models.TblProductcatalogMaster.objects.filter(Q(pc_code__icontains=search) | Q(pc_name__icontains=search) | Q(pc_description__icontains=search)).order_by('-id')[:1000])
            serialize = app_serializers.TblProductcatalogMasterSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblProductcatalogMasterFilter(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblProductcatalogMaster.objects.all()
    serializer_class = app_serializers.TblProductcatalogMasterSerializer
    serializer_class = app_serializers.TblProductcatalogMasterSerializer
    queryset = app_models.TblProductcatalogMaster.objects.all()
    serializer_class = app_serializers.TblProductcatalogMasterSerializer
    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False)
        ],
        responses={200: app_serializers.TblProductcatalogMasterSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            from_val = data.get('from', '')
            to_val = data.get('to', '')
            cache_key = f"tblproductcatalogmaster_filter_{from_val}_{to_val}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblProductcatalogMaster.objects.all().order_by('-id')
            if from_val and to_val: qs = qs.filter(Q(created_date__range=[from_val, to_val]))
            module = list(qs[:1000])
            serialize = app_serializers.TblProductcatalogMasterSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

#===================TblProductcatalog Model API's===============================#
class TblProductcatalogCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated] 

    def _invalidate_cache(self):
        cache.clear()

    @extend_schema(request=app_serializers.TblProductcatalogSerializer, responses={201: app_serializers.TblProductcatalogSerializer})
    def post(self, request, *args, **kwargs):
        serializer = app_serializers.TblProductcatalogSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            self._invalidate_cache()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=False, description="ID of the item")],
        responses={200: app_serializers.TblProductcatalogSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            if id:
                module = get_object_or_404(app_models.TblProductcatalog, pk=id)
                serializer = app_serializers.TblProductcatalogSerializer(module)
                return Response(serializer.data)
            else:
                modules = list(app_models.TblProductcatalog.objects.all().order_by('-id')[:1000])
                serializer = app_serializers.TblProductcatalogSerializer(modules, many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblProductcatalogSerializer, responses={200: app_serializers.TblProductcatalogSerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblProductcatalog, pk=id)
            serializer = app_serializers.TblProductcatalogSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                self._invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblProductcatalogSerializer, responses={200: app_serializers.TblProductcatalogSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblProductcatalog, pk=id)
            serializer = app_serializers.TblProductcatalogSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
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
            module = get_object_or_404(app_models.TblProductcatalog, pk=id)
            module.delete()
            self._invalidate_cache()
            return Response({"message": "Deleted successfully"}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class TblProductcatalogAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblProductcatalog.objects.select_related('ProductCatalog_Master_id', 'product_id', 'product_uom', 'product_category_code', 'product_subcategory_code', 'created_by', 'last_updated_by', 'deleted_by').all().order_by('-id')
    serializer_class = app_serializers.TblProductcatalogAdditionalSerializer

    @extend_schema(
        responses={200: app_serializers.TblProductcatalogAdditionalSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            page = request.query_params.get('page', '1')
            cache_key = f"tblproductcatalog_additional_page_{page}"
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

class TblProductcatalogSearch(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblProductcatalog.objects.all()
    serializer_class = app_serializers.TblProductcatalogSerializer
    serializer_class = app_serializers.TblProductcatalogSerializer
    queryset = app_models.TblProductcatalog.objects.all()
    serializer_class = app_serializers.TblProductcatalogSerializer
    @extend_schema(
        parameters=[OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False)],
        responses={200: app_serializers.TblProductcatalogSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = data.get('search', '')
            cache_key = f"tblproductcatalog_search_{search}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            module = list(app_models.TblProductcatalog.objects.filter(Q(product_code__icontains=search) | Q(product_specification__icontains=search)).order_by('-id')[:1000])
            serialize = app_serializers.TblProductcatalogSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblProductcatalogFilter(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblProductcatalog.objects.all()
    serializer_class = app_serializers.TblProductcatalogSerializer
    serializer_class = app_serializers.TblProductcatalogSerializer
    queryset = app_models.TblProductcatalog.objects.all()
    serializer_class = app_serializers.TblProductcatalogSerializer
    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False)
        ],
        responses={200: app_serializers.TblProductcatalogSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            from_val = data.get('from', '')
            to_val = data.get('to', '')
            cache_key = f"tblproductcatalog_filter_{from_val}_{to_val}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblProductcatalog.objects.all().order_by('-id')
            if from_val and to_val: qs = qs.filter(Q(last_price_rewise_date__range=[from_val, to_val]))
            module = list(qs[:1000])
            serialize = app_serializers.TblProductcatalogSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)


class TblMasterCompanycontactsByCom(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[OpenApiParameter(name='com', type=OpenApiTypes.STR, required=True, description="Company details ID")],
        responses={200: app_serializers.TblMasterCompanycontactsSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            com = request.query_params.get('com')
            if not com:
                return Response({"Error": "com query parameter is required"}, status=status.HTTP_400_BAD_REQUEST)
            modules = list(app_models.TblMasterCompanycontacts.objects.filter(com_id=com).order_by('-id'))
            serializer = app_serializers.TblMasterCompanycontactsSerializer(modules, many=True)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class TblMasterCompanybankByBPid(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[OpenApiParameter(name='b_pid', type=OpenApiTypes.STR, required=True, description="Company bank parent ID")],
        responses={200: app_serializers.TblMasterCompanybankSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            b_pid = request.query_params.get('b_pid')
            if not b_pid:
                return Response({"Error": "b_pid query parameter is required"}, status=status.HTTP_400_BAD_REQUEST)
            modules = list(app_models.TblMasterCompanybank.objects.filter(b_pid_id=b_pid).order_by('-id'))
            serializer = app_serializers.TblMasterCompanybankSerializer(modules, many=True)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class TblMasterCommByCom(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[OpenApiParameter(name='com', type=OpenApiTypes.STR, required=True, description="Company details ID")],
        responses={200: app_serializers.TblMasterCommSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            com = request.query_params.get('com')
            if not com:
                return Response({"Error": "com query parameter is required"}, status=status.HTTP_400_BAD_REQUEST)
            modules = list(app_models.TblMasterComm.objects.filter(com_id=com).order_by('-id'))
            serializer = app_serializers.TblMasterCommSerializer(modules, many=True)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class TblStoremasterDropdown(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: app_serializers.TblStoremasterDropdownSerializer(many=True)},
        description="Dropdown list of store masters containing details like code, name, user, country, state, city, zipcode, and address."
    )
    def get(self, request, *args, **kwargs):
        try:
            queryset = app_models.TblStoremaster.objects.all().order_by('sm_name')
            serializer = app_serializers.TblStoremasterDropdownSerializer(queryset, many=True)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

#===================TblPrintTemplate Model API's===============================#
class TblPrintTemplateCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def _invalidate_cache(self):
        cache.clear()

    @extend_schema(request=app_serializers.TblPrintTemplateSerializer, responses={201: app_serializers.TblPrintTemplateSerializer})
    def post(self, request, *args, **kwargs):
        serializer = app_serializers.TblPrintTemplateSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            self._invalidate_cache()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[
            OpenApiParameter(name='id', type=OpenApiTypes.STR, required=False, description="ID of the print template"),
            OpenApiParameter(name='menu_type', type=OpenApiTypes.STR, required=False, description="Menu type to filter print templates by"),
        ],
        responses={200: app_serializers.TblPrintTemplateSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            menu_type = request.query_params.get('menu_type')
            if id:
                module = get_object_or_404(app_models.TblPrintTemplate, pk=id)
                serializer = app_serializers.TblPrintTemplateSerializer(module)
                return Response(serializer.data)
            elif menu_type:
                modules = list(app_models.TblPrintTemplate.objects.filter(menu_type=menu_type).order_by('-id')[:1000])
                serializer = app_serializers.TblPrintTemplateSerializer(modules, many=True)
                return Response(serializer.data)
            else:
                modules = list(app_models.TblPrintTemplate.objects.all().order_by('-id')[:1000])
                serializer = app_serializers.TblPrintTemplateSerializer(modules, many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblPrintTemplateSerializer, responses={200: app_serializers.TblPrintTemplateSerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblPrintTemplate, pk=id)
            serializer = app_serializers.TblPrintTemplateSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                self._invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblPrintTemplateSerializer, responses={200: app_serializers.TblPrintTemplateSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblPrintTemplate, pk=id)
            serializer = app_serializers.TblPrintTemplateSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                self._invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=417)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=True, description="ID of the print template")],
        responses={200: OpenApiTypes.OBJECT}
    )
    def delete(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            module = get_object_or_404(app_models.TblPrintTemplate, pk=id)
            module.delete()
            self._invalidate_cache()
            return Response({"message": "Deleted successfully"}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class TblPrintTemplateAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblPrintTemplate.objects.select_related('created_by', 'last_updated_by', 'deleted_by').all().order_by('-id')
    serializer_class = app_serializers.TblPrintTemplateAdditionalSerializer

    @extend_schema(
        parameters=[OpenApiParameter(name='page', type=OpenApiTypes.STR, required=False, description="Page number for pagination")],
        responses={200: app_serializers.TblPrintTemplateAdditionalSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            page = request.query_params.get('page', '1')
            cache_key = f"tblprinttemplate_additional_page_{page}"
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

class TblPrintTemplateSearch(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblPrintTemplate.objects.all()
    serializer_class = app_serializers.TblPrintTemplateSerializer

    @extend_schema(
        parameters=[OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False, description="Search by template code, name or menu type")],
        responses={200: app_serializers.TblPrintTemplateSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = data.get('search', '')
            cache_key = f"tblprinttemplate_search_{search}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            module = list(app_models.TblPrintTemplate.objects.filter(
                Q(template_code__icontains=search) |
                Q(template_name__icontains=search) |
                Q(menu_type__icontains=search) |
                Q(language__icontains=search) |
                Q(description__icontains=search)
            ).order_by('-id')[:1000])
            serialize = app_serializers.TblPrintTemplateSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblPrintTemplateFilter(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblPrintTemplate.objects.all()
    serializer_class = app_serializers.TblPrintTemplateSerializer

    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False, description="Start date (created_date)"),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False, description="End date (created_date)"),
            OpenApiParameter(name='menu_type', type=OpenApiTypes.STR, required=False, description="Menu type to filter print templates by"),
        ],
        responses={200: app_serializers.TblPrintTemplateSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            from_val = data.get('from', '')
            to_val = data.get('to', '')
            menu_type = data.get('menu_type', '')
            cache_key = f"tblprinttemplate_filter_{from_val}_{to_val}_{menu_type}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)
 
            qs = app_models.TblPrintTemplate.objects.all().order_by('-id')
            if from_val and to_val: qs = qs.filter(Q(created_date__range=[from_val, to_val]))
            if menu_type: qs = qs.filter(menu_type=menu_type)
            module = list(qs[:1000])
            serialize = app_serializers.TblPrintTemplateSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)


#===================TblForwarderTrackContainer Model API's===============================#
class TblForwarderTrackContainerCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def _invalidate_cache(self):
        cache.clear()

    @extend_schema(request=app_serializers.TblForwarderTrackContainerSerializer, responses={201: app_serializers.TblForwarderTrackContainerSerializer})
    def post(self, request, *args, **kwargs):
        serializer = app_serializers.TblForwarderTrackContainerSerializer(data=request.data)
        if serializer.is_valid():
            instance = serializer.save(created_by=request.user)
            self._invalidate_cache()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=False, description="ID of the forwarder")],
        responses={200: app_serializers.TblForwarderTrackContainerSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            if id:
                module = get_object_or_404(app_models.TblForwarderTrackContainer, pk=id, deleted=False)
                serializer = app_serializers.TblForwarderTrackContainerSerializer(module)
                return Response(serializer.data)
            else:
                modules = list(app_models.TblForwarderTrackContainer.objects.filter(deleted=False).order_by('-id')[:1000])
                serializer = app_serializers.TblForwarderTrackContainerSerializer(modules, many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblForwarderTrackContainerSerializer, responses={200: app_serializers.TblForwarderTrackContainerSerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblForwarderTrackContainer, pk=id, deleted=False)
            serializer = app_serializers.TblForwarderTrackContainerSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save(last_updated_by=request.user)
                self._invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblForwarderTrackContainerSerializer, responses={200: app_serializers.TblForwarderTrackContainerSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblForwarderTrackContainer, pk=id, deleted=False)
            serializer = app_serializers.TblForwarderTrackContainerSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save(last_updated_by=request.user)
                self._invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=417)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=True, description="ID of the forwarder")],
        responses={200: OpenApiTypes.OBJECT}
    )
    def delete(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            module = get_object_or_404(app_models.TblForwarderTrackContainer, pk=id)
            module.deleted = True
            module.deleted_by = request.user
            module.deleted_date = timezone.now()
            module.save()
            self._invalidate_cache()
            return Response({"message": "Deleted successfully"}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class TblForwarderTrackContainerAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblForwarderTrackContainer.objects.select_related('created_by', 'last_updated_by', 'deleted_by').filter(deleted=False).order_by('-id')
    serializer_class = app_serializers.TblForwarderTrackContainerAdditionalSerializer

    @extend_schema(
        parameters=[OpenApiParameter(name='page', type=OpenApiTypes.STR, required=False, description="Page number for pagination")],
        responses={200: app_serializers.TblForwarderTrackContainerAdditionalSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            page = request.query_params.get('page', '1')
            cache_key = f"tblforwardertrackcontainer_additional_page_{page}"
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


class TblForwarderTrackContainerSearch(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblForwarderTrackContainer.objects.filter(deleted=False)
    serializer_class = app_serializers.TblForwarderTrackContainerSerializer

    @extend_schema(
        parameters=[OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False, description="Search by forwarder code, name or URL")],
        responses={200: app_serializers.TblForwarderTrackContainerSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = str(data.get('search', '') or '').strip()
            page = data.get('page', '1')
            cache_key = f"tblforwardertrackcontainer_search_{search}_page_{page}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblForwarderTrackContainer.objects.filter(deleted=False).order_by('-id')
            if search:
                qs = qs.filter(
                    Q(forwarder_code__icontains=search) |
                    Q(forwarder_name__icontains=search) |
                    Q(tracking_url__icontains=search) |
                    Q(description__icontains=search)
                )

            paginated_queryset = self.paginate_queryset(qs)
            if paginated_queryset is not None:
                serialize = app_serializers.TblForwarderTrackContainerSerializer(paginated_queryset, many=True)
                response = self.get_paginated_response(serialize.data)
                output = JSONRenderer().render(response.data)
                cache.set(cache_key, output, 3600)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)

            module = list(qs[:1000])
            serialize = app_serializers.TblForwarderTrackContainerSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)


class TblForwarderTrackContainerFilter(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblForwarderTrackContainer.objects.filter(deleted=False)
    serializer_class = app_serializers.TblForwarderTrackContainerSerializer

    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False, description="Start date (created_date)"),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False, description="End date (created_date)"),
            OpenApiParameter(name='status', type=OpenApiTypes.STR, required=False, description="Status filter (active/inactive/true/false)"),
            OpenApiParameter(name='code', type=OpenApiTypes.STR, required=False, description="Filter by forwarder code"),
        ],
        responses={200: app_serializers.TblForwarderTrackContainerSerializer(many=True)}
    )
    def post(self, request, *args, **kwargs):
        return self._filter(request, *args, **kwargs)

    def get(self, request, *args, **kwargs):
        return self._filter(request, *args, **kwargs)

    def _filter(self, request, *args, **kwargs):
        try:
            data = {}
            if hasattr(request, 'query_params') and request.query_params:
                data.update(request.query_params.dict() if hasattr(request.query_params, 'dict') else dict(request.query_params))
            if hasattr(request, 'data') and isinstance(request.data, dict) and request.data:
                data.update(request.data)

            from_val = data.get('from', '')
            to_val = data.get('to', '')
            status_val = str(data.get('status', '') or '').strip().lower()
            code_val = data.get('code', '') or data.get('forwarder_code', '')
            page = data.get('page', '1')

            import hashlib
            query_hash = hashlib.md5(str(dict(data)).encode()).hexdigest()
            cache_key = f"tblforwardertrackcontainer_filter_{query_hash}_page_{page}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblForwarderTrackContainer.objects.filter(deleted=False).order_by('-id')
            if from_val and to_val:
                qs = qs.filter(created_date__range=[from_val, to_val])
            elif from_val:
                qs = qs.filter(created_date__gte=from_val)
            elif to_val:
                qs = qs.filter(created_date__lte=to_val)

            if status_val and status_val != 'all':
                if status_val in ['active', 'true', '1']:
                    qs = qs.filter(status=True)
                elif status_val in ['inactive', 'false', '0']:
                    qs = qs.filter(status=False)

            if code_val:
                qs = qs.filter(Q(forwarder_code__icontains=code_val) | Q(forwarder_name__icontains=code_val))

            paginated_queryset = self.paginate_queryset(qs)
            if paginated_queryset is not None:
                serialize = app_serializers.TblForwarderTrackContainerSerializer(paginated_queryset, many=True)
                response = self.get_paginated_response(serialize.data)
                output = JSONRenderer().render(response.data)
                cache.set(cache_key, output, 3600)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)

            module = list(qs[:1000])
            serialize = app_serializers.TblForwarderTrackContainerSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)


class TblForwarderTrackContainerExport(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False, description="Start date (created_date)"),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False, description="End date (created_date)"),
            OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False, description="Search by code, name, tracking URL, description"),
            OpenApiParameter(name='status', type=OpenApiTypes.STR, required=False, description="Status filter (active/inactive/true/false)"),
        ],
        responses={200: OpenApiTypes.BINARY}
    )
    def post(self, request, *args, **kwargs):
        return self._export(request)

    def get(self, request, *args, **kwargs):
        return self._export(request)

    def _export(self, request):
        try:
            import csv
            import io
            data = {}
            if hasattr(request, 'query_params') and request.query_params:
                data.update(request.query_params.dict() if hasattr(request.query_params, 'dict') else dict(request.query_params))
            if hasattr(request, 'data') and isinstance(request.data, dict) and request.data:
                data.update(request.data)

            search = str(data.get('search', '') or '').strip()
            from_val = data.get('from') or data.get('from_date') or data.get('start_date')
            to_val = data.get('to') or data.get('to_date') or data.get('end_date')
            status_val = str(data.get('status', '') or '').strip().lower()

            qs = app_models.TblForwarderTrackContainer.objects.filter(deleted=False).order_by('-id')
            if search:
                qs = qs.filter(
                    Q(forwarder_code__icontains=search) |
                    Q(forwarder_name__icontains=search) |
                    Q(tracking_url__icontains=search) |
                    Q(description__icontains=search)
                )

            if from_val and to_val:
                qs = qs.filter(created_date__range=[from_val, to_val])
            elif from_val:
                qs = qs.filter(created_date__gte=from_val)
            elif to_val:
                qs = qs.filter(created_date__lte=to_val)

            if status_val and status_val != 'all':
                if status_val in ['active', 'true', '1']:
                    qs = qs.filter(status=True)
                elif status_val in ['inactive', 'false', '0']:
                    qs = qs.filter(status=False)

            stream = io.StringIO()
            stream.write('\ufeff')
            writer = csv.writer(stream)
            writer.writerow(["Forwarder Code", "Forwarder Name", "Tracking URL", "Description", "Status", "Created Date"])
            for item in qs:
                writer.writerow([
                    item.forwarder_code or "",
                    item.forwarder_name or "",
                    item.tracking_url or "",
                    item.description or "",
                    "Active" if item.status else "Inactive",
                    item.created_date.strftime("%Y-%m-%d %H:%M:%S") if item.created_date else ""
                ])

            filename = f"forwarders_export_{timezone.now().strftime('%Y%m%d_%H%M%S')}.csv"
            response = HttpResponse(stream.getvalue(), content_type='text/csv; charset=utf-8')
            response['Content-Disposition'] = f'attachment; filename="{filename}"'
            return response
        except Exception as e:
            return HttpResponse(JSONRenderer().render({"Error": str(e)}), content_type='application/json', status=status.HTTP_400_BAD_REQUEST)


class TblForwarderTrackContainerKPI(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, *args, **kwargs):
        try:
            total = app_models.TblForwarderTrackContainer.objects.filter(deleted=False).count()
            active = app_models.TblForwarderTrackContainer.objects.filter(deleted=False, status=True).count()
            inactive = total - active
            return Response({
                "total_forwarders": total,
                "active_forwarders": active,
                "inactive_forwarders": inactive
            }, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class TblForwarderTrackContainerDropdown(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(name='status', description='Filter by active status (true/false)', required=False, type=OpenApiTypes.BOOL),
            OpenApiParameter(name='search', description='Search by forwarder code or name', required=False, type=OpenApiTypes.STR),
        ],
        responses={200: app_serializers.TblForwarderTrackContainerDropdownSerializer(many=True)},
        description="Dropdown list of forwarders containing id, forwarder_code, forwarder_name, tracking_url, and status."
    )
    def get(self, request, *args, **kwargs):
        try:
            queryset = app_models.TblForwarderTrackContainer.objects.filter(deleted=False)

            status_val = request.query_params.get('status')
            if status_val is not None:
                status_str = str(status_val).strip().lower()
                if status_str in ['active', 'true', '1']:
                    queryset = queryset.filter(status=True)
                elif status_str in ['inactive', 'false', '0']:
                    queryset = queryset.filter(status=False)

            search = request.query_params.get('search')
            if search:
                search = str(search).strip()
                queryset = queryset.filter(
                    Q(forwarder_code__icontains=search) |
                    Q(forwarder_name__icontains=search) |
                    Q(tracking_url__icontains=search)
                )

            queryset = queryset.order_by('forwarder_name')
            serializer = app_serializers.TblForwarderTrackContainerDropdownSerializer(queryset, many=True)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class AccountAttachmentAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[OpenApiParameter(name='com_id', type=OpenApiTypes.INT, required=True, description="Company/Account ID")],
        responses={200: MediaListSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        com_id = request.query_params.get('com_id') or request.query_params.get('id')
        if not com_id:
            return Response({"error": "com_id query parameter is required"}, status=status.HTTP_400_BAD_REQUEST)
        company = get_object_or_404(app_models.TblMasterCompanydetails, pk=com_id)
        attachments = company.company_document.filter(is_deleted=False)
        serializer = MediaListSerializer(attachments, many=True)
        return Response({"success": True, "data": serializer.data}, status=status.HTTP_200_OK)

    def post(self, request, *args, **kwargs):
        com_id = request.data.get('com_id') or request.data.get('id')
        media_id = request.data.get('media_id') or request.data.get('attachment_id')
        if not com_id or not media_id:
            return Response({"error": "Both com_id and media_id are required"}, status=status.HTTP_400_BAD_REQUEST)
        
        company = get_object_or_404(app_models.TblMasterCompanydetails, pk=com_id)
        media_asset = get_object_or_404(MediaAsset, pk=media_id)
        
        company.company_document.add(media_asset)
        return Response({
            "success": True,
            "message": "Attachment added successfully to account",
            "data": MediaListSerializer(media_asset).data
        }, status=status.HTTP_200_OK)

    def delete(self, request, *args, **kwargs):
        com_id = request.query_params.get('com_id') or request.data.get('com_id')
        media_id = request.query_params.get('media_id') or request.data.get('media_id')
        if not com_id or not media_id:
            return Response({"error": "Both com_id and media_id are required"}, status=status.HTTP_400_BAD_REQUEST)
        
        company = get_object_or_404(app_models.TblMasterCompanydetails, pk=com_id)
        media_asset = get_object_or_404(MediaAsset, pk=media_id)
        
        company.company_document.remove(media_asset)
        return Response({"success": True, "message": "Attachment removed from account"}, status=status.HTTP_200_OK)



#====================================Company CRM API Views====================================#
from django.utils import timezone
from django.core.mail import EmailMultiAlternatives


class TblCompanyNotesListCreateAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(name='company_id', type=OpenApiTypes.INT, required=True, description="Company ID (COM_ID)"),
            OpenApiParameter(name='note_type', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='is_pinned', type=OpenApiTypes.BOOL, required=False),
            OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False),
        ],
        responses={200: app_serializers.TblCompanyNotesSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            company_id = request.query_params.get('company_id')
            if not company_id:
                return Response(
                    {"success": False, "message": "company_id query parameter is required.", "data": []},
                    status=status.HTTP_400_BAD_REQUEST
                )

            qs = app_models.TblCompanyNotes.objects.filter(
                com_id=company_id
            ).exclude(deleted=True).select_related('com', 'contact', 'created_by')

            note_type = request.query_params.get('note_type')
            if note_type:
                qs = qs.filter(note_type__iexact=note_type)

            is_pinned = request.query_params.get('is_pinned')
            if is_pinned is not None:
                is_pinned_bool = is_pinned.lower() in ['true', '1']
                qs = qs.filter(is_pinned=is_pinned_bool)

            search = request.query_params.get('search')
            if search:
                qs = qs.filter(Q(subject__icontains=search) | Q(note_text__icontains=search))

            serializer = app_serializers.TblCompanyNotesSerializer(qs, many=True)
            return Response(
                {"success": True, "message": "Company notes retrieved successfully.", "data": serializer.data},
                status=status.HTTP_200_OK
            )
        except Exception as e:
            return Response({"success": False, "message": str(e), "data": []}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        request=app_serializers.TblCompanyNotesSerializer,
        responses={201: app_serializers.TblCompanyNotesSerializer}
    )
    def post(self, request, *args, **kwargs):
        try:
            data = request.data.copy()
            if 'company_id' in data and 'com' not in data:
                data['com'] = data['company_id']

            serializer = app_serializers.TblCompanyNotesSerializer(data=data)
            if serializer.is_valid():
                note = serializer.save(created_by=request.user)
                return Response(
                    {"success": True, "message": "Company note created successfully.", "data": app_serializers.TblCompanyNotesSerializer(note).data},
                    status=status.HTTP_201_CREATED
                )
            return Response({"success": False, "message": "Validation failed.", "errors": serializer.errors}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"success": False, "message": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class TblCompanyNotesDetailAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, pk, *args, **kwargs):
        try:
            note = get_object_or_404(app_models.TblCompanyNotes, pk=pk, deleted=False)
            serializer = app_serializers.TblCompanyNotesSerializer(note)
            return Response({"success": True, "data": serializer.data}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"success": False, "message": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    def put(self, request, pk, *args, **kwargs):
        try:
            note = get_object_or_404(app_models.TblCompanyNotes, pk=pk, deleted=False)
            serializer = app_serializers.TblCompanyNotesSerializer(note, data=request.data, partial=True)
            if serializer.is_valid():
                updated_note = serializer.save(last_updated_by=request.user)
                return Response({"success": True, "message": "Company note updated successfully.", "data": app_serializers.TblCompanyNotesSerializer(updated_note).data}, status=status.HTTP_200_OK)
            return Response({"success": False, "errors": serializer.errors}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"success": False, "message": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, pk, *args, **kwargs):
        try:
            note = get_object_or_404(app_models.TblCompanyNotes, pk=pk, deleted=False)
            note.deleted = True
            note.deleted_by = request.user
            note.deleted_date = timezone.now()
            note.save()
            return Response({"success": True, "message": "Company note deleted successfully."}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"success": False, "message": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class TblCompanyNotesTogglePinAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request, pk, *args, **kwargs):
        try:
            note = get_object_or_404(app_models.TblCompanyNotes, pk=pk, deleted=False)
            note.is_pinned = not note.is_pinned
            note.last_updated_by = request.user
            note.save()
            status_str = "pinned" if note.is_pinned else "unpinned"
            return Response({"success": True, "message": f"Company note {status_str} successfully.", "is_pinned": note.is_pinned}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"success": False, "message": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class TblCompanyActivitiesListCreateAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(name='company_id', type=OpenApiTypes.INT, required=True, description="Company ID (COM_ID)"),
            OpenApiParameter(name='status', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='activity_type', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='assigned_to', type=OpenApiTypes.INT, required=False),
            OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False),
        ],
        responses={200: app_serializers.TblCompanyActivitiesSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            company_id = request.query_params.get('company_id')
            if not company_id:
                return Response(
                    {"success": False, "message": "company_id query parameter is required.", "data": []},
                    status=status.HTTP_400_BAD_REQUEST
                )

            qs = app_models.TblCompanyActivities.objects.filter(
                com_id=company_id
            ).exclude(deleted=True).select_related('com', 'contact', 'created_by', 'assigned_to')

            activity_status = request.query_params.get('status')
            if activity_status:
                qs = qs.filter(status__iexact=activity_status)

            activity_type = request.query_params.get('activity_type')
            if activity_type:
                qs = qs.filter(activity_type__iexact=activity_type)

            assigned_to = request.query_params.get('assigned_to')
            if assigned_to:
                qs = qs.filter(assigned_to_id=assigned_to)

            search = request.query_params.get('search')
            if search:
                qs = qs.filter(Q(title__icontains=search) | Q(description__icontains=search))

            serializer = app_serializers.TblCompanyActivitiesSerializer(qs, many=True)
            return Response(
                {"success": True, "message": "Company activities retrieved successfully.", "data": serializer.data},
                status=status.HTTP_200_OK
            )
        except Exception as e:
            return Response({"success": False, "message": str(e), "data": []}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        request=app_serializers.TblCompanyActivitiesSerializer,
        responses={201: app_serializers.TblCompanyActivitiesSerializer}
    )
    def post(self, request, *args, **kwargs):
        try:
            data = request.data.copy()
            if 'company_id' in data and 'com' not in data:
                data['com'] = data['company_id']

            serializer = app_serializers.TblCompanyActivitiesSerializer(data=data)
            if serializer.is_valid():
                activity = serializer.save(created_by=request.user)
                return Response(
                    {"success": True, "message": "Company activity scheduled successfully.", "data": app_serializers.TblCompanyActivitiesSerializer(activity).data},
                    status=status.HTTP_201_CREATED
                )
            return Response({"success": False, "message": "Validation failed.", "errors": serializer.errors}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"success": False, "message": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class TblCompanyActivitiesDetailAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, pk, *args, **kwargs):
        try:
            activity = get_object_or_404(app_models.TblCompanyActivities, pk=pk, deleted=False)
            serializer = app_serializers.TblCompanyActivitiesSerializer(activity)
            return Response({"success": True, "data": serializer.data}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"success": False, "message": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    def put(self, request, pk, *args, **kwargs):
        try:
            activity = get_object_or_404(app_models.TblCompanyActivities, pk=pk, deleted=False)
            serializer = app_serializers.TblCompanyActivitiesSerializer(activity, data=request.data, partial=True)
            if serializer.is_valid():
                updated_act = serializer.save(last_updated_by=request.user)
                return Response({"success": True, "message": "Company activity updated successfully.", "data": app_serializers.TblCompanyActivitiesSerializer(updated_act).data}, status=status.HTTP_200_OK)
            return Response({"success": False, "errors": serializer.errors}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"success": False, "message": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, pk, *args, **kwargs):
        try:
            activity = get_object_or_404(app_models.TblCompanyActivities, pk=pk, deleted=False)
            activity.deleted = True
            activity.deleted_by = request.user
            activity.deleted_date = timezone.now()
            activity.save()
            return Response({"success": True, "message": "Company activity deleted successfully."}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"success": False, "message": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class TblCompanyActivitiesCompleteAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request, pk, *args, **kwargs):
        try:
            activity = get_object_or_404(app_models.TblCompanyActivities, pk=pk, deleted=False)
            activity.status = 'Completed'
            activity.completed_date = timezone.now()
            activity.last_updated_by = request.user
            activity.save()
            return Response(
                {"success": True, "message": "Company activity marked as completed.", "data": app_serializers.TblCompanyActivitiesSerializer(activity).data},
                status=status.HTTP_200_OK
            )
        except Exception as e:
            return Response({"success": False, "message": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class TblCompanyHistoryListAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(name='company_id', type=OpenApiTypes.INT, required=True, description="Company ID (COM_ID)"),
            OpenApiParameter(name='event_type', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='from_date', type=OpenApiTypes.DATE, required=False),
            OpenApiParameter(name='to_date', type=OpenApiTypes.DATE, required=False),
            OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False),
        ],
        responses={200: app_serializers.TblCompanyHistorySerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            company_id = request.query_params.get('company_id')
            if not company_id:
                return Response(
                    {"success": False, "message": "company_id query parameter is required.", "data": []},
                    status=status.HTTP_400_BAD_REQUEST
                )

            qs = app_models.TblCompanyHistory.objects.filter(
                com_id=company_id
            ).select_related('com', 'created_by')

            event_type = request.query_params.get('event_type')
            if event_type:
                qs = qs.filter(event_type__iexact=event_type)

            from_date = request.query_params.get('from_date')
            to_date = request.query_params.get('to_date')
            if from_date:
                qs = qs.filter(created_date__date__gte=from_date)
            if to_date:
                qs = qs.filter(created_date__date__lte=to_date)

            search = request.query_params.get('search')
            if search:
                qs = qs.filter(Q(event_summary__icontains=search) | Q(event_type__icontains=search))

            serializer = app_serializers.TblCompanyHistorySerializer(qs, many=True)
            return Response(
                {"success": True, "message": "Company history retrieved successfully.", "data": serializer.data},
                status=status.HTTP_200_OK
            )
        except Exception as e:
            return Response({"success": False, "message": str(e), "data": []}, status=status.HTTP_400_BAD_REQUEST)


class TblCompanyMailListAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(name='company_id', type=OpenApiTypes.INT, required=True, description="Company ID (COM_ID)"),
            OpenApiParameter(name='direction', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='status', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False),
        ],
        responses={200: app_serializers.TblCompanyMailSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            company_id = request.query_params.get('company_id')
            if not company_id:
                return Response(
                    {"success": False, "message": "company_id query parameter is required.", "data": []},
                    status=status.HTTP_400_BAD_REQUEST
                )

            qs = app_models.TblCompanyMail.objects.filter(
                com_id=company_id
            ).exclude(deleted=True).select_related('com', 'contact', 'created_by')

            direction = request.query_params.get('direction')
            if direction:
                qs = qs.filter(direction__iexact=direction)

            mail_status = request.query_params.get('status')
            if mail_status:
                qs = qs.filter(status__iexact=mail_status)

            search = request.query_params.get('search')
            if search:
                qs = qs.filter(Q(subject__icontains=search) | Q(recipient_email__icontains=search) | Q(body_text__icontains=search))

            serializer = app_serializers.TblCompanyMailSerializer(qs, many=True)
            return Response(
                {"success": True, "message": "Company emails retrieved successfully.", "data": serializer.data},
                status=status.HTTP_200_OK
            )
        except Exception as e:
            return Response({"success": False, "message": str(e), "data": []}, status=status.HTTP_400_BAD_REQUEST)


class TblCompanyMailSendAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=app_serializers.CompanyMailSendSerializer,
        responses={201: app_serializers.TblCompanyMailSerializer}
    )
    def post(self, request, *args, **kwargs):
        try:
            serializer = app_serializers.CompanyMailSendSerializer(data=request.data)
            if not serializer.is_valid():
                return Response({"success": False, "message": "Validation failed.", "errors": serializer.errors}, status=status.HTTP_400_BAD_REQUEST)

            vdata = serializer.validated_data
            company = get_object_or_404(app_models.TblMasterCompanydetails, pk=vdata['company_id'])
            contact = None
            if vdata.get('contact_id'):
                contact = app_models.TblMasterCompanycontacts.objects.filter(pk=vdata['contact_id']).first()

            sender_email = getattr(request.user, 'email', None) or 'noreply@indraerp.com'
            recipient_email = vdata['recipient_email']
            cc_email = vdata.get('cc_email', '')
            bcc_email = vdata.get('bcc_email', '')
            subject = vdata['subject']
            body_html = vdata['body_html']
            attachments = vdata.get('attachments', [])

            mail_record = app_models.TblCompanyMail.objects.create(
                com=company,
                contact=contact,
                sender_email=sender_email,
                recipient_email=recipient_email,
                cc_email=cc_email,
                bcc_email=bcc_email,
                subject=subject,
                body_html=body_html,
                direction='Outbound',
                status='Sent',
                sent_date=timezone.now(),
                attachments=attachments,
                created_by=request.user
            )

            try:
                cc_list = [x.strip() for x in cc_email.split(',') if x.strip()] if cc_email else []
                bcc_list = [x.strip() for x in bcc_email.split(',') if x.strip()] if bcc_email else []
                
                msg = EmailMultiAlternatives(
                    subject=subject,
                    body=body_html,
                    from_email=sender_email,
                    to=[recipient_email],
                    cc=cc_list,
                    bcc=bcc_list
                )
                msg.attach_alternative(body_html, "text/html")
                msg.send(fail_silently=True)
            except Exception as mail_err:
                mail_record.status = 'Failed'
                mail_record.save()

            return Response(
                {"success": True, "message": "Email dispatched and logged successfully.", "data": app_serializers.TblCompanyMailSerializer(mail_record).data},
                status=status.HTTP_201_CREATED
            )
        except Exception as e:
            return Response({"success": False, "message": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class TblCompanyMailDetailAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, pk, *args, **kwargs):
        try:
            mail = get_object_or_404(app_models.TblCompanyMail, pk=pk, deleted=False)
            serializer = app_serializers.TblCompanyMailSerializer(mail)
            return Response({"success": True, "data": serializer.data}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"success": False, "message": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, pk, *args, **kwargs):
        try:
            mail = get_object_or_404(app_models.TblCompanyMail, pk=pk, deleted=False)
            mail.deleted = True
            mail.save()
            return Response({"success": True, "message": "Company email record deleted successfully."}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"success": False, "message": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class TblPaymentTermsExport(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, *args, **kwargs):
        return self._export(request)

    def post(self, request, *args, **kwargs):
        return self._export(request)

    def _export(self, request):
        try:
            import csv
            import io
            data = {}
            if hasattr(request, 'query_params') and request.query_params:
                data.update(request.query_params.dict() if hasattr(request.query_params, 'dict') else dict(request.query_params))
            if hasattr(request, 'data') and isinstance(request.data, dict) and request.data:
                data.update(request.data)

            search = str(data.get('search', '') or '').strip()
            qs = app_models.TblPaymentTerms.objects.filter(deleted=False).order_by('-id')
            if search:
                qs = qs.filter(
                    Q(pt_code__icontains=search) |
                    Q(pt_name__icontains=search) |
                    Q(pt_details__icontains=search)
                )

            stream = io.StringIO()
            stream.write('\ufeff')
            writer = csv.writer(stream)
            writer.writerow([
                "Code", "Payment Name", "Credit Days", "Discount Type", "Discount %",
                "Discount Amount", "Discount Days", "Is Advance", "Advance Type",
                "Advance %", "Advance Amount", "Details", "Created Date"
            ])
            for item in qs:
                writer.writerow([
                    item.pt_code or "",
                    item.pt_name or "",
                    item.pt_credit_days or 0,
                    item.pt_discount_type or "",
                    item.pt_discount_per or 0,
                    item.pt_discount_amount or 0,
                    item.pt_discount_days or 0,
                    "Yes" if item.pt_is_advance else "No",
                    item.pt_advance_type or "",
                    item.pt_advance_per or 0,
                    item.pt_advance_amount or 0,
                    item.pt_details or "",
                    item.created_date.strftime("%Y-%m-%d %H:%M:%S") if item.created_date else ""
                ])

            filename = f"payment_terms_{timezone.now().strftime('%Y%m%d_%H%M%S')}.csv"
            response = HttpResponse(stream.getvalue(), content_type='text/csv; charset=utf-8')
            response['Content-Disposition'] = f'attachment; filename="{filename}"'
            return response
        except Exception as e:
            return HttpResponse(JSONRenderer().render({"Error": str(e)}), content_type='application/json', status=status.HTTP_400_BAD_REQUEST)


class TblStoremasterExport(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, *args, **kwargs):
        return self._export(request)

    def post(self, request, *args, **kwargs):
        return self._export(request)

    def _export(self, request):
        try:
            import csv
            import io
            data = {}
            if hasattr(request, 'query_params') and request.query_params:
                data.update(request.query_params.dict() if hasattr(request.query_params, 'dict') else dict(request.query_params))
            if hasattr(request, 'data') and isinstance(request.data, dict) and request.data:
                data.update(request.data)

            search = str(data.get('search', '') or '').strip()
            qs = app_models.TblStoremaster.objects.filter(
                Q(sm_delete_status=0) | Q(sm_delete_status__isnull=True)
            ).order_by('-id')
            if search:
                qs = qs.filter(
                    Q(sm_code__icontains=search) |
                    Q(sm_name__icontains=search) |
                    Q(sm_city__icontains=search) |
                    Q(sm_state__icontains=search) |
                    Q(sm_country__icontains=search)
                )

            stream = io.StringIO()
            stream.write('\ufeff')
            writer = csv.writer(stream)
            writer.writerow([
                "Code", "Store Name", "Store User", "Address Line 1", "Address Line 2",
                "City", "State", "Country", "Zip Code", "Status", "Entered Date"
            ])
            for item in qs:
                writer.writerow([
                    item.sm_code or "",
                    item.sm_name or "",
                    item.sm_store_user or "",
                    item.sm_addressline1 or "",
                    item.sm_addressline2 or "",
                    item.sm_city or "",
                    item.sm_state or "",
                    item.sm_country or "",
                    item.sm_zipcode or "",
                    "Active" if item.sm_activeflag is not False else "Inactive",
                    item.sm_entered_date.strftime("%Y-%m-%d %H:%M:%S") if item.sm_entered_date else ""
                ])

            filename = f"stores_export_{timezone.now().strftime('%Y%m%d_%H%M%S')}.csv"
            response = HttpResponse(stream.getvalue(), content_type='text/csv; charset=utf-8')
            response['Content-Disposition'] = f'attachment; filename="{filename}"'
            return response
        except Exception as e:
            return HttpResponse(JSONRenderer().render({"Error": str(e)}), content_type='application/json', status=status.HTTP_400_BAD_REQUEST)


class TblProductcatalogMasterExport(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, *args, **kwargs):
        return self._export(request)

    def post(self, request, *args, **kwargs):
        return self._export(request)

    def _export(self, request):
        try:
            import csv
            import io
            data = {}
            if hasattr(request, 'query_params') and request.query_params:
                data.update(request.query_params.dict() if hasattr(request.query_params, 'dict') else dict(request.query_params))
            if hasattr(request, 'data') and isinstance(request.data, dict) and request.data:
                data.update(request.data)

            search = str(data.get('search', '') or '').strip()
            qs = app_models.TblProductcatalogMaster.objects.filter(deleted=False).order_by('-id')
            if search:
                qs = qs.filter(
                    Q(pc_catalogue_code__icontains=search) |
                    Q(pc_name__icontains=search) |
                    Q(pc_description__icontains=search)
                )

            stream = io.StringIO()
            stream.write('\ufeff')
            writer = csv.writer(stream)
            writer.writerow([
                "Catalog Code", "Catalog Name", "Description", "Type", "Validity Date", "Status", "Created Date"
            ])
            for item in qs:
                type_label = "Supplier" if item.pc_catalog_type == 1 else ("Customer" if item.pc_catalog_type == 2 else "Internal")
                writer.writerow([
                    item.pc_catalogue_code or item.pc_code or "",
                    item.pc_name or "",
                    item.pc_description or "",
                    type_label,
                    item.validity_date.strftime("%Y-%m-%d") if item.validity_date else "",
                    "Active" if item.active_status is not False else "Inactive",
                    item.created_date.strftime("%Y-%m-%d %H:%M:%S") if item.created_date else ""
                ])

            filename = f"product_catalogs_{timezone.now().strftime('%Y%m%d_%H%M%S')}.csv"
            response = HttpResponse(stream.getvalue(), content_type='text/csv; charset=utf-8')
            response['Content-Disposition'] = f'attachment; filename="{filename}"'
            return response
        except Exception as e:
            return HttpResponse(JSONRenderer().render({"Error": str(e)}), content_type='application/json', status=status.HTTP_400_BAD_REQUEST)


class TblSalesTargetExport(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, *args, **kwargs):
        return self._export(request)

    def post(self, request, *args, **kwargs):
        return self._export(request)

    def _export(self, request):
        try:
            import csv
            import io
            data = {}
            if hasattr(request, 'query_params') and request.query_params:
                data.update(request.query_params.dict() if hasattr(request.query_params, 'dict') else dict(request.query_params))
            if hasattr(request, 'data') and isinstance(request.data, dict) and request.data:
                data.update(request.data)

            search = str(data.get('search', '') or '').strip()
            fy = str(data.get('financial_year') or data.get('fy') or '').strip()
            qs = app_models.TblSalesTarget.objects.filter(deleted=False).order_by('-id')
            if search:
                qs = qs.filter(
                    Q(group_target_id__icontains=search) |
                    Q(st_product_group_name__icontains=search) |
                    Q(financial_year__icontains=search)
                )
            if fy and fy.lower() != 'all':
                qs = qs.filter(financial_year=fy)

            stream = io.StringIO()
            stream.write('\ufeff')
            writer = csv.writer(stream)
            writer.writerow([
                "Target ID", "Group Target ID", "Financial Year", "Sales Org ID", "Employee ID",
                "Product Group", "Annual Target", "M1 (Apr)", "M2 (May)", "M3 (Jun)",
                "M4 (Jul)", "M5 (Aug)", "M6 (Sep)", "M7 (Oct)", "M8 (Nov)", "M9 (Dec)",
                "M10 (Jan)", "M11 (Feb)", "M12 (Mar)", "Created Date"
            ])
            for item in qs:
                writer.writerow([
                    item.id,
                    item.group_target_id or "",
                    item.financial_year or "",
                    item.org_id or "",
                    item.st_emp_id or "",
                    item.st_product_group_name or "",
                    item.sales_target or 0,
                    item.st_m1 or 0,
                    item.st_m2 or 0,
                    item.st_m3 or 0,
                    item.st_m4 or 0,
                    item.st_m5 or 0,
                    item.st_m6 or 0,
                    item.st_m7 or 0,
                    item.st_m8 or 0,
                    item.st_m9 or 0,
                    item.st_m10 or 0,
                    item.st_m11 or 0,
                    item.st_m12 or 0,
                    item.created_date.strftime("%Y-%m-%d %H:%M:%S") if item.created_date else ""
                ])

            filename = f"sales_targets_{timezone.now().strftime('%Y%m%d_%H%M%S')}.csv"
            response = HttpResponse(stream.getvalue(), content_type='text/csv; charset=utf-8')
            response['Content-Disposition'] = f'attachment; filename="{filename}"'
            return response
        except Exception as e:
            return HttpResponse(JSONRenderer().render({"Error": str(e)}), content_type='application/json', status=status.HTTP_400_BAD_REQUEST)


class TblSalesOrganizationExport(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, *args, **kwargs):
        return self._export(request)

    def post(self, request, *args, **kwargs):
        return self._export(request)

    def _export(self, request):
        try:
            import csv
            import io
            data = {}
            if hasattr(request, 'query_params') and request.query_params:
                data.update(request.query_params.dict() if hasattr(request.query_params, 'dict') else dict(request.query_params))
            if hasattr(request, 'data') and isinstance(request.data, dict) and request.data:
                data.update(request.data)

            search = str(data.get('search', '') or '').strip()
            qs = app_models.TblSalesOrganization.objects.filter(deleted=False).order_by('-id')
            if search:
                qs = qs.filter(
                    Q(org_code__icontains=search) |
                    Q(org_name__icontains=search) |
                    Q(sales_organization__icontains=search)
                )

            stream = io.StringIO()
            stream.write('\ufeff')
            writer = csv.writer(stream)
            writer.writerow(["Org Code", "Org Name", "Org Type", "Org Head ID", "Sales Organization", "Created Date"])
            for item in qs:
                writer.writerow([
                    item.org_code or "",
                    item.org_name or "",
                    item.org_type or "",
                    item.org_head_id or "",
                    item.sales_organization or "",
                    item.created_date.strftime("%Y-%m-%d %H:%M:%S") if item.created_date else ""
                ])

            filename = f"sales_organizations_{timezone.now().strftime('%Y%m%d_%H%M%S')}.csv"
            response = HttpResponse(stream.getvalue(), content_type='text/csv; charset=utf-8')
            response['Content-Disposition'] = f'attachment; filename="{filename}"'
            return response
        except Exception as e:
            return HttpResponse(JSONRenderer().render({"Error": str(e)}), content_type='application/json', status=status.HTTP_400_BAD_REQUEST)


class ConfigExportUnifiedAPIView(APIView):
    """
    Unified Export Endpoint for Configuration Masters:
    Accepts GET or POST with ?entity=company|contact|product|forwarder|payment_terms|store|catalog|target|sales_org
    Passes through all query parameters and request body filters to the corresponding master exporter.
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name='entity',
                type=OpenApiTypes.STR,
                required=True,
                description="Master entity to export: 'company', 'contact', 'product', 'forwarder', 'payment_terms', 'store', 'product_catalog', 'sales_target', 'sales_organization'"
            ),
            OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False, description="Search term"),
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False, description="Start date (YYYY-MM-DD)"),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False, description="End date (YYYY-MM-DD)"),
        ],
        responses={200: OpenApiTypes.BINARY}
    )
    def post(self, request, *args, **kwargs):
        return self._dispatch_export(request)

    def get(self, request, *args, **kwargs):
        return self._dispatch_export(request)

    def _dispatch_export(self, request):
        params = {}
        if hasattr(request, 'query_params') and request.query_params:
            params.update(request.query_params.dict() if hasattr(request.query_params, 'dict') else dict(request.query_params))
        if hasattr(request, 'data') and isinstance(request.data, dict) and request.data:
            params.update(request.data)

        entity = str(params.get('entity') or params.get('type') or params.get('module') or params.get('table') or '').strip().lower()

        if entity in ['company', 'companies', 'account', 'accounts', 'tblmastercompanydetails']:
            exporter = TblMasterCompanydetailsExport()
            fn = getattr(exporter, '_export', None) or getattr(exporter, '_export_csv')
            return fn(request)
        elif entity in ['contact', 'contacts', 'tblmastercompanycontacts']:
            exporter = TblMasterCompanycontactsExport()
            fn = getattr(exporter, '_export', None) or getattr(exporter, '_export_csv')
            return fn(request)
        elif entity in ['product', 'products', 'tblproductmaster']:
            exporter = TblProductMasterExport()
            fn = getattr(exporter, '_export', None) or getattr(exporter, '_export_csv')
            return fn(request)
        elif entity in ['forwarder', 'forwarders', 'track', 'tracking', 'tblforwardertrackcontainer']:
            exporter = TblForwarderTrackContainerExport()
            fn = getattr(exporter, '_export', None) or getattr(exporter, '_export_csv')
            return fn(request)
        elif entity in ['payment_terms', 'paymentterms', 'tblpaymentterms', 'payment_term', 'payments']:
            exporter = TblPaymentTermsExport()
            fn = getattr(exporter, '_export', None) or getattr(exporter, '_export_csv')
            return fn(request)
        elif entity in ['store', 'stores', 'store_master', 'storemaster', 'tblstoremaster', 'tblstoredetails']:
            exporter = TblStoremasterExport()
            fn = getattr(exporter, '_export', None) or getattr(exporter, '_export_csv')
            return fn(request)
        elif entity in ['product_catalog', 'productcatalog', 'tblproductcatalogmaster', 'catalog', 'catalogs']:
            exporter = TblProductcatalogMasterExport()
            fn = getattr(exporter, '_export', None) or getattr(exporter, '_export_csv')
            return fn(request)
        elif entity in ['sales_target', 'salestarget', 'tblsalestarget', 'target', 'targets']:
            exporter = TblSalesTargetExport()
            fn = getattr(exporter, '_export', None) or getattr(exporter, '_export_csv')
            return fn(request)
        elif entity in ['sales_organization', 'salesorganization', 'tblsalesorganization', 'sales_org', 'org']:
            exporter = TblSalesOrganizationExport()
            fn = getattr(exporter, '_export', None) or getattr(exporter, '_export_csv')
            return fn(request)
        else:
            return Response(
                {
                    "error": f"Invalid or missing entity: '{entity}'.",
                    "supported_entities": [
                        "company (or accounts)",
                        "contact (or contacts)",
                        "product (or products)",
                        "forwarder (or tracking)",
                        "payment_terms",
                        "store (or store_master)",
                        "product_catalog (or catalog)",
                        "sales_target (or target)",
                        "sales_organization"
                    ]
                },
                status=status.HTTP_400_BAD_REQUEST
            )




