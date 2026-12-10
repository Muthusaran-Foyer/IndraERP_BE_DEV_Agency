from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views
from . import dashboard_views

router = DefaultRouter()
router.register(r'tasks', views.TaskViewSet, basename='task')
router.register(r'assignments', views.TaskAssignmentViewSet, basename='task-assignment')
router.register(r'reminders', views.TaskReminderViewSet, basename='task-reminder')
router.register(r'comments', views.TaskCommentViewSet, basename='task-comment')
router.register(r'attachments', views.TaskAttachmentViewSet, basename='task-attachment')
router.register(r'audit-logs', views.AuditLogViewSet, basename='audit-log')
router.register(r'lookup-groups', views.LookupGroupViewSet, basename='lookup-group')
router.register(r'lookup-values', views.LookupValueViewSet, basename='lookup-value')

urlpatterns = [

    path('dashboard/', views.TaskDashboardAPIView.as_view(), name='task-dashboard'),
    path('calendar/', views.TaskCalendarAPIView.as_view(), name='task-calendar'),
    path('lookup-kpi/', views.LookupKPIAPIView.as_view(), name='lookup-kpi'),

    # Executive Dashboard Modular Widget APIs (Mode B)
    path('executive-dashboard/summary-cards/', dashboard_views.ExecutiveDashboardSummaryCardsAPIView.as_view(), name='executive-dashboard-summary-cards'),
    path('executive-dashboard/revenue-trend/', dashboard_views.ExecutiveDashboardRevenueTrendAPIView.as_view(), name='executive-dashboard-revenue-trend'),
    path('executive-dashboard/department-performance/', dashboard_views.ExecutiveDashboardDepartmentPerformanceAPIView.as_view(), name='executive-dashboard-department-performance'),
    path('executive-dashboard/top-performers/', dashboard_views.ExecutiveDashboardTopPerformersAPIView.as_view(), name='executive-dashboard-top-performers'),
    path('executive-dashboard/product-country-analytics/', dashboard_views.ExecutiveDashboardProductCountryAnalyticsAPIView.as_view(), name='executive-dashboard-product-country-analytics'),
    path('executive-dashboard/quick-insights/', dashboard_views.ExecutiveDashboardQuickInsightsAPIView.as_view(), name='executive-dashboard-quick-insights'),
    path('executive-dashboard/consolidated-overview/', dashboard_views.ConsolidatedExecutiveDashboardAPIView.as_view(), name='executive-dashboard-consolidated-overview'),

    # Tasks CSV Export URLs (Assigned task & Assigned by me)
    path('tasks/export/', views.TaskViewSet.as_view({'get': 'export', 'post': 'export'}), name='tasks-export'),
    path('tasks/export', views.TaskViewSet.as_view({'get': 'export', 'post': 'export'})),
    path('tasks/export-my-tasks/', views.TaskViewSet.as_view({'get': 'export_my_tasks', 'post': 'export_my_tasks'}), name='tasks-export-my-tasks'),
    path('tasks/export-my-tasks', views.TaskViewSet.as_view({'get': 'export_my_tasks', 'post': 'export_my_tasks'})),
    path('tasks/export-assigned-tasks/', views.TaskViewSet.as_view({'get': 'export_assigned_tasks', 'post': 'export_assigned_tasks'}), name='tasks-export-assigned-tasks'),
    path('tasks/export-assigned-tasks', views.TaskViewSet.as_view({'get': 'export_assigned_tasks', 'post': 'export_assigned_tasks'})),

    path('', include(router.urls)),
]

