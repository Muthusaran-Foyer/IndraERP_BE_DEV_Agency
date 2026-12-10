import logging
from typing import Any, Dict, List, Optional, Sequence, Tuple
from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from ..models.approval import ApprovalHistory, ApprovalRequest
from ..models.workflow import NotificationWorkflow
from .approval_filter_helpers import (
    AUTO_APPROVED_FILTER_VALUES,
    EXPLICIT_APPROVAL_STATUS_VALUES,
    _model_has_db_field,
    _parse_filter_tokens,
    apply_approval_status_filter,
    extract_approval_filter_params,
    is_approval_filter_keyword,
)

logger = logging.getLogger(__name__)

__all__ = [
    "AUTO_APPROVED_FILTER_VALUES",
    "EXPLICIT_APPROVAL_STATUS_VALUES",
    "_model_has_db_field",
    "_parse_filter_tokens",
    "is_approval_filter_keyword",
    "extract_approval_filter_params",
    "apply_approval_status_filter",
    "find_matching_approval_workflows",
    "has_matching_delete_approval_workflow",
    "handle_record_delete_with_approval",
    "trigger_record_approval_workflow",
    "get_document_approval_status",
    "sync_related_schedule_approval",
]


def _get_notification_service():
    """Lazily import NotificationService to break circular dependency cycles during module import."""
    from .notification_service import NotificationService
    return NotificationService


def get_user_display_name(user) -> str:
    """Return a clean human-readable display name for a user instance."""
    if not user:
        return "Unassigned"
    try:
        full_name = user.get_full_name()
        if full_name and full_name.strip():
            return full_name.strip()
    except Exception:
        pass
    for attr in ("display_name", "username", "email"):
        val = getattr(user, attr, None)
        if val and str(val).strip():
            return str(val).strip()
    return f"User #{getattr(user, 'pk', '?')}"


def build_instance_condition_payload(instance) -> Dict[str, Any]:
    """
    Build a payload dictionary from a model instance for evaluating workflow conditions
    and rendering approval notification templates synchronously.
    """
    payload: Dict[str, Any] = {}
    if instance is None:
        return payload

    for field in instance._meta.fields:
        try:
            val = getattr(instance, field.name, None)
        except Exception:
            val = None
        if hasattr(val, "pk"):
            payload[field.name] = val.pk
        else:
            payload[field.name] = val

    payload["id"] = instance.pk

    for tenant_attr in ("com_key", "tenant_id"):
        if hasattr(instance, tenant_attr):
            tenant_val = getattr(instance, tenant_attr, None)
            if tenant_val is not None:
                try:
                    payload["tenant_id"] = int(tenant_val)
                except (ValueError, TypeError):
                    payload["tenant_id"] = tenant_val
                break

    for doc_attr in (
        "e_code",
        "q_code",
        "so_code",
        "sh_code",
        "s_code",
        "dn_code",
        "cr_code",
        "rfq_code",
        "code",
        "reference_no",
    ):
        if hasattr(instance, doc_attr):
            doc_val = getattr(instance, doc_attr, None)
            if doc_val:
                payload["document_reference"] = str(doc_val)
                break

    for total_attr in ("q_total_value", "so_total_value", "s_inv_amt", "dn_shipment_amount", "total_value"):
        if hasattr(instance, total_attr):
            val = getattr(instance, total_attr, None)
            if val is not None:
                payload.setdefault("total_value", str(val))
                break

    return payload


def _extract_trigger_type(event_code: str, workflow_name: str = "") -> str:
    """Determine base lifecycle trigger type (CREATE, EDIT, DELETE, or APPROVAL)."""
    code = (event_code or "").upper().strip()
    name = (workflow_name or "").upper()
    if code.endswith("_DELETED") or code.endswith("_DELETE") or "DELETE" in name:
        return "DELETE"
    if code.endswith("_CREATED") or code.endswith("_CREATE") or "CREATION" in name or "CREATE" in name:
        return "CREATE"
    if code.endswith("_UPDATED") or code.endswith("_UPDATE") or "EDITION" in name or "UPDATE" in name or "EDIT" in name:
        return "EDIT"
    return "APPROVAL"


