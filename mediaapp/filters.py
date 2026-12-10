import django_filters
from mediaapp.models import MediaAsset

class MediaAssetFilter(django_filters.FilterSet):
    date_from = django_filters.DateTimeFilter(field_name='created_at', lookup_expr='gte')
    date_to = django_filters.DateTimeFilter(field_name='created_at', lookup_expr='lte')
    category = django_filters.CharFilter(field_name='category', lookup_expr='iexact')
    file_type = django_filters.CharFilter(field_name='file_type', lookup_expr='icontains')

    class Meta:
        model = MediaAsset
        fields = ['category', 'media_type', 'status', 'uploaded_by', 'file_type']
