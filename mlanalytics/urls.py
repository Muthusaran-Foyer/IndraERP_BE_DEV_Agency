from django.urls import path
from .views import *


urlpatterns = [
    # mlanalytics API endpoints
    # 1. Executive Dashboard
    path('ml/ExecutiveDashboardAPIView/', ExecutiveDashboardAPIView.as_view()),
    # 2. Sales Analytics Dashboard
    path('ml/SalesAnalyticsDashboardAPIView/', SalesAnalyticsDashboardAPIView.as_view()),
    # 3. Customer Analytics Dashboard
    path('ml/CustomerAnalyticsDashboardAPIView/', CustomerAnalyticsDashboardAPIView.as_view()),
    # 4. Product Analytics
    path('ml/ProductAnalyticsView/', ProductAnalyticsView.as_view()),
    # 5. Profitability Analytics
    path('ml/ProfitabilityAnalyticsAPIView/', ProfitabilityAnalyticsAPIView.as_view()),

    # 6. Collection Analytics
    path('ml/CollectionAnalyticsAPIView/', CollectionAnalyticsAPIView.as_view()),

    # 8. Employee Performance
    path('ml/EmployeePerformanceAnalyticsAPIView/', EmployeePerformanceAnalyticsAPIView.as_view()),

    # 9. AI Forecast
    path('ml/AIForecastAnalyticsAPIView/', AIForecastAnalyticsAPIView.as_view()),
]
