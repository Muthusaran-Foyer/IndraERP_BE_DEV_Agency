from django.urls import path
from .views.shipment_details import ShipmentDetailsReportView
from .views.pending_shipment_details import PendingShipmentDetailsReportAPIView
from .views.commission_receipt_details import CommissionReceiptDetailsReportAPIView
from .views.pending_commission_details import PendingCommissionDetailsReportAPIView
from .views.supplier_po_status import SupplierPOStatusReportAPIView
from .views.article_report import ArticleReportAPIView
from .views.article_report_details import ArticleReportDetailsAPIView
from .views.shipment_schedule_calendar import ShipmentScheduleCalendarAPIView
from .views.shipment_calendar import ShipmentCalendarAPIView
from .views.shipment_documentation_calendar import DocumentationCalendarAPIView
from .views.booking_details import BookingDetailsReportAPI
from .views.purchase_order_dropdown import TblPurchaseOrderHeaderDropdown
from .views.all_schedule_details import AllScheduleDetailsReportAPI
from .views.pending_schedule_details import PendingScheduleForOrderDetailsReportAPI
from .views.shipment_details_report import ShipmentDetailsReportAPIView

from .views.shipment_report import ShipmentReportAPIView
from .views.customer_open_order_status import CustomerOpenOrderStatusReportAPIView, CustomerOpenOrderStatusDetailsAPIView
from .views.supplier_open_order_status import SupplierOpenOrderStatusReportAPIView, SupplierOpenOrderStatusDetailsAPIView
from .views.order_schedule_analytics import CustomerOrderScheduleAnalyticsAPIView

urlpatterns = [
    path('reports/shipment-details/', ShipmentDetailsReportView.as_view(), name='shipment-details-report'),
    path('reports/pending-shipment-details/', PendingShipmentDetailsReportAPIView.as_view(), name='pending-shipment-details-report'),
    path('reports/commission-receipt-details/', CommissionReceiptDetailsReportAPIView.as_view(), name='commission-receipt-details-report'),
    path('reports/pending-commission-details/', PendingCommissionDetailsReportAPIView.as_view(), name='pending-commission-details-report'),
    path('reports/supplier-po-status/', SupplierPOStatusReportAPIView.as_view(), name='supplier-po-status-report'),
    path('reports/article-report/', ArticleReportAPIView.as_view(), name='article-report'),
    path('reports/article-report-details/', ArticleReportDetailsAPIView.as_view(), name='article-report-details'),
    path('calendar/shipment-schedule/', ShipmentScheduleCalendarAPIView.as_view(), name='shipment-schedule-calendar'),
    path('calendar/shipment/', ShipmentCalendarAPIView.as_view(), name='shipment-calendar'),
    path('calendar/documentation/', DocumentationCalendarAPIView.as_view(), name='documentation-calendar'),
    # path('reports/booking-details/', BookingDetailsReportAPI.as_view(), name='reports_booking_details_report'),
    path('dropdown/po-numbers/', TblPurchaseOrderHeaderDropdown.as_view(), name='reports_tblpurchaseorderheader_dropdown'),
    # path('reports/all-schedule-details/', AllScheduleDetailsReportAPI.as_view(), name='reports_all_schedule_details_report'),
    # path('reports/pending-schedule-for-order/', PendingScheduleForOrderDetailsReportAPI.as_view(), name='reports_pending_schedule_for_order_report'),
    path('reports/agency-shipment-details/', ShipmentDetailsReportAPIView.as_view(), name='reports_agency_shipment_details_report'),

    # my api
    path('reports/booking-details/', BookingDetailsReportAPI.as_view(), name='booking-details-report'),
    path('reports/all-schedule-details/', AllScheduleDetailsReportAPI.as_view(), name='all-schedule-details-report'),
    path('reports/pending-schedule-details/', PendingScheduleForOrderDetailsReportAPI.as_view(), name='pending-schedule-details-report'),
    path('reports/shipment-report/', ShipmentReportAPIView.as_view(), name='shipment-report'),
    path('reports/customer-open-order-status/', CustomerOpenOrderStatusReportAPIView.as_view(), name='customer-open-order-status-report'),
    path('reports/customer-open-order-status/details/', CustomerOpenOrderStatusDetailsAPIView.as_view(), name='customer-open-order-status-details'),
    path('reports/supplier-open-order-status/', SupplierOpenOrderStatusReportAPIView.as_view(), name='supplier-open-order-status-report'),
    path('reports/supplier-open-order-status/details/', SupplierOpenOrderStatusDetailsAPIView.as_view(), name='supplier-open-order-status-details'),

    # Customer Order Schedule Analytics
    path('reports/order-schedule-analytics/', CustomerOrderScheduleAnalyticsAPIView.as_view(), name='order-schedule-analytics'),
    path('reports/order-schedule-analytics/<int:customer_order_id>/', CustomerOrderScheduleAnalyticsAPIView.as_view(), name='order-schedule-analytics-by-id'),
    path('order-schedule-analytics/', CustomerOrderScheduleAnalyticsAPIView.as_view(), name='order-schedule-analytics-alias'),
    path('order-schedule-analytics/<int:customer_order_id>/', CustomerOrderScheduleAnalyticsAPIView.as_view(), name='order-schedule-analytics-alias-by-id'),
]







