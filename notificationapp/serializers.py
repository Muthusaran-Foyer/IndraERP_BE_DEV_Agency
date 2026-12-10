from decimal import Decimal
from rest_framework import serializers
from notificationapp.services.document_resolver_service import (
    AUTO_CODE_FIELDS_PRIORITY,
    is_valid_auto_code,
    resolve_approval_target,
    extract_document_full_data,
)
from .models.workflow import (
    NotificationEvent,
    NotificationWorkflow,
    NotificationCondition,
    NotificationRecipient,
    NotificationTemplate,
    NotificationLog,
    WorkflowField,
)

# ----------------- Flat Serializers (For CRUD operations) -----------------

class NotificationEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = NotificationEvent
        fields = '__all__'

    def validate_app_name(self, value):
        if value != 'agencyapp':
            raise serializers.ValidationError("Only 'agencyapp' events are supported.")
        return value

class NotificationWorkflowSerializer(serializers.ModelSerializer):
    class Meta:
        model = NotificationWorkflow
        fields = '__all__'

class NotificationConditionSerializer(serializers.ModelSerializer):
    class Meta:
        model = NotificationCondition
        fields = '__all__'

class NotificationRecipientSerializer(serializers.ModelSerializer):
    class Meta:
        model = NotificationRecipient
        fields = '__all__'

class NotificationRecipientBulkSerializer(serializers.Serializer):
    workflow = serializers.IntegerField(required=False, help_text="ID of the NotificationWorkflow")
    to_recipients = serializers.ListField(
        child=serializers.CharField(),
        required=False,
        default=[],
        help_text="List of User IDs, emails, or usernames for TO recipients"
    )
    cc_recipients = serializers.ListField(
        child=serializers.CharField(),
        required=False,
        default=[],
        help_text="List of User IDs, emails, or usernames for CC recipients"
    )
    bcc_recipients = serializers.ListField(
        child=serializers.CharField(),
        required=False,
        default=[],
        help_text="List of User IDs, emails, or usernames for BCC recipients"
    )
    recipients = serializers.ListField(
        child=serializers.DictField(),
        required=False,
        default=[],
        help_text="Detailed list of recipient items [{'user': ..., 'recipient_type': 'TO', ...}]"
    )
    step_number = serializers.IntegerField(default=1, required=False)
    is_active = serializers.BooleanField(default=True, required=False)
    replace_existing = serializers.BooleanField(default=False, required=False, help_text="If true, deactivates or removes existing recipients for this workflow before creating new ones")


class NotificationLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = NotificationLog
        fields = '__all__'

class WorkflowFieldSerializer(serializers.ModelSerializer):
    class Meta:
        model = WorkflowField
        fields = '__all__'


# ----------------- Additional / Depth=1 Serializers (For All List operations) -----------------

class NotificationEventAdditionalSerializer(serializers.ModelSerializer):
    class Meta:
        model = NotificationEvent
        fields = '__all__'
        depth = 1

# class NotificationWorkflowAdditionalSerializer(serializers.ModelSerializer):
#     class Meta:
#         model = NotificationWorkflow
#         fields = '__all__'
#         depth = 1


