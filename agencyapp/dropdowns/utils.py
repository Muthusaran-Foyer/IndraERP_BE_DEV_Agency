from django.db.models import Q

def get_approval_dropdown_q(prefix=''):
    """
    Dropdown Filtering Rules for Agency Workflow:
    1. If approvalflow = false (or null), display the record in the dropdown.
    2. If approvalflow = true, display the record only when approvalstatus = "APPROVED".
    3. Do not display records with approvalstatus as PENDING, REJECTED, or CANCELLED.
    """
    flow_field = f"{prefix}approvalflow"
    status_field = f"{prefix}approvalstatus"

    disallowed_statuses = [
        'PENDING', 'REJECTED', 'CANCELLED',
        'pending', 'rejected', 'cancelled',
        'Pending', 'Rejected', 'Cancelled'
    ]

    # Rule 1 & Rule 3: approvalflow is False or NULL, and status is NOT PENDING/REJECTED/CANCELLED
    rule_flow_false = (
        (Q(**{flow_field: False}) | Q(**{f"{flow_field}__isnull": True})) &
        ~Q(**{f"{status_field}__in": disallowed_statuses})
    )

    # Rule 2: approvalflow is True, and status is APPROVED
    rule_flow_true = (
        Q(**{flow_field: True}) &
        Q(**{f"{status_field}__iexact": 'APPROVED'})
    )

    return rule_flow_false | rule_flow_true


def is_record_eligible_for_dropdown(instance):
    """
    Python-level check matching the same approval dropdown rules:
    1. If approvalflow = false (or None), return True unless approvalstatus in PENDING/REJECTED/CANCELLED.
    2. If approvalflow = true, return True only when approvalstatus = "APPROVED".
    3. Do not allow records with approvalstatus as PENDING, REJECTED, or CANCELLED.
    """
    if instance is None:
        return False

    flow = getattr(instance, 'approvalflow', None)
    status_val = str(getattr(instance, 'approvalstatus', '') or '').upper().strip()

    if status_val in ('PENDING', 'REJECTED', 'CANCELLED'):
        return False

    if flow:
        return status_val == 'APPROVED'

    return True
