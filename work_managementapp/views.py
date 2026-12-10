from rest_framework import viewsets, status, filters
from rest_framework.views import APIView
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework_simplejwt.authentication import JWTAuthentication
from django_filters.rest_framework import DjangoFilterBackend
import django_filters
from django.db.models import Q
from django.utils import timezone
import datetime
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes

from .models import Task, TaskReminder, TaskComment, TaskAttachment, AuditLog, LookupGroup, LookupValue
from . import serializers as app_serializers


class TaskViewSet(viewsets.ModelViewSet):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = Task.objects.all()
    serializer_class = app_serializers.TaskSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    
    # Filtering settings
    filterset_fields = {
        'status': ['exact', 'in'],
        'priority': ['exact', 'in'],
        'due_date': ['exact', 'gte', 'lte', 'range'],
        'start_date': ['exact', 'gte', 'lte', 'range'],
        'is_active': ['exact'],
        'assigned_to': ['exact', 'in'],
        'assigned_by': ['exact', 'in'],
    }
    search_fields = ['task_number', 'title', 'description', 'remarks']
    ordering_fields = ['id', 'task_number', 'created_at', 'due_date', 'priority', 'status', 'assigned_date']
    ordering = ['-id']  # Default descending order

    def get_queryset(self):
        qs = super().get_queryset()
        # Filter by Assignee ID if provided in query params
        assignee_id = self.request.query_params.get('assignee') or self.request.query_params.get('assigned_to')
        if assignee_id:
            qs = qs.filter(assigned_to_id=assignee_id)
        
        # Filter by Assigner ID if provided in query params
        assigner_id = self.request.query_params.get('assigner') or self.request.query_params.get('assigned_by')
        if assigner_id:
            qs = qs.filter(Q(assigned_by_id=assigner_id) | Q(created_by_id=assigner_id))
        
        return qs.distinct()

    @action(detail=False, methods=['get'], url_path='my-tasks')
    def my_tasks(self, request):
        """
        Returns tasks assigned to the logged-in user.
        """
        queryset = self.get_queryset().filter(
            assigned_to=request.user,
            is_active=True
        ).distinct()
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)

        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)

    def _export_tasks_to_csv(self, queryset, filename_prefix="tasks"):
        import csv
        from django.http import HttpResponse

        queryset = queryset.select_related(
            'assigned_to', 'assigned_by', 'created_by', 'updated_by'
        ).order_by('-id')

        response = HttpResponse(content_type='text/csv; charset=utf-8')
        filename = f"{filename_prefix}_{timezone.now().strftime('%Y%m%d_%H%M%S')}.csv"
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        response['Access-Control-Expose-Headers'] = 'Content-Disposition'

        # UTF-8 BOM for Microsoft Excel compatibility
        response.write('\ufeff')

        writer = csv.writer(response, quoting=csv.QUOTE_MINIMAL, lineterminator='\r\n')
        writer.writerow([
            'Task Number',
            'Title',
            'Priority',
            'Status',
            'Assigned To',
            'Assigned To Email',
            'Assigned By',
            'Assigned Date',
            'Start Date',
            'Due Date',
            'Completion Date',
            'Estimated Hours',
            'Description',
            'Remarks',
            'Is Active',
            'Created By',
            'Created At',
            'Updated At',
        ])

        def format_user(user):
            if not user:
                return '-'
            name = (
                getattr(user, 'display_name', '') or
                f"{getattr(user, 'first_name', '')} {getattr(user, 'last_name', '')}".strip() or
                getattr(user, 'username', '-')
            )
            return name

        for task in queryset:
            writer.writerow([
                task.task_number or '-',
                task.title or '-',
                task.get_priority_display() if hasattr(task, 'get_priority_display') else (task.priority or '-'),
                task.get_status_display() if hasattr(task, 'get_status_display') else (task.status or '-'),
                format_user(task.assigned_to),
                task.assigned_to.email if task.assigned_to and getattr(task.assigned_to, 'email', None) else '-',
                format_user(task.assigned_by),
                task.assigned_date.strftime('%Y-%m-%d %H:%M:%S') if task.assigned_date else '-',
                task.start_date.strftime('%Y-%m-%d') if task.start_date else '-',
                task.due_date.strftime('%Y-%m-%d') if task.due_date else '-',
                task.completion_date.strftime('%Y-%m-%d') if task.completion_date else '-',
                str(task.estimated_hours) if task.estimated_hours is not None else '-',
                task.description or '',
                task.remarks or '',
                'Yes' if task.is_active else 'No',
                format_user(task.created_by),
                task.created_at.strftime('%Y-%m-%d %H:%M:%S') if task.created_at else '-',
                task.updated_at.strftime('%Y-%m-%d %H:%M:%S') if task.updated_at else '-',
            ])

        return response

    @extend_schema(
        parameters=[
            OpenApiParameter(name='scope', type=OpenApiTypes.STR, required=False, description="Filter scope: 'assigned_to_me' (Assigned task), 'assigned_by_me' (Assigned by me), or 'all'"),
            OpenApiParameter(name='type', type=OpenApiTypes.STR, required=False, description="Alias for scope"),
            OpenApiParameter(name='status', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='priority', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='from_date', type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name='to_date', type=OpenApiTypes.STR, required=False),
        ],
        responses={200: OpenApiTypes.BINARY},
        description="Export tasks matching filter/scope to CSV format with UTF-8 BOM."
    )
    @action(detail=False, methods=['get', 'post'], url_path='export')
    def export(self, request):
        """
        Unified CSV export endpoint for tasks.
        Supports query parameter or POST body:
          - scope / type: 'assigned_to_me' (or 'my_tasks'), 'assigned_by_me' (or 'assigned_tasks'), 'all'
          - status, priority, search, due_date, start_date filters
        """
        data = request.data if request.method == 'POST' else request.query_params
        scope = str(data.get('scope') or data.get('type') or '').strip().lower()

        queryset = self.filter_queryset(self.get_queryset())

        prefix = "tasks"
        if scope in ['assigned_to_me', 'my_tasks', 'my-tasks', 'mytasks', 'assigned_task', 'assigned']:
            queryset = queryset.filter(assigned_to=request.user, is_active=True)
            prefix = "my_assigned_tasks"
        elif scope in ['assigned_by_me', 'assigned_tasks', 'assigned-tasks', 'assignedbyuser', 'by_me', 'assign']:
            queryset = queryset.filter(Q(created_by=request.user) | Q(assigned_by=request.user), is_active=True)
            prefix = "tasks_assigned_by_me"

        # Date range filtering
        from_date = data.get('from_date') or data.get('from') or data.get('start_date')
        if from_date:
            queryset = queryset.filter(Q(start_date__gte=from_date) | Q(due_date__gte=from_date))

        to_date = data.get('to_date') or data.get('to') or data.get('end_date')
        if to_date:
            queryset = queryset.filter(Q(due_date__lte=to_date) | Q(start_date__lte=to_date))

        return self._export_tasks_to_csv(queryset, filename_prefix=prefix)

    @extend_schema(
        responses={200: OpenApiTypes.BINARY},
        description="Dedicated CSV export for tasks assigned to the current user (Assigned task / my-tasks)."
    )
    @action(detail=False, methods=['get', 'post'], url_path='export-my-tasks')
    def export_my_tasks(self, request):
        """
        Dedicated export endpoint for tasks assigned to the logged-in user.
        """
        data = request.data if request.method == 'POST' else request.query_params
        queryset = self.filter_queryset(self.get_queryset()).filter(
            assigned_to=request.user,
            is_active=True
        )
        from_date = data.get('from_date') or data.get('from') or data.get('start_date')
        if from_date:
            queryset = queryset.filter(Q(start_date__gte=from_date) | Q(due_date__gte=from_date))

        to_date = data.get('to_date') or data.get('to') or data.get('end_date')
        if to_date:
            queryset = queryset.filter(Q(due_date__lte=to_date) | Q(start_date__lte=to_date))

        return self._export_tasks_to_csv(queryset, filename_prefix="assigned_tasks")

    @extend_schema(
        responses={200: OpenApiTypes.BINARY},
        description="Dedicated CSV export for tasks created or assigned by the current user (Assigned by me)."
    )
    @action(detail=False, methods=['get', 'post'], url_path='export-assigned-tasks')
    def export_assigned_tasks(self, request):
        """
        Dedicated export endpoint for tasks assigned or created by the logged-in user.
        """
        data = request.data if request.method == 'POST' else request.query_params
        queryset = self.filter_queryset(self.get_queryset()).filter(
            Q(created_by=request.user) | Q(assigned_by=request.user),
            is_active=True
        )
        from_date = data.get('from_date') or data.get('from') or data.get('start_date')
        if from_date:
            queryset = queryset.filter(Q(start_date__gte=from_date) | Q(due_date__gte=from_date))

        to_date = data.get('to_date') or data.get('to') or data.get('end_date')
        if to_date:
            queryset = queryset.filter(Q(due_date__lte=to_date) | Q(start_date__lte=to_date))

        return self._export_tasks_to_csv(queryset, filename_prefix="assigned_by_me_tasks")

    @action(detail=False, methods=['get'], url_path='assigned-tasks')
    def assigned_tasks(self, request):
        """
        Returns tasks created or assigned by the logged-in user.
        """
        queryset = self.get_queryset().filter(
            Q(created_by=request.user) | Q(assigned_by=request.user),
            is_active=True
        ).distinct()
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)

        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)


