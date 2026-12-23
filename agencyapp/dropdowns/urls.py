from django.urls import path
from . import views
from reports.views.purchase_order_dropdown import TblPurchaseOrderHeaderDropdown
from agencyapp.views import ScheduledOrdersAPIView

urlpatterns = [
    #==============================Dropdown API's==========================================================================#
    path('company/customer-dropdown/', views.CustomerDropdownAPIView.as_view(), name='customer_company_dropdown'),
    path('company/supplier-dropdown/', views.SupplierDropdownAPIView.as_view(), name='supplier_company_dropdown'),
    path('agency/company/customer-dropdown/', views.CustomerDropdownAPIView.as_view(), name='agency_customer_company_dropdown'),
    path('agency/company/supplier-dropdown/', views.SupplierDropdownAPIView.as_view(), name='agency_supplier_company_dropdown'),
    path('dropdown/company/', views.TblMasterCompanydetailsDropdown.as_view(), name='tblmastercompanydetails_dropdown'),
    path('dropdown/contacts/', views.TblMasterCompanycontactsDropdown.as_view(), name='tblmastercompanycontacts_dropdown'),
    path('dropdown/supplier-contacts/', views.SupplierContactDropdownAPIView.as_view(), name='supplier_contact_dropdown'),
    path('dropdown/users/', views.AuthUserDropdown.as_view(), name='auth_user_dropdown'),
    path('dropdown/products/', views.TblProductMasterDropdown.as_view(), name='tblproductmaster_dropdown'),
    path('dropdown/product-catalogue/', views.TblProductcatalogMasterDropdown.as_view(), name='tblproductcatalogmaster_dropdown'),
    path('dropdown/enquiries/', views.TblEnquiryheaderByCompanyDropdown.as_view(), name='enquiryheader_by_company_dropdown'),
    path('dropdown/enquiry-details/', views.TblEnquiryDetailsByEnquiryDropdown.as_view(), name='enquiry_details_by_enquiry_dropdown'),
    path('agency/dropdown/enquiry-details/', views.TblEnquiryDetailsByEnquiryDropdown.as_view(), name='agency_enquiry_details_by_enquiry_dropdown'),
    path('dropdown/currencies/', views.TblCurrencyMasterDropdown.as_view(), name='tblcurrencymaster_dropdown'),
    path('dropdown/payment-terms/', views.TblPaymentTermsDropdown.as_view(), name='tblpaymentterms_dropdown'),
    path('dropdown/po-numbers/', TblPurchaseOrderHeaderDropdown.as_view(), name='tblpurchaseorderheader_dropdown'),
    path('dropdown/sales-organization/', views.TblSalesOrganizationDropdown.as_view(), name='tblsalesorganization_dropdown'),
    path('dropdown/product-category/', views.TblProductCategoryDropdown.as_view(), name='tblproductcategory_dropdown'),
    path('dropdown/product-group/', views.TblProductgroupDropdown.as_view(), name='tblproductgroup_dropdown'),
    path('dropdown/store-details/', views.TblStoredetailsByStoreDropdown.as_view(), name='tblstoredetails_by_store_dropdown'),
    path('dropdown/uom/', views.TblMasterUomDropdown.as_view(), name='tblmasteruom_dropdown'),
    path('dropdown/shipments/', views.ShipmentDropdownAPIView.as_view(), name='shipment_dropdown'),
    path('dropdown/shipments/detail/', views.ShipmentDetailDropdownAPIView.as_view(), name='shipment_detail_dropdown'),
    path('dropdown/customer-orders/', views.CustomerOrderDropdownAPIView.as_view(), name='customer_orders_dropdown'),
    path('dropdown/orders/', views.TblMasterOrderDropdown.as_view(), name='tblmasterorder_dropdown'),
    path('dropdown/invoices/', views.InvoiceDropdownAPIView.as_view(), name='invoice_dropdown'),
    path('dropdown/supplier-offers/', views.SupplierOfferDropdownAPIView.as_view(), name='supplier_offer_dropdown'),
    path('dropdown/customer-offers/', views.CustomerOfferDropdownAPIView.as_view(), name='customer_offer_dropdown'),
    path('dropdown/schedules/', views.ScheduleDropdownAPIView.as_view(), name='schedule_dropdown'),
    path('scheduled-orders/', ScheduledOrdersAPIView.as_view(), name='scheduled_orders'),
    path('agency/scheduled-orders/', ScheduledOrdersAPIView.as_view(), name='agency_scheduled_orders'),
]
