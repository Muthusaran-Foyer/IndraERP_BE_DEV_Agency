from django.urls import path
from .views import (
    EnquiryKPICardAPIView,
    CustomerOrderKPICardAPIView,
    CustomerOfferKPICardAPIView,
    SupplierOfferKPICardAPIView,
    ScheduleKPICardAPIView,
    ShipmentKPICardAPIView,
    DebitNoteKPICardAPIView,
    PaymentKPICardAPIView,
    InvoiceKPICardAPIView,
    StoreRfqKPICardAPIView,
)

app_name = 'kpiapp'

urlpatterns = [
    # 1. Enquiry KPI
    path('enquiry/', EnquiryKPICardAPIView.as_view(), name='enquiry-kpi-cards'),
    path('enquiry/cards/', EnquiryKPICardAPIView.as_view(), name='enquiry-kpi-cards-alt'),

    # 2. Customer Order KPI
    path('customer-order/', CustomerOrderKPICardAPIView.as_view(), name='customer-order-kpi-cards'),
    path('customer-order/cards/', CustomerOrderKPICardAPIView.as_view(), name='customer-order-kpi-cards-alt'),

    # 3. Customer Offer KPI
    path('customer-offer/', CustomerOfferKPICardAPIView.as_view(), name='customer-offer-kpi-cards'),
    path('customer-offer/cards/', CustomerOfferKPICardAPIView.as_view(), name='customer-offer-kpi-cards-alt'),

    # 4. Supplier Offer KPI
    path('supplier-offer/', SupplierOfferKPICardAPIView.as_view(), name='supplier-offer-kpi-cards'),
    path('supplier-offer/cards/', SupplierOfferKPICardAPIView.as_view(), name='supplier-offer-kpi-cards-alt'),

    # 5. Schedule KPI
    path('schedule/', ScheduleKPICardAPIView.as_view(), name='schedule-kpi-cards'),
    path('schedule/cards/', ScheduleKPICardAPIView.as_view(), name='schedule-kpi-cards-alt'),

    # 6. Shipment KPI
    path('shipment/', ShipmentKPICardAPIView.as_view(), name='shipment-kpi-cards'),
    path('shipment/cards/', ShipmentKPICardAPIView.as_view(), name='shipment-kpi-cards-alt'),

    # 7. Debit Note KPI
    path('debit-note/', DebitNoteKPICardAPIView.as_view(), name='debit-note-kpi-cards'),
    path('debit-note/cards/', DebitNoteKPICardAPIView.as_view(), name='debit-note-kpi-cards-alt'),

    # 8. Payment KPI (Agency)
    path('payment/', PaymentKPICardAPIView.as_view(), name='payment-kpi-cards'),
    path('payment/cards/', PaymentKPICardAPIView.as_view(), name='payment-kpi-cards-alt'),

    # 9. Customer Invoice KPI (Agency)
    path('invoice/', InvoiceKPICardAPIView.as_view(), name='invoice-kpi-cards'),
    path('invoice/cards/', InvoiceKPICardAPIView.as_view(), name='invoice-kpi-cards-alt'),

    # 10. RFQ KPI (Agency)
    path('store-rfq/', StoreRfqKPICardAPIView.as_view(), name='store-rfq-kpi-cards'),
    path('store-rfq/cards/', StoreRfqKPICardAPIView.as_view(), name='store-rfq-kpi-cards-alt'),
    path('rfq/', StoreRfqKPICardAPIView.as_view(), name='rfq-kpi-cards'),
    path('rfq/cards/', StoreRfqKPICardAPIView.as_view(), name='rfq-kpi-cards-alt'),
]
