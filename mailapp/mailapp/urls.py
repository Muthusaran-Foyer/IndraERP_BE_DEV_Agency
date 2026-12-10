from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views

router = DefaultRouter()
router.register(r'config', views.EmailConfigurationViewSet, basename='email-configuration')
router.register(r'folders', views.MailFolderViewSet, basename='mail-folder')
router.register(r'messages', views.EmailMessageViewSet, basename='email-message')
router.register(r'attachments', views.EmailAttachmentViewSet, basename='email-attachment')

urlpatterns = [
    path('', include(router.urls)),
    path('tblmailinbox/', views.TblMailinboxCRUD.as_view(), name='tblmailinbox_crud'),
    path('tblmailinbox/additional/', views.TblMailinboxAdditional.as_view(), name='tblmailinbox_additional'),
    path('tblmailinbox/search/', views.TblMailinboxSearch.as_view(), name='tblmailinbox_search'),
    path('tblmailinbox/filter/', views.TblMailinboxFilter.as_view(), name='tblmailinbox_filter'),
    path('tblmailsent/', views.TblMailsentCRUD.as_view(), name='tblmailsent_crud'),
    path('tblmailsent/additional/', views.TblMailsentAdditional.as_view(), name='tblmailsent_additional'),
    path('tblmailsent/search/', views.TblMailsentSearch.as_view(), name='tblmailsent_search'),
    path('tblmailsent/filter/', views.TblMailsentFilter.as_view(), name='tblmailsent_filter'),
    path('tblmailsentattachment/', views.TblMailsentattachmentCRUD.as_view(), name='tblmailsentattachment_crud'),
    path('tblmailsentattachment/additional/', views.TblMailsentattachmentAdditional.as_view(), name='tblmailsentattachment_additional'),
    path('tblmailsentattachment/search/', views.TblMailsentattachmentSearch.as_view(), name='tblmailsentattachment_search'),
    path('tblmailsentattachment/filter/', views.TblMailsentattachmentFilter.as_view(), name='tblmailsentattachment_filter'),
    path('tblmailsettings/', views.TblMailsettingsCRUD.as_view(), name='tblmailsettings_crud'),
    path('tblmailsettings/additional/', views.TblMailsettingsAdditional.as_view(), name='tblmailsettings_additional'),
    path('tblmailsettings/search/', views.TblMailsettingsSearch.as_view(), name='tblmailsettings_search'),
    path('tblmailsettings/filter/', views.TblMailsettingsFilter.as_view(), name='tblmailsettings_filter'),
    path('tblmailattachment/', views.TblMailattachmentCRUD.as_view(), name='tblmailattachment_crud'),
    path('tblmailattachment/additional/', views.TblMailattachmentAdditional.as_view(), name='tblmailattachment_additional'),
    path('tblmailattachment/search/', views.TblMailattachmentSearch.as_view(), name='tblmailattachment_search'),
    path('tblmailattachment/filter/', views.TblMailattachmentFilter.as_view(), name='tblmailattachment_filter'),
]