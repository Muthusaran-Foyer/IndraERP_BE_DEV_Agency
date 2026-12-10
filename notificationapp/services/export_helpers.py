"""
Shared helpers for Agency, Trading, and Store CSV/PDF export views.
Centralizes soft-delete filtering, UOM resolution, currency/user lookup,
and readable approval/boolean formatting.
"""
from django.db import models
from django.db.models import Q


def exclude_deleted(queryset, *relation_prefixes):
    """
    Exclude soft-deleted records from an export queryset.

    For each prefix ("" for the queryset's root model, or e.g. "ed_pid__" for
    a detail queryset joining a header), filters:
      - deleted=False OR deleted IS NULL (if the target model has `deleted`)
      - deleted_date IS NULL (if `deleted_date` is a DateField/DateTimeField)
    """
    if not relation_prefixes:
        relation_prefixes = ("",)

    root_model = queryset.model
    combined_q = Q()

    for raw_prefix in relation_prefixes:
        prefix = raw_prefix or ""
        target_model = root_model
        if prefix:
            parts = [p for p in prefix.strip("_").split("__") if p]
            for part in parts:
                try:
                    field = target_model._meta.get_field(part)
                    if field.related_model is None:
                        target_model = None
                        break
                    target_model = field.related_model
                except Exception:
                    target_model = None
                    break
        if target_model is None:
            continue

        field_map = {f.name: f for f in target_model._meta.fields}
        if "deleted" in field_map:
            combined_q &= Q(**{f"{prefix}deleted": False}) | Q(**{f"{prefix}deleted__isnull": True})
        if "is_deleted" in field_map:
            combined_q &= Q(**{f"{prefix}is_deleted": False}) | Q(**{f"{prefix}is_deleted__isnull": True})
        if "deleted_date" in field_map and isinstance(field_map["deleted_date"], (models.DateField, models.DateTimeField)):
            combined_q &= Q(**{f"{prefix}deleted_date__isnull": True})

    return queryset.filter(combined_q) if combined_q else queryset


def filter_active_details(details_iterable):
    """Filter prefetched detail instances in Python so deleted=True lines never export."""
    active = []
    for item in details_iterable or ():
        if getattr(item, "deleted", None) is True or getattr(item, "is_deleted", None) is True:
            continue
        if getattr(item, "deleted_date", None) is not None and not isinstance(getattr(item, "deleted_date", None), (int, float)):
            # Only treat non-numeric (date/datetime) deleted_date as deleted marker
            if str(item.deleted_date) not in ("0", "0.0", "0.00"):
                continue
        active.append(item)
    return active


def resolve_uom_name(detail=None, product=None, order_detail=None):
    """Resolve human-readable UOM name from a line item, order detail, or product master."""
    if detail is not None:
        for attr in ("uom", "qd_uom", "dd_uom", "gd_uom", "sld_uom", "uom_name"):
            val = getattr(detail, attr, None)
            if isinstance(val, str) and val.strip():
                return val.strip()

        for rel_attr in ("pd_uom", "gd_uom", "uom_id"):
            rel_obj = getattr(detail, rel_attr, None)
            if rel_obj is not None and not isinstance(rel_obj, str):
                name = getattr(rel_obj, "uom_name", None) or getattr(rel_obj, "u_name", None)
                if name:
                    return str(name).strip()

    if order_detail is not None:
        od_uom = getattr(order_detail, "uom", None)
        if isinstance(od_uom, str) and od_uom.strip():
            return od_uom.strip()

    if product is not None:
        p_uom = getattr(product, "p_uom", None)
        if p_uom is not None:
            name = getattr(p_uom, "uom_name", None) or getattr(p_uom, "u_name", None)
            if name:
                return str(name).strip()

    return ""


