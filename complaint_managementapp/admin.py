from django.contrib import admin
from .models import Complaint, ComplaintHistory

class ComplaintHistoryInline(admin.TabularInline):
    model = ComplaintHistory
    readonly_fields = ['old_status', 'new_status', 'comments', 'updated_by', 'created_at']
    extra = 0
    can_delete = False

@admin.register(Complaint)
class ComplaintAdmin(admin.ModelAdmin):
    list_display = ['complaint_no', 'complaint_type', 'customer', 'supplier', 'category', 'priority', 'status', 'complaint_date', 'is_active']
    list_filter = ['complaint_type', 'category', 'priority', 'status', 'is_active', 'complaint_date']
    search_fields = ['complaint_no', 'subject', 'description', 'customer__com_name', 'supplier__com_name']
    inlines = [ComplaintHistoryInline]
    readonly_fields = ['complaint_no', 'created_by', 'updated_by', 'created_at', 'updated_at']
    fieldsets = (
        (None, {
            'fields': ('complaint_no', 'complaint_type', 'customer', 'supplier', 'status', 'priority', 'category')
        }),
        ('Agency Context', {
            'fields': ('agency_order', 'agency_shipment', 'agency_schedule')
        }),
        ('Details', {
            'fields': ('subject', 'description', 'supplier_reply', 'root_cause', 'corrective_action', 'closed_date', 'remarks', 'reporting_manager', 'ticket_responsible_person', 'complaintattachment')
        }),
        ('System Fields', {
            'fields': ('created_by', 'updated_by', 'created_at', 'updated_at', 'is_active')
        }),
    )

admin.site.register(ComplaintHistory)
