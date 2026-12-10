from django.contrib import admin
from .models.workflow import WorkflowField

@admin.register(WorkflowField)
class WorkflowFieldAdmin(admin.ModelAdmin):
    list_display = ('event', 'display_name', 'field_name', 'field_type', 'is_active')
    search_fields = ('display_name', 'field_name')
    list_filter = ('event', 'field_type', 'is_active')
