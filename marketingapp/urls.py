from marketingapp.overview_common import (CustomerOverviewFinancialsV2APIView, SupplierOverviewFinancialsV2APIView, CustomerOverviewRecordsAPIView, SupplierOverviewRecordsAPIView, CustomerOverviewNotesAPIView, SupplierOverviewNotesAPIView)
from django.urls import path
from marketingapp.views import *
from marketingapp.supplier_overview import (
    SupplierOverviewDetailsAPIView,
    SupplierOverviewFinancialsAPIView,
    SupplierOverviewInteractionsAPIView,
    SupplierPOLifecycleTreeAPIView,
    SupplierPOsListAPIView,
    SupplierPOShipmentsListAPIView,
    SupplierShipmentInvoicesListAPIView,
    SupplierInvoicePaymentsListAPIView,
    SupplierPOSearchAPIView,
)
from marketingapp.customer_overview import (
    CustomerOverviewDetailsAPIView,
    CustomerOverviewFinancialsAPIView,
    CustomerOverviewInteractionsAPIView,
    CustomerOrderLifecycleTreeAPIView,
    CustomerOrdersListAPIView,
    OrderShipmentsListAPIView,
    ShipmentInvoicesListAPIView,
    InvoicePaymentsListAPIView,
    CustomerPOSearchAPIView,
)
from marketingapp.overview_cards import (
    CustomerOverviewCardsSummaryAPIView,
    SupplierOverviewCardsSummaryAPIView,
)


urlpatterns = [
    path('UserQualifiedLeadsCRUD/',UserQualifiedLeadsCRUD.as_view()),

    path('UserQualifiedLeadsList/',UserQualifiedLeadsList.as_view()),

    path('UserQualifiedLeadsSearch/',UserQualifiedLeadsSearch.as_view()),

    path('CEO_LeadsSalesPipeline/',CEO_LeadsSalesPipeline.as_view()),

    path('DealCRUD/',DealCRUD.as_view()),

    path('DealAdditional/',DealAdditional.as_view()),

    path('DealScreenKPIsAPI/',DealScreenKPIsAPI.as_view()),

    path('DealMyAdditional/',DealMyAdditional.as_view()),
    
    path('UserLeadNotesCRUD/',UserLeadNotesCRUD.as_view()),

    path('LeadNotesMyAdditional/',LeadNotesMyAdditional.as_view()),

    path('UserLeadMailMasterCRUD/',UserLeadMailMasterCRUD.as_view()),

    path('LeadMailListAdditional/',LeadMailListAdditional.as_view()),

    path('DealActivitiesCRUD/',DealActivitiesCRUD.as_view()),

    path('DealActivitiesFilter/',DealActivitiesFilter.as_view()),

    path('DealActivitiesSearch/',DealActivitiesSearch.as_view()),

    path('DealNotesCRUD/',DealNotesCRUD.as_view()),

    path('DealNotesSearch/',DealNotesSearch.as_view()),

    path('DealNotesMyAdditional/',DealNotesMyAdditional.as_view()),

    path('UserCallCenterListCRUD/',UserCallCenterListCRUD.as_view()),

    path('UserCallCenterListAdditional/',UserCallCenterListAdditional.as_view()),

    path('UserCallCenterListwithoutpagination/',UserCallCenterListwithoutpagination.as_view()),

    path('UserCallCenterListDashboard/',UserCallCenterListDashboard.as_view()),

    path('KnowlarityConfigurationCRUD/',KnowlarityConfigurationCRUD.as_view()),

    path('UserQualifiedLeadsActivitiesMyAdditional/',UserQualifiedLeadsActivitiesMyAdditional.as_view()),

    path('UserQualifiedLeadsActivitiesCRUD/',UserQualifiedLeadsActivitiesCRUD.as_view()),
    path('supplier-overview/details/', SupplierOverviewDetailsAPIView.as_view(), name='supplier-overview-details'),
    path('supplier-overview/financials/', SupplierOverviewFinancialsV2APIView.as_view(), name='supplier-overview-financials'),
    path('supplier-overview/records/', SupplierOverviewRecordsAPIView.as_view(), name='supplier-overview-records'),
    path('supplier-overview/notes/', SupplierOverviewNotesAPIView.as_view(), name='supplier-overview-notes'),
    path('supplier-overview/interactions/', SupplierOverviewInteractionsAPIView.as_view(), name='supplier-overview-interactions'),
    path('supplier-overview/tree-flow/', SupplierPOLifecycleTreeAPIView.as_view(), name='supplier-overview-tree-flow'),
    path('supplier-overview/po-search/', SupplierPOSearchAPIView.as_view(), name='supplier-overview-po-search'),
    path('supplier-overview/pos/', SupplierPOsListAPIView.as_view(), name='supplier-overview-pos'),
    path('supplier-overview/po-shipments/', SupplierPOShipmentsListAPIView.as_view(), name='supplier-overview-po-shipments'),
    path('supplier-overview/shipment-invoices/', SupplierShipmentInvoicesListAPIView.as_view(), name='supplier-overview-shipment-invoices'),
    path('supplier-overview/invoice-payments/', SupplierInvoicePaymentsListAPIView.as_view(), name='supplier-overview-invoice-payments'),
    path('customer-overview/details/', CustomerOverviewDetailsAPIView.as_view(), name='customer-overview-details'),
    path('customer-overview/financials/', CustomerOverviewFinancialsV2APIView.as_view(), name='customer-overview-financials'),
    path('customer-overview/records/', CustomerOverviewRecordsAPIView.as_view(), name='customer-overview-records'),
    path('customer-overview/notes/', CustomerOverviewNotesAPIView.as_view(), name='customer-overview-notes'),
    path('customer-overview/interactions/', CustomerOverviewInteractionsAPIView.as_view(), name='customer-overview-interactions'),
    path('customer-overview/tree-flow/', CustomerOrderLifecycleTreeAPIView.as_view(), name='customer-overview-tree-flow'),
    path('customer-overview/po-search/', CustomerPOSearchAPIView.as_view(), name='customer-overview-po-search'),
    path('customer-overview/orders/', CustomerOrdersListAPIView.as_view(), name='customer-overview-orders'),
    path('customer-overview/order-shipments/', OrderShipmentsListAPIView.as_view(), name='customer-overview-order-shipments'),
    path('customer-overview/shipment-invoices/', ShipmentInvoicesListAPIView.as_view(), name='customer-overview-shipment-invoices'),
    path('customer-overview/invoice-payments/', InvoicePaymentsListAPIView.as_view(), name='customer-overview-invoice-payments'),
    path('supplier-overview/cards-summary/', SupplierOverviewCardsSummaryAPIView.as_view(), name='supplier-overview-cards-summary'),
    path('customer-overview/cards-summary/', CustomerOverviewCardsSummaryAPIView.as_view(), name='customer-overview-cards-summary'),
    path('DealSearch/',DealSearch.as_view()),
    path('UserQualifiedLeadsFilter/',UserQualifiedLeadsFilter.as_view()),
    path('UserQualifiedLeadsExport/',UserQualifiedLeadsExport.as_view()),

    path('DealFilter/',DealFilter.as_view()),
    path('userqualifiedlead_manual_assigning_CRUD/', userqualifiedlead_manual_assigning_CRUD.as_view()),









]