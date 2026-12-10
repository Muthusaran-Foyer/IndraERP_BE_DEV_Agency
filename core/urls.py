from django.contrib import admin
from django.urls import path, include

from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView, SpectacularRedocView

urlpatterns = [
    path('admin/', admin.site.urls),
    
    # Auth
    path('api/auth/', include('authapp.urls')),
    
    
    # Swagger OpenAPI Docs
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
    path('api/redoc/', SpectacularRedocView.as_view(url_name='schema'), name='redoc'),

    # ZUGFeRD Electronic Invoicing
    path('api/', include('services.zugferd.urls')),
    path('api/services/zugferd/', include('services.zugferd.urls')),

    # Application APIs
    path('api/adminapp/', include('adminapp.urls')),
    path('api/agencyapp/', include('agencyapp.urls')),
    path('api/configapp/', include('configapp.urls')),
    path('api/mailapp/', include('mailapp.urls')),
    path('api/work-management/', include('work_managementapp.urls')),
    path('api/work_managementapp/', include('work_managementapp.urls')),
    path('api/complaint_managementapp/', include('complaint_managementapp.urls')),
    path('api/', include('complaint_managementapp.urls')),
    path('api/', include('reports.urls')),
    path('api/', include('notificationapp.urls')),
    path('api/', include('marketingapp.urls')),
    path('api/', include('mlanalytics.urls')),
    path('api/media/', include('mediaapp.urls')),
    path('api/kpi/', include('kpiapp.urls')),
]

from django.conf import settings
from django.conf.urls.static import static

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

