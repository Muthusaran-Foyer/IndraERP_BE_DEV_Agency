from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.filters import SearchFilter, OrderingFilter
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.http import FileResponse
import mimetypes

from .models import Complaint, ComplaintHistory
from .serializers import ComplaintSerializer, ComplaintHistorySerializer
from .filters import ComplaintFilter
from .services import get_complaint_statistics, get_supplier_scorecard

class ComplaintViewSet(viewsets.ModelViewSet):
    """
    ViewSet for managing complaints. Supports complete CRUD operations,
    searching, filtering, ordering, soft deletion, and stats/scorecards.
    """
    queryset = Complaint.objects.select_related(
        'customer', 'supplier', 'agency_order', 'agency_shipment', 'agency_schedule',
        'reporting_manager', 'ticket_responsible_person', 'created_by', 'updated_by'
    ).all()
    serializer_class = ComplaintSerializer
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_class = ComplaintFilter
    search_fields = [
        'complaint_no',
        'complaint_type',
        'subject',
        'description',
        'remarks',
        'supplier_reply',
        'customer__com_name',
        'customer__com_displayname',
        'customer__com_code',
        'supplier__com_name',
        'supplier__com_displayname',
        'supplier__com_code',
        'agency_order__so_code',
        'agency_shipment__s_code',
        'agency_schedule__sh_code',
        'status',
        'category',
        'priority',
        'root_cause',
        'corrective_action',
        'reporting_manager__username',
        'reporting_manager__display_name',
        'reporting_manager__first_name',
        'reporting_manager__last_name',
        'reporting_manager__email',
        'ticket_responsible_person__username',
        'ticket_responsible_person__display_name',
        'ticket_responsible_person__first_name',
        'ticket_responsible_person__last_name',
        'ticket_responsible_person__email',
    ]
    ordering_fields = [
        'created_at', 'updated_at', 'complaint_date', 'closed_date',
        'complaint_no', 'complaint_type', 'status', 'priority',
        'reporting_manager', 'ticket_responsible_person'
    ]

    def perform_destroy(self, instance):
        # Soft delete execution
        instance.is_active = False
        instance.save(update_fields=['is_active'])

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        self.perform_destroy(instance)
        return Response({"message": "Deleted successfully"}, status=status.HTTP_200_OK)

    def _paginated_response(self, queryset):
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)

    @extend_schema(responses={200: ComplaintHistorySerializer(many=True)})
    @action(detail=True, methods=['get'])
    def history(self, request, pk=None):
        """
        Returns the complete transition history timeline for a given complaint.
        """
        complaint = self.get_object()
        history_records = complaint.history.all().order_by('created_at')
        serializer = ComplaintHistorySerializer(history_records, many=True)
        return Response(serializer.data)

    @extend_schema(responses={200: ComplaintSerializer(many=True)})
    @action(detail=False, methods=['get'])
    def my(self, request):
        """
        Returns only complaints created by the logged-in user.
        """
        queryset = self.filter_queryset(self.get_queryset().filter(created_by=request.user))
        return self._paginated_response(queryset)

    def _resolve_target_user_id(self, request, *param_names):
        for name in param_names:
            raw = request.query_params.get(name)
            if raw is not None and str(raw).strip() != '':
                if str(raw).strip().isdigit():
                    return int(str(raw).strip()), None
                return None, Response(
                    {"Error": f"'{name}' must be an integer user ID."},
                    status=status.HTTP_400_BAD_REQUEST
                )
        return request.user.id, None

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name='reporting_manager_id',
                type=OpenApiTypes.INT,
                required=False,
                description="Optional reporting manager user ID (defaults to logged-in user)."
            ),
            OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False, description="Search complaints"),
            OpenApiParameter(name='status', type=OpenApiTypes.STR, required=False, description="Filter by status"),
            OpenApiParameter(name='priority', type=OpenApiTypes.STR, required=False, description="Filter by priority"),
            OpenApiParameter(name='category', type=OpenApiTypes.STR, required=False, description="Filter by category"),
            OpenApiParameter(name='ordering', type=OpenApiTypes.STR, required=False, description="Order by field"),
        ],
        responses={200: ComplaintSerializer(many=True)},
        description="Returns complaints where the user (or specified reporting_manager_id) is the reporting_manager, with full search, filter, ordering, and pagination."
    )
    @action(detail=False, methods=['get'], url_path='reporting-manager')
    def reporting_manager_tickets(self, request):
        user_id, err = self._resolve_target_user_id(request, 'reporting_manager_id', 'user_id')
        if err is not None:
            return err
        queryset = self.filter_queryset(self.get_queryset().filter(reporting_manager_id=user_id))
        return self._paginated_response(queryset)

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name='ticket_responsible_person_id',
                type=OpenApiTypes.INT,
                required=False,
                description="Optional responsible person user ID (defaults to logged-in user)."
            ),
            OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False, description="Search complaints"),
            OpenApiParameter(name='status', type=OpenApiTypes.STR, required=False, description="Filter by status"),
            OpenApiParameter(name='priority', type=OpenApiTypes.STR, required=False, description="Filter by priority"),
            OpenApiParameter(name='category', type=OpenApiTypes.STR, required=False, description="Filter by category"),
            OpenApiParameter(name='ordering', type=OpenApiTypes.STR, required=False, description="Order by field"),
        ],
        responses={200: ComplaintSerializer(many=True)},
        description="Returns complaints where the user (or specified ticket_responsible_person_id) is the ticket_responsible_person, with full search, filter, ordering, and pagination."
    )
    @action(detail=False, methods=['get'], url_path='responsible-person')
    def responsible_person_tickets(self, request):
        user_id, err = self._resolve_target_user_id(
            request, 'ticket_responsible_person_id', 'responsible_person_id', 'user_id'
        )
        if err is not None:
            return err
        queryset = self.filter_queryset(self.get_queryset().filter(ticket_responsible_person_id=user_id))
        return self._paginated_response(queryset)

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name='role',
                type=OpenApiTypes.STR,
                required=False,
                enum=['all', 'manager', 'reporting_manager', 'responsible', 'ticket_responsible_person', 'created', 'created_by'],
                description="Scope: 'all' (manager, responsible, or created_by), 'manager', 'responsible', or 'created'."
            ),
            OpenApiParameter(
                name='user_id',
                type=OpenApiTypes.INT,
                required=False,
                description="Optional user ID (defaults to logged-in user)."
            ),
            OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False, description="Search complaints"),
            OpenApiParameter(name='status', type=OpenApiTypes.STR, required=False, description="Filter by status"),
            OpenApiParameter(name='priority', type=OpenApiTypes.STR, required=False, description="Filter by priority"),
            OpenApiParameter(name='category', type=OpenApiTypes.STR, required=False, description="Filter by category"),
            OpenApiParameter(name='ordering', type=OpenApiTypes.STR, required=False, description="Order by field"),
        ],
        responses={200: ComplaintSerializer(many=True)},
        description="Returns tickets assigned to the user as reporting_manager, ticket_responsible_person, or created_by, with role scoping, search, filters, ordering, and pagination."
    )
    @action(detail=False, methods=['get'], url_path='my-tickets')
    def my_tickets(self, request):
        user_id, err = self._resolve_target_user_id(request, 'user_id')
        if err is not None:
            return err
        role = (request.query_params.get('role') or 'all').strip().lower()
        base_qs = self.get_queryset()
        if role in ('manager', 'reporting_manager'):
            scoped_qs = base_qs.filter(reporting_manager_id=user_id)
        elif role in ('responsible', 'ticket_responsible_person', 'responsible_person'):
            scoped_qs = base_qs.filter(ticket_responsible_person_id=user_id)
        elif role in ('created', 'created_by'):
            scoped_qs = base_qs.filter(created_by_id=user_id)
        else:
            scoped_qs = base_qs.filter(
                Q(reporting_manager_id=user_id) |
                Q(ticket_responsible_person_id=user_id) |
                Q(created_by_id=user_id)
            ).distinct()
        queryset = self.filter_queryset(scoped_qs)
        return self._paginated_response(queryset)

    @extend_schema(
        parameters=[OpenApiParameter(name='customer_id', type=OpenApiTypes.INT, location=OpenApiParameter.PATH)],
        responses={200: ComplaintSerializer(many=True)}
    )
    @action(detail=False, methods=['get'], url_path='customer/(?P<customer_id>[^/.]+)')
    def customer_complaints(self, request, customer_id=None):
        """
        Returns complaints associated with a specific customer.
        """
        queryset = self.filter_queryset(self.get_queryset().filter(customer_id=customer_id))
        return self._paginated_response(queryset)

    @extend_schema(
        parameters=[OpenApiParameter(name='supplier_id', type=OpenApiTypes.INT, location=OpenApiParameter.PATH)],
        responses={200: ComplaintSerializer(many=True)}
    )
    @action(detail=False, methods=['get'], url_path='supplier/(?P<supplier_id>[^/.]+)')
    def supplier_complaints(self, request, supplier_id=None):
        """
        Returns complaints associated with a specific supplier.
        """
        queryset = self.filter_queryset(self.get_queryset().filter(supplier_id=supplier_id))
        return self._paginated_response(queryset)

    @extend_schema(
        parameters=[OpenApiParameter(name='shipment_id', type=OpenApiTypes.INT, location=OpenApiParameter.PATH)],
        responses={200: ComplaintSerializer(many=True)}
    )
    @action(detail=False, methods=['get'], url_path='shipment/(?P<shipment_id>[^/.]+)')
    def shipment_complaints(self, request, shipment_id=None):
        """
        Returns complaints associated with a specific shipment.
        """
        queryset = self.filter_queryset(self.get_queryset().filter(agency_shipment_id=shipment_id))
        return self._paginated_response(queryset)

    @extend_schema(
        parameters=[OpenApiParameter(name='schedule_id', type=OpenApiTypes.INT, location=OpenApiParameter.PATH)],
        responses={200: ComplaintSerializer(many=True)}
    )
    @action(detail=False, methods=['get'], url_path='schedule/(?P<schedule_id>[^/.]+)')
    def schedule_complaints(self, request, schedule_id=None):
        """
        Returns complaints associated with a specific shipment schedule.
        """
        queryset = self.filter_queryset(self.get_queryset().filter(agency_schedule_id=schedule_id))
        return self._paginated_response(queryset)

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    @action(detail=False, methods=['get'])
    def statistics(self, request):
        """
        Returns general metrics summary (total, counts by status, average resolution time, etc.).
        """
        stats = get_complaint_statistics()
        return Response(stats, status=status.HTTP_200_OK)

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    @action(detail=False, methods=['get'])
    def kpi(self, request):
        """
        Returns KPI metrics (total, open, under investigation, settled/closed)
        supporting dynamic filtering.
        """
        queryset = self.filter_queryset(self.get_queryset())
        
        total = queryset.count()
        open_count = queryset.filter(status='Open').count()
        under_investigation = queryset.filter(status__in=['Under Investigation', 'Supplier Responded']).count()
        settled_closed = queryset.filter(status__in=['Settled', 'Closed', 'Rejected']).count()
        
        return Response({
            "total_complaints": total,
            "open": open_count,
            "under_investigation": under_investigation,
            "settled_closed": settled_closed
        }, status=status.HTTP_200_OK)

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    @action(detail=False, methods=['get'], url_path='supplier-scorecard')
    def supplier_scorecard(self, request):
        """
        Returns a scorecard list evaluating suppliers by complaint rate and categories.
        """
        scorecard = get_supplier_scorecard()
        return Response(scorecard, status=status.HTTP_200_OK)

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    @action(detail=False, methods=['get'], url_path='dashboard-stats')
    def dashboard_stats(self, request):
        """
        Returns rich metrics, monthly trends, status & category breakdowns,
        and supplier scorecards for the Complaint Intelligence Dashboard.
        Respects active filters (e.g. complaint_type, customer, supplier, date_from, date_to).
        """
        from django.db.models import Count, Q
        from django.utils import timezone
        import datetime

        queryset = self.filter_queryset(self.get_queryset())

        total = queryset.count()
        open_count = queryset.filter(status='Open').count()
        ui_count = queryset.filter(status='Under Investigation').count()
        sr_count = queryset.filter(status='Supplier Responded').count()
        in_progress = ui_count + sr_count
        settled_count = queryset.filter(status='Settled').count()
        closed_count = queryset.filter(status='Closed').count()
        resolved = settled_count + closed_count
        rejected_count = queryset.filter(status='Rejected').count()

        critical_count = queryset.filter(priority='Critical').count()
        high_count = queryset.filter(priority='High').count()
        medium_count = queryset.filter(priority='Medium').count()
        low_count = queryset.filter(priority='Low').count()

        # Resolution rate
        resolution_rate = round((resolved / total * 100), 1) if total > 0 else 0.0

        # Average resolution time
        durations = []
        for c in queryset.filter(closed_date__isnull=False, complaint_date__isnull=False):
            delta = c.closed_date - c.complaint_date
            if delta.days >= 0:
                durations.append(delta.days)
        avg_resolution_days = round(sum(durations) / len(durations), 1) if durations else 0.0

        # Module distribution
        type_counts = queryset.values('complaint_type').annotate(count=Count('id'))
        type_dict = {item['complaint_type'] or 'Other': item['count'] for item in type_counts}
        module_distribution = [
            {'name': 'Agency', 'count': type_dict.get('Agency', 0)},
        ]

        # Category distribution
        cat_counts = queryset.values('category').annotate(count=Count('id')).order_by('-count')
        category_distribution = [
            {
                'category': item['category'] or 'Uncategorized',
                'count': item['count'],
                'percentage': round((item['count'] / total * 100), 1) if total > 0 else 0
            }
            for item in cat_counts
        ]

        # Priority distribution
        priority_distribution = [
            {'priority': 'Critical', 'count': critical_count, 'color': '#ef4444'},
            {'priority': 'High', 'count': high_count, 'color': '#f59e0b'},
            {'priority': 'Medium', 'count': medium_count, 'color': '#3b82f6'},
            {'priority': 'Low', 'count': low_count, 'color': '#64748b'},
        ]

        # Monthly Trend (last 6 months)
        now = timezone.now().date()
        monthly_trend = []
        for i in range(5, -1, -1):
            year = now.year
            month = now.month - i
            while month <= 0:
                month += 12
                year -= 1
            month_date = datetime.date(year, month, 1)
            month_label = month_date.strftime('%b')

            m_qs = queryset.filter(complaint_date__year=year, complaint_date__month=month)
            m_total = m_qs.count()
            m_resolved = m_qs.filter(status__in=['Settled', 'Closed']).count()
            m_open = m_qs.filter(status='Open').count()
            monthly_trend.append({
                'month': month_label,
                'total': m_total,
                'resolved': m_resolved,
                'open': m_open,
            })

        # Top Suppliers by complaints
        supplier_complaints = queryset.filter(supplier__isnull=False).values(
            'supplier__id', 'supplier__com_name', 'supplier__com_displayname', 'supplier__com_code'
        ).annotate(count=Count('id')).order_by('-count')[:5]

        top_suppliers = []
        for s in supplier_complaints:
            s_name = s['supplier__com_name'] or s['supplier__com_displayname'] or f"Supplier #{s['supplier__id']}"
            s_id = s['supplier__id']
            s_qs = queryset.filter(supplier_id=s_id)
            s_resolved = s_qs.filter(status__in=['Settled', 'Closed']).count()
            s_rate = round((s_resolved / s['count'] * 100), 1) if s['count'] > 0 else 0
            top_suppliers.append({
                'id': s_id,
                'name': s_name,
                'code': s['supplier__com_code'] or '-',
                'count': s['count'],
                'resolution_rate': s_rate,
            })

        # Top Customers affected
        customer_complaints = queryset.filter(customer__isnull=False).values(
            'customer__id', 'customer__com_name', 'customer__com_displayname', 'customer__com_code'
        ).annotate(count=Count('id')).order_by('-count')[:5]

        top_customers = []
        for c in customer_complaints:
            c_name = c['customer__com_name'] or c['customer__com_displayname'] or f"Customer #{c['customer__id']}"
            top_customers.append({
                'id': c['customer__id'],
                'name': c_name,
                'code': c['customer__com_code'] or '-',
                'count': c['count'],
            })

        # Recent Complaints stream (most recent 8 complaints)
        recent_qs = queryset.select_related('customer', 'supplier').order_by('-complaint_date', '-id')[:8]
        recent_complaints = []
        for rc in recent_qs:
            c_name = '-'
            if rc.customer:
                c_name = rc.customer.com_name or rc.customer.com_displayname or '-'
            s_name = '-'
            if rc.supplier:
                s_name = rc.supplier.com_name or rc.supplier.com_displayname or '-'
            recent_complaints.append({
                'id': rc.id,
                'complaint_no': rc.complaint_no or f"CMP-{rc.id}",
                'complaint_date': rc.complaint_date.strftime('%Y-%m-%d') if rc.complaint_date else '-',
                'customer_name': c_name,
                'supplier_name': s_name,
                'complaint_type': rc.complaint_type or '-',
                'category': rc.category or 'Quality',
                'priority': rc.priority or 'Medium',
                'status': rc.status or 'Open',
                'subject': rc.subject or '',
            })

        return Response({
            'kpis': {
                'total': total,
                'open': open_count,
                'in_progress': in_progress,
                'resolved': resolved,
                'rejected': rejected_count,
                'resolution_rate': resolution_rate,
                'avg_resolution_days': avg_resolution_days,
                'critical': critical_count,
                'high': high_count,
                'medium': medium_count,
                'low': low_count,
            },
            'monthly_trend': monthly_trend,
            'category_distribution': category_distribution,
            'priority_distribution': priority_distribution,
            'module_distribution': module_distribution,
            'top_suppliers': top_suppliers,
            'top_customers': top_customers,
            'recent_complaints': recent_complaints,
        }, status=status.HTTP_200_OK)

    @extend_schema(
        responses={200: OpenApiTypes.BINARY},
        description="Exports complaints matching active filter/search parameters (or specified IDs) as CSV."
    )
    @action(detail=False, methods=['get', 'post'])
    def export(self, request):
        """
        Exports complaints matching current filter/search parameters to CSV.
        Does not paginate so all matching records are included in the CSV file.
        Supports filtering by specific IDs (ids=1,2,3 or id=1) and date ranges.
        Accepts both GET query parameters and POST request payload.
        """
        import csv
        from django.http import HttpResponse
        from django.utils import timezone

        params = request.data if request.method == 'POST' else request.query_params
        queryset = self.filter_queryset(self.get_queryset())

        # Support direct ID or multi-ID filtering
        ids_param = params.get('ids') or params.get('id')
        if ids_param:
            if isinstance(ids_param, list):
                queryset = queryset.filter(id__in=ids_param)
            else:
                id_list = [i.strip() for i in str(ids_param).split(',') if i.strip().isdigit()]
                if id_list:
                    queryset = queryset.filter(id__in=id_list)

        # Support 'from' and 'to' date aliases if date_from/date_to were not processed
        from_val = params.get('from') or params.get('start_date') or params.get('from_date') or params.get('date_from')
        if from_val:
            queryset = queryset.filter(complaint_date__gte=from_val)

        to_val = params.get('to') or params.get('end_date') or params.get('to_date') or params.get('date_to')
        if to_val:
            queryset = queryset.filter(complaint_date__lte=to_val)

        # Support complaint_type filter alias
        c_type = params.get('complaint_type') or params.get('type')
        if c_type and str(c_type).lower() not in ['all', 'none']:
            queryset = queryset.filter(complaint_type__iexact=str(c_type).strip())
        
        queryset = queryset.select_related(
            'customer',
            'supplier',
            'agency_order',
            'agency_shipment',
            'agency_schedule',
            'created_by',
            'updated_by'
        ).prefetch_related('complaintattachment')

        response = HttpResponse(content_type='text/csv; charset=utf-8')
        filename = f"complaints_{timezone.now().strftime('%Y%m%d_%H%M%S')}.csv"
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        response['Access-Control-Expose-Headers'] = 'Content-Disposition'

        # UTF-8 BOM so Microsoft Excel correctly displays special characters
        response.write('\ufeff')

        writer = csv.writer(response, quoting=csv.QUOTE_MINIMAL, lineterminator='\r\n')
        writer.writerow([
            'Complaint Date',
            'Complaint No',
            'Customer Name',
            'Customer Code',
            'Supplier Name',
            'Supplier Code',
            'Complaint Type',
            'Order No',
            'Schedule No',
            'Shipment No',
            'Category',
            'Priority',
            'Status',
            'Subject',
            'Description',
            'Supplier Reply',
            'Root Cause',
            'Corrective Action',
            'Closed Date',
            'Remarks',
            'Attachments Count',
            'Attachment Files',
            'Created By',
            'Created At',
            'Updated At',
        ])

        for c in queryset:
            order_no = '-'
            schedule_no = '-'
            shipment_no = '-'

            if c.agency_order:
                order_no = c.agency_order.so_code or '-'
            if c.agency_schedule:
                schedule_no = c.agency_schedule.sh_code or '-'
            if c.agency_shipment:
                shipment_no = c.agency_shipment.s_code or '-'

            # Standardize code formatting matching frontend
            if order_no and order_no != '-':
                o_str = str(order_no).strip()
                order_no = o_str.upper() if o_str.upper().startswith('ORD') else f"ORD{o_str}"
            else:
                order_no = '-'

            if schedule_no and schedule_no != '-':
                sch_str = str(schedule_no).strip()
                schedule_no = sch_str.upper() if sch_str.upper().startswith('SCH') else f"SCH{sch_str}"
            else:
                schedule_no = '-'

            if shipment_no and shipment_no != '-':
                shp_str = str(shipment_no).strip()
                shipment_no = shp_str.upper() if shp_str.upper().startswith('SHP') else f"SHP{shp_str}"
            else:
                shipment_no = '-'

            customer_name = '-'
            customer_code = '-'
            if c.customer:
                customer_name = c.customer.com_name or c.customer.com_displayname or '-'
                customer_code = c.customer.com_code or '-'

            supplier_name = '-'
            supplier_code = '-'
            if c.supplier:
                supplier_name = c.supplier.com_name or c.supplier.com_displayname or '-'
                supplier_code = c.supplier.com_code or '-'

            # Use prefetch cache to avoid N+1 queries
            attachments_all = list(c.complaintattachment.all())
            attachments_count = len(attachments_all)
            file_names = [
                getattr(a, 'file_name', '') or (a.file.name if hasattr(a, 'file') and a.file else '')
                for a in attachments_all
            ]
            attachment_files_str = '; '.join([f for f in file_names if f]) or '-'

            created_by_name = '-'
            if c.created_by:
                created_by_name = (
                    getattr(c.created_by, 'display_name', '') or
                    f"{getattr(c.created_by, 'first_name', '')} {getattr(c.created_by, 'last_name', '')}".strip() or
                    getattr(c.created_by, 'username', '-')
                )

            writer.writerow([
                c.complaint_date.strftime('%Y-%m-%d') if c.complaint_date else '-',
                c.complaint_no or '-',
                customer_name,
                customer_code,
                supplier_name,
                supplier_code,
                c.complaint_type or '-',
                order_no,
                schedule_no,
                shipment_no,
                c.category or '-',
                c.priority or '-',
                c.status or '-',
                c.subject or '',
                c.description or '',
                c.supplier_reply or '',
                c.root_cause or '',
                c.corrective_action or '',
                c.closed_date.strftime('%Y-%m-%d') if c.closed_date else '',
                c.remarks or '',
                attachments_count,
                attachment_files_str,
                created_by_name,
                c.created_at.strftime('%Y-%m-%d %H:%M:%S') if c.created_at else '-',
                c.updated_at.strftime('%Y-%m-%d %H:%M:%S') if c.updated_at else '-',
            ])

        return response



