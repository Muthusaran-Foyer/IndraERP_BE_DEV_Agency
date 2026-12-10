from rest_framework import serializers
from django.contrib.auth import get_user_model
from drf_spectacular.utils import extend_schema_field
from drf_spectacular.types import OpenApiTypes
from .models import Task, TaskReminder, TaskComment, TaskAttachment, AuditLog, LookupGroup, LookupValue


User = get_user_model()

class UserMiniSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ('id', 'username', 'first_name', 'last_name', 'email', 'display_name')


class TaskAssignmentSerializer(serializers.ModelSerializer):
    task = serializers.IntegerField(source='id', read_only=True)
    assigned_by_detail = UserMiniSerializer(source='assigned_by', read_only=True)
    assigned_to_detail = UserMiniSerializer(source='assigned_to', read_only=True)

    class Meta:
        model = Task
        fields = (
            'id', 'task', 'assigned_by', 'assigned_by_detail', 'assigned_to', 'assigned_to_detail',
            'assigned_date', 'status', 'created_at', 'updated_at', 'created_by', 'updated_by'
        )
        read_only_fields = ('assigned_by', 'assigned_date', 'created_by', 'updated_by')

    def update(self, instance, validated_data):
        old_assigned_to_id = instance.assigned_to_id
        old_status = instance.status
        request = self.context.get('request')

        if request and request.user:
            validated_data['updated_by'] = request.user
            if 'assigned_to' in validated_data and validated_data['assigned_to']:
                validated_data['assigned_by'] = request.user
                from django.utils import timezone
                validated_data['assigned_date'] = timezone.now()

        task = super().update(instance, validated_data)

        # Notify if task is newly assigned or reassigned
        if task.assigned_to and task.assigned_to_id != old_assigned_to_id:
            from .services import send_task_assignment_notification
            send_task_assignment_notification(
                task=task,
                recipient_user=task.assigned_to,
                assigner_user=task.assigned_by or (request.user if request else None),
                is_reassignment=bool(old_assigned_to_id)
            )

        # Notify assigner if status changed
        if task.status != old_status:
            from .services import send_task_status_notification
            send_task_status_notification(
                task=task,
                actor_user=request.user if request else None,
                new_status=task.status
            )

        return task


class TaskReminderSerializer(serializers.ModelSerializer):
    class Meta:
        model = TaskReminder
        fields = (
            'id', 'task', 'reminder_date_time', 'reminder_type', 'status',
            'created_at', 'updated_at', 'created_by', 'updated_by'
        )
        read_only_fields = ('created_by', 'updated_by')

    def create(self, validated_data):
        request = self.context.get('request')
        if request and request.user:
            validated_data['created_by'] = request.user
        return super().create(validated_data)


class TaskCommentSerializer(serializers.ModelSerializer):
    user_detail = UserMiniSerializer(source='user', read_only=True)

    class Meta:
        model = TaskComment
        fields = (
            'id', 'task', 'user', 'user_detail', 'comment', 'created_at', 'updated_at',
            'created_by', 'updated_by'
        )
        read_only_fields = ('user', 'created_by', 'updated_by')

    def create(self, validated_data):
        request = self.context.get('request')
        if request and request.user:
            validated_data['user'] = request.user
            validated_data['created_by'] = request.user
        return super().create(validated_data)


class TaskAttachmentSerializer(serializers.ModelSerializer):
    file_url = serializers.SerializerMethodField()

    class Meta:
        model = TaskAttachment
        fields = (
            'id', 'task', 'file', 'file_name', 'file_size', 'content_type', 'file_url',
            'created_at', 'updated_at', 'created_by', 'updated_by'
        )
        read_only_fields = ('file_name', 'file_size', 'content_type', 'created_by', 'updated_by')

    @extend_schema_field(OpenApiTypes.STR)
    def get_file_url(self, obj):
        if obj.file:
            return obj.file.url
        return None

    def create(self, validated_data):
        request = self.context.get('request')
        file_obj = validated_data.get('file')
        if file_obj:
            validated_data['file_name'] = file_obj.name
            validated_data['file_size'] = file_obj.size
            validated_data['content_type'] = getattr(file_obj, 'content_type', None)
        if request and request.user:
            validated_data['created_by'] = request.user
        return super().create(validated_data)


