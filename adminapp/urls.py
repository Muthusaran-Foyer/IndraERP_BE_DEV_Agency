from django.urls import path
from . import views

urlpatterns = [
    path('tblsystemsetup/', views.TblSystemsetupCRUD.as_view(), name='tblsystemsetup_crud'),
    path('tblsystemsetup/test-connection/', views.TblSystemsetupTestConnection.as_view(), name='tblsystemsetup_test_connection'),
    path('tblsystemsetup/send-test-email/', views.TblSystemsetupSendTestEmail.as_view(), name='tblsystemsetup_send_test_email'),
    path('tblsystemsetup/additional/', views.TblSystemsetupAdditional.as_view(), name='tblsystemsetup_additional'),
    path('tblsystemsetup/search/', views.TblSystemsetupSearch.as_view(), name='tblsystemsetup_search'),
    path('tblsystemsetup/filter/', views.TblSystemsetupFilter.as_view(), name='tblsystemsetup_filter'),
    path('tbldocumentmaster/', views.TblDocumentMasterCRUD.as_view(), name='tbldocumentmaster_crud'),
    path('tbldocumentmaster/preview/', views.DocumentNumberPreviewAPIView.as_view(), name='tbldocumentmaster_preview'),
    path('document-number/preview/', views.DocumentNumberPreviewAPIView.as_view(), name='document_number_preview'),
    path('tbldocumentmaster/additional/', views.TblDocumentMasterAdditional.as_view(), name='tbldocumentmaster_additional'),
    path('tbldocumentmaster/search/', views.TblDocumentMasterSearch.as_view(), name='tbldocumentmaster_search'),
    path('tbldocumentmaster/filter/', views.TblDocumentMasterFilter.as_view(), name='tbldocumentmaster_filter'),
    path('tblmasterrole/', views.TblMasterRoleCRUD.as_view(), name='tblmasterrole_crud'),
    path('tblmasterrole/additional/', views.TblMasterRoleAdditional.as_view(), name='tblmasterrole_additional'),
    path('tblmasterrole/search/', views.TblMasterRoleSearch.as_view(), name='tblmasterrole_search'),
    path('tblmasterrole/filter/', views.TblMasterRoleFilter.as_view(), name='tblmasterrole_filter'),
    path('tblformmaster/', views.TblFormMasterCRUD.as_view(), name='tblformmaster_crud'),
    path('tblformmaster/additional/', views.TblFormMasterAdditional.as_view(), name='tblformmaster_additional'),
    path('tblformmaster/search/', views.TblFormMasterSearch.as_view(), name='tblformmaster_search'),
    path('tblformmaster/filter/', views.TblFormMasterFilter.as_view(), name='tblformmaster_filter'),
    path('tblsystemsetupbankdetails/', views.TblSystemsetupBankdetailsCRUD.as_view(), name='tblsystemsetupbankdetails_crud'),
    path('tblsystemsetupbankdetails/additional/', views.TblSystemsetupBankdetailsAdditional.as_view(), name='tblsystemsetupbankdetails_additional'),
    path('tblsystemsetupbankdetails/search/', views.TblSystemsetupBankdetailsSearch.as_view(), name='tblsystemsetupbankdetails_search'),
    path('tblsystemsetupbankdetails/filter/', views.TblSystemsetupBankdetailsFilter.as_view(), name='tblsystemsetupbankdetails_filter'),
]