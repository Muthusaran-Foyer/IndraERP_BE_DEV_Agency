from rest_framework import serializers
from mediaapp.models import MediaAsset
from mediaapp.validators import validate_file_size, validate_file_extension

class MediaUploadSerializer(serializers.Serializer):
    file = serializers.FileField(validators=[validate_file_size, validate_file_extension])
    category = serializers.CharField(max_length=100, default="general")
    description = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")

class MediaListSerializer(serializers.ModelSerializer):
    uploaded_by_username = serializers.CharField(source='uploaded_by.username', read_only=True)

    class Meta:
        model = MediaAsset
        fields = [
            'id', 'media_type', 'category', 'file_type', 'original_name',
            'stored_name', 'url', 'thumbnail', 'mime_type', 'extension',
            'size', 'width', 'height', 'duration', 'description',
            'uploaded_by', 'uploaded_by_username', 'created_at', 'updated_at',
            'status', 'is_deleted'
        ]
        read_only_fields = ['id', 'media_type', 'file_type', 'stored_name', 'url', 'thumbnail', 'mime_type', 'extension', 'size', 'width', 'height', 'duration', 'uploaded_by', 'created_at', 'updated_at', 'is_deleted']

class MediaDetailSerializer(serializers.ModelSerializer):
    uploaded_by_username = serializers.CharField(source='uploaded_by.username', read_only=True)

    class Meta:
        model = MediaAsset
        fields = '__all__'
        read_only_fields = ['id', 'media_type', 'file_type', 'stored_name', 'url', 'thumbnail', 'mime_type', 'extension', 'size', 'width', 'height', 'duration', 'uploaded_by', 'created_at', 'updated_at', 'is_deleted']