class NumberInFilter(django_filters.BaseInFilter, django_filters.NumberFilter):
    pass


class TaskAssignmentFilter(django_filters.FilterSet):
    task = django_filters.NumberFilter(field_name='id')
    task__in = NumberInFilter(field_name='id', lookup_expr='in')
    assigned_to = django_filters.NumberFilter(field_name='assigned_to_id')
    assigned_to__in = NumberInFilter(field_name='assigned_to_id', lookup_expr='in')
    assigned_by = django_filters.NumberFilter(field_name='assigned_by_id')
    assigned_by__in = NumberInFilter(field_name='assigned_by_id', lookup_expr='in')
    status = django_filters.CharFilter(field_name='status')
    status__in = django_filters.BaseInFilter(field_name='status', lookup_expr='in')

    class Meta:
        model = Task
        fields = ['task', 'task__in', 'assigned_to', 'assigned_to__in', 'assigned_by', 'assigned_by__in', 'status', 'status__in']


class TaskAssignmentViewSet(viewsets.ModelViewSet):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = Task.objects.filter(assigned_to__isnull=False)
    serializer_class = app_serializers.TaskAssignmentSerializer
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_class = TaskAssignmentFilter
    ordering_fields = ['id', 'assigned_date', 'status']
    ordering = ['-id']


