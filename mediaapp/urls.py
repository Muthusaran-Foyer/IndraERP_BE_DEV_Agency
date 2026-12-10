from django.urls import path
from mediaapp import views

urlpatterns = [
    path('', views.MediaListView.as_view(), name='media_list'),
    path('upload/', views.MediaUploadView.as_view(), name='media_upload'),
    path('bulk-upload/', views.MediaBulkUploadView.as_view(), name='media_bulk_upload'),
    path('bulk-delete/', views.MediaBulkDeleteView.as_view(), name='media_bulk_delete'),
    path('<uuid:pk>/', views.MediaDetailView.as_view(), name='media_detail'),
]
