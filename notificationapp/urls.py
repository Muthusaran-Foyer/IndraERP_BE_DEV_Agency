from django.urls import path
from . import views

urlpatterns = [
    # Kept original view for compatibility
    path('notification/workflow-fields/<int:event_id>/', views.WorkflowFieldListAPIView.as_view(), name='workflow_fields_list'),
    path('notification/event-templates/<int:event_id>/', views.EventTemplateListAPIView.as_view(), name='event_templates_list'),

    # 1. NotificationEvent endpoints
    path('notification-event/', views.NotificationEventCRUD.as_view(), name='notification_event_crud'),
    path('notification-event/additional/', views.NotificationEventAdditional.as_view(), name='notification_event_additional'),
    path('notification-event/search/', views.NotificationEventSearch.as_view(), name='notification_event_search'),

    # 2. NotificationWorkflow endpoints
    path('notification-workflow/', views.NotificationWorkflowCRUD.as_view(), name='notification_workflow_crud'),
    path('notification-workflow/additional/', views.NotificationWorkflowAdditional.as_view(), name='notification_workflow_additional'),
    path('notification-workflow/search/', views.NotificationWorkflowSearch.as_view(), name='notification_workflow_search'),

    # 3. NotificationCondition endpoints
    path('notification-condition/', views.NotificationConditionCRUD.as_view(), name='notification_condition_crud'),
    path('notification-condition/additional/', views.NotificationConditionAdditional.as_view(), name='notification_condition_additional'),
    path('notification-condition/search/', views.NotificationConditionSearch.as_view(), name='notification_condition_search'),

    # 4. NotificationRecipient endpoints
    path('notification-recipient/', views.NotificationRecipientCRUD.as_view(), name='notification_recipient_crud'),
    path('notification-recipient/bulk/', views.NotificationRecipientBulkAPIView.as_view(), name='notification_recipient_bulk'),
    path('notification-recipient/additional/', views.NotificationRecipientAdditional.as_view(), name='notification_recipient_additional'),
    path('notification-recipient/search/', views.NotificationRecipientSearch.as_view(), name='notification_recipient_search'),

    # 5. NotificationLog endpoints
    path('notification-log/', views.NotificationLogCRUD.as_view(), name='notification_log_crud'),
    path('notification-log/additional/', views.NotificationLogAdditional.as_view(), name='notification_log_additional'),
    path('notification-log/search/', views.NotificationLogSearch.as_view(), name='notification_log_search'),

    # 6. WorkflowField endpoints
    path('workflow-field/', views.WorkflowFieldCRUD.as_view(), name='workflow_field_crud'),
    path('workflow-field/additional/', views.WorkflowFieldAdditional.as_view(), name='workflow_field_additional'),
    path('workflow-field/search/', views.WorkflowFieldSearch.as_view(), name='workflow_field_search'),

    # 7. NotificationTemplate endpoints
    path('notification-template/', views.NotificationTemplateCRUD.as_view(), name='notification_template_crud'),
    path('notification-template/additional/', views.NotificationTemplateAdditional.as_view(), name='notification_template_additional'),
    path('notification-template/search/', views.NotificationTemplateSearch.as_view(), name='notification_template_search'),

    # 8. ApprovalRequest endpoints
    path('approval-request/', views.ApprovalRequestListAPIView.as_view(), name='approval_request_list'),
    path('approval-request/search/', views.ApprovalRequestSearchAPIView.as_view(), name='approval_request_search'),
    path('approval-request/document-details/', views.ApprovalDocumentDetailAPIView.as_view(), name='approval_document_details'),
    path('approval-request/action/', views.ApprovalRequestActionAPIView.as_view(), name='approval_request_action'),
    path('approval-request/secure-action/', views.ApprovalRequestSecureActionAPIView.as_view(), name='approval_request_secure_action'),

    # 9. Scheduled Reminder endpoints
    path('reminder/', views.ReminderListCreateAPIView.as_view(), name='reminder_list_create'),
    path('reminder/<int:pk>/', views.ReminderDetailAPIView.as_view(), name='reminder_detail'),
    path('reminder/<int:pk>/cancel/', views.ReminderCancelAPIView.as_view(), name='reminder_cancel'),
    path('reminder/<int:pk>/audit-logs/', views.ReminderAuditLogAPIView.as_view(), name='reminder_audit_logs'),

    # 10. User Real-Time In-App Notifications
    path('notifications/', views.UserNotificationListAPIView.as_view(), name='user_notifications_list'),
    path('notifications/mark-all-read/', views.NotificationMarkAllReadAPIView.as_view(), name='user_notifications_mark_all_read'),
    path('notifications/<int:pk>/read/', views.NotificationMarkReadAPIView.as_view(), name='user_notifications_mark_read'),
    path('notifications/clear/', views.NotificationClearAPIView.as_view(), name='user_notifications_clear'),
]