class TaskReminderFilter(django_filters.FilterSet):
    task = django_filters.NumberFilter(field_name='task_id')
    reminder_type = django_filters.CharFilter(field_name='reminder_type')
    status = django_filters.CharFilter(field_name='status')

    class Meta:
        model = TaskReminder
        fields = ['task', 'reminder_type', 'status']


class TaskReminderViewSet(viewsets.ModelViewSet):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = TaskReminder.objects.all()
    serializer_class = app_serializers.TaskReminderSerializer
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_class = TaskReminderFilter
    ordering_fields = ['id', 'reminder_date_time', 'status']
    ordering = ['-reminder_date_time']


class TaskCommentFilter(django_filters.FilterSet):
    task = django_filters.NumberFilter(field_name='task_id')
    user = django_filters.NumberFilter(field_name='user_id')

    class Meta:
        model = TaskComment
        fields = ['task', 'user']


class TaskCommentViewSet(viewsets.ModelViewSet):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = TaskComment.objects.all()
    serializer_class = app_serializers.TaskCommentSerializer
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_class = TaskCommentFilter
    ordering_fields = ['id', 'created_at']
    ordering = ['created_at']  # Comments chronological order


class TaskAttachmentFilter(django_filters.FilterSet):
    task = django_filters.NumberFilter(field_name='task_id')

    class Meta:
        model = TaskAttachment
        fields = ['task']


class TaskAttachmentViewSet(viewsets.ModelViewSet):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = TaskAttachment.objects.all()
    serializer_class = app_serializers.TaskAttachmentSerializer
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_class = TaskAttachmentFilter
    ordering_fields = ['id', 'created_at']
    ordering = ['-id']


class TaskDashboardAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: OpenApiTypes.OBJECT},
        description="Returns global and personal task statistics for the dashboard."
    )
    def get(self, request, *args, **kwargs):
        today = datetime.date.today()
        tasks = Task.objects.filter(is_active=True)

        # Global stats
        global_stats = {
            'total': tasks.count(),
            'todo': tasks.filter(status='TO_DO').count(),
            'in_progress': tasks.filter(status='IN_PROGRESS').count(),
            'completed': tasks.filter(status='COMPLETED').count(),
            'cancelled': tasks.filter(status='CANCELLED').count(),
            'overdue': tasks.exclude(status__in=['COMPLETED', 'CANCELLED']).filter(due_date__lt=today).count(),
            'today': tasks.filter(due_date=today).count(),
            'upcoming': tasks.exclude(status__in=['COMPLETED', 'CANCELLED']).filter(due_date__gt=today).count(),
        }

        # Personal stats (tasks assigned to or created by request.user)
        user_tasks = tasks.filter(
            Q(assigned_to=request.user) | Q(created_by=request.user) | Q(assigned_by=request.user)
        ).distinct()

        personal_stats = {
            'total': user_tasks.count(),
            'todo': user_tasks.filter(status='TO_DO').count(),
            'in_progress': user_tasks.filter(status='IN_PROGRESS').count(),
            'completed': user_tasks.filter(status='COMPLETED').count(),
            'cancelled': user_tasks.filter(status='CANCELLED').count(),
            'overdue': user_tasks.exclude(status__in=['COMPLETED', 'CANCELLED']).filter(due_date__lt=today).count(),
            'today': user_tasks.filter(due_date=today).count(),
            'upcoming': user_tasks.exclude(status__in=['COMPLETED', 'CANCELLED']).filter(due_date__gt=today).count(),
        }

        return Response({
            'global': global_stats,
            'personal': personal_stats
        }, status=status.HTTP_200_OK)


class TaskCalendarAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(name='start_date', type=OpenApiTypes.STR, required=False, description="Filter start date (YYYY-MM-DD)"),
            OpenApiParameter(name='end_date', type=OpenApiTypes.STR, required=False, description="Filter end date (YYYY-MM-DD)")
        ],
        responses={200: OpenApiTypes.OBJECT},
        description="Returns task details formatted for calendar visualization."
    )
    def get(self, request, *args, **kwargs):
        # Allow filtering by a range of dates
        start_date_str = request.query_params.get('start_date')
        end_date_str = request.query_params.get('end_date')

        tasks = Task.objects.filter(is_active=True)

        if start_date_str and end_date_str:
            try:
                start_date = datetime.datetime.strptime(start_date_str, '%Y-%m-%d').date()
                end_date = datetime.datetime.strptime(end_date_str, '%Y-%m-%d').date()
                
                # Retrieve tasks where start_date or due_date falls in the window, or completion_date falls in the window
                tasks = tasks.filter(
                    Q(start_date__range=[start_date, end_date]) |
                    Q(due_date__range=[start_date, end_date]) |
                    Q(completion_date__range=[start_date, end_date])
                )
            except ValueError:
                return Response(
                    {"Error": "Invalid date format. Use YYYY-MM-DD."},
                    status=status.HTTP_400_BAD_REQUEST
                )

        # Map task list for calendar
        calendar_data = []
        for task in tasks:
            calendar_data.append({
                'id': task.id,
                'task_number': task.task_number,
                'title': task.title,
                'status': task.status,
                'priority': task.priority,
                'start_date': task.start_date.strftime('%Y-%m-%d') if task.start_date else None,
                'due_date': task.due_date.strftime('%Y-%m-%d') if task.due_date else None,
                'completion_date': task.completion_date.strftime('%Y-%m-%d') if task.completion_date else None,
            })

        return Response(calendar_data, status=status.HTTP_200_OK)


