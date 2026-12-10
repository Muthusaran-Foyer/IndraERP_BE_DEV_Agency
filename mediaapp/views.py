from rest_framework import status
from rest_framework.views import APIView
from rest_framework.generics import GenericAPIView
from rest_framework.response import Response
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework.permissions import IsAuthenticated
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework.filters import OrderingFilter, SearchFilter
from django_filters.rest_framework import DjangoFilterBackend
from django.shortcuts import get_object_or_404
from mediaapp.models import MediaAsset
from mediaapp.serializers import (MediaUploadSerializer,MediaListSerializer,MediaDetailSerializer)
from mediaapp.services.file_service import FileService
from mediaapp.filters import MediaAssetFilter
from mediaapp.pagination import MediaPagination

class MediaUploadView(GenericAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]
    serializer_class = MediaUploadSerializer

    def post(self, request, *args, **kwargs):
        files = request.FILES.getlist('file') or request.FILES.getlist('files')
        if not files:
            return Response({
                'success': False,
                'status': False,
                'message': 'No files provided.',
                'data': {},
                'errors': ['file field is required.']
            }, status=status.HTTP_400_BAD_REQUEST)

        category = request.data.get('category', 'general')
        description = request.data.get('description', '')

        uploaded_assets = []
        errors = []

        for f in files:
            # Validate file properties using the serializer
            serializer = self.get_serializer(data={'file': f, 'category': category, 'description': description})
            if serializer.is_valid():
                try:
                    asset = FileService.handle_upload(
                        uploaded_file=f,
                        category=category,
                        uploaded_by=request.user,
                        description=description
                    )
                    uploaded_assets.append(asset)
                except Exception as e:
                    errors.append(f"{f.name}: {str(e)}")
            else:
                for field, err_msgs in serializer.errors.items():
                    for msg in err_msgs:
                        errors.append(f"{f.name} - {field}: {msg}")

        if errors and not uploaded_assets:
            return Response({
                'success': False,
                'status': False,
                'message': 'Upload failed.',
                'data': {},
                'errors': errors
            }, status=status.HTTP_400_BAD_REQUEST)

        # Build responses
        result_data = []
        for asset in uploaded_assets:
            result_data.append({
                "id": str(asset.id),
                "url": asset.url,
                "thumbnail": asset.thumbnail.url if asset.thumbnail else None,
                "media_type": asset.media_type,
                "size": asset.size,
                "width": asset.width,
                "height": asset.height
            })

        response_data = result_data[0] if len(result_data) == 1 else result_data

        return Response({
            'success': True,
            'status': True,
            'message': 'Media uploaded successfully.',
            'data': response_data,
            'errors': errors
        }, status=status.HTTP_201_CREATED)

class MediaBulkUploadView(MediaUploadView):
    """
    Endpoint for uploading multiple media assets.
    """
    pass

class MediaListView(GenericAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    serializer_class = MediaListSerializer
    pagination_class = MediaPagination
    filter_backends = [DjangoFilterBackend, OrderingFilter, SearchFilter]
    filterset_class = MediaAssetFilter
    search_fields = ['original_name', 'category', 'description', 'mime_type']
    ordering_fields = ['created_at', 'size', 'original_name']
    ordering = ['-created_at']

    def get_queryset(self):
        return MediaAsset.objects.filter(is_deleted=False).select_related('uploaded_by')

    def get(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            paginated_response = self.get_paginated_response(serializer.data)
            return Response({
                'success': True,
                'status': True,
                'message': 'Success',
                'data': paginated_response.data,
                'errors': []
            })

        serializer = self.get_serializer(queryset, many=True)
        return Response({
            'success': True,
            'status': True,
            'message': 'Success',
            'data': serializer.data,
            'errors': []
        })

class MediaDetailView(GenericAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    serializer_class = MediaDetailSerializer

    def get_object(self, pk):
        return get_object_or_404(MediaAsset.objects.filter(is_deleted=False), pk=pk)

    def get(self, request, pk, *args, **kwargs):
        asset = self.get_object(pk)
        serializer = self.get_serializer(asset)
        return Response({
            'success': True,
            'status': True,
            'message': 'Success',
            'data': serializer.data,
            'errors': []
        })

    def put(self, request, pk, *args, **kwargs):
        asset = self.get_object(pk)
        serializer = self.get_serializer(asset, data=request.data, partial=False)
        if serializer.is_valid():
            serializer.save()
            return Response({
                'success': True,
                'status': True,
                'message': 'Media updated successfully.',
                'data': serializer.data,
                'errors': []
            })
        return Response({
            'success': False,
            'status': False,
            'message': 'Update failed.',
            'data': {},
            'errors': [f"{k}: {v}" for k, v in serializer.errors.items()]
        }, status=status.HTTP_400_BAD_REQUEST)

    def patch(self, request, pk, *args, **kwargs):
        asset = self.get_object(pk)
        serializer = self.get_serializer(asset, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response({
                'success': True,
                'status': True,
                'message': 'Media updated successfully.',
                'data': serializer.data,
                'errors': []
            })
        return Response({
            'success': False,
            'status': False,
            'message': 'Update failed.',
            'data': {},
            'errors': [f"{k}: {v}" for k, v in serializer.errors.items()]
        }, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, pk, *args, **kwargs):
        asset = self.get_object(pk)
        asset.is_deleted = True
        asset.status = 'INACTIVE'
        asset.save()
        return Response({
            'success': True,
            'status': True,
            'message': 'Media soft-deleted successfully.',
            'data': {},
            'errors': []
        })

class MediaBulkDeleteView(GenericAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request, *args, **kwargs):
        ids = request.data.get('ids', [])
        if not ids or not isinstance(ids, list):
            return Response({
                'success': False,
                'status': False,
                'message': 'Invalid payload. "ids" list is required.',
                'data': {},
                'errors': ['ids key must be a list of asset UUIDs.']
            }, status=status.HTTP_400_BAD_REQUEST)

        updated_count = MediaAsset.objects.filter(id__in=ids, is_deleted=False).update(is_deleted=True, status='INACTIVE')

        return Response({
            'success': True,
            'status': True,
            'message': f'{updated_count} media assets soft-deleted successfully.',
            'data': {'deleted_count': updated_count},
            'errors': []
        })