class NotificationWorkflowAdditionalSerializer(serializers.ModelSerializer):
    recipients = serializers.SerializerMethodField()
    approval_stats = serializers.SerializerMethodField()
    approval_decisions = serializers.SerializerMethodField()

    class Meta:
        model = NotificationWorkflow
        fields = '__all__'
        depth = 1

    def get_recipients(self, obj):
        try:
            qs = obj.recipients.filter(is_active=True).select_related('user').order_by('step_number', 'id')
            return [
                {
                    "id": r.id,
                    "recipient_type": r.recipient_type,
                    "step_number": r.step_number,
                    "is_active": r.is_active,
                    "workflow": obj.id,
                    "user": {
                        "id": r.user.id if r.user else None,
                        "username": r.user.username if r.user else None,
                        "email": r.user.email if r.user else None,
                        "first_name": getattr(r.user, 'first_name', '') if r.user else '',
                        "last_name": getattr(r.user, 'last_name', '') if r.user else '',
                    } if r.user else None
                }
                for r in qs
            ]
        except Exception:
            return []

    def get_approval_stats(self, obj):
        if str(getattr(obj, 'workflow_type', '')).upper() != 'APPROVAL':
            return None
        try:
            reqs = obj.approval_requests.all()
            total_requests = reqs.count()
            approved_count = reqs.filter(status='APPROVED').count()
            pending_count = reqs.filter(status='PENDING').count()
            rejected_count = reqs.filter(status='REJECTED').count()
            cancelled_count = reqs.filter(status='CANCELLED').count()

            from .models.approval import ApprovalHistory
            latest_history = ApprovalHistory.objects.filter(
                request__workflow=obj
            ).select_related('approver', 'request').order_by('-actioned_at', '-id').first()

            latest_decision = None
            if latest_history:
                doc_no = None
                target = getattr(latest_history.request, 'content_object', None)
                if not target and latest_history.request:
                    target = resolve_approval_target(latest_history.request)
                if target:
                    for doc_field in AUTO_CODE_FIELDS_PRIORITY:
                        if hasattr(target, doc_field):
                            val = getattr(target, doc_field)
                            if is_valid_auto_code(val):
                                doc_no = str(val).strip()
                                break
                if not doc_no:
                    doc_no = f"Req #{latest_history.request_id}"

                approver_name = (
                    latest_history.approver.get_full_name()
                    if hasattr(latest_history.approver, 'get_full_name') and latest_history.approver.get_full_name()
                    else (latest_history.approver.username or latest_history.approver.email or f"User #{latest_history.approver_id}")
                )

                latest_decision = {
                    "id": latest_history.id,
                    "request_id": latest_history.request_id,
                    "document_no": doc_no,
                    "step_number": latest_history.step_number,
                    "action": latest_history.action,
                    "comments": latest_history.comments or "",
                    "approver_id": latest_history.approver_id,
                    "approver_name": approver_name,
                    "approver_email": latest_history.approver.email if latest_history.approver else "",
                    "actioned_at": latest_history.actioned_at.isoformat() if latest_history.actioned_at else None,
                }

            # Find latest non-empty comment for approved actions
            latest_approved_with_comment = ApprovalHistory.objects.filter(
                request__workflow=obj,
                action='APPROVED'
            ).exclude(comments__isnull=True).exclude(comments__exact='').select_related('approver', 'request').order_by('-actioned_at', '-id').first()

            latest_approval_comment = None
            if latest_approved_with_comment:
                c_doc_no = None
                c_target = getattr(latest_approved_with_comment.request, 'content_object', None)
                if not c_target and latest_approved_with_comment.request:
                    c_target = resolve_approval_target(latest_approved_with_comment.request)
                if c_target:
                    for doc_field in AUTO_CODE_FIELDS_PRIORITY:
                        if hasattr(c_target, doc_field):
                            val = getattr(c_target, doc_field)
                            if is_valid_auto_code(val):
                                c_doc_no = str(val).strip()
                                break
                if not c_doc_no:
                    c_doc_no = f"Req #{latest_approved_with_comment.request_id}"

                c_approver_name = (
                    latest_approved_with_comment.approver.get_full_name()
                    if hasattr(latest_approved_with_comment.approver, 'get_full_name') and latest_approved_with_comment.approver.get_full_name()
                    else (latest_approved_with_comment.approver.username or latest_approved_with_comment.approver.email or f"User #{latest_approved_with_comment.approver_id}")
                )

                latest_approval_comment = {
                    "id": latest_approved_with_comment.id,
                    "request_id": latest_approved_with_comment.request_id,
                    "document_no": c_doc_no,
                    "step_number": latest_approved_with_comment.step_number,
                    "action": latest_approved_with_comment.action,
                    "comments": latest_approved_with_comment.comments or "",
                    "approver_name": c_approver_name,
                    "approver_email": latest_approved_with_comment.approver.email if latest_approved_with_comment.approver else "",
                    "actioned_at": latest_approved_with_comment.actioned_at.isoformat() if latest_approved_with_comment.actioned_at else None,
                }

            return {
                "total_requests": total_requests,
                "approved_count": approved_count,
                "pending_count": pending_count,
                "rejected_count": rejected_count,
                "cancelled_count": cancelled_count,
                "latest_decision": latest_decision,
                "latest_approval_comment": latest_approval_comment
            }
        except Exception as e:
            return {
                "total_requests": 0,
                "approved_count": 0,
                "pending_count": 0,
                "rejected_count": 0,
                "cancelled_count": 0,
                "latest_decision": None,
                "latest_approval_comment": None,
                "error": str(e)
            }

    def get_approval_decisions(self, obj):
        if str(getattr(obj, 'workflow_type', '')).upper() != 'APPROVAL':
            return []
        try:
            from .models.approval import ApprovalHistory
            histories = ApprovalHistory.objects.filter(
                request__workflow=obj
            ).select_related('approver', 'request').order_by('-actioned_at', '-id')[:50]

            results = []
            for h in histories:
                doc_no = None
                target = getattr(h.request, 'content_object', None)
                if target:
                    for doc_field in ['document_no', 'doc_no', 'c_code', 'code', 'reconciliation_no', 'adjustment_no', 'reference_no', 'ref_no', 'number', 'e_code', 'q_code', 'so_code', 's_code', 'sh_code', 'e_no', 'po_no', 'so_no', 'inv_no']:
                        if hasattr(target, doc_field):
                            val = getattr(target, doc_field)
                            if val:
                                doc_no = str(val)
                                break
                    if not doc_no and hasattr(target, '__str__'):
                        doc_no = str(target)
                if not doc_no:
                    doc_no = f"Req #{h.request_id}"

                approver_name = (
                    h.approver.get_full_name()
                    if hasattr(h.approver, 'get_full_name') and h.approver.get_full_name()
                    else (h.approver.username or h.approver.email or f"User #{h.approver_id}")
                )

                results.append({
                    "id": h.id,
                    "request_id": h.request_id,
                    "request_status": h.request.status,
                    "document_no": doc_no,
                    "step_number": h.step_number,
                    "action": h.action,
                    "comments": h.comments or "",
                    "approver_id": h.approver_id,
                    "approver_name": approver_name,
                    "approver_email": h.approver.email if h.approver else "",
                    "actioned_at": h.actioned_at.isoformat() if h.actioned_at else None,
                })
            return results
        except Exception:
            return []


