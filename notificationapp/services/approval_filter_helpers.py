"""
approval_filter_helpers.py
--------------------------
Pure filtering helpers for approval status - extracted into a separate module
to avoid circular imports when approval_status_service.py is imported from views.

This module has NO imports of other app models at module level (only lazy imports
inside functions), so it is safe to import from any views module.
"""
import logging
from typing import Any, Dict, List, Optional, Sequence, Tuple
from django.db.models import Q

logger = logging.getLogger(__name__)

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

# Only well-known approval-workflow status tokens.
# NOTE: "DRAFT", "1", "0", "2" are intentionally excluded —
#   "DRAFT" is a business-process status, not an approval keyword;
#   numeric tokens create false positives on numeric business fields.
EXPLICIT_APPROVAL_STATUS_VALUES = frozenset({
    "PENDING",
    "CANCELLED",
    "CANCELED",
    "REJECTED",
    "APPROVED",
    "APPROVE",
    "REJECT",
})


def _get_content_type_model():
    from django.apps import apps
    try:
        return apps.get_model('contenttypes', 'ContentType')
    except Exception:
        return None


def _get_approval_request_model():
    from django.apps import apps
    try:
        return apps.get_model('notificationapp', 'ApprovalRequest')
    except Exception:
        return None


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
    - Falls back to ``ApprovalRequest`` table lookup for models without approvalstatus/approvalflow columns.
    - Adapts for Payment tables (``ip_approval`` / ``ip_status``).

    NOTE: Legacy business-process columns (``so_approval``, ``q_approved_status``,
    ``po_approval_status``) are intentionally NOT used here — they are business-step
    booleans, not the approval workflow status.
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
    ContentType = _get_content_type_model()
    ApprovalRequest = _get_approval_request_model()

    for token in tokens:
        t_upper = token.upper().strip()
        if t_upper == "ALL":
            continue

        # --- Auto Approved / Auto Approval ---
        if t_upper in AUTO_APPROVED_FILTER_VALUES:
            if has_flow:
                status_q |= Q(approvalflow=False) | Q(approvalflow__isnull=True)
            elif has_appstatus:
                status_q |= (
                    Q(approvalstatus__iexact="AUTO APPROVED")
                    | Q(approvalstatus__iexact="AUTO APPROVAL")
                )
            elif has_ip_approval and ContentType and ApprovalRequest:
                ct = ContentType.objects.get_for_model(model)
                req_ids = ApprovalRequest.objects.filter(content_type=ct).values_list("object_id", flat=True)
                status_q |= (Q(ip_approval__isnull=True) | ~Q(pk__in=req_ids))
            elif ContentType and ApprovalRequest:
                ct = ContentType.objects.get_for_model(model)
                req_ids = ApprovalRequest.objects.filter(content_type=ct).values_list("object_id", flat=True)
                status_q |= ~Q(pk__in=req_ids)
            continue

        # --- Canonical approval status tokens ---
        if t_upper in ("1", "APPROVE", "APPROVED"):
            canonical = "APPROVED"
        elif t_upper in ("0", "PENDING"):
            canonical = "PENDING"
        elif t_upper in ("2", "REJECT", "REJECTED"):
            canonical = "REJECTED"
        elif t_upper in ("CANCELLED", "CANCELED"):
            canonical = "CANCELLED"
        else:
            canonical = t_upper

        if canonical in ("PENDING", "CANCELLED", "REJECTED", "APPROVED"):
            branch_q = Q()

            # Primary: use ``approvalstatus`` column (the canonical approval workflow field)
            if has_appstatus:
                if canonical == "CANCELLED":
                    branch_q |= (
                        Q(approvalstatus__iexact="CANCELLED")
                        | Q(approvalstatus__iexact="CANCELED")
                    )
                else:
                    branch_q |= Q(approvalstatus__iexact=canonical)

            # Payment-specific approval columns
            if has_ip_approval and ContentType and ApprovalRequest:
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
            elif ContentType and ApprovalRequest:
                # Fallback: check ApprovalRequest table for models with no approval columns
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
            # Unknown token: attempt best-effort match on available approval columns
            if has_appstatus:
                status_q |= Q(approvalstatus__iexact=token)
            elif has_ip_status:
                status_q |= Q(ip_status__iexact=token)
            elif _model_has_db_field(model, "status"):
                status_q |= Q(status__iexact=token)

    if status_q:
        qs = qs.filter(status_q)
    return qs


__all__ = [
    "AUTO_APPROVED_FILTER_VALUES",
    "EXPLICIT_APPROVAL_STATUS_VALUES",
    "_model_has_db_field",
    "_parse_filter_tokens",
    "is_approval_filter_keyword",
    "extract_approval_filter_params",
    "apply_approval_status_filter",
]
