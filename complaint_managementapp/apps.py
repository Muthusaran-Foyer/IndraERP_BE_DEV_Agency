from django.apps import AppConfig

class ComplaintManagementConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'complaint_managementapp'

    def ready(self):
        import complaint_managementapp.signals