class NotificationConditionAdditionalSerializer(serializers.ModelSerializer):
    class Meta:
        model = NotificationCondition
        fields = '__all__'
        depth = 1

class NotificationRecipientAdditionalSerializer(serializers.ModelSerializer):
    class Meta:
        model = NotificationRecipient
        fields = '__all__'
        depth = 1

class NotificationLogAdditionalSerializer(serializers.ModelSerializer):
    class Meta:
        model = NotificationLog
        fields = '__all__'
        depth = 1

class WorkflowFieldAdditionalSerializer(serializers.ModelSerializer):
    event = NotificationEventSerializer(read_only=True)

    class Meta:
        model = WorkflowField
        fields = '__all__'

class NotificationTemplateSerializer(serializers.ModelSerializer):
    event_id = serializers.IntegerField(source='workflow.event_id', read_only=True, default=None)
    event_name = serializers.CharField(source='workflow.event.event_name', read_only=True, default=None)
    workflow_name = serializers.CharField(source='workflow.workflow_name', read_only=True, default=None)

    class Meta:
        model = NotificationTemplate
        fields = '__all__'

class NotificationTemplateAdditionalSerializer(serializers.ModelSerializer):
    event_id = serializers.IntegerField(source='workflow.event_id', read_only=True, default=None)
    event_name = serializers.CharField(source='workflow.event.event_name', read_only=True, default=None)
    workflow_name = serializers.CharField(source='workflow.workflow_name', read_only=True, default=None)

    class Meta:
        model = NotificationTemplate
        fields = '__all__'
        depth = 1

from .models.approval import ApprovalRequest, ApprovalHistory

class ApprovalHistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = ApprovalHistory
        fields = '__all__'

class ApprovalHistoryAdditionalSerializer(serializers.ModelSerializer):
    class Meta:
        model = ApprovalHistory
        fields = '__all__'
        depth = 1