class TaskSerializer(serializers.ModelSerializer):
    task_number = serializers.CharField(read_only=True)
    assigned_to_detail = UserMiniSerializer(source='assigned_to', read_only=True)
    assigned_by_detail = UserMiniSerializer(source='assigned_by', read_only=True)
    comments = TaskCommentSerializer(many=True, read_only=True)
    reminders = TaskReminderSerializer(many=True, read_only=True)
    attachments = TaskAttachmentSerializer(many=True, read_only=True)
    
    created_by_detail = UserMiniSerializer(source='created_by', read_only=True)
    updated_by_detail = UserMiniSerializer(source='updated_by', read_only=True)

    assignees = serializers.ListField(
        child=serializers.IntegerField(),
        write_only=True,
        required=False,
        help_text="List of User IDs to assign this task to."
    )

    class Meta:
        model = Task
        fields = (
            'id', 'task_number', 'title', 'description', 'priority', 'status',
            'start_date', 'due_date', 'completion_date', 'estimated_hours', 'remarks',
            'is_active', 'assigned_to', 'assigned_to_detail', 'assigned_by',
            'assigned_by_detail', 'assigned_date', 'created_at', 'updated_at',
            'created_by', 'created_by_detail', 'updated_by', 'updated_by_detail',
            'comments', 'reminders', 'attachments', 'assignees'
        )
        read_only_fields = ('created_by', 'updated_by', 'assigned_by', 'assigned_date')

    def create(self, validated_data):
        assignees = validated_data.pop('assignees', [])
        request = self.context.get('request')
        if request and request.user:
            validated_data['created_by'] = request.user
            if validated_data.get('assigned_to') and not validated_data.get('assigned_by'):
                validated_data['assigned_by'] = request.user
                from django.utils import timezone
                validated_data['assigned_date'] = timezone.now()
        
        task = super().create(validated_data)

        # Handle assignees list if assigned_to is not directly set
        if not task.assigned_to and assignees:
            try:
                first_user = User.objects.get(id=assignees[0])
                task.assigned_to = first_user
                if request and request.user:
                    task.assigned_by = request.user
                from django.utils import timezone
                task.assigned_date = timezone.now()
                task.save(update_fields=['assigned_to', 'assigned_by', 'assigned_date'])
            except User.DoesNotExist:
                pass

        # Send in-app notification and real-time WebSocket alert to assignee
        if task.assigned_to:
            from .services import send_task_assignment_notification
            send_task_assignment_notification(
                task=task,
                recipient_user=task.assigned_to,
                assigner_user=task.assigned_by or (request.user if request else None),
                is_reassignment=False
            )

        return task

    def update(self, instance, validated_data):
        assignees = validated_data.pop('assignees', None)
        request = self.context.get('request')
        old_assigned_to_id = instance.assigned_to_id
        old_status = instance.status

        if request and request.user:
            validated_data['updated_by'] = request.user
            if 'assigned_to' in validated_data and validated_data['assigned_to']:
                validated_data['assigned_by'] = request.user
                from django.utils import timezone
                validated_data['assigned_date'] = timezone.now()
        
        task = super().update(instance, validated_data)

        # If assignees list is explicitly supplied
        if assignees is not None:
            if assignees:
                try:
                    first_user = User.objects.get(id=assignees[0])
                    task.assigned_to = first_user
                    if request and request.user:
                        task.assigned_by = request.user
                    from django.utils import timezone
                    task.assigned_date = timezone.now()
                    task.save(update_fields=['assigned_to', 'assigned_by', 'assigned_date'])
                except User.DoesNotExist:
                    pass
            else:
                task.assigned_to = None
                task.assigned_by = None
                task.assigned_date = None
                task.save(update_fields=['assigned_to', 'assigned_by', 'assigned_date'])

        # Notify if newly assigned or reassigned
        if task.assigned_to and task.assigned_to_id != old_assigned_to_id:
            from .services import send_task_assignment_notification
            send_task_assignment_notification(
                task=task,
                recipient_user=task.assigned_to,
                assigner_user=task.assigned_by or (request.user if request else None),
                is_reassignment=bool(old_assigned_to_id)
            )

        # Notify assigner if status was changed
        if task.status != old_status:
            from .services import send_task_status_notification
            send_task_status_notification(
                task=task,
                actor_user=request.user if request else None,
                new_status=task.status
            )

        return task


class AuditLogSerializer(serializers.ModelSerializer):
    user_detail = UserMiniSerializer(source='user', read_only=True)

    class Meta:
        model = AuditLog
        fields = (
            'id', 'action', 'module_name', 'model_name', 'object_id', 'object_repr',
            'changes', 'description', 'user', 'user_detail', 'user_ip', 'timestamp'
        )
        read_only_fields = fields

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        changes = representation.get('changes')
        if changes and isinstance(changes, dict):
            try:
                from .services import sanitize_and_resolve_changes
                representation['changes'] = sanitize_and_resolve_changes(
                    changes,
                    instance.module_name,
                    instance.model_name
                )
            except Exception:
                pass
        return representation


class LookupValueSerializer(serializers.ModelSerializer):
    created_by_detail = UserMiniSerializer(source='created_by', read_only=True)
    updated_by_detail = UserMiniSerializer(source='updated_by', read_only=True)
    group_name = serializers.CharField(source='group.name', read_only=True)
    group_code = serializers.CharField(source='group.code', read_only=True)
    group_id = serializers.IntegerField(source='group.id', read_only=True)

    class Meta:
        model = LookupValue
        fields = (
            'id', 'group', 'group_id', 'group_name', 'group_code', 'code', 'value_display',
            'value_extra', 'sort_order', 'is_active', 'created_at', 'updated_at',
            'created_by', 'created_by_detail', 'updated_by', 'updated_by_detail'
        )
        read_only_fields = ('created_by', 'updated_by')

    def create(self, validated_data):
        request = self.context.get('request')
        if request and request.user:
            validated_data['created_by'] = request.user
        return super().create(validated_data)

    def update(self, instance, validated_data):
        request = self.context.get('request')
        if request and request.user:
            validated_data['updated_by'] = request.user
        return super().update(instance, validated_data)


class LookupGroupSerializer(serializers.ModelSerializer):
    values = LookupValueSerializer(many=True, read_only=True)
    created_by_detail = UserMiniSerializer(source='created_by', read_only=True)
    updated_by_detail = UserMiniSerializer(source='updated_by', read_only=True)

    class Meta:
        model = LookupGroup
        fields = (
            'id', 'code', 'name', 'description', 'is_system', 'is_active',
            'created_at', 'updated_at', 'created_by', 'created_by_detail', 'updated_by', 'updated_by_detail',
            'values'
        )
        read_only_fields = ('created_by', 'updated_by')

    def create(self, validated_data):
        request = self.context.get('request')
        if request and request.user:
            validated_data['created_by'] = request.user
        return super().create(validated_data)

    def update(self, instance, validated_data):
        request = self.context.get('request')
        if request and request.user:
            validated_data['updated_by'] = request.user
        return super().update(instance, validated_data)

