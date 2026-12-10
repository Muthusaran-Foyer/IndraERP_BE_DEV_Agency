from django.contrib import admin
from django.utils.safestring import mark_safe
from mediaapp.models import MediaAsset

@admin.register(MediaAsset)
class MediaAssetAdmin(admin.ModelAdmin):
    list_display = (
        'admin_thumbnail', 'original_name', 'media_type', 'category',
        'uploaded_by', 'formatted_size', 'status', 'created_at'
    )
    list_filter = ('media_type', 'category', 'status', 'is_deleted', 'created_at')
    search_fields = ('original_name', 'category', 'description', 'mime_type')
    ordering = ('-created_at',)
    readonly_fields = ('id', 'created_at', 'updated_at')

    def admin_thumbnail(self, obj):
        if obj.thumbnail:
            return mark_safe(f'<img src="{obj.thumbnail.url}" width="50" height="50" style="object-fit: cover; border-radius: 4px;" />')
        elif obj.media_type == 'IMAGE' and obj.file:
            return mark_safe(f'<img src="{obj.file.url}" width="50" height="50" style="object-fit: cover; border-radius: 4px;" />')
        return "No Thumbnail"
    admin_thumbnail.short_description = 'Thumbnail'

    def formatted_size(self, obj):
        size_bytes = obj.size
        if size_bytes < 1024:
            return f"{size_bytes} B"
        elif size_bytes < 1024 * 1024:
            return f"{size_bytes / 1024:.2f} KB"
        else:
            return f"{size_bytes / (1024 * 1024):.2f} MB"
    formatted_size.short_description = 'Size'