class ApprovalRequestSerializer(serializers.ModelSerializer):
    document_type = serializers.SerializerMethodField()
    target_api_url = serializers.SerializerMethodField()
    target_object_details = serializers.SerializerMethodField()

    class Meta:
        model = ApprovalRequest
        fields = '__all__'

    def get_document_type(self, obj):
        if obj.workflow and getattr(obj.workflow, 'workflow_name', None):
            wf_name = obj.workflow.workflow_name
            for suffix in [' Creation Approval', ' Edition Approval', ' Deletion Approval', ' Approval']:
                if wf_name.endswith(suffix):
                    return wf_name[:-len(suffix)]
            return wf_name
        if obj.content_type:
            model_name = obj.content_type.model.lower()
            if 'goodsinward' in model_name:
                return "Store Goods Inward" if 'store' in model_name else "Goods Inward"
            if 'despatch' in model_name or 'shipment' in model_name:
                return "Store Shipment" if 'store' in model_name else ("Trading Shipment" if 'trading' in model_name else "Shipment")
            if 'schedule' in model_name:
                return "Trading Schedule" if 'trading' in model_name else ("Store Schedule" if 'store' in model_name else "Schedule")
            if 'onetomany' in model_name:
                return "Store One-Many Invoice"
            if 'onetoone' in model_name:
                return "Trading One-to-One Invoice"
            if 'purchaseorder' in model_name:
                return "Trading Supplier PO" if 'trading' in model_name else ("Store Supplier PO" if 'store' in model_name else "Supplier PO")
            if 'quotation' in model_name:
                return "Trading Customer Offer" if 'trading' in model_name else ("Store Customer Offer" if 'store' in model_name else "Customer Offer")
            if 'yep' in model_name:
                return "Store YEP"
            if 'itemtransfers' in model_name or 'transfer' in model_name:
                return "Store Transfer"
            if 'masterorder' in model_name or 'order' in model_name:
                return "Store Customer Order" if 'store' in model_name else ("Trading Customer Order" if 'trading' in model_name else "Customer Order")
            if 'enquiry' in model_name:
                return "Store Enquiry" if 'store' in model_name else ("Trading Enquiry" if 'trading' in model_name else "Enquiry")
            if 'reconciliation' in model_name:
                return "Store Reconciliation"
            if 'stockadjustment' in model_name or 'stock_adjustment' in model_name:
                return "Stock Adjustment"
            if 'offersmaster' in model_name or 'offer' in model_name:
                return "Supplier Offer"
            if 'debitnote' in model_name:
                return "Debit Note"
            name = model_name
            if name.startswith('tbl'):
                name = name[3:]
            words = [w.capitalize() for w in name.replace('_', ' ').split() if w]
            return " ".join(words)
        return "Approval Request"

    def get_target_api_url(self, obj):
        target = resolve_approval_target(obj)
        auto_code = None
        if target:
            for f in AUTO_CODE_FIELDS_PRIORITY:
                if hasattr(target, f):
                    v = getattr(target, f)
                    if is_valid_auto_code(v):
                        auto_code = str(v).strip()
                        break
        if auto_code:
            return f"/api/approval-request/document-details/?code={auto_code}&request_id={obj.id}"
        return f"/api/approval-request/document-details/?request_id={obj.id}"

    def get_target_object_details(self, obj):
        target = resolve_approval_target(obj)
        if not target:
            return {
                "id": obj.object_id,
                "status": getattr(obj, 'status', 'PENDING'),
                "document_no": f"REQ-{obj.id}",
                "auto_code": f"REQ-{obj.id}",
                "items": [],
                "total_items": 0,
            }

        # Check for model custom summary if present
        if hasattr(target, 'get_approval_summary') and callable(getattr(target, 'get_approval_summary')):
            try:
                summary = target.get_approval_summary()
                if summary and isinstance(summary, dict) and summary.get('document_no') and is_valid_auto_code(summary.get('document_no')):
                    return summary
            except Exception:
                pass

        return extract_document_full_data(target, approval_request=obj)