def get_currency_map():
    """Return {currency_pk: currency_code_or_name} for export resolution."""
    from configapp.models import TblCurrencyMaster

    mapping = {}
    for curr in TblCurrencyMaster.objects.all():
        label = (
            getattr(curr, "currency_code", None)
            or getattr(curr, "cur_name", None)
            or getattr(curr, "currency_name", None)
            or str(curr.pk)
        )
        mapping[curr.pk] = str(label)
    return mapping


def resolve_currency_label(raw_value, currency_map=None):
    """Resolve a currency FK, code string, or integer PK into a readable currency code."""
    if raw_value is None or raw_value == "":
        return ""
    if hasattr(raw_value, "pk"):
        for attr in ("currency_code", "cur_name", "currency_name"):
            val = getattr(raw_value, attr, None)
            if val:
                return str(val)
        return str(raw_value.pk)

    if currency_map is None:
        currency_map = get_currency_map()

    try:
        key = int(raw_value)
        if key in currency_map:
            return currency_map[key]
    except (TypeError, ValueError):
        pass
    return str(raw_value)


def resolve_user_label(user_obj, user_map=None):
    """Resolve a User object or ID to display name, full name, or username."""
    if user_obj is None:
        return ""
    if user_map is not None:
        if user_obj in user_map:
            return user_map[user_obj]
        if hasattr(user_obj, "pk") and user_obj.pk in user_map:
            return user_map[user_obj.pk]
        try:
            val_int = int(user_obj)
            if val_int in user_map:
                return user_map[val_int]
        except (TypeError, ValueError):
            pass
    if not hasattr(user_obj, "pk"):
        return str(user_obj)
    display_name = getattr(user_obj, "display_name", None)
    if display_name and str(display_name).strip():
        return str(display_name).strip()
    full_name = f"{getattr(user_obj, 'first_name', '') or ''} {getattr(user_obj, 'last_name', '') or ''}".strip()
    if full_name:
        return full_name
    return getattr(user_obj, "username", "") or ""


def get_user_label_map(users):
    """
    Build a mapping of user id / user object to display string for bulk lookups.
    """
    from django.contrib.auth import get_user_model
    User = get_user_model()
    mapping = {}
    ids_to_fetch = set()
    for u in users or []:
        if u is None:
            continue
        if hasattr(u, "pk"):
            label = resolve_user_label(u)
            mapping[u.pk] = label
            mapping[u] = label
        else:
            try:
                ids_to_fetch.add(int(u))
            except (TypeError, ValueError):
                pass
    if ids_to_fetch:
        for u in User.objects.filter(pk__in=ids_to_fetch):
            label = resolve_user_label(u)
            mapping[u.pk] = label
            mapping[u] = label
    return mapping


def resolve_approval_label(obj, fallback=None):
    """Resolve consistent human-readable approval status label for exports."""
    if obj is None:
        return ""
    raw_status = getattr(obj, "approvalstatus", None)
    if raw_status and str(raw_status).strip():
        return str(raw_status).strip()
    if fallback:
        return str(fallback)
    flow = getattr(obj, "approvalflow", None)
    if flow is False or flow is None:
        return "Auto Approved"
    return "PENDING"


def get_product_info_map(product_ids):
    """Return {product_pk: (p_code, p_name, uom_name)} for integer product ID lookups."""
    from configapp.models import TblProductMaster

    clean_ids = []
    for pid in product_ids:
        try:
            if pid is not None and str(pid).strip() != "":
                clean_ids.append(int(pid))
        except (TypeError, ValueError):
            continue
    if not clean_ids:
        return {}

    result = {}
    for prod in TblProductMaster.objects.select_related("p_uom").filter(pk__in=set(clean_ids)):
        uom_name = prod.p_uom.uom_name if getattr(prod, "p_uom", None) else ""
        result[prod.pk] = (prod.p_code or "", prod.p_name or "", uom_name or "")
    return result


from .approval_filter_helpers import (
    AUTO_APPROVED_FILTER_VALUES,
    EXPLICIT_APPROVAL_STATUS_VALUES,
    apply_approval_status_filter,
    extract_approval_filter_params,
    is_approval_filter_keyword,
)
