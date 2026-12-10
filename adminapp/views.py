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
from . import models as app_models
from . import serializers as app_serializers


#===================TblSystemsetup Model API's===============================#
class TblSystemsetupCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated] 

    def _invalidate_cache(self):
        cache.clear()

    @extend_schema(request=app_serializers.TblSystemsetupSerializer, responses={201: app_serializers.TblSystemsetupSerializer})
    def post(self, request, *args, **kwargs):
        serializer = app_serializers.TblSystemsetupSerializer(data=request.data, context={'request': request})
        if serializer.is_valid():
            serializer.save()
            self._invalidate_cache()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[
            OpenApiParameter(name='id', type=OpenApiTypes.STR, required=False, description="ID of the item"),
            OpenApiParameter(name='as_list', type=OpenApiTypes.BOOL, required=False, description="Return as list array")
        ],
        responses={200: app_serializers.TblSystemsetupAdditionalSerializer(many=False)}
    )
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            as_list = request.query_params.get('as_list') or request.query_params.get('list')
            if id:
                module = get_object_or_404(app_models.TblSystemsetup.objects.select_related('bankdetails'), pk=id)
                serializer = app_serializers.TblSystemsetupAdditionalSerializer(module, context={'request': request})
                return Response(serializer.data)
            elif as_list:
                modules = list(app_models.TblSystemsetup.objects.select_related('bankdetails').all().order_by('-id')[:1000])
                serializer = app_serializers.TblSystemsetupAdditionalSerializer(modules, many=True, context={'request': request})
                return Response(serializer.data)
            else:
                module = app_models.TblSystemsetup.objects.select_related('bankdetails').first()
                if not module:
                    return Response({}, status=status.HTTP_200_OK)
                serializer = app_serializers.TblSystemsetupAdditionalSerializer(module, context={'request': request})
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblSystemsetupSerializer, responses={200: app_serializers.TblSystemsetupSerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id')
            if not id:
                # Fall back to active setup if id is omitted in single-setup edit
                module = app_models.TblSystemsetup.objects.first()
                if not module:
                    return Response({"Error": "No setup record found to update"}, status=status.HTTP_404_NOT_FOUND)
            else:
                module = get_object_or_404(app_models.TblSystemsetup, pk=id)
            serializer = app_serializers.TblSystemsetupSerializer(instance=module, data=request.data, partial=True, context={'request': request})
            if serializer.is_valid():
                serializer.save()
                self._invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblSystemsetupSerializer, responses={200: app_serializers.TblSystemsetupSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            id = request.data.get('id')
            if not id:
                module = app_models.TblSystemsetup.objects.first()
                if not module:
                    return Response({"Error": "No setup record found to update"}, status=status.HTTP_404_NOT_FOUND)
            else:
                module = get_object_or_404(app_models.TblSystemsetup, pk=id)
            serializer = app_serializers.TblSystemsetupSerializer(instance=module, data=request.data, partial=True, context={'request': request})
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
            module = get_object_or_404(app_models.TblSystemsetup, pk=id)
            module.delete()
            self._invalidate_cache()
            return Response({"message": "Deleted successfully"}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class TblSystemsetupTestConnection(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=OpenApiTypes.OBJECT,
        responses={200: OpenApiTypes.OBJECT}
    )
    def post(self, request, *args, **kwargs):
        try:
            from services.system_email_service import test_system_smtp_connection
            data = request.data or {}
            host = data.get('smtphostname')
            port = data.get('smtpport')
            username = data.get('emailid')
            password = data.get('emailpassword')
            use_ssl = data.get('use_ssl')
            use_tls = data.get('use_tls')

            success, message = test_system_smtp_connection(
                host=host,
                port=port,
                username=username,
                password=password,
                use_ssl=use_ssl,
                use_tls=use_tls
            )
            if success:
                return Response({"success": True, "message": message}, status=status.HTTP_200_OK)
            return Response({"success": False, "message": message}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"success": False, "message": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class TblSystemsetupSendTestEmail(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=OpenApiTypes.OBJECT,
        responses={200: OpenApiTypes.OBJECT},
        description="Sends a live test notification or test approval email using System Setup configuration."
    )
    def post(self, request, *args, **kwargs):
        data = request.data or {}
        recipient_email = data.get('recipient_email')
        test_type = data.get('test_type', 'NOTIFICATION')

        if not recipient_email or not str(recipient_email).strip():
            return Response({"success": False, "message": "recipient_email is required."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            from services.system_email_service import send_test_email
            success, message = send_test_email(to_email=recipient_email.strip(), test_type=test_type)
            if success:
                return Response({
                    "success": True,
                    "message": f"Test {test_type.lower()} email successfully dispatched to {recipient_email}!"
                }, status=status.HTTP_200_OK)
            return Response({
                "success": False,
                "message": f"Failed to send test email: {message}"
            }, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"success": False, "message": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class TblSystemsetupAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblSystemsetup.objects.select_related('bankdetails', 'created_by', 'last_updated_by', 'deleted_by').all().order_by('-id')
    serializer_class = app_serializers.TblSystemsetupAdditionalSerializer

    @extend_schema(
        responses={200: app_serializers.TblSystemsetupAdditionalSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            page = request.query_params.get('page', '1')
            cache_key = f"tblsystemsetup_additional_page_{page}"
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

class TblSystemsetupSearch(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblSystemsetup.objects.all()
    serializer_class = app_serializers.TblSystemsetupSerializer

    @extend_schema(
        parameters=[OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False)],
        responses={200: app_serializers.TblSystemsetupSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = data.get('search', '')
            cache_key = f"tblsystemsetup_search_{search}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            module = list(app_models.TblSystemsetup.objects.filter(Q(company_name__icontains=search) | Q(company_address_line_1__icontains=search) | Q(company_address_line_2__icontains=search)).order_by('-id')[:1000])
            serialize = app_serializers.TblSystemsetupSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblSystemsetupFilter(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblSystemsetup.objects.all()
    serializer_class = app_serializers.TblSystemsetupSerializer
    
    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False)
        ],
        responses={200: app_serializers.TblSystemsetupSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            from_val = data.get('from', '')
            to_val = data.get('to', '')
            cache_key = f"tblsystemsetup_filter_{from_val}_{to_val}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblSystemsetup.objects.all().order_by('-id')
            if from_val and to_val: qs = qs.filter(Q(created_date__range=[from_val, to_val]))
            module = list(qs[:1000])
            serialize = app_serializers.TblSystemsetupSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

#===================TblDocumentMaster Model API's===============================#
class TblDocumentMasterCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated] 

    def _invalidate_cache(self):
        cache.clear()

    @extend_schema(request=app_serializers.TblDocumentMasterSerializer, responses={201: app_serializers.TblDocumentMasterSerializer})
    def post(self, request, *args, **kwargs):
        serializer = app_serializers.TblDocumentMasterSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            self._invalidate_cache()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=False, description="ID of the item")],
        responses={200: app_serializers.TblDocumentMasterSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            if id:
                module = get_object_or_404(app_models.TblDocumentMaster, pk=id)
                serializer = app_serializers.TblDocumentMasterSerializer(module)
                return Response(serializer.data)
            else:
                modules = list(app_models.TblDocumentMaster.objects.all().order_by('-id')[:1000])
                serializer = app_serializers.TblDocumentMasterSerializer(modules, many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblDocumentMasterSerializer, responses={200: app_serializers.TblDocumentMasterSerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblDocumentMaster, pk=id)
            serializer = app_serializers.TblDocumentMasterSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                self._invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblDocumentMasterSerializer, responses={200: app_serializers.TblDocumentMasterSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblDocumentMaster, pk=id)
            serializer = app_serializers.TblDocumentMasterSerializer(instance=module, data=request.data, partial=True)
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
            module = get_object_or_404(app_models.TblDocumentMaster, pk=id)
            module.delete()
            self._invalidate_cache()
            return Response({"message": "Deleted successfully"}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class TblDocumentMasterAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblDocumentMaster.objects.all().order_by('-id')
    serializer_class = app_serializers.TblDocumentMasterAdditionalSerializer

    @extend_schema(
        responses={200: app_serializers.TblDocumentMasterAdditionalSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            page = request.query_params.get('page', '1')
            cache_key = f"tbldocumentmaster_additional_page_{page}"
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

class TblDocumentMasterSearch(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblDocumentMaster.objects.all()
    serializer_class = app_serializers.TblDocumentMasterSerializer

    @extend_schema(
        parameters=[OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False)],
        responses={200: app_serializers.TblDocumentMasterSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = data.get('search', '')
            cache_key = f"tbldocumentmaster_search_{search}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            module = list(app_models.TblDocumentMaster.objects.filter(Q(autogen_formname__icontains=search) | Q(autogen_type__icontains=search) | Q(autogen_prefix__icontains=search)).order_by('-id')[:1000])
            serialize = app_serializers.TblDocumentMasterSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblDocumentMasterFilter(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblDocumentMaster.objects.all()
    serializer_class = app_serializers.TblDocumentMasterSerializer
    
    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False)
        ],
        responses={200: app_serializers.TblDocumentMasterSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            from_val = data.get('from', '')
            to_val = data.get('to', '')
            cache_key = f"tbldocumentmaster_filter_{from_val}_{to_val}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblDocumentMaster.objects.all().order_by('-id')
            if from_val and to_val: qs = qs.filter(Q(pk__range=[from_val, to_val]))
            module = list(qs[:1000])
            serialize = app_serializers.TblDocumentMasterSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

#===================TblMasterRole Model API's===============================#
class TblMasterRoleCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated] 

    def _invalidate_cache(self):
        cache.clear()

    @extend_schema(request=app_serializers.TblMasterRoleSerializer, responses={201: app_serializers.TblMasterRoleSerializer})
    def post(self, request, *args, **kwargs):
        serializer = app_serializers.TblMasterRoleSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            self._invalidate_cache()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=False, description="ID of the item")],
        responses={200: app_serializers.TblMasterRoleSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            if id:
                module = get_object_or_404(app_models.TblMasterRole, pk=id)
                serializer = app_serializers.TblMasterRoleSerializer(module)
                return Response(serializer.data)
            else:
                modules = list(app_models.TblMasterRole.objects.all().order_by('-id')[:1000])
                serializer = app_serializers.TblMasterRoleSerializer(modules, many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblMasterRoleSerializer, responses={200: app_serializers.TblMasterRoleSerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblMasterRole, pk=id)
            serializer = app_serializers.TblMasterRoleSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                self._invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblMasterRoleSerializer, responses={200: app_serializers.TblMasterRoleSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblMasterRole, pk=id)
            serializer = app_serializers.TblMasterRoleSerializer(instance=module, data=request.data, partial=True)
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
            module = get_object_or_404(app_models.TblMasterRole, pk=id)
            module.delete()
            self._invalidate_cache()
            return Response({"message": "Deleted successfully"}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class TblMasterRoleAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblMasterRole.objects.select_related('created_by', 'last_updated_by', 'deleted_by').all().order_by('-id')
    serializer_class = app_serializers.TblMasterRoleAdditionalSerializer

    @extend_schema(
        responses={200: app_serializers.TblMasterRoleAdditionalSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            page = request.query_params.get('page', '1')
            cache_key = f"tblmasterrole_additional_page_{page}"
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

class TblMasterRoleSearch(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblMasterRole.objects.all()
    serializer_class = app_serializers.TblMasterRoleSerializer

    @extend_schema(
        parameters=[OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False)],
        responses={200: app_serializers.TblMasterRoleSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = data.get('search', '')
            cache_key = f"tblmasterrole_search_{search}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            module = list(app_models.TblMasterRole.objects.filter(Q(role_name__icontains=search) | Q(role_description__icontains=search) | Q(machine_name__icontains=search)).order_by('-id')[:1000])
            serialize = app_serializers.TblMasterRoleSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblMasterRoleFilter(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblMasterRole.objects.all()
    serializer_class = app_serializers.TblMasterRoleSerializer
    
    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False)
        ],
        responses={200: app_serializers.TblMasterRoleSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            from_val = data.get('from', '')
            to_val = data.get('to', '')
            cache_key = f"tblmasterrole_filter_{from_val}_{to_val}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblMasterRole.objects.all().order_by('-id')
            if from_val and to_val: qs = qs.filter(Q(created_date__range=[from_val, to_val]))
            module = list(qs[:1000])
            serialize = app_serializers.TblMasterRoleSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

#===================TblFormMaster Model API's===============================#
class TblFormMasterCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated] 

    def _invalidate_cache(self):
        cache.clear()

    @extend_schema(request=app_serializers.TblFormMasterSerializer, responses={201: app_serializers.TblFormMasterSerializer})
    def post(self, request, *args, **kwargs):
        serializer = app_serializers.TblFormMasterSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            self._invalidate_cache()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=False, description="ID of the item")],
        responses={200: app_serializers.TblFormMasterSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            if id:
                module = get_object_or_404(app_models.TblFormMaster, pk=id)
                serializer = app_serializers.TblFormMasterSerializer(module)
                return Response(serializer.data)
            else:
                modules = list(app_models.TblFormMaster.objects.all().order_by('-id')[:1000])
                serializer = app_serializers.TblFormMasterSerializer(modules, many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblFormMasterSerializer, responses={200: app_serializers.TblFormMasterSerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblFormMaster, pk=id)
            serializer = app_serializers.TblFormMasterSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                self._invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblFormMasterSerializer, responses={200: app_serializers.TblFormMasterSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblFormMaster, pk=id)
            serializer = app_serializers.TblFormMasterSerializer(instance=module, data=request.data, partial=True)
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
            module = get_object_or_404(app_models.TblFormMaster, pk=id)
            module.delete()
            self._invalidate_cache()
            return Response({"message": "Deleted successfully"}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class TblFormMasterAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblFormMaster.objects.all().order_by('-id')
    serializer_class = app_serializers.TblFormMasterAdditionalSerializer

    @extend_schema(
        responses={200: app_serializers.TblFormMasterAdditionalSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            page = request.query_params.get('page', '1')
            cache_key = f"tblformmaster_additional_page_{page}"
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

class TblFormMasterSearch(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblFormMaster.objects.all()
    serializer_class = app_serializers.TblFormMasterSerializer

    @extend_schema(
        parameters=[OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False)],
        responses={200: app_serializers.TblFormMasterSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = data.get('search', '')
            cache_key = f"tblformmaster_search_{search}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            module = list(app_models.TblFormMaster.objects.filter(Q(form_name__icontains=search) | Q(form_group__icontains=search)).order_by('-id')[:1000])
            serialize = app_serializers.TblFormMasterSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblFormMasterFilter(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblFormMaster.objects.all()
    serializer_class = app_serializers.TblFormMasterSerializer
    
    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False)
        ],
        responses={200: app_serializers.TblFormMasterSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            from_val = data.get('from', '')
            to_val = data.get('to', '')
            cache_key = f"tblformmaster_filter_{from_val}_{to_val}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblFormMaster.objects.all().order_by('-id')
            if from_val and to_val: qs = qs.filter(Q(pk__range=[from_val, to_val]))
            module = list(qs[:1000])
            serialize = app_serializers.TblFormMasterSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

#===================TblSystemsetupBankdetails Model API's===============================#
class TblSystemsetupBankdetailsCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated] 

    def _invalidate_cache(self):
        cache.clear()

    @extend_schema(request=app_serializers.TblSystemsetupBankdetailsSerializer, responses={201: app_serializers.TblSystemsetupBankdetailsSerializer})
    def post(self, request, *args, **kwargs):
        serializer = app_serializers.TblSystemsetupBankdetailsSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            self._invalidate_cache()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=False, description="ID of the item")],
        responses={200: app_serializers.TblSystemsetupBankdetailsSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            if id:
                module = get_object_or_404(app_models.TblSystemsetupBankdetails, pk=id)
                serializer = app_serializers.TblSystemsetupBankdetailsSerializer(module)
                return Response(serializer.data)
            else:
                modules = list(app_models.TblSystemsetupBankdetails.objects.all().order_by('-id')[:1000])
                serializer = app_serializers.TblSystemsetupBankdetailsSerializer(modules, many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblSystemsetupBankdetailsSerializer, responses={200: app_serializers.TblSystemsetupBankdetailsSerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblSystemsetupBankdetails, pk=id)
            serializer = app_serializers.TblSystemsetupBankdetailsSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                self._invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblSystemsetupBankdetailsSerializer, responses={200: app_serializers.TblSystemsetupBankdetailsSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblSystemsetupBankdetails, pk=id)
            serializer = app_serializers.TblSystemsetupBankdetailsSerializer(instance=module, data=request.data, partial=True)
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
            module = get_object_or_404(app_models.TblSystemsetupBankdetails, pk=id)
            module.delete()
            self._invalidate_cache()
            return Response({"message": "Deleted successfully"}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class TblSystemsetupBankdetailsAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblSystemsetupBankdetails.objects.select_related('created_by', 'last_updated_by', 'deleted_by').all().order_by('-id')
    serializer_class = app_serializers.TblSystemsetupBankdetailsAdditionalSerializer

    @extend_schema(
        responses={200: app_serializers.TblSystemsetupBankdetailsAdditionalSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            page = request.query_params.get('page', '1')
            cache_key = f"tblsystemsetupbankdetails_additional_page_{page}"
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

class TblSystemsetupBankdetailsSearch(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblSystemsetupBankdetails.objects.all()
    serializer_class = app_serializers.TblSystemsetupBankdetailsSerializer

    @extend_schema(
        parameters=[OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False)],
        responses={200: app_serializers.TblSystemsetupBankdetailsSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = data.get('search', '')
            cache_key = f"tblsystemsetupbankdetails_search_{search}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            module = list(app_models.TblSystemsetupBankdetails.objects.filter(Q(b_name__icontains=search) | Q(b_account_no__icontains=search) | Q(b_address__icontains=search)).order_by('-id')[:1000])
            serialize = app_serializers.TblSystemsetupBankdetailsSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblSystemsetupBankdetailsFilter(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = app_models.TblSystemsetupBankdetails.objects.all()
    serializer_class = app_serializers.TblSystemsetupBankdetailsSerializer
    
    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='b_pid', type=OpenApiTypes.STR, required=False)
        ],
        responses={200: app_serializers.TblSystemsetupBankdetailsSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            from_val = data.get('from', '')
            to_val = data.get('to', '')
            b_pid_val = data.get('b_pid', '')
            cache_key = f"tblsystemsetupbankdetails_filter_{from_val}_{to_val}_{b_pid_val}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblSystemsetupBankdetails.objects.all().order_by('-id')
            if from_val and to_val: qs = qs.filter(Q(created_date__range=[from_val, to_val]))
            if b_pid_val: qs = qs.filter(systemsetup_set__id=b_pid_val)
            module = list(qs[:1000])
            serialize = app_serializers.TblSystemsetupBankdetailsSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)


class DocumentNumberPreviewAPIView(APIView):
    """
    Returns the preview of the next document number for a given form_name or model_name.
    Does NOT increment sequence numbers in the database.
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(name='form_name', type=OpenApiTypes.STR, required=False, description="Form name in TblDocumentMaster (e.g. 'General Offer', 'Enquiry', 'Quotation')"),
            OpenApiParameter(name='model_name', type=OpenApiTypes.STR, required=False, description="Django model name (e.g. 'TblOffersMaster', 'TblEnquiryheader')"),
            OpenApiParameter(name='type', type=OpenApiTypes.STR, required=False, description="Stage type shorthand (e.g. 'offer', 'enquiry', 'quotation', 'order', 'schedule')"),
        ],
        responses={200: OpenApiTypes.OBJECT}
    )
    def get(self, request, *args, **kwargs):
        from adminapp.document_numbering import DocumentNumberService

        type_aliases = {
            'offer': 'General Offer',
            'supplier_offer': 'General Offer',
            'enquiry': 'Enquiry',
            'quotation': 'Quotation',
            'customer_offer': 'Quotation',
            'order': 'General Order',
            'customer_order': 'General Order',
            'schedule': 'Schedule',
            'shipment': 'Shipment',
            'rfq': 'RFQ',
            'po': 'Purchase Order',
            'goods_inward': 'Goods Inward',
            'packing_list': 'Packing List',
            'item_transfer': 'Item Transfer',
            'debit_note': 'Store',
            'forwarder': 'Forwarder',
            'forwarder_track_container': 'Forwarder',
        }

        form_name = request.query_params.get('form_name')
        model_name = request.query_params.get('model_name')
        stage_type = request.query_params.get('type')

        target = form_name or model_name
        if not target and stage_type:
            target = type_aliases.get(stage_type.lower(), stage_type)

        if not target:
            return Response(
                {"success": False, "error": "form_name, model_name, or type query parameter is required"},
                status=status.HTTP_400_BAD_REQUEST
            )

        preview_code = DocumentNumberService.preview_next_number(target)
        canonical_form = DocumentNumberService.get_form_name(target)

        if not preview_code:
            return Response(
                {"success": False, "error": f"No document sequence configured for '{target}'"},
                status=status.HTTP_404_NOT_FOUND
            )

        return Response({
            "success": True,
            "target": target,
            "form_name": canonical_form,
            "code": preview_code,
        }, status=status.HTTP_200_OK)