class AuditLogFilter(django_filters.FilterSet):
    from_date = django_filters.DateTimeFilter(field_name="timestamp", lookup_expr='gte')
    end_date = django_filters.DateTimeFilter(field_name="timestamp", lookup_expr='lte')
    object_id = django_filters.CharFilter(method='filter_object_id')

    def filter_object_id(self, queryset, name, value):
        if not value:
            return queryset
        val_str = str(value).strip()
        if getattr(queryset, '_resolved_by_trans_ref', False):
            return queryset
        from work_managementapp.audit_resolver import resolve_transaction_audit_logs
        resolved = resolve_transaction_audit_logs(val_str)
        if resolved.exists():
            return resolved
        return queryset.filter(models.Q(object_id=val_str) | models.Q(object_repr__iexact=val_str))

    class Meta:
        model = AuditLog
        fields = ['action', 'module_name', 'model_name', 'object_id', 'user', 'object_repr']


class AuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    """
    ReadOnly ViewSet for viewing and filtering system Audit Logs.
    Filter fields: action, module_name, model_name, object_id, user, object_repr, from_date, end_date
    Search fields: object_repr, description, user_ip
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = AuditLog.objects.select_related('user').all()
    serializer_class = app_serializers.AuditLogSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_class = AuditLogFilter
    search_fields = ['object_repr', 'description', 'user_ip']
    ordering_fields = ['timestamp', 'id']
    ordering = ['-timestamp']

    def get_queryset(self):
        req = self.request
        trans_code = (
            req.query_params.get('code')
            or req.query_params.get('autogen_code')
            or req.query_params.get('transaction_id')
        )
        object_id = req.query_params.get('object_id')
        module_name = req.query_params.get('module_name')
        model_name = req.query_params.get('model_name')
        search_query = req.query_params.get('search')

        ref = trans_code or (object_id if (object_id and not str(object_id).isdigit()) else None) or (search_query if (search_query and not str(search_query).isdigit()) else None)
        if ref:
            from work_managementapp.audit_resolver import resolve_transaction_audit_logs
            resolved = resolve_transaction_audit_logs(ref, module_hint=module_name, model_hint=model_name)
            if resolved.exists():
                resolved._resolved_by_trans_ref = True
                return resolved

        return super().get_queryset()


class LookupGroupViewSet(viewsets.ModelViewSet):
    """
    ViewSet for managing system and user lookup groups (lookup types).
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = LookupGroup.objects.all()
    serializer_class = app_serializers.LookupGroupSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['is_active', 'is_system']
    search_fields = ['code', 'name', 'description']
    ordering_fields = ['code', 'name']
    ordering = ['code']


class LookupValueFilter(django_filters.FilterSet):
    id = django_filters.NumberFilter(field_name='id')
    id__in = django_filters.BaseInFilter(field_name='id', lookup_expr='in')
    group = django_filters.ModelChoiceFilter(queryset=LookupGroup.objects.all())
    group_id = django_filters.NumberFilter(field_name='group__id')
    group_name = django_filters.CharFilter(field_name='group__name', lookup_expr='icontains')
    group_code = django_filters.CharFilter(field_name='group__code', lookup_expr='iexact')
    is_active = django_filters.BooleanFilter()

    class Meta:
        model = LookupValue
        fields = ['id', 'group', 'group_id', 'group_name', 'group_code', 'is_active']