def classify_approval_round(
    event_code: str,
    workflow_name: str,
    round_number: int,
    prior_statuses: Sequence[str],
) -> Dict[str, Any]:
    """
    Classify an approval round as Create Approval, Edit Approval, Delete Approval, or Reapproval.
    Returns both the underlying trigger type and whether it represents a reapproval round.
    """
    trigger_type = _extract_trigger_type(event_code, workflow_name)
    has_prior = round_number > 1 and len(prior_statuses) > 0
    last_prior_status = prior_statuses[-1] if prior_statuses else None
    prior_rejected_or_cancelled = last_prior_status in ("REJECTED", "CANCELLED")

    if trigger_type == "DELETE":
        is_reapproval = has_prior and prior_rejected_or_cancelled
        approval_category = "REAPPROVAL" if is_reapproval else "DELETE"
        round_label = "Delete Reapproval" if is_reapproval else "Delete Approval"
    elif trigger_type == "CREATE":
        is_reapproval = has_prior
        approval_category = "REAPPROVAL" if is_reapproval else "CREATE"
        round_label = "Reapproval (Create)" if is_reapproval else "Create Approval"
    elif trigger_type == "EDIT":
        is_reapproval = has_prior and prior_rejected_or_cancelled
        approval_category = "REAPPROVAL" if is_reapproval else "EDIT"
        round_label = "Reapproval (Resubmitted)" if is_reapproval else "Edit Approval"
    else:
        is_reapproval = has_prior
        approval_category = "REAPPROVAL" if is_reapproval else "APPROVAL"
        round_label = "Reapproval" if is_reapproval else "Approval"

    return {
        "trigger_type": trigger_type,
        "approval_category": approval_category,
        "is_reapproval": is_reapproval,
        "round_label": round_label,
    }


def _serialize_workflow_recipients(workflow: NotificationWorkflow) -> List[Dict[str, Any]]:
    """Serialize active recipients ordered by approval step_number."""
    recipients = (
        workflow.recipients.filter(is_active=True)
        .select_related("user")
        .order_by("step_number", "id")
    )
    return [
        {
            "step_number": r.step_number,
            "user_id": r.user.id if r.user else None,
            "user_name": get_user_display_name(r.user),
            "user_email": r.user.email if r.user else "",
            "role_or_title": r.recipient_type or "APPROVER",
        }
        for r in recipients
    ]


def _serialize_round_stages(approval_req: ApprovalRequest) -> Tuple[List[Dict[str, Any]], int, int]:
    """
    Build detailed step-by-step progression and comments for a single ApprovalRequest round.
    Returns (stages, completed_steps, total_steps).
    """
    workflow = approval_req.workflow
    if not workflow:
        return [], 0, 0

    recipients = sorted(
        [r for r in workflow.recipients.all() if r.is_active],
        key=lambda r: (r.step_number, r.id),
    )
    history_entries = sorted(
        approval_req.history.all(),
        key=lambda h: (h.actioned_at or approval_req.created_at, h.id),
    )
    history_by_step: Dict[int, ApprovalHistory] = {}
    for entry in history_entries:
        history_by_step[entry.step_number] = entry

    stages: List[Dict[str, Any]] = []
    req_status = (approval_req.status or "PENDING").upper()

    for r in recipients:
        step_num = r.step_number
        hist = history_by_step.get(step_num)

        if hist:
            step_status = hist.action
        elif req_status == "CANCELLED":
            step_status = "CANCELLED"
        elif req_status == "REJECTED":
            step_status = "REJECTED" if step_num <= approval_req.current_step else "SKIPPED"
        elif req_status == "APPROVED":
            step_status = "APPROVED"
        elif step_num < approval_req.current_step:
            step_status = "APPROVED"
        elif step_num == approval_req.current_step:
            step_status = "CURRENT"
        else:
            step_status = "UPCOMING"

        stages.append(
            {
                "step_number": step_num,
                "user_id": r.user.id if r.user else None,
                "user_name": get_user_display_name(r.user),
                "user_email": r.user.email if r.user else None,
                "role_or_title": r.recipient_type or "APPROVER",
                "status": step_status,
                "action": hist.action if hist else None,
                "comments": hist.comments if (hist and hist.comments) else "",
                "actioned_at": hist.actioned_at.isoformat() if (hist and hist.actioned_at) else None,
                "actioned_by": get_user_display_name(hist.approver) if (hist and hist.approver) else None,
                "actioned_by_id": hist.approver.id if (hist and hist.approver) else None,
            }
        )

    total_steps = len({r.step_number for r in recipients})
    if req_status == "APPROVED":
        completed_steps = total_steps
    else:
        completed_steps = len(
            {h.step_number for h in history_entries if h.action == "APPROVED"}
        )

    return stages, completed_steps, total_steps


def _can_user_approve_request(approval_req: ApprovalRequest, request_user) -> bool:
    """Check whether request_user is an active approver for the request's current step."""
    if not request_user or not getattr(request_user, "is_authenticated", False):
        return False
    if (approval_req.status or "").upper() != "PENDING" or not approval_req.workflow:
        return False
    return any(
        r.is_active and r.step_number == approval_req.current_step and r.user_id == request_user.id
        for r in approval_req.workflow.recipients.all()
    )


