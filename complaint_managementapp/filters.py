import django_filters
from django.db.models import Q
from .models import Complaint

class ComplaintFilter(django_filters.FilterSet):
    customer = django_filters.CharFilter(method='filter_customer')
    supplier = django_filters.CharFilter(method='filter_supplier')
    customer_id = django_filters.NumberFilter(field_name='customer_id')
    supplier_id = django_filters.NumberFilter(field_name='supplier_id')
    
    agency_order_id = django_filters.NumberFilter(field_name='agency_order_id')
    agency_shipment_id = django_filters.NumberFilter(field_name='agency_shipment_id')
    agency_schedule_id = django_filters.NumberFilter(field_name='agency_schedule_id')
    
    status = django_filters.CharFilter(method='filter_status')
    priority = django_filters.CharFilter(method='filter_priority')
    category = django_filters.CharFilter(method='filter_category')
    complaint_date = django_filters.DateFilter(field_name='complaint_date')
    date_from = django_filters.DateFilter(field_name='complaint_date', lookup_expr='gte')
    date_to = django_filters.DateFilter(field_name='complaint_date', lookup_expr='lte')
    from_date = django_filters.DateFilter(field_name='complaint_date', lookup_expr='gte')
    to_date = django_filters.DateFilter(field_name='complaint_date', lookup_expr='lte')
    complaint_type = django_filters.CharFilter(method='filter_complaint_type')
    reporting_manager = django_filters.NumberFilter(field_name='reporting_manager_id')
    ticket_responsible_person = django_filters.NumberFilter(field_name='ticket_responsible_person_id')
    created_by = django_filters.NumberFilter(field_name='created_by_id')
    is_active = django_filters.BooleanFilter(field_name='is_active')

    class Meta:
        model = Complaint
        fields = [
            'customer', 'supplier', 'customer_id', 'supplier_id',
            'agency_order_id', 'agency_shipment_id', 'agency_schedule_id',
            'status', 'priority', 'category', 'complaint_date', 'date_from', 'date_to',
            'from_date', 'to_date', 'complaint_type', 'reporting_manager',
            'ticket_responsible_person', 'created_by', 'is_active'
        ]

    def filter_customer(self, queryset, name, value):
        if not value or str(value).lower() in ['all', 'none']:
            return queryset
        if str(value).isdigit():
            return queryset.filter(customer_id=int(value))
        return queryset.filter(
            Q(customer__com_name__icontains=value) |
            Q(customer__com_displayname__icontains=value) |
            Q(customer__com_code__icontains=value)
        )

    def filter_supplier(self, queryset, name, value):
        if not value or str(value).lower() in ['all', 'none']:
            return queryset
        if str(value).isdigit():
            return queryset.filter(supplier_id=int(value))
        return queryset.filter(
            Q(supplier__com_name__icontains=value) |
            Q(supplier__com_displayname__icontains=value) |
            Q(supplier__com_code__icontains=value)
        )

    def filter_status(self, queryset, name, value):
        if not value or str(value).lower() in ['all', 'none']:
            return queryset
        return queryset.filter(status__iexact=value)

    def filter_priority(self, queryset, name, value):
        if not value or str(value).lower() in ['all', 'none']:
            return queryset
        return queryset.filter(priority__iexact=value)

    def filter_category(self, queryset, name, value):
        if not value or str(value).lower() in ['all', 'none']:
            return queryset
        return queryset.filter(category__iexact=value)

    def filter_complaint_type(self, queryset, name, value):
        if not value or str(value).lower() in ['all', 'none']:
            return queryset
        return queryset.filter(complaint_type__iexact=value)