class ApprovalRequestAdditionalSerializer(ApprovalRequestSerializer):
    history = ApprovalHistoryAdditionalSerializer(many=True, read_only=True)
    stages = serializers.SerializerMethodField()
    approvers_count = serializers.SerializerMethodField()
    total_steps = serializers.SerializerMethodField()
    can_approve = serializers.SerializerMethodField()
    current_step_approvers = serializers.SerializerMethodField()

    class Meta:
        model = ApprovalRequest
        fields = '__all__'
        depth = 1

    def get_can_approve(self, obj):
        request = self.context.get('request')
        if not request or not request.user or not request.user.is_authenticated:
            return False
        if obj.status != 'PENDING':
            return False
        if not obj.workflow:
            return False
        return obj.workflow.recipients.filter(
            user=request.user,
            step_number=obj.current_step,
            is_active=True
        ).exists()

    def get_current_step_approvers(self, obj):
        if not obj.workflow:
            return []
        recipients = list(obj.workflow.recipients.filter(
            step_number=obj.current_step,
            is_active=True
        ).select_related('user'))
        return [
            {
                "id": r.user.id,
                "username": r.user.username,
                "display_name": r.user.get_full_name() or getattr(r.user, 'display_name', None) or r.user.username,
                "email": r.user.email or ""
            }
            for r in recipients if r.user
        ]

    def get_stages(self, obj):
        stages = []
        if not obj.workflow:
            return stages
        
        recipients = list(obj.workflow.recipients.filter(is_active=True).select_related('user').order_by('step_number'))
        history_map = {h.step_number: h for h in obj.history.all().order_by('actioned_at')}
        
        for r in recipients:
            step_num = r.step_number
            h = history_map.get(step_num)
            
            if h:
                step_status = h.action
            elif obj.status == 'CANCELLED':
                step_status = 'CANCELLED'
            elif obj.status == 'REJECTED':
                step_status = 'REJECTED' if step_num <= obj.current_step else 'SKIPPED'
            elif obj.status == 'APPROVED':
                step_status = 'APPROVED'
            elif step_num < obj.current_step:
                step_status = 'APPROVED'
            elif step_num == obj.current_step:
                step_status = 'CURRENT'
            else:
                step_status = 'UPCOMING'
                
            stages.append({
                "step_number": step_num,
                "user_id": r.user.id if r.user else None,
                "user_name": (r.user.get_full_name() or getattr(r.user, 'display_name', None) or r.user.username) if r.user else "Unassigned",
                "user_email": r.user.email if r.user else None,
                "role_or_title": r.recipient_type or "APPROVER",
                "status": step_status,
                "action": h.action if h else None,
                "comments": h.comments if h else "",
                "actioned_at": h.actioned_at.isoformat() if (h and h.actioned_at) else None,
                "actioned_by": (h.approver.get_full_name() or getattr(h.approver, 'display_name', None) or h.approver.username) if (h and h.approver) else None
            })
        return stages

    def get_approvers_count(self, obj):
        if not obj.workflow:
            return 0
        return obj.workflow.recipients.filter(is_active=True).count()

    def get_total_steps(self, obj):
        if not obj.workflow:
            return 0
        return obj.workflow.recipients.filter(is_active=True).values('step_number').distinct().count()



from .models.reminder import Reminder
from .models.reminder_audit import ReminderAuditLog

class ReminderAuditLogSerializer(serializers.ModelSerializer):
    performed_by_username = serializers.CharField(source='performed_by.username', read_only=True)

    class Meta:
        model = ReminderAuditLog
        fields = '__all__'

class ReminderSerializer(serializers.ModelSerializer):
    target_username = serializers.CharField(source='target_user.username', read_only=True)
    created_by_username = serializers.CharField(source='created_by.username', read_only=True)
    audit_logs = ReminderAuditLogSerializer(many=True, read_only=True)

    class Meta:
        model = Reminder
        fields = '__all__'

class ReminderCreateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=255)
    description = serializers.CharField(required=False, allow_blank=True, default="")
    scheduled_at = serializers.DateTimeField()
    target_user_id = serializers.IntegerField()
    module_name = serializers.CharField(max_length=100, required=False, default="general")
    delivery_channel = serializers.ChoiceField(choices=Reminder.DELIVERY_CHANNEL_CHOICES, default="ALL")
    extra_data = serializers.DictField(required=False, default=dict)


from .models.notification import Notification

class NotificationModelSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ['id', 'title', 'message', 'notification_type', 'is_read', 'created_at']


class DocumentApprovalStatusResponseSerializer(serializers.Serializer):
    """OpenAPI schema for multi-round document approval status endpoints across modules."""

    success = serializers.BooleanField()
    has_approval = serializers.BooleanField()
    approvalflow = serializers.BooleanField()
    stage_type = serializers.CharField()
    app_name = serializers.CharField()
    model_name = serializers.CharField()
    document_id = serializers.IntegerField()
    document_code = serializers.CharField()
    is_deleted = serializers.BooleanField()
    current_status = serializers.CharField()
    current_status_display = serializers.CharField()
    can_approve = serializers.BooleanField()
    can_request_reapproval = serializers.BooleanField()
    has_delete_approval = serializers.BooleanField()
    active_request = serializers.DictField(allow_null=True)
    latest_round = serializers.DictField(allow_null=True)
    summary = serializers.DictField()
    configured_workflows = serializers.ListField(child=serializers.DictField())
    rounds = serializers.ListField(child=serializers.DictField())
    comments_feed = serializers.ListField(child=serializers.DictField())


class DocumentApprovalReapprovalRequestSerializer(serializers.Serializer):
    """Request body schema for reapproval or delete approval submission."""

    action = serializers.ChoiceField(choices=['reapproval', 'delete_approval'], required=False, default='reapproval')
    comments = serializers.CharField(required=False, allow_blank=True, default='')


class DocumentApprovalErrorResponseSerializer(serializers.Serializer):
    """Error schema for document approval status endpoints."""

    success = serializers.BooleanField(default=False)
    message = serializers.CharField()