def find_matching_approval_workflows(
    app_name: str,
    model_name: str,
    payload: Dict[str, Any],
    event_suffix: Optional[str] = None,
) -> List[NotificationWorkflow]:
    """
    Find all active APPROVAL workflows configured for (app_name, model_name) that match
    the record payload conditions, ordered by priority.
    """
    qs = (
        NotificationWorkflow.objects.filter(
            workflow_type="APPROVAL",
            is_active=True,
            event__is_active=True,
            event__app_name__iexact=app_name,
            event__model_name__iexact=model_name,
        )
        .select_related("event")
        .prefetch_related("conditions", "recipients__user")
        .order_by("priority", "id")
    )
    if event_suffix:
        qs = qs.filter(event__event_code__iendswith=event_suffix)

    matched: List[NotificationWorkflow] = []
    ns_cls = _get_notification_service()
    for wf in qs:
        try:
            if ns_cls.evaluate_workflow_conditions(wf, payload):
                matched.append(wf)
        except Exception as exc:
            logger.warning("Failed evaluating condition on workflow %s: %s", wf.id, exc)
    return matched


def has_matching_delete_approval_workflow(instance, event_code: Optional[str] = None) -> bool:
    """
    Return True if an active Delete Approval workflow matches this instance.
    Used by delete handlers to intercept immediate deletion and submit for approval instead.
    """
    if instance is None:
        return False
    payload = build_instance_condition_payload(instance)
    app_label = instance._meta.app_label
    model_name = instance._meta.model_name

    if event_code:
        qs = (
            NotificationWorkflow.objects.filter(
                workflow_type="APPROVAL",
                is_active=True,
                event__is_active=True,
                event__event_code__iexact=event_code,
            )
            .select_related("event")
            .prefetch_related("conditions")
            .order_by("priority", "id")
        )
        ns_cls = _get_notification_service()
        return any(ns_cls.evaluate_workflow_conditions(wf, payload) for wf in qs)

    return bool(
        find_matching_approval_workflows(
            app_name=app_label,
            model_name=model_name,
            payload=payload,
            event_suffix="_DELETED",
        )
    )


def sync_related_schedule_approval(
    target_record,
    approval_status: Optional[str] = None,
    approval_flow: Optional[bool] = None,
    deleted: Optional[bool] = None,
    deleted_date=None,
    deleted_by=None,
) -> None:
    """
    When a schedule (Agency, Trading, or Store) is stored across multiple schedule rows
    sharing `sh_code`, propagate approval/deletion fields consistently across all sibling rows.
    """
    if target_record is None:
        return
    if getattr(target_record._meta, "model_name", "").lower() not in (
        "tblschedule",
        "tblscheduletrading",
        "tblschedulestore",
    ):
        return
    sh_code = getattr(target_record, "sh_code", None)
    if not sh_code:
        return

    ModelClass = target_record.__class__
    updates: Dict[str, Any] = {}
    if approval_status is not None and hasattr(target_record, "approvalstatus"):
        updates["approvalstatus"] = approval_status
    if approval_flow is not None and hasattr(target_record, "approvalflow"):
        updates["approvalflow"] = approval_flow
    if deleted is not None and hasattr(target_record, "deleted"):
        updates["deleted"] = deleted
    if deleted_date is not None and hasattr(target_record, "deleted_date"):
        updates["deleted_date"] = deleted_date
    if deleted_by is not None and hasattr(target_record, "deleted_by"):
        updates["deleted_by"] = deleted_by

    if updates:
        ModelClass.objects.filter(
            Q(deleted=False) | Q(deleted__isnull=True),
            sh_code=sh_code,
        ).exclude(pk=target_record.pk).update(**updates)


def trigger_approval_for_instance(
    instance,
    user,
    event_code: Optional[str] = None,
    force_reapproval: bool = False,
    comments: str = "",
) -> Optional[ApprovalRequest]:
    """
    Synchronously evaluate and trigger an ApprovalRequest for a target model instance.
    Supports Delete Approval workflows and manual/automatic Reapproval triggers.
    """
    if instance is None:
        return None

    app_label = instance._meta.app_label
    model_name = instance._meta.model_name
    payload = build_instance_condition_payload(instance)
    if user and getattr(user, "is_authenticated", False):
        payload["creator_id"] = user.id
        payload["creator_email"] = getattr(user, "email", "") or ""
        payload["created_by_name"] = get_user_display_name(user)
    if comments:
        payload["reapproval_comments"] = comments
    payload["_force_reapproval"] = force_reapproval
    payload["_target_app_label"] = app_label
    payload["_target_model_name"] = model_name

    workflows: List[NotificationWorkflow] = []
    if event_code:
        qs = (
            NotificationWorkflow.objects.filter(
                workflow_type="APPROVAL",
                is_active=True,
                event__is_active=True,
                event__event_code__iexact=event_code,
            )
            .select_related("event")
            .prefetch_related("conditions", "recipients__user")
            .order_by("priority", "id")
        )
        ns_cls = _get_notification_service()
        workflows = [wf for wf in qs if ns_cls.evaluate_workflow_conditions(wf, payload)]
    else:
        for suffix in ("_UPDATED", "_CREATED"):
            workflows = find_matching_approval_workflows(
                app_name=app_label,
                model_name=model_name,
                payload=payload,
                event_suffix=suffix,
            )
            if workflows:
                break

    if not workflows:
        return None

    ns_cls = _get_notification_service()
    service = ns_cls(init_kafka=False)
    created_request: Optional[ApprovalRequest] = None
    with transaction.atomic():
        for wf in workflows:
            service._execute_approval_actions(wf, payload)
            ct = ContentType.objects.get_for_model(instance.__class__)
            created_request = (
                ApprovalRequest.objects.filter(
                    content_type=ct,
                    object_id=instance.pk,
                    workflow=wf,
                    status="PENDING",
                )
                .order_by("-id")
                .first()
            )
            if wf.stop_after_match:
                break

    instance.refresh_from_db()
    sync_related_schedule_approval(
        instance,
        approval_status=getattr(instance, "approvalstatus", None),
        approval_flow=getattr(instance, "approvalflow", None),
    )
    return created_request