class LookupValueViewSet(viewsets.ModelViewSet):
    """
    ViewSet for managing individual options / values within lookup groups.
    Supports filtering by LookupGroup ID (`group`, `group_id`), LookupGroup Name (`group_name`), and LookupGroup Code (`group_code`).
    Supports retrieving by LookupValue ID or by LookupGroup ID / Name / Code.
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = LookupValue.objects.select_related('group').all()
    serializer_class = app_serializers.LookupValueSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_class = LookupValueFilter
    search_fields = ['code', 'value_display', 'group__name', 'group__code']
    ordering_fields = ['sort_order', 'value_display', 'group__name', 'group__code', 'id']
    ordering = ['group', 'sort_order', 'value_display']

    def retrieve(self, request, pk=None, *args, **kwargs):
        # 1. First try retrieving as standard LookupValue ID
        try:
            val_id = int(pk)
            lookup_val = LookupValue.objects.select_related('group').filter(pk=val_id).first()
            if lookup_val:
                serializer = self.get_serializer(lookup_val)
                return Response(serializer.data)
        except (ValueError, TypeError):
            pass

        # 2. If not found by LookupValue ID, try finding LookupGroup by ID, Name, or Code
        group_qs = LookupGroup.objects.all()
        group = None

        if str(pk).isdigit():
            group = group_qs.filter(id=int(pk)).first()

        if not group:
            group = group_qs.filter(code__iexact=str(pk)).first()

        if not group:
            group = group_qs.filter(name__iexact=str(pk)).first()

        if not group:
            group = group_qs.filter(name__icontains=str(pk)).first()

        if group:
            values = LookupValue.objects.select_related('group').filter(group=group, is_active=True).order_by('sort_order', 'value_display')
            serializer = self.get_serializer(values, many=True)
            return Response({
                'group': {
                    'id': group.id,
                    'code': group.code,
                    'name': group.name,
                    'description': group.description,
                    'is_system': group.is_system,
                    'is_active': group.is_active
                },
                'values': serializer.data
            }, status=status.HTTP_200_OK)

        return Response(
            {"detail": f"No LookupValue or LookupGroup found matching '{pk}'."},
            status=status.HTTP_404_NOT_FOUND
        )

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name='group_identifier',
                type=OpenApiTypes.STR,
                location=OpenApiParameter.PATH,
                description='Group ID, Code, or Name'
            )
        ]
    )
    @action(detail=False, methods=['get'], url_path='by-group/(?P<group_identifier>[^/.]+)')
    def get_by_group(self, request, group_identifier=None):
        """
        GET /work-management/lookup-values/by-group/<group_id_or_name_or_code>/
        Retrieves all values belonging to a LookupGroup by group ID, Name, or Code.
        """
        group_qs = LookupGroup.objects.all()
        group = None

        if str(group_identifier).isdigit():
            group = group_qs.filter(id=int(group_identifier)).first()

        if not group:
            group = group_qs.filter(code__iexact=str(group_identifier)).first()

        if not group:
            group = group_qs.filter(name__iexact=str(group_identifier)).first()

        if not group:
            group = group_qs.filter(name__icontains=str(group_identifier)).first()

        if not group:
            return Response(
                {"detail": f"LookupGroup matching '{group_identifier}' was not found."},
                status=status.HTTP_404_NOT_FOUND
            )

        values = LookupValue.objects.select_related('group').filter(group=group)
        is_active_param = request.query_params.get('is_active')
        if is_active_param is not None:
            if is_active_param.lower() in ['true', '1']:
                values = values.filter(is_active=True)
            elif is_active_param.lower() in ['false', '0']:
                values = values.filter(is_active=False)

        values = values.order_by('sort_order', 'value_display')
        serializer = self.get_serializer(values, many=True)
        return Response({
            'group': {
                'id': group.id,
                'code': group.code,
                'name': group.name,
                'description': group.description,
                'is_system': group.is_system,
                'is_active': group.is_active
            },
            'values': serializer.data
        }, status=status.HTTP_200_OK)


class LookupKPIAPIView(APIView):
    """
    API View to retrieve Key Performance Indicators (KPIs) for Lookup Groups and Lookup Values.
    KPIs returned:
    - total_groups: Total active lookup groups.
    - total_values: Total active lookup values.
    - system_groups: Total system-defined lookup groups.
    - last_updated: Latest updated timestamp across all lookup groups and values.
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: OpenApiTypes.OBJECT},
        description="Returns lookup KPI metrics for the Lookup Management dashboard."
    )
    def get(self, request, *args, **kwargs):
        from django.db.models import Max
        total_groups = LookupGroup.objects.filter(is_active=True).count()
        total_values = LookupValue.objects.filter(is_active=True).count()
        system_groups = LookupGroup.objects.filter(is_system=True, is_active=True).count()
        
        max_group_update = LookupGroup.objects.aggregate(max_val=Max('updated_at'))['max_val']
        max_value_update = LookupValue.objects.aggregate(max_val=Max('updated_at'))['max_val']
        
        dates = [d for d in [max_group_update, max_value_update] if d is not None]
        last_updated = max(dates) if dates else None

        return Response({
            'total_groups': total_groups,
            'total_values': total_values,
            'system_groups': system_groups,
            'last_updated': last_updated
        }, status=status.HTTP_200_OK)
