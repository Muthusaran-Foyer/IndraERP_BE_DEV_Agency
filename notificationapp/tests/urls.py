from django.urls import path, include

urlpatterns = [
    path('api/mailapp/', include('mailapp.urls')),
    path('api/', include('notificationapp.urls')),
]