def _resolve_overall_status(
    primary_record,
    rounds_chronological: List[ApprovalRequest],
) -> Tuple[str, str]:
    """Compute canonical status code and UI label from record fields and latest approval round."""
    if getattr(primary_record, "deleted", False):
        if rounds_chronological and rounds_chronological[-1].status == "APPROVED":
            event_code = (
                rounds_chronological[-1].workflow.event.event_code
                if rounds_chronological[-1].workflow and rounds_chronological[-1].workflow.event
                else ""
            )
            if str(event_code).upper().endswith("_DELETED"):
                return "DELETED", "Deleted (Approved)"

    raw_status = str(getattr(primary_record, "approvalstatus", "") or "").upper().strip()
    flow_flag = bool(getattr(primary_record, "approvalflow", False))

    if rounds_chronological:
        latest_req = rounds_chronological[-1]
        latest_status = (latest_req.status or "").upper().strip()
        if latest_status == "PENDING":
            return "PENDING", "Pending"
        if raw_status in ("PENDING", "APPROVED", "REJECTED", "CANCELLED"):
            return raw_status, raw_status.title()
        if latest_status in ("APPROVED", "REJECTED", "CANCELLED"):
            return latest_status, latest_status.title()

    if flow_flag:
        if raw_status in ("PENDING", "APPROVED", "REJECTED", "CANCELLED"):
            return raw_status, raw_status.title()
        return "PENDING", "Pending"

    if raw_status in ("CANCELLED", "REJECTED"):
        return raw_status, raw_status.title()

    return "AUTO_APPROVED", "Auto Approved"


