from django.urls import path, include
from . import views

urlpatterns = [
    #======================================================================================================================#
    path('tblenquiryheader/', views.TblEnquiryheaderCRUD.as_view(), name='tblenquiryheader_crud'),
    path('tblenquiryheader/list/', views.TblEnquiryheaderList.as_view(), name='tblenquiryheader_list'),
    path('tblenquiryheader/additional/', views.TblEnquiryheaderAdditional.as_view(), name='tblenquiryheader_additional'),
    path('tblenquiryheader/search/', views.TblEnquiryheaderSearch.as_view(), name='tblenquiryheader_search'),
    path('tblenquiryheader/filter/', views.TblEnquiryheaderFilter.as_view(), name='tblenquiryheader_filter'),
    path('tblenquiryheader/export/', views.TblEnquiryheaderExport.as_view(), name='tblenquiryheader_export'),
    path('tblenquiryheader/<int:pk>/export_rfq/', views.TblEnquiryheaderExportRfq.as_view(), name='tblenquiryheader_export_rfq'),
    path('tblenquiryheader/<int:pk>/export_rfq', views.TblEnquiryheaderExportRfq.as_view(), name='tblenquiryheader_export_rfq_noslash'),
    path('tblenquiryheader/kpi/', views.TblEnquiryheaderKPI.as_view(), name='tblenquiryheader_kpi'),
    #======================================================================================================================#
    
    path('tblquotationheader/', views.TblQuotationheaderCRUD.as_view(), name='tblquotationheader_crud'),
    path('tblquotationheader/<int:pk>/export_rfq/', views.TblEnquiryheaderExportRfq.as_view(), name='tblquotationheader_export_rfq'),
    path('tblquotationheader/<int:pk>/export_rfq', views.TblEnquiryheaderExportRfq.as_view(), name='tblquotationheader_export_rfq_noslash'),
    path('tblquotationheader/additional/', views.TblQuotationheaderAdditional.as_view(), name='tblquotationheader_additional'),
    path('tblquotationheader/search/', views.TblQuotationheaderSearch.as_view(), name='tblquotationheader_search'),
    path('tblquotationheader/filter/', views.TblQuotationheaderFilter.as_view(), name='tblquotationheader_filter'),
    path('tblquotationheader/export/', views.TblQuotationheaderExport.as_view(), name='tblquotationheader_export'),
    path('tblquotationheader/kpi/', views.TblQuotationheaderKPI.as_view(), name='tblquotationheader_kpi'),
    #======================================================================================================================#
    
    path('tblmasterorder/', views.TblMasterOrderCRUD.as_view(), name='tblmasterorder_crud'),
    path('tblmasterorder/additional/', views.TblMasterOrderAdditional.as_view(), name='tblmasterorder_additional'),
    path('tblmasterorder/available-balance/<int:order_id>/', views.TblMasterOrderAvailableBalanceAPIView.as_view(), name='tblmasterorder_available_balance_id'),
    path('tblmasterorder/available-balance/', views.TblMasterOrderAvailableBalanceAPIView.as_view(), name='tblmasterorder_available_balance_param'),
    path('tblmasterorder/schedule-analytics/<int:customer_order_id>/', views.CustomerOrderScheduleAnalyticsAPIView.as_view(default_business_type='agency'), name='tblmasterorder_schedule_analytics_id'),
    path('tblmasterorder/schedule-analytics/', views.CustomerOrderScheduleAnalyticsAPIView.as_view(default_business_type='agency'), name='tblmasterorder_schedule_analytics_param'),
    path('order-schedule-analytics/', views.CustomerOrderScheduleAnalyticsAPIView.as_view(default_business_type='agency'), name='agency_order_schedule_analytics'),
    path('tblmasterorder/amend-history/<int:order_id>/', views.TblMasterOrderAmendHistoryView.as_view(), name='tblmasterorder_amend_history_id'),
    path('tblmasterorder/amend-history/', views.TblMasterOrderAmendHistoryView.as_view(), name='tblmasterorder_amend_history_param'),
    path('tblmasterorder/search/', views.TblMasterOrderSearch.as_view(), name='tblmasterorder_search'),
    path('tblmasterorder/filter/', views.TblMasterOrderFilter.as_view(), name='tblmasterorder_filter'),
    path('tblmasterorder/export/', views.TblMasterOrderExport.as_view(), name='tblmasterorder_export'),
    path('tblmasterorder/kpi/', views.TblMasterOrderKPI.as_view(), name='tblmasterorder_kpi'),
    #======================================================================================================================#
    
    path('tbloffersmaster/', views.TblOffersMasterCRUD.as_view(), name='tbloffersmaster_crud'),
    path('tbloffersmaster/list/', views.TblOffersMasterList.as_view(), name='tbloffersmaster_list'),
    path('tbloffersmaster/additional/', views.TblOffersMasterAdditional.as_view(), name='tbloffersmaster_additional'),
    path('tbloffersmaster/search/', views.TblOffersMasterSearch.as_view(), name='tbloffersmaster_search'),
    path('tbloffersmaster/filter/', views.TblOffersMasterFilter.as_view(), name='tbloffersmaster_filter'),
    path('tbloffersmaster/export/', views.TblOffersMasterExport.as_view(), name='tbloffersmaster_export'),
    path('tbloffersmaster/kpi/', views.TblOffersMasterKPI.as_view(), name='tbloffersmaster_kpi'),
    #======================================================================================================================#
    
    path('tblschedule/', views.TblScheduleCRUD.as_view(), name='tblschedule_crud'),
    path('tblschedule/by-code/<str:sh_code>/', views.TblScheduleByCodeView.as_view(), name='tblschedule_by_code'),
    path('tblschedule/by-code/<str:sh_code>', views.TblScheduleByCodeView.as_view(), name='tblschedule_by_code_noslash'),
    path('tblschedule/sh_code/<str:sh_code>/', views.TblScheduleByCodeView.as_view(), name='tblschedule_sh_code_path'),
    path('tblschedule/sh_code/<str:sh_code>', views.TblScheduleByCodeView.as_view(), name='tblschedule_sh_code_path_noslash'),
    path('tblschedule/sh-code/<str:sh_code>/', views.TblScheduleByCodeView.as_view(), name='tblschedule_sh_hyphen_code_path'),
    path('tblschedule/sh-code/<str:sh_code>', views.TblScheduleByCodeView.as_view(), name='tblschedule_sh_hyphen_code_path_noslash'),
    path('tblschedule/additional/', views.TblScheduleAdditional.as_view(), name='tblschedule_additional'),
    path('tblschedule/by-order/<int:order_id>/', views.TblScheduleByOrderView.as_view(), name='tblschedule_by_order_id'),
    
    path('tblschedule/by-order/', views.TblScheduleByOrderView.as_view(), name='tblschedule_by_order_param'),
    ##new urls 
    path('tblschedule/by-sh-code/<str:sh_code>/', views.TblScheduleByShCodeView.as_view(), name='tblschedule_by_sh_code_id'),
    path('tblschedule/by-sh-code/', views.TblScheduleByShCodeView.as_view(), name='tblschedule_by_sh_code_param'),
    #end
    path('tblschedule/search/', views.TblScheduleSearch.as_view(), name='tblschedule_search'),
    path('tblschedule/filter/', views.TblScheduleFilter.as_view(), name='tblschedule_filter'),
    path('tblschedule/available-balance/<int:order_id>/', views.TblMasterOrderAvailableBalanceAPIView.as_view(), name='tblschedule_available_balance_id'),
    path('tblschedule/available-balance/', views.TblMasterOrderAvailableBalanceAPIView.as_view(), name='tblschedule_available_balance_param'),
    path('tblschedule/export/', views.TblScheduleExport.as_view(), name='tblschedule_export'),
    path('tblschedule/kpi/', views.TblScheduleKPI.as_view(), name='tblschedule_kpi'),
    path('report/all-schedule-details/', views.AllScheduleDetailsReportAPI.as_view(), name='all_schedule_details_report'),
    path('report/pending-schedule-for-order/', views.PendingScheduleForOrderDetailsReportAPI.as_view(), name='pending_schedule_for_order_report'),
    #======================================================================================================================#
    
    path('tblshipmentheader/', views.TblShipmentHeaderCRUD.as_view(), name='tblshipmentheader_crud'),
    path('tblshipmentheader/<int:id>/', views.TblShipmentHeaderCRUD.as_view(), name='tblshipmentheader_crud_by_id'),
    path('tblshipmentheader/order-commission/', views.ShipmentOrderCommissionAPIView.as_view(), name='shipment_order_commission'),
    path('tblshipmentheader/order-commission/<int:shipment_id>/', views.ShipmentOrderCommissionAPIView.as_view(), name='shipment_order_commission_by_id'),
    path('tblshipmentheader/currency/<int:shipment_id>/', views.TblShipmentHeaderCurrencyAPIView.as_view(), name='tblshipmentheader_currency'),
    path('shipment/order-commission/', views.ShipmentOrderCommissionAPIView.as_view(), name='shipment_order_commission_alias'),
    path('shipment/order-commission/<int:shipment_id>/', views.ShipmentOrderCommissionAPIView.as_view(), name='shipment_order_commission_alias_by_id'),
    path('tblshipmentheader/additional/', views.TblShipmentHeaderAdditional.as_view(), name='tblshipmentheader_additional'),
    path('tblshipmentheader/search/', views.TblShipmentHeaderSearch.as_view(), name='tblshipmentheader_search'),
    path('tblshipmentheader/filter/', views.TblShipmentHeaderFilter.as_view(), name='tblshipmentheader_filter'),
    path('tblshipmentheader/export/', views.TblShipmentHeaderExport.as_view(), name='tblshipmentheader_export'),
    path('tblshipmentheader/kpi/', views.TblShipmentHeaderKPI.as_view(), name='tblshipmentheader_kpi'),
    #======================================================================================================================#
    
    path('tblgeneratedebitnote/', views.TblGeneratedebitnoteCRUD.as_view(), name='tblgeneratedebitnote_crud'),
    path('tblgeneratedebitnote/additional/', views.TblGeneratedebitnoteAdditional.as_view(), name='tblgeneratedebitnote_additional'),
    path('tblgeneratedebitnote/search/', views.TblGeneratedebitnoteSearch.as_view(), name='tblgeneratedebitnote_search'),
    path('tblgeneratedebitnote/filter/', views.TblGeneratedebitnoteFilter.as_view(), name='tblgeneratedebitnote_filter'),
    path('tblgeneratedebitnote/export/', views.TblGeneratedebitnoteExport.as_view(), name='tblgeneratedebitnote_export'),
    path('tblgeneratedebitnote/kpi/', views.TblGeneratedebitnoteKPI.as_view(), name='tblgeneratedebitnote_kpi'),
    #======================================================================================================================#
    
    path('tblcommissionrecieve/', views.TblCommissionrecieveCRUD.as_view(), name='tblcommissionrecieve_crud'),
    path('tblcommissionrecieve/additional/', views.TblCommissionrecieveAdditional.as_view(), name='tblcommissionrecieve_additional'),
    path('tblcommissionrecieve/search/', views.TblCommissionrecieveSearch.as_view(), name='tblcommissionrecieve_search'),
    path('tblcommissionrecieve/filter/', views.TblCommissionrecieveFilter.as_view(), name='tblcommissionrecieve_filter'),
    path('tblcommissionrecieve/export/', views.TblCommissionrecieveExport.as_view(), name='tblcommissionrecieve_export'),
    path('tblcommissionrecieve/kpi/', views.TblCommissionrecieveAgencyKPI.as_view(), name='tblcommissionrecieve_agency_kpi'),
    #======================================================================================================================#
    path('qualityspecification/', views.QualitySpecificationCRUD.as_view(), name='qualityspecification_crud'),
    path('qualityspecification/list/', views.QualitySpecificationList.as_view(), name='qualityspecification_list'),
    path('qualityspecification/search/', views.QualitySpecificationSearch.as_view(), name='qualityspecification_search'),
    #======================================================================================================================#
    path('tblrfqagency/', views.TblRfqAgencyCRUD.as_view(), name='tblrfqagency_crud'),
    path('tblrfqagency/<int:id>/', views.TblRfqAgencyCRUD.as_view(), name='tblrfqagency_crud_by_id'),
    path('tblrfqagency/additional/', views.TblRfqAgencyAdditional.as_view(), name='tblrfqagency_additional'),
    path('tblrfqagency/search/', views.TblRfqAgencySearch.as_view(), name='tblrfqagency_search'),
    path('tblrfqagency/filter/', views.TblRfqAgencyFilter.as_view(), name='tblrfqagency_filter'),
    path('tblrfqagency/export/', views.TblRfqAgencyExport.as_view(), name='tblrfqagency_export'),
    path('tblrfqagency/kpi/', views.TblRfqAgencyKPI.as_view(), name='tblrfqagency_kpi'),
    path('tblrfqagency/generate-rfq/', views.GenerateRfqAgencyView.as_view(), name='tblrfqagency_generate_rfq'),
    #======================================================================================================================#

    #==============================Dropdown API's==========================================================================#
    path('', include('agencyapp.dropdowns.urls')),
    #======================================================================================================================#
    path('report/booking-details/', views.BookingDetailsReportAPI.as_view(), name='booking_details_report'),
    path('report/shipment-details/', views.ShipmentDetailsReportAPIView.as_view(), name='shipment_details_report'),
    path('transaction-workflow/<str:transaction_id>/', views.TransactionWorkflowAPIView.as_view(), name='transaction_workflow_api'),
    path('audit-history/<str:transaction_id>/', views.AgencyAuditHistoryAPIView.as_view(), name='agency_audit_history_api'),
    path('audit-history/<str:transaction_id>', views.AgencyAuditHistoryAPIView.as_view(), name='agency_audit_history_api_noslash'),
    path('approval-status/<str:transaction_id>/', views.AgencyApprovalStatusAPIView.as_view(), name='agency_approval_status_api'),
    path('approval-status/<str:transaction_id>', views.AgencyApprovalStatusAPIView.as_view(), name='agency_approval_status_api_noslash'),
    path('approval-status/<str:transaction_id>/reapproval/', views.AgencyApprovalStatusAPIView.as_view(), name='agency_approval_reapproval_api'),
    path('approval-status/<str:transaction_id>/reapproval', views.AgencyApprovalStatusAPIView.as_view(), name='agency_approval_reapproval_api_noslash'),
]

