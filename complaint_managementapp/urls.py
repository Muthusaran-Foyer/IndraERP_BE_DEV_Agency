from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import ComplaintViewSet

router = DefaultRouter()
router.register(r'complaints', ComplaintViewSet, basename='complaint')

urlpatterns = [
    path('complaints/export/', ComplaintViewSet.as_view({'get': 'export', 'post': 'export'}), name='complaint-export'),
    path('complaints/export', ComplaintViewSet.as_view({'get': 'export', 'post': 'export'})),
    path('export/', ComplaintViewSet.as_view({'get': 'export', 'post': 'export'})),
    path('export', ComplaintViewSet.as_view({'get': 'export', 'post': 'export'})),
    path('', include(router.urls)),
]
