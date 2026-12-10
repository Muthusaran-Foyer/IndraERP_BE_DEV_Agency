from rest_framework.views import APIView
from rest_framework.generics import ListAPIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.pagination import PageNumberPagination
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework.renderers import JSONRenderer
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes
from django.shortcuts import get_object_or_404
from django.http import HttpResponse
from django.db.models import Q
from django.utils import timezone
from django.core.cache import cache
from . import models as app_models
from . import serializers as app_serializers


class EmailMessagePagination(PageNumberPagination):
    page_size = 50
    page_size_query_param = 'page_size'
    max_page_size = 100


#===================TblMailinbox Model API's===============================#
class TblMailinboxCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated] 

    def _invalidate_cache(self):
        cache.clear()

    @extend_schema(request=app_serializers.TblMailinboxSerializer, responses={201: app_serializers.TblMailinboxSerializer})
    def post(self, request, *args, **kwargs):
        serializer = app_serializers.TblMailinboxSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            self._invalidate_cache()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=False, description="ID of the item")],
        responses={200: app_serializers.TblMailinboxSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            if id:
                module = get_object_or_404(app_models.TblMailinbox, pk=id)
                serializer = app_serializers.TblMailinboxSerializer(module)
                return Response(serializer.data)
            else:
                modules = list(app_models.TblMailinbox.objects.all()[:1000])
                serializer = app_serializers.TblMailinboxSerializer(modules, many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblMailinboxSerializer, responses={200: app_serializers.TblMailinboxSerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblMailinbox, pk=id)
            serializer = app_serializers.TblMailinboxSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                self._invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblMailinboxSerializer, responses={200: app_serializers.TblMailinboxSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblMailinbox, pk=id)
            serializer = app_serializers.TblMailinboxSerializer(instance=module, data=request.data, partial=True)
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
            module = get_object_or_404(app_models.TblMailinbox, pk=id)
            module.delete()
            self._invalidate_cache()
            return Response({"message": "Deleted successfully"}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class TblMailinboxAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: app_serializers.TblMailinboxSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            cache_key = f"tblmailinbox_additional"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            module = list(app_models.TblMailinbox.objects.all()[:1000])
            serialize = app_serializers.TblMailinboxSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblMailinboxSearch(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False)],
        responses={200: app_serializers.TblMailinboxSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = data.get('search', '')
            cache_key = f"tblmailinbox_search_{search}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            module = list(app_models.TblMailinbox.objects.filter(Q(mi_uid__icontains=search) | Q(mi_subject__icontains=search) | Q(mi_message__icontains=search))[:1000])
            serialize = app_serializers.TblMailinboxSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblMailinboxFilter(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    
    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False)
        ],
        responses={200: app_serializers.TblMailinboxSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            from_val = data.get('from', '')
            to_val = data.get('to', '')
            cache_key = f"tblmailinbox_filter_{from_val}_{to_val}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblMailinbox.objects.all()
            if from_val and to_val: qs = qs.filter(Q(mi_date__range=[from_val, to_val]))
            module = list(qs[:1000])
            serialize = app_serializers.TblMailinboxSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

#===================TblMailsent Model API's===============================#
class TblMailsentCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated] 

    def _invalidate_cache(self):
        cache.clear()

    @extend_schema(request=app_serializers.TblMailsentSerializer, responses={201: app_serializers.TblMailsentSerializer})
    def post(self, request, *args, **kwargs):
        serializer = app_serializers.TblMailsentSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            self._invalidate_cache()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=False, description="ID of the item")],
        responses={200: app_serializers.TblMailsentSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            if id:
                module = get_object_or_404(app_models.TblMailsent, pk=id)
                serializer = app_serializers.TblMailsentSerializer(module)
                return Response(serializer.data)
            else:
                modules = list(app_models.TblMailsent.objects.all()[:1000])
                serializer = app_serializers.TblMailsentSerializer(modules, many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblMailsentSerializer, responses={200: app_serializers.TblMailsentSerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblMailsent, pk=id)
            serializer = app_serializers.TblMailsentSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                self._invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblMailsentSerializer, responses={200: app_serializers.TblMailsentSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblMailsent, pk=id)
            serializer = app_serializers.TblMailsentSerializer(instance=module, data=request.data, partial=True)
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
            module = get_object_or_404(app_models.TblMailsent, pk=id)
            module.delete()
            self._invalidate_cache()
            return Response({"message": "Deleted successfully"}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class TblMailsentAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: app_serializers.TblMailsentSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            cache_key = f"tblmailsent_additional"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            module = list(app_models.TblMailsent.objects.all()[:1000])
            serialize = app_serializers.TblMailsentSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblMailsentSearch(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False)],
        responses={200: app_serializers.TblMailsentSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = data.get('search', '')
            cache_key = f"tblmailsent_search_{search}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            module = list(app_models.TblMailsent.objects.filter(Q(mst_subject__icontains=search) | Q(mst_message__icontains=search) | Q(mst_cc__icontains=search))[:1000])
            serialize = app_serializers.TblMailsentSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblMailsentFilter(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    
    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False)
        ],
        responses={200: app_serializers.TblMailsentSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            from_val = data.get('from', '')
            to_val = data.get('to', '')
            cache_key = f"tblmailsent_filter_{from_val}_{to_val}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblMailsent.objects.all()
            if from_val and to_val: qs = qs.filter(Q(mst_date__range=[from_val, to_val]))
            module = list(qs[:1000])
            serialize = app_serializers.TblMailsentSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

#===================TblMailsentattachment Model API's===============================#
class TblMailsentattachmentCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated] 

    def _invalidate_cache(self):
        cache.clear()

    @extend_schema(request=app_serializers.TblMailsentattachmentSerializer, responses={201: app_serializers.TblMailsentattachmentSerializer})
    def post(self, request, *args, **kwargs):
        serializer = app_serializers.TblMailsentattachmentSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            self._invalidate_cache()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=False, description="ID of the item")],
        responses={200: app_serializers.TblMailsentattachmentSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            if id:
                module = get_object_or_404(app_models.TblMailsentattachment, pk=id)
                serializer = app_serializers.TblMailsentattachmentSerializer(module)
                return Response(serializer.data)
            else:
                modules = list(app_models.TblMailsentattachment.objects.all()[:1000])
                serializer = app_serializers.TblMailsentattachmentSerializer(modules, many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblMailsentattachmentSerializer, responses={200: app_serializers.TblMailsentattachmentSerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblMailsentattachment, pk=id)
            serializer = app_serializers.TblMailsentattachmentSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                self._invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblMailsentattachmentSerializer, responses={200: app_serializers.TblMailsentattachmentSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblMailsentattachment, pk=id)
            serializer = app_serializers.TblMailsentattachmentSerializer(instance=module, data=request.data, partial=True)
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
            module = get_object_or_404(app_models.TblMailsentattachment, pk=id)
            module.delete()
            self._invalidate_cache()
            return Response({"message": "Deleted successfully"}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class TblMailsentattachmentAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: app_serializers.TblMailsentattachmentSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            cache_key = f"tblmailsentattachment_additional"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            module = list(app_models.TblMailsentattachment.objects.all()[:1000])
            serialize = app_serializers.TblMailsentattachmentSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblMailsentattachmentSearch(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False)],
        responses={200: app_serializers.TblMailsentattachmentSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = data.get('search', '')
            cache_key = f"tblmailsentattachment_search_{search}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            module = list(app_models.TblMailsentattachment.objects.filter(Q(msta_path__icontains=search))[:1000])
            serialize = app_serializers.TblMailsentattachmentSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblMailsentattachmentFilter(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    
    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False)
        ],
        responses={200: app_serializers.TblMailsentattachmentSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            from_val = data.get('from', '')
            to_val = data.get('to', '')
            cache_key = f"tblmailsentattachment_filter_{from_val}_{to_val}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblMailsentattachment.objects.all()
            if from_val and to_val: qs = qs.filter(Q(created_date__range=[from_val, to_val]))
            module = list(qs[:1000])
            serialize = app_serializers.TblMailsentattachmentSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

#===================TblMailsettings Model API's===============================#
class TblMailsettingsCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated] 

    def _invalidate_cache(self):
        cache.clear()

    @extend_schema(request=app_serializers.TblMailsettingsSerializer, responses={201: app_serializers.TblMailsettingsSerializer})
    def post(self, request, *args, **kwargs):
        serializer = app_serializers.TblMailsettingsSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            self._invalidate_cache()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=False, description="ID of the item")],
        responses={200: app_serializers.TblMailsettingsSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            if id:
                module = get_object_or_404(app_models.TblMailsettings, pk=id)
                serializer = app_serializers.TblMailsettingsSerializer(module)
                return Response(serializer.data)
            else:
                modules = list(app_models.TblMailsettings.objects.all()[:1000])
                serializer = app_serializers.TblMailsettingsSerializer(modules, many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblMailsettingsSerializer, responses={200: app_serializers.TblMailsettingsSerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblMailsettings, pk=id)
            serializer = app_serializers.TblMailsettingsSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                self._invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblMailsettingsSerializer, responses={200: app_serializers.TblMailsettingsSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblMailsettings, pk=id)
            serializer = app_serializers.TblMailsettingsSerializer(instance=module, data=request.data, partial=True)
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
            module = get_object_or_404(app_models.TblMailsettings, pk=id)
            module.delete()
            self._invalidate_cache()
            return Response({"message": "Deleted successfully"}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class TblMailsettingsAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: app_serializers.TblMailsettingsSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            cache_key = f"tblmailsettings_additional"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            module = list(app_models.TblMailsettings.objects.all()[:1000])
            serialize = app_serializers.TblMailsettingsSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblMailsettingsSearch(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False)],
        responses={200: app_serializers.TblMailsettingsSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = data.get('search', '')
            cache_key = f"tblmailsettings_search_{search}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            module = list(app_models.TblMailsettings.objects.filter(Q(smtp_server__icontains=search) | Q(smtp_user__icontains=search) | Q(smtp_pass__icontains=search))[:1000])
            serialize = app_serializers.TblMailsettingsSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblMailsettingsFilter(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    
    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False)
        ],
        responses={200: app_serializers.TblMailsettingsSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            from_val = data.get('from', '')
            to_val = data.get('to', '')
            cache_key = f"tblmailsettings_filter_{from_val}_{to_val}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblMailsettings.objects.all()
            if from_val and to_val: qs = qs.filter(Q(pk__range=[from_val, to_val]))
            module = list(qs[:1000])
            serialize = app_serializers.TblMailsettingsSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

#===================TblMailattachment Model API's===============================#
class TblMailattachmentCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated] 

    def _invalidate_cache(self):
        cache.clear()

    @extend_schema(request=app_serializers.TblMailattachmentSerializer, responses={201: app_serializers.TblMailattachmentSerializer})
    def post(self, request, *args, **kwargs):
        serializer = app_serializers.TblMailattachmentSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            self._invalidate_cache()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        parameters=[OpenApiParameter(name='id', type=OpenApiTypes.STR, required=False, description="ID of the item")],
        responses={200: app_serializers.TblMailattachmentSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id')
            if id:
                module = get_object_or_404(app_models.TblMailattachment, pk=id)
                serializer = app_serializers.TblMailattachmentSerializer(module)
                return Response(serializer.data)
            else:
                modules = list(app_models.TblMailattachment.objects.all()[:1000])
                serializer = app_serializers.TblMailattachmentSerializer(modules, many=True)
                return Response(serializer.data)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblMailattachmentSerializer, responses={200: app_serializers.TblMailattachmentSerializer})
    def put(self, request, *args, **kwargs):
        try:
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblMailattachment, pk=id)
            serializer = app_serializers.TblMailattachmentSerializer(instance=module, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                self._invalidate_cache()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(request=app_serializers.TblMailattachmentSerializer, responses={200: app_serializers.TblMailattachmentSerializer})
    def patch(self, request, *args, **kwargs):
        try:
            if not request.data: return Response({"Error": "Empty data"}, status=400)
            id = request.data.get('id')
            module = get_object_or_404(app_models.TblMailattachment, pk=id)
            serializer = app_serializers.TblMailattachmentSerializer(instance=module, data=request.data, partial=True)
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
            module = get_object_or_404(app_models.TblMailattachment, pk=id)
            module.delete()
            self._invalidate_cache()
            return Response({"message": "Deleted successfully"}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

class TblMailattachmentAdditional(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: app_serializers.TblMailattachmentSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            cache_key = f"tblmailattachment_additional"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            module = list(app_models.TblMailattachment.objects.all()[:1000])
            serialize = app_serializers.TblMailattachmentSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblMailattachmentSearch(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False)],
        responses={200: app_serializers.TblMailattachmentSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            search = data.get('search', '')
            cache_key = f"tblmailattachment_search_{search}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            module = list(app_models.TblMailattachment.objects.filter(Q(ma_path__icontains=search))[:1000])
            serialize = app_serializers.TblMailattachmentSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class TblMailattachmentFilter(ListAPIView): 
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    
    @extend_schema(
        parameters=[
            OpenApiParameter(name='from', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='to', type=OpenApiTypes.STR, required=False)
        ],
        responses={200: app_serializers.TblMailattachmentSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            from_val = data.get('from', '')
            to_val = data.get('to', '')
            cache_key = f"tblmailattachment_filter_{from_val}_{to_val}"
            cached_data = cache.get(cache_key)
            if cached_data: return HttpResponse(cached_data, content_type='application/json', status=status.HTTP_200_OK)

            qs = app_models.TblMailattachment.objects.all()
            if from_val and to_val: qs = qs.filter(Q(created_date__range=[from_val, to_val]))
            module = list(qs[:1000])
            serialize = app_serializers.TblMailattachmentSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            cache.set(cache_key, output, 3600)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

#============================New Mail Module ViewSets==================================#
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from django.db.models import Q
from django.http import FileResponse

class EmailConfigurationViewSet(viewsets.ModelViewSet):
    serializer_class = app_serializers.EmailConfigurationSerializer
    # authentication_classes = [JWTAuthentication]
    # permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return app_models.EmailConfiguration.objects.filter(user=self.request.user)

    @extend_schema(request=app_serializers.TestConnectionSerializer, responses={200: OpenApiTypes.OBJECT})
    @action(detail=False, methods=['post'], url_path='test-connection')
    def test_connection(self, request):
        serializer = app_serializers.TestConnectionSerializer(data=request.data)
        if serializer.is_valid():
            # Create a mock/temporary config to test
            temp_config = app_models.EmailConfiguration(
                incoming_server=serializer.validated_data['incoming_server'],
                incoming_port=serializer.validated_data['incoming_port'],
                outgoing_server=serializer.validated_data['outgoing_server'],
                outgoing_port=serializer.validated_data['outgoing_port'],
                username=serializer.validated_data['username'],
                use_ssl=serializer.validated_data['use_ssl'],
                use_tls=serializer.validated_data['use_tls'],
            )
            password = serializer.validated_data.get('password')
            if not password:
                config_id = serializer.validated_data.get('config_id') or request.data.get('config_id') or request.data.get('id')
                existing_config = None
                if config_id:
                    existing_config = app_models.EmailConfiguration.objects.filter(id=config_id).first()
                if not existing_config:
                    existing_config = app_models.EmailConfiguration.objects.filter(username=serializer.validated_data.get('username')).first()
                if not existing_config and request.user and request.user.is_authenticated:
                    existing_config = app_models.EmailConfiguration.objects.filter(user=request.user).first()
                if existing_config and existing_config.encrypted_password:
                    from .services.crypto import decrypt_password
                    password = decrypt_password(existing_config.encrypted_password)

            if not password:
                return Response({
                    "success": False,
                    "message": "Password is required to test mail connection."
                }, status=status.HTTP_400_BAD_REQUEST)
            
            # Test IMAP
            from .services.imap_service import test_imap_connection
            imap_ok, imap_msg = test_imap_connection(temp_config, password)
            
            # Test SMTP
            from .services.smtp_service import test_smtp_connection
            smtp_ok, smtp_msg = test_smtp_connection(temp_config, password)
            
            return Response({
                "success": imap_ok or smtp_ok,
                "imap": {"status": "success" if imap_ok else "failed", "message": imap_msg},
                "smtp": {"status": "success" if smtp_ok else "failed", "message": smtp_msg}
            })
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

class MailFolderViewSet(viewsets.ModelViewSet):
    serializer_class = app_serializers.MailFolderSerializer
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        tenant_id = self.request.user.com_key
        # Automatically make sure system folders exist
        from .services.imap_service import get_or_create_system_folders
        get_or_create_system_folders(tenant_id)
        return app_models.MailFolder.objects.filter(tenant_id=tenant_id)

    # Convenience folder API endpoints
    def _get_folder_by_type(self, f_type):
        tenant_id = self.request.user.com_key
        from .services.imap_service import get_or_create_system_folders
        folders = get_or_create_system_folders(tenant_id)
        folder = folders.get(f_type)
        serializer = self.get_serializer(folder)
        return Response(serializer.data)

    @action(detail=False, methods=['get'])
    def inbox(self, request):
        return self._get_folder_by_type('Inbox')

    @action(detail=False, methods=['get'])
    def sent(self, request):
        return self._get_folder_by_type('Sent')

    @action(detail=False, methods=['get'])
    def drafts(self, request):
        return self._get_folder_by_type('Draft')

    @action(detail=False, methods=['get'])
    def spam(self, request):
        return self._get_folder_by_type('Spam')

    @action(detail=False, methods=['get'])
    def trash(self, request):
        return self._get_folder_by_type('Trash')

class EmailMessageViewSet(viewsets.ModelViewSet):
    serializer_class = app_serializers.EmailMessageSerializer
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    pagination_class = EmailMessagePagination

    def get_queryset(self):
        tenant_id = self.request.user.com_key
        qs = app_models.EmailMessage.objects.filter(
            tenant_id=tenant_id,
            email_configuration__user=self.request.user
        ).prefetch_related('attachments')
        
        # Filter by folder
        folder_id = self.request.query_params.get('folder_id')
        if folder_id:
            qs = qs.filter(folder_id=folder_id)
            
        # Filter by system folder type
        folder_type = self.request.query_params.get('folder_type')
        if folder_type:
            qs = qs.filter(folder__folder_type=folder_type)
            
        # Filter by starred status
        is_starred = self.request.query_params.get('is_starred')
        if is_starred:
            if is_starred.lower() in ['true', '1']:
                qs = qs.filter(is_starred=True)
            
        # Search query
        search = self.request.query_params.get('search')
        if search:
            qs = qs.filter(
                Q(subject__icontains=search) |
                Q(body__icontains=search) |
                Q(from_email__icontains=search) |
                Q(to_email__icontains=search)
            )
        return qs.order_by('-id')

    @extend_schema(
        parameters=[
            OpenApiParameter(name='folder_type', type=OpenApiTypes.STR, required=False, description="System folder type (Inbox, Sent, Draft, Spam, Trash)"),
            OpenApiParameter(name='folder_id', type=OpenApiTypes.INT, required=False, description="Specific folder ID"),
            OpenApiParameter(name='is_read', type=OpenApiTypes.BOOL, required=False, description="Filter by read status (true or false)"),
            OpenApiParameter(name='email_configuration_id', type=OpenApiTypes.INT, required=False, description="Specific email config ID"),
            OpenApiParameter(name='page', type=OpenApiTypes.INT, required=False, description="Page number (1, 2, 3...)"),
            OpenApiParameter(name='page_size', type=OpenApiTypes.INT, required=False, description="Number of emails per page (default 50)")
        ],
        responses={200: app_serializers.EmailMessageSerializer(many=True)}
    )
    @action(detail=False, methods=['get'], url_path='by-folder')
    def get_emails_by_folder(self, request):
        tenant_id = request.user.com_key
        qs = app_models.EmailMessage.objects.filter(
            tenant_id=tenant_id,
            email_configuration__user=request.user
        ).select_related('folder', 'email_configuration').prefetch_related('attachments')

        # Filter by folder_type (Inbox, Sent, Draft, Spam, Trash)
        folder_type = request.query_params.get('folder_type')
        if folder_type:
            qs = qs.filter(folder__folder_type=folder_type)

        # Filter by specific folder_id
        folder_id = request.query_params.get('folder_id')
        if folder_id:
            qs = qs.filter(folder_id=folder_id)

        # Filter by email_configuration_id
        config_id = request.query_params.get('email_configuration_id')
        if config_id:
            qs = qs.filter(email_configuration_id=config_id)

        # Filter by read status (is_read=true or is_read=false)
        is_read_param = request.query_params.get('is_read')
        if is_read_param is not None:
            if is_read_param.lower() in ['true', '1']:
                qs = qs.filter(is_read=True)
            elif is_read_param.lower() in ['false', '0']:
                qs = qs.filter(is_read=False)

        # Order by latest ID descending
        qs = qs.order_by('-id')

        # Paginate with page_size=50 (Page 1 = 1-50, Page 2 = 51-100, Page 3 = 101-150, etc.)
        paginator = EmailMessagePagination()
        page = paginator.paginate_queryset(qs, request)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return paginator.get_paginated_response(serializer.data)

        serializer = self.get_serializer(qs, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    @action(detail=False, methods=['post'])
    def sync(self, request):
        configs = app_models.EmailConfiguration.objects.filter(user=request.user, is_active=True)
        if not configs.exists():
            return Response({"message": "No active email configurations found for this user."}, status=400)
            
        total_synced = 0
        print('total_synced',total_synced)
        from .services.imap_service import sync_imap_emails
        for config in configs:
            count, _ = sync_imap_emails(config)
            total_synced += count
        
            
        return Response({"message": f"Sync completed. {total_synced} new emails downloaded."})

    @extend_schema(request=app_serializers.SendEmailSerializer, responses={201: app_serializers.EmailMessageSerializer})
    @action(detail=False, methods=['post'], url_path='send')
    def send_email(self, request):
        serializer = app_serializers.SendEmailSerializer(data=request.data)
        if serializer.is_valid():
            tenant_id = request.user.com_key
            config_id = serializer.validated_data['email_configuration_id']
            config = get_object_or_404(app_models.EmailConfiguration, pk=config_id, user=request.user)
            
            to_emails = serializer.validated_data['to_email']
            cc_emails = serializer.validated_data.get('cc_email', [])
            bcc_emails = serializer.validated_data.get('bcc_email', [])
            subject = serializer.validated_data.get('subject', '')
            body = serializer.validated_data.get('body', '')
            html_body = serializer.validated_data.get('html_body', '')
            
            # Extract files/attachments from multipart request
            attachments_data = []
            for file_key in request.FILES:
                for uploaded_file in request.FILES.getlist(file_key):
                    attachments_data.append((
                        uploaded_file.name,
                        uploaded_file.read(),
                        uploaded_file.content_type
                    ))
            
            # Send using SMTP service
            from .services.smtp_service import send_smtp_email
            try:
                msg_id = send_smtp_email(
                    config=config,
                    to_emails=to_emails,
                    subject=subject,
                    body=body,
                    html_body=html_body,
                    cc_emails=cc_emails,
                    bcc_emails=bcc_emails,
                    attachments=attachments_data
                )
            except Exception as e:
                return Response({"Error": f"Failed to send email: {str(e)}"}, status=status.HTTP_400_BAD_REQUEST)
                
            # Save message locally in the Sent folder
            from .services.imap_service import get_or_create_system_folders
            folders = get_or_create_system_folders(tenant_id)
            sent_folder = folders['Sent']
            
            email_msg = app_models.EmailMessage.objects.create(
                tenant_id=tenant_id,
                email_configuration=config,
                message_id=msg_id,
                folder=sent_folder,
                from_email=config.email_address,
                to_email=", ".join(to_emails),
                cc_email=", ".join(cc_emails) if cc_emails else None,
                bcc_email=", ".join(bcc_emails) if bcc_emails else None,
                subject=subject,
                body=body,
                html_body=html_body,
                sent_date=timezone.now(),
                received_date=timezone.now(),
                is_read=True
            )
            
            # Save uploaded attachments
            for uploaded_file in request.FILES.getlist('attachments') if 'attachments' in request.FILES else []:
                attachment = app_models.EmailAttachment(
                    email_message=email_msg,
                    file_name=uploaded_file.name,
                    file_size=uploaded_file.size,
                    content_type=uploaded_file.content_type
                )
                attachment.file_path.save(uploaded_file.name, uploaded_file, save=True)
                
            return Response(self.get_serializer(email_msg).data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=['post'], url_path='mark-read')
    def mark_read(self, request, pk=None):
        msg = self.get_object()
        msg.is_read = True
        msg.save()
        return Response({"status": "success", "is_read": True})

    @action(detail=True, methods=['post'], url_path='mark-unread')
    def mark_unread(self, request, pk=None):
        msg = self.get_object()
        msg.is_read = False
        msg.save()
        return Response({"status": "success", "is_read": False})

    @action(detail=True, methods=['post'])
    def star(self, request, pk=None):
        msg = self.get_object()
        msg.is_starred = True
        msg.save()
        return Response({"status": "success", "is_starred": True})

    @action(detail=True, methods=['post'])
    def unstar(self, request, pk=None):
        msg = self.get_object()
        msg.is_starred = False
        msg.save()
        return Response({"status": "success", "is_starred": False})

    @action(detail=True, methods=['post'], url_path='move')
    def move_to_folder(self, request, pk=None):
        msg = self.get_object()
        folder_id = request.data.get('folder_id')
        folder = get_object_or_404(app_models.MailFolder, pk=folder_id, tenant_id=request.user.com_key)
        msg.folder = folder
        msg.save()
        return Response({"status": "success", "folder": folder.folder_name})

    @action(detail=True, methods=['post'])
    def restore(self, request, pk=None):
        msg = self.get_object()
        from .services.imap_service import get_or_create_system_folders
        folders = get_or_create_system_folders(request.user.com_key)
        inbox_folder = folders['Inbox']
        msg.folder = inbox_folder
        msg.is_deleted = False
        msg.save()
        return Response({"status": "success", "message": "Restored to Inbox"})

    def destroy(self, request, *args, **kwargs):
        msg = self.get_object()
        # If already in Trash, delete permanently
        if msg.folder.folder_type == 'Trash':
            msg.delete()
            return Response({"status": "deleted", "message": "Email permanently deleted."})
        else:
            from .services.imap_service import get_or_create_system_folders
            folders = get_or_create_system_folders(request.user.com_key)
            trash_folder = folders['Trash']
            msg.folder = trash_folder
            msg.is_deleted = True
            msg.save()
            return Response({"status": "trashed", "message": "Email moved to Trash."})

class EmailAttachmentViewSet(viewsets.ModelViewSet):
    serializer_class = app_serializers.EmailAttachmentSerializer
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def get_queryset(self):
        return app_models.EmailAttachment.objects.filter(email_message__tenant_id=self.request.user.com_key)

    @action(detail=True, methods=['get'])
    def download(self, request, pk=None):
        attachment = self.get_object()
        response = FileResponse(attachment.file_path, content_type=attachment.content_type)
        response['Content-Disposition'] = f'attachment; filename="{attachment.file_name}"'
        return response