def get_document_approval_status(
    model_cls,
    object_ids: Sequence[int],
    primary_record,
    stage_type: str = "",
    document_code: str = "",
    request_user=None,
    event_prefix: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Assemble the complete approval status, multi-round history (Create/Edit/Delete/Reapproval),
    approver comments feed, active workflow steps, and user action capabilities for a document.
    """
    ct = ContentType.objects.get_for_model(model_cls)
    clean_ids = [int(oid) for oid in object_ids if oid is not None]

    requests_qs = (
        ApprovalRequest.objects.filter(content_type=ct, object_id__in=clean_ids)
        .select_related("workflow", "workflow__event")
        .prefetch_related("workflow__recipients__user", "history__approver")
        .order_by("created_at", "id")
    )
    rounds_chronological = list(requests_qs)

    payload = build_instance_condition_payload(primary_record)
    event_q = Q(event__model_name__iexact=model_cls._meta.model_name)
    if event_prefix:
        clean_prefix = str(event_prefix).strip()
        if clean_prefix:
            for suffix in ("_CREATED", "_UPDATED", "_DELETED", "_REAPPROVAL"):
                event_q |= Q(event__event_code__iexact=f"{clean_prefix}{suffix}")

    configured_wf_qs = (
        NotificationWorkflow.objects.filter(
            event_q,
            workflow_type="APPROVAL",
            is_active=True,
            event__is_active=True,
            event__app_name__iexact=model_cls._meta.app_label,
        )
        .select_related("event")
        .prefetch_related("conditions", "recipients__user")
        .order_by("priority", "id")
        .distinct()
    )

    configured_workflows: List[Dict[str, Any]] = []
    matching_non_delete_workflows: List[NotificationWorkflow] = []
    has_delete_approval_workflow = False

    ns_cls = _get_notification_service()
    for wf in configured_wf_qs:
        event_code = wf.event.event_code if wf.event else ""
        trigger_type = _extract_trigger_type(event_code, wf.workflow_name)
        try:
            is_matching = ns_cls.evaluate_workflow_conditions(wf, payload)
        except Exception:
            is_matching = False

        if is_matching and trigger_type == "DELETE":
            has_delete_approval_workflow = True
        if is_matching and trigger_type != "DELETE":
            matching_non_delete_workflows.append(wf)

        configured_workflows.append(
            {
                "id": wf.id,
                "workflow_name": wf.workflow_name,
                "event_code": event_code,
                "event_name": wf.event.event_name if wf.event else "",
                "trigger_type": trigger_type,
                "is_matching": is_matching,
                "levels": _serialize_workflow_recipients(wf),
            }
        )

    serialized_rounds: List[Dict[str, Any]] = []
    comments_feed: List[Dict[str, Any]] = []
    prior_statuses: List[str] = []

    summary_counts = {
        "total_rounds": len(rounds_chronological),
        "approved_rounds": 0,
        "rejected_rounds": 0,
        "cancelled_rounds": 0,
        "pending_rounds": 0,
        "create_rounds": 0,
        "edit_rounds": 0,
        "delete_rounds": 0,
        "reapproval_rounds": 0,
        "total_comments": 0,
    }

    for idx, req in enumerate(rounds_chronological, start=1):
        wf = req.workflow
        event_code = wf.event.event_code if (wf and wf.event) else ""
        event_name = wf.event.event_name if (wf and wf.event) else ""
        wf_name = wf.workflow_name if wf else "Approval Workflow"

        classification = classify_approval_round(event_code, wf_name, idx, prior_statuses)
        req_status = (req.status or "PENDING").upper()
        prior_statuses.append(req_status)

        if req_status == "APPROVED":
            summary_counts["approved_rounds"] += 1
        elif req_status == "REJECTED":
            summary_counts["rejected_rounds"] += 1
        elif req_status == "CANCELLED":
            summary_counts["cancelled_rounds"] += 1
        elif req_status == "PENDING":
            summary_counts["pending_rounds"] += 1

        trig = classification["trigger_type"]
        if trig == "CREATE":
            summary_counts["create_rounds"] += 1
        elif trig == "EDIT":
            summary_counts["edit_rounds"] += 1
        elif trig == "DELETE":
            summary_counts["delete_rounds"] += 1
        if classification["is_reapproval"]:
            summary_counts["reapproval_rounds"] += 1

        stages, completed_steps, total_steps = _serialize_round_stages(req)
        can_approve = _can_user_approve_request(req, request_user)

        current_step_approvers = [
            {
                "id": st["user_id"],
                "display_name": st["user_name"],
                "email": st["user_email"] or "",
            }
            for st in stages
            if st["step_number"] == req.current_step
        ] if req_status == "PENDING" else []

        history_list: List[Dict[str, Any]] = []
        sorted_history = sorted(
            req.history.all(),
            key=lambda h: (h.actioned_at or req.created_at, h.id),
        )
        for h in sorted_history:
            approver_name = get_user_display_name(h.approver)
            comment_text = (h.comments or "").strip()
            hist_item = {
                "id": h.id,
                "step_number": h.step_number,
                "action": h.action,
                "comments": comment_text,
                "approver_id": h.approver_id,
                "approver_name": approver_name,
                "approver_email": getattr(h.approver, "email", "") if h.approver else "",
                "actioned_at": h.actioned_at.isoformat() if h.actioned_at else None,
            }
            history_list.append(hist_item)

            if comment_text or h.action:
                if comment_text:
                    summary_counts["total_comments"] += 1
                comments_feed.append(
                    {
                        "id": h.id,
                        "request_id": req.id,
                        "round_number": idx,
                        "round_label": classification["round_label"],
                        "trigger_type": trig,
                        "is_reapproval": classification["is_reapproval"],
                        "step_number": h.step_number,
                        "action": h.action,
                        "comments": comment_text,
                        "approver_name": approver_name,
                        "approver_email": getattr(h.approver, "email", "") if h.approver else "",
                        "actioned_at": h.actioned_at.isoformat() if h.actioned_at else None,
                    }
                )

        serialized_rounds.append(
            {
                "id": req.id,
                "round_number": idx,
                "workflow_id": wf.id if wf else None,
                "workflow_name": wf_name,
                "event_code": event_code,
                "event_name": event_name,
                "trigger_type": trig,
                "approval_category": classification["approval_category"],
                "round_label": classification["round_label"],
                "is_reapproval": classification["is_reapproval"],
                "status": req_status,
                "current_step": req.current_step,
                "total_steps": total_steps,
                "completed_steps": completed_steps,
                "approvers_count": len(stages),
                "can_approve": can_approve,
                "current_step_approvers": current_step_approvers,
                "stages": stages,
                "history": history_list,
                "created_at": req.created_at.isoformat() if req.created_at else None,
                "updated_at": req.updated_at.isoformat() if req.updated_at else None,
            }
        )

    # Display newest round & comments first
    rounds_desc = list(reversed(serialized_rounds))
    comments_feed_desc = sorted(
        comments_feed,
        key=lambda c: (c["actioned_at"] or "", c["id"]),
        reverse=True,
    )

    overall_status, overall_status_display = _resolve_overall_status(
        primary_record, rounds_chronological
    )
    active_round = next((r for r in rounds_desc if r["status"] == "PENDING"), None)
    latest_round = rounds_desc[0] if rounds_desc else None

    has_approval_flow = bool(getattr(primary_record, "approvalflow", False))
    has_matching_wf = bool(matching_non_delete_workflows or has_delete_approval_workflow)
    has_approval = bool(has_approval_flow or rounds_desc or has_matching_wf)

    is_deleted = bool(getattr(primary_record, "deleted", False))
    can_request_reapproval = bool(
        not is_deleted
        and active_round is None
        and matching_non_delete_workflows
        and (
            overall_status in ("REJECTED", "CANCELLED")
            or (not rounds_desc and has_matching_wf)
        )
    )

    return {
        "success": True,
        "has_approval": has_approval,
        "approvalflow": has_approval_flow,
        "stage_type": stage_type,
        "app_name": model_cls._meta.app_label,
        "model_name": model_cls.__name__,
        "document_id": primary_record.pk,
        "document_code": document_code or str(primary_record.pk),
        "is_deleted": is_deleted,
        "current_status": overall_status,
        "current_status_display": overall_status_display,
        "can_approve": bool(active_round and active_round["can_approve"]),
        "can_request_reapproval": can_request_reapproval,
        "has_delete_approval": has_delete_approval_workflow,
        "active_request": active_round,
        "latest_round": latest_round,
        "summary": summary_counts,
        "configured_workflows": configured_workflows,
        "rounds": rounds_desc,
        "comments_feed": comments_feed_desc,
    }


def handle_record_delete_with_approval(
    request,
    instance,
    event_code: str,
    deleted_message: str,
    cache_invalidate_fn=None,
    soft_delete: bool = False,
    before_delete_publish_fn=None,
):
    """
    Shared CRUD delete handler across Agency, Trading, and Store modules.

    If an active APPROVAL workflow matches the record's delete event (`event_code`),
    intercept immediate deletion and submit a Delete Approval request instead.
    Otherwise publish the delete notification event and perform soft or hard delete.
    """
    from django.core.cache import cache
    from rest_framework import status
    from rest_framework.response import Response
    from notificationapp.publishers import EventPublisher

    if has_matching_delete_approval_workflow(instance, event_code=event_code):
        approval_req = trigger_approval_for_instance(
            instance,
            request.user,
            event_code=event_code,
            force_reapproval=True,
        )
        if cache_invalidate_fn:
            cache_invalidate_fn()
        else:
            cache.clear()
        return Response(
            {
                "message": "Delete request submitted for approval.",
                "approval_required": True,
                "approvalstatus": "PENDING",
                "approval_request_id": approval_req.id if approval_req else None,
            },
            status=status.HTTP_200_OK,
        )

    EventPublisher.publish(
        event_type=event_code,
        instance=instance,
        user=request.user,
    )
    if before_delete_publish_fn:
        before_delete_publish_fn(instance)

    # Cancel any pending creation/edition approval requests for this instance
    from django.contrib.contenttypes.models import ContentType
    from ..models.approval import ApprovalRequest
    try:
        ct = ContentType.objects.get_for_model(instance.__class__)
        ApprovalRequest.objects.filter(
            content_type=ct,
            object_id=instance.pk,
            status='PENDING'
        ).exclude(
            workflow__event__event_code__icontains='DELETE'
        ).update(status='CANCELLED')
    except Exception as e:
        logger.warning("Failed to cancel pending approval requests on deletion of %s pk=%s: %s", instance.__class__.__name__, instance.pk, e)

    if soft_delete and hasattr(instance, "deleted"):
        update_fields = ["deleted"]
        instance.deleted = True
        if hasattr(instance, "deleted_date"):
            instance.deleted_date = timezone.now()
            update_fields.append("deleted_date")
        if hasattr(instance, "deleted_by"):
            instance.deleted_by = request.user
            update_fields.append("deleted_by")
        instance.save(update_fields=update_fields)
    else:
        instance.delete()

    if cache_invalidate_fn:
        cache_invalidate_fn()
    else:
        cache.clear()
    return Response({"message": deleted_message}, status=status.HTTP_200_OK)


AUTO_APPROVED_FILTER_VALUES = frozenset({
    "AUTO APPROVED",
    "AUTO_APPROVED",
    "AUTO APPROVAL",
    "AUTO_APPROVAL",
    "AUTOAPPROVAL",
    "AUTOAPPROVED",
    "DEFAULT APPROVE",
    "DEFAULT APPROVAL",
})

EXPLICIT_APPROVAL_STATUS_VALUES = frozenset({
    "PENDING",
    "CANCELLED",
    "CANCELED",
    "REJECTED",
    "APPROVED",
    "APPROVE",
    "REJECT",
    "1",
    "0",
    "2",
})


def _model_has_db_field(model, field_name: str) -> bool:
    """Return True only if ``field_name`` is a real Django ORM model field."""
    from django.core.exceptions import FieldDoesNotExist

    if model is None:
        return False
    try:
        model._meta.get_field(field_name)
        return True
    except FieldDoesNotExist:
        return False


def _parse_filter_tokens(raw_val: Any) -> List[str]:
    """Parse a comma-separated string or sequence into stripped non-empty tokens."""
    if raw_val is None:
        return []
    if isinstance(raw_val, (list, tuple, set)):
        items = raw_val
    else:
        items = str(raw_val).split(",")
    return [str(x).strip() for x in items if str(x).strip()]


def is_approval_filter_keyword(raw_val: Any) -> bool:
    """Return True when all tokens in ``raw_val`` are approval-status keywords."""
    tokens = _parse_filter_tokens(raw_val)
    if not tokens:
        return False
    return all(
        tok.upper() in AUTO_APPROVED_FILTER_VALUES
        or tok.upper() in EXPLICIT_APPROVAL_STATUS_VALUES
        for tok in tokens
    )


def extract_approval_filter_params(
    data: Any,
    *,
    allow_status_fallback: bool = True,
    adv_filters: Optional[Sequence[Dict[str, Any]]] = None,
) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """
    Extract ``(approvalstatus_val, status_val, approvalflow_val)`` uniformly across
    Agency, Trading, and Store filter views (query params, POST body, or ``filters`` array).
    """
    approvalstatus_val = None
    approvalflow_val = None
    status_val = ""

    if data is not None:
        approvalstatus_val = (
            data.get("approvalstatus")
            or data.get("approval_status")
            or data.get("approvalStatus")
        )
        approvalflow_val = data.get("approvalflow")
        if approvalflow_val is None:
            approvalflow_val = data.get("approval_flow")
        status_val = str(data.get("status") or data.get("Status") or "").strip()

    if adv_filters and isinstance(adv_filters, list):
        for rule in adv_filters:
            if not isinstance(rule, dict):
                continue
            r_field = str(rule.get("field") or rule.get("selectedField") or "").lower().strip()
            r_val = rule.get("value")
            if r_val is None or str(r_val).strip() == "":
                continue
            if r_field in ("approvalstatus", "approval_status", "approval status"):
                approvalstatus_val = r_val
            elif r_field in ("approvalflow", "approval_flow"):
                approvalflow_val = r_val
            elif r_field == "status" and not status_val:
                status_val = str(r_val).strip()

    if (
        (approvalstatus_val is None or str(approvalstatus_val).strip() in ("", "all", "ALL"))
        and allow_status_fallback
        and status_val
        and status_val.lower() != "all"
        and is_approval_filter_keyword(status_val)
    ):
        approvalstatus_val = status_val

    return approvalstatus_val, status_val, approvalflow_val


def apply_approval_status_filter(
    qs,
    model=None,
    approvalstatus_val: Any = None,
    status_val: Any = None,
    approvalflow_val: Any = None,
    *,
    allow_status_fallback: bool = True,
):
    """
    Apply unified Advanced Filter ``Approval Status`` rules to any model queryset:
    - ``Auto Approved`` -> ``approvalflow = False`` (including nullable legacy ``approvalflow IS NULL``).
    - ``PENDING`` / ``CANCELLED`` / ``REJECTED`` / ``APPROVED`` -> case-insensitive match on ``approvalstatus``.
    - Safely adapts for Payment tables (``ip_approval`` / ``ip_status``) and models lacking approval columns.
    """
    if model is None:
        model = qs.model

    has_flow = _model_has_db_field(model, "approvalflow")
    has_appstatus = _model_has_db_field(model, "approvalstatus")
    has_ip_approval = _model_has_db_field(model, "ip_approval")
    has_ip_status = _model_has_db_field(model, "ip_status")

    # 1. Explicit approvalflow parameter if supplied alongside/independently
    if approvalflow_val is not None and str(approvalflow_val).strip() != "" and has_flow:
        flow_raw = str(approvalflow_val).strip().lower()
        if flow_raw in ("false", "0", "no"):
            qs = qs.filter(Q(approvalflow=False) | Q(approvalflow__isnull=True))
        elif flow_raw in ("true", "1", "yes"):
            qs = qs.filter(approvalflow=True)

    # 2. Resolve effective approval status filter value
    effective_raw = approvalstatus_val
    if (
        (effective_raw is None or str(effective_raw).strip() in ("", "all", "ALL"))
        and allow_status_fallback
        and status_val
        and str(status_val).strip().lower() != "all"
        and is_approval_filter_keyword(status_val)
    ):
        effective_raw = status_val

    tokens = _parse_filter_tokens(effective_raw)
    if not tokens or all(t.lower() == "all" for t in tokens):
        return qs

    status_q = Q()
    for token in tokens:
        t_upper = token.upper().strip()
        if t_upper == "ALL":
            continue

        if t_upper in AUTO_APPROVED_FILTER_VALUES:
            if has_flow:
                status_q |= Q(approvalflow=False) | Q(approvalflow__isnull=True)
            elif has_appstatus:
                status_q |= (
                    Q(approvalstatus__iexact="AUTO APPROVED")
                    | Q(approvalstatus__iexact="AUTO APPROVAL")
                )
            elif has_ip_approval:
                # Payment records without approvalflow: match records not governed by an ApprovalRequest
                ct = ContentType.objects.get_for_model(model)
                req_ids = ApprovalRequest.objects.filter(content_type=ct).values_list("object_id", flat=True)
                status_q |= (Q(ip_approval__isnull=True) | ~Q(pk__in=req_ids))
            else:
                # Model without approvalflow column (e.g. SupplierPriceList/RFQ/Commission): match ApprovalRequest absence
                ct = ContentType.objects.get_for_model(model)
                req_ids = ApprovalRequest.objects.filter(content_type=ct).values_list("object_id", flat=True)
                status_q |= ~Q(pk__in=req_ids)
            continue

        if t_upper in ("1", "APPROVE", "APPROVED"):
            canonical = "APPROVED"
        elif t_upper in ("0", "DRAFT", "PENDING"):
            canonical = "PENDING"
        elif t_upper in ("2", "REJECT", "REJECTED"):
            canonical = "REJECTED"
        elif t_upper in ("CANCELLED", "CANCELED"):
            canonical = "CANCELLED"
        else:
            canonical = t_upper

        if canonical in ("PENDING", "CANCELLED", "REJECTED", "APPROVED"):
            branch_q = Q()
            if has_appstatus:
                if canonical == "CANCELLED":
                    branch_q |= (
                        Q(approvalstatus__iexact="CANCELLED")
                        | Q(approvalstatus__iexact="CANCELED")
                    )
                else:
                    branch_q |= Q(approvalstatus__iexact=canonical)
            else:
                if _model_has_db_field(model, "so_approval"):
                    if canonical == "APPROVED":
                        branch_q |= Q(so_approval="1") | Q(so_approval=1) | Q(so_approval__iexact="Approved")
                    elif canonical == "PENDING":
                        branch_q |= Q(so_approval="0") | Q(so_approval=0) | Q(so_approval__iexact="Pending") | Q(so_approval__isnull=True)
                    elif canonical == "REJECTED":
                        branch_q |= Q(so_approval="2") | Q(so_approval=2) | Q(so_approval__iexact="Rejected")

                if _model_has_db_field(model, "q_approved_status"):
                    if canonical == "APPROVED":
                        branch_q |= Q(q_approved_status="1") | Q(q_approved_status=1) | Q(q_approved_status__iexact="Approved")
                    elif canonical == "PENDING":
                        branch_q |= Q(q_approved_status="0") | Q(q_approved_status=0) | Q(q_approved_status__iexact="Pending") | Q(q_approved_status__isnull=True)
                    elif canonical == "REJECTED":
                        branch_q |= Q(q_approved_status="2") | Q(q_approved_status=2) | Q(q_approved_status__iexact="Rejected")

                if _model_has_db_field(model, "po_approval_status"):
                    if canonical == "APPROVED":
                        branch_q |= Q(po_approval_status="1") | Q(po_approval_status=1) | Q(po_approval_status__iexact="Approved")
                    elif canonical == "PENDING":
                        branch_q |= Q(po_approval_status="0") | Q(po_approval_status=0) | Q(po_approval_status__iexact="Pending") | Q(po_approval_status__isnull=True)
                    elif canonical == "REJECTED":
                        branch_q |= Q(po_approval_status="2") | Q(po_approval_status=2) | Q(po_approval_status__iexact="Rejected")

                if has_ip_approval:
                    ct = ContentType.objects.get_for_model(model)
                    req_ids = ApprovalRequest.objects.filter(
                        content_type=ct,
                        status=canonical,
                    ).values_list("object_id", flat=True)
                    if canonical == "APPROVED":
                        branch_q |= Q(ip_approval=1) | Q(pk__in=req_ids)
                    elif canonical == "PENDING":
                        branch_q |= Q(ip_approval=0) | Q(ip_approval__isnull=True) | Q(pk__in=req_ids)
                    elif canonical == "REJECTED":
                        branch_q |= Q(ip_approval=2) | Q(pk__in=req_ids)
                    elif canonical == "CANCELLED":
                        q_cancel = Q(ip_approval=3) | Q(pk__in=req_ids)
                        if has_ip_status:
                            q_cancel |= (
                                Q(ip_status__iexact="Cancelled")
                                | Q(ip_status__iexact="CANCELLED")
                                | Q(ip_status__iexact="Canceled")
                            )
                        branch_q |= q_cancel

            if branch_q:
                status_q |= branch_q
            else:
                ct = ContentType.objects.get_for_model(model)
                req_ids = ApprovalRequest.objects.filter(
                    content_type=ct,
                    status=canonical,
                ).values_list("object_id", flat=True)
                field_q = Q(pk__in=req_ids)
                if _model_has_db_field(model, "status"):
                    field_q |= Q(status__iexact=canonical)
                if _model_has_db_field(model, "spl_status"):
                    field_q |= Q(spl_status__iexact=canonical)
                status_q |= field_q
        else:
            if has_appstatus:
                status_q |= Q(approvalstatus__iexact=token)
            elif has_ip_status:
                status_q |= Q(ip_status__iexact=token)
            elif _model_has_db_field(model, "status"):
                status_q |= Q(status__iexact=token)

    if status_q:
        qs = qs.filter(status_q)
    return qs


