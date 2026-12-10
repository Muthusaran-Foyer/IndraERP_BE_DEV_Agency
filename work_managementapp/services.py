import datetime
import decimal
from django.forms.models import model_to_dict
from django.db.models.signals import pre_save, post_save, post_delete
from .models import AuditLog
from .middleware import get_current_user, get_current_ip, get_current_request


def serialize_value(val):
    if val is None:
        return None
    if isinstance(val, (datetime.date, datetime.datetime)):
        return val.isoformat()
    if isinstance(val, decimal.Decimal):
        return str(val)
    if hasattr(val, 'pk'):
        return str(val.pk)
    if not isinstance(val, (int, float, bool, dict, list)):
        return str(val)
    return val


IGNORED_AUDIT_FIELDS = {
    'id', 'com_key', 'created_date', 'last_updated_date',
    'created_by', 'last_updated_by', 'deleted_by', 'deleted_date',
    'deleted', 'approvalflow', 'approval_flow'
}

PARENT_HEADER_FIELDS = {
    'ed_pid', 'qd_pid', 'sd_pid', 'pd_pid', 'gd_pid', 'dd_pid', 'td_pid', 'pld_pid', 'sld_id',
    'agen_trad_po_id', 'offer_id', 'reconciliation_header', 'adjustment_header', 'yep_header',
    'history_header', 'enquiry_header', 'quotation_header', 'order_header',
    'pods_pid', 'pods_pdid', 'sd_schedule_id', 'sd_order_detail_id', 'sh_order_detail_id',
    'stock_adjustment_id', 'reconciliation_header_id', 'adjustment_header_id', 'yep_header_id',
    'supplier_key', 'po_order_reference', 'sh_order_id', 'so_quotation_id', 'q_enquiry_id',
    'q_catalog_id', 'otoi_shipment_id', 'pl_order_no', 'order_id', 'shipment_id',
    'store_enquiry_id', 'store_customer_offer_id', 'agency_enquiry_id',
    'agency_customer_offer_id', 'trading_enquiry_id', 'trading_customer_offer_id'
}


def resolve_relation_repr(rel_obj):
    if not rel_obj:
        return None
    # 1. Product Master
    if hasattr(rel_obj, 'p_code') or hasattr(rel_obj, 'p_article_no') or hasattr(rel_obj, 'p_name'):
        code = getattr(rel_obj, 'p_article_no', '') or getattr(rel_obj, 'p_code', '') or ''
        name = getattr(rel_obj, 'p_name', '') or ''
        if code and name:
            return f"{code} - {name}"
        return name or code or str(rel_obj)
    # 2. Company
    if hasattr(rel_obj, 'com_name') or hasattr(rel_obj, 'com_displayname'):
        return getattr(rel_obj, 'com_name', None) or getattr(rel_obj, 'com_displayname', None) or str(rel_obj)
    # 3. User
    if hasattr(rel_obj, 'username'):
        full_name = getattr(rel_obj, 'get_full_name', lambda: '')()
        return full_name if full_name else getattr(rel_obj, 'username', str(rel_obj))
    # 4. Contact
    if hasattr(rel_obj, 'first_name') and hasattr(rel_obj, 'last_name'):
        fn = getattr(rel_obj, 'first_name', '') or ''
        ln = getattr(rel_obj, 'last_name', '') or ''
        full = f"{fn} {ln}".strip()
        if full and full != '-':
            return full
    # 5. UOM
    if hasattr(rel_obj, 'uom_name'):
        return getattr(rel_obj, 'uom_name', None) or str(rel_obj)
    # 6. Store Master
    if hasattr(rel_obj, 'store_name'):
        return getattr(rel_obj, 'store_name', None) or str(rel_obj)
    # 7. Category / Group
    if hasattr(rel_obj, 'cat_name'):
        return getattr(rel_obj, 'cat_name', None) or str(rel_obj)
    if hasattr(rel_obj, 'pg_name'):
        return getattr(rel_obj, 'pg_name', None) or str(rel_obj)
    # 8. Codes on headers (Enquiry, Offer, Order, Schedule, etc.)
    for code_attr in ['e_code', 'q_code', 'so_code', 'sh_code', 's_code', 'pl_code', 'po_code', 'inv_code', 'code']:
        if hasattr(rel_obj, code_attr):
            val = getattr(rel_obj, code_attr)
            if val:
                return str(val)
    return str(rel_obj)


_PRODUCT_CACHE = {}
_COMPANY_CACHE = {}
_CONTACT_CACHE = {}
_USER_CACHE = {}
_STORE_CACHE = {}
_UOM_CACHE = {}
_PAYMENT_TERMS_CACHE = {}
_CURRENCY_CACHE = {}
_MODEL_BOOL_FIELDS_CACHE = {}


def _is_bool_like_value(val):
    if isinstance(val, bool):
        return True
    if isinstance(val, str) and val.strip().lower() in ('true', 'false'):
        return True
    return False


def _is_empty_audit_value(val):
    return val is None or val == '' or val == 'None' or val == 'null'


def _get_model_boolean_fields(module_name, model_name):
    if not module_name or not model_name:
        return set()
    cache_key = (str(module_name), str(model_name))
    if cache_key in _MODEL_BOOL_FIELDS_CACHE:
        return _MODEL_BOOL_FIELDS_CACHE[cache_key]
    bool_fields = set()
    try:
        from django.apps import apps
        model_cls = apps.get_model(str(module_name), str(model_name))
        if model_cls is not None:
            for field in model_cls._meta.fields:
                if field.get_internal_type() in ('BooleanField', 'NullBooleanField'):
                    bool_fields.add(field.name.lower())
    except Exception:
        pass
    _MODEL_BOOL_FIELDS_CACHE[cache_key] = bool_fields
    return bool_fields


def _is_ignored_or_boolean_audit_entry(key_name, old_val=None, new_val=None, model_bool_fields=None):
    k_lower = str(key_name).lower()
    if (
        k_lower in IGNORED_AUDIT_FIELDS
        or k_lower in PARENT_HEADER_FIELDS
        or k_lower == 'id'
        or k_lower == 'deleted'
        or 'approvalflow' in k_lower
        or 'approval_flow' in k_lower
        or k_lower.endswith('_pid')
        or k_lower.endswith('_header')
        or k_lower.endswith('_header_id')
        or k_lower.endswith('_key')
        or k_lower.startswith('deleted_')
        or (model_bool_fields and k_lower in model_bool_fields)
    ):
        return True

    if isinstance(old_val, bool) or isinstance(new_val, bool):
        return True

    if _is_bool_like_value(old_val) and (_is_empty_audit_value(new_val) or _is_bool_like_value(new_val)):
        return True
    if _is_bool_like_value(new_val) and (_is_empty_audit_value(old_val) or _is_bool_like_value(old_val)):
        return True

    return False


def sanitize_and_resolve_changes(changes, module_name=None, model_name=None):
    """
    Sanitizes raw audit log changes by:
    - Strictly stripping internal database primary keys ('id', 'ed_id', 'eh_id', etc.)
    - Strictly stripping internal foreign key headers ('ed_pid', 'qd_pid', etc.)
    - Strictly stripping approvalflow, deleted, and all boolean fields
    - Intelligently converting raw surrogate integer IDs (products, companies, users, contacts)
      into human-readable business strings.
    """
    if not changes or not isinstance(changes, dict):
        return {}

    model_bool_fields = _get_model_boolean_fields(module_name, model_name)
    sanitized = {}
    for k, val in changes.items():
        if isinstance(val, (list, tuple)) and len(val) == 2:
            old_val = val[0]
            new_val = val[1]
        elif isinstance(val, dict):
            old_val = val.get('old')
            new_val = val.get('new')
        else:
            old_val = None
            new_val = val

        if _is_ignored_or_boolean_audit_entry(k, old_val, new_val, model_bool_fields):
            continue

        def resolve_val(v, key_name):
            if v is None or v == '' or v == 'None' or v == 'null' or isinstance(v, bool):
                return v
            if isinstance(v, dict):
                return v.get('com_name') or v.get('p_name') or v.get('name') or v.get('username') or str(v)
            v_str = str(v).strip()
            k_norm = key_name.lower()
            # If it's a numeric ID that needs FK resolution
            if v_str.isdigit() or (isinstance(v, (int, float)) and int(v) == v):
                numeric_id = int(v)
                # 1. Product
                if 'product' in k_norm:
                    if numeric_id in _PRODUCT_CACHE:
                        return _PRODUCT_CACHE[numeric_id]
                    try:
                        from configapp.models import TblProductMaster
                        prod = TblProductMaster.objects.filter(pk=numeric_id).first()
                        if prod:
                            p_repr = f"{prod.p_article_no or prod.p_code} - {prod.p_name}" if (prod.p_article_no or prod.p_code) and prod.p_name else (prod.p_name or prod.p_article_no or prod.p_code)
                            _PRODUCT_CACHE[numeric_id] = p_repr
                            return p_repr
                    except Exception:
                        pass
                # 2. Customer / Supplier Company
                elif 'customer' in k_norm or 'supplier' in k_norm or 'company' in k_norm:
                    if numeric_id in _COMPANY_CACHE:
                        return _COMPANY_CACHE[numeric_id]
                    try:
                        from configapp.models import TblMasterCompanydetails
                        comp = TblMasterCompanydetails.objects.filter(pk=numeric_id).first()
                        if comp:
                            c_repr = comp.com_name or comp.com_displayname or str(comp)
                            _COMPANY_CACHE[numeric_id] = c_repr
                            return c_repr
                    except Exception:
                        pass
                # 3. Contact Person
                elif 'contact' in k_norm:
                    if numeric_id in _CONTACT_CACHE:
                        return _CONTACT_CACHE[numeric_id]
                    try:
                        from configapp.models import TblMasterCompanycontacts
                        cnt = TblMasterCompanycontacts.objects.filter(pk=numeric_id).first()
                        if cnt:
                            fn = (cnt.first_name or '').strip()
                            ln = (cnt.last_name or '').strip()
                            full = f"{fn} {ln}".strip() if fn != '-' else ln
                            cnt_repr = full or cnt.display_name or str(cnt)
                            _CONTACT_CACHE[numeric_id] = cnt_repr
                            return cnt_repr
                    except Exception:
                        pass
                # 4. User / Sales Person
                elif 'sales_person' in k_norm or 'user' in k_norm or 'approved_by' in k_norm or 'created_by' in k_norm:
                    if numeric_id in _USER_CACHE:
                        return _USER_CACHE[numeric_id]
                    try:
                        from django.contrib.auth import get_user_model
                        User = get_user_model()
                        usr = User.objects.filter(pk=numeric_id).first()
                        if usr:
                            u_repr = usr.get_full_name() or usr.username
                            _USER_CACHE[numeric_id] = u_repr
                            return u_repr
                    except Exception:
                        pass
                # 5. Store Location
                elif 'store' in k_norm:
                    if numeric_id in _STORE_CACHE:
                        return _STORE_CACHE[numeric_id]
                    try:
                        from configapp.models import TblStoremaster
                        sm = TblStoremaster.objects.filter(pk=numeric_id).first()
                        if sm:
                            sm_repr = sm.sm_name or sm.sm_code or str(sm)
                            _STORE_CACHE[numeric_id] = sm_repr
                            return sm_repr
                    except Exception:
                        pass
                # 6. UOM
                elif 'uom' in k_norm:
                    if numeric_id in _UOM_CACHE:
                        return _UOM_CACHE[numeric_id]
                    try:
                        from configapp.models import TblMasterUom
                        u = TblMasterUom.objects.filter(pk=numeric_id).first()
                        if u:
                            u_repr = u.uom_name or str(u)
                            _UOM_CACHE[numeric_id] = u_repr
                            return u_repr
                    except Exception:
                        pass
                # 7. Payment Terms
                elif 'payment_term' in k_norm:
                    if numeric_id in _PAYMENT_TERMS_CACHE:
                        return _PAYMENT_TERMS_CACHE[numeric_id]
                    try:
                        from configapp.models import TblPaymentTerms
                        pt = TblPaymentTerms.objects.filter(pk=numeric_id).first()
                        if pt:
                            pt_repr = pt.pt_name or pt.pt_code or str(pt)
                            _PAYMENT_TERMS_CACHE[numeric_id] = pt_repr
                            return pt_repr
                    except Exception:
                        pass
                # 8. Currency
                elif 'currency' in k_norm:
                    if numeric_id in _CURRENCY_CACHE:
                        return _CURRENCY_CACHE[numeric_id]
                    try:
                        from configapp.models import TblCurrencyMaster
                        cur = TblCurrencyMaster.objects.filter(pk=numeric_id).first()
                        if cur:
                            cur_repr = cur.currency_code or cur.currency_name or str(cur)
                            _CURRENCY_CACHE[numeric_id] = cur_repr
                            return cur_repr
                    except Exception:
                        pass
            return v

        resolved_old = resolve_val(old_val, k)
        resolved_new = resolve_val(new_val, k)
        sanitized[k] = {"old": resolved_old, "new": resolved_new}

    return sanitized


def intelligent_model_to_dict(instance):
    """
    Extracts a dictionary of field values from a model instance for audit logging:
    - Resolves ForeignKey relationships to human-readable strings.
    - Excludes internal surrogate primary keys ('id') and parent header links ('ed_pid', etc.).
    - Excludes internal metadata ('com_key', timestamps).
    """
    data = {}
    if not instance:
        return data

    for field in instance._meta.fields:
        field_name = field.name
        fname_lower = field_name.lower()
        internal_type = getattr(field, 'get_internal_type', lambda: '')()
        if (
            fname_lower in IGNORED_AUDIT_FIELDS
            or fname_lower in PARENT_HEADER_FIELDS
            or 'approvalflow' in fname_lower
            or 'approval_flow' in fname_lower
            or fname_lower.endswith('_pid')
            or fname_lower.endswith('_header')
            or fname_lower.endswith('_header_id')
            or internal_type in ('BooleanField', 'NullBooleanField')
        ):
            continue

        if field.is_relation and field.many_to_one:
            try:
                rel_obj = getattr(instance, field_name, None)
                if rel_obj:
                    data[field_name] = resolve_relation_repr(rel_obj)
                else:
                    data[field_name] = None
            except Exception:
                data[field_name] = serialize_value(getattr(instance, f"{field_name}_id", None))
        else:
            val = getattr(instance, field_name, None)
            if isinstance(val, bool):
                continue
            data[field_name] = serialize_value(val)

    return data


def generate_intelligent_description(action, instance, changes):
    """
    Generates a clear, human-readable, intelligent description of model changes.
    """
    model_name = instance.__class__.__name__
    obj_repr = str(instance)[:100]

    friendly_name = model_name
    m_lower = model_name.lower()
    if 'enquirydetail' in m_lower:
        friendly_name = 'Enquiry Item'
    elif 'enquiryheader' in m_lower:
        friendly_name = 'Enquiry'
    elif 'quotationdetail' in m_lower or 'offerdetail' in m_lower:
        friendly_name = 'Quotation Item'
    elif 'quotationheader' in m_lower or 'offerheader' in m_lower or 'offersmaster' in m_lower:
        friendly_name = 'Quotation / Offer'
    elif 'purchaseorderdetail' in m_lower or 'podetail' in m_lower:
        friendly_name = 'PO Item'
    elif 'purchaseorderheader' in m_lower or 'poheader' in m_lower:
        friendly_name = 'Purchase Order'
    elif 'orderdetail' in m_lower:
        friendly_name = 'Order Item'
    elif 'masterorder' in m_lower:
        friendly_name = 'Order'
    elif 'packinglistdetail' in m_lower:
        friendly_name = 'Packing List Item'
    elif 'packinglist' in m_lower:
        friendly_name = 'Packing List'
    elif 'goodsinwarddetail' in m_lower:
        friendly_name = 'Goods Inward Item'
    elif 'goodsinwardheader' in m_lower:
        friendly_name = 'Goods Inward'
    elif 'despatchdetail' in m_lower:
        friendly_name = 'Despatch Item'
    elif 'despatchheader' in m_lower:
        friendly_name = 'Despatch'
    elif 'shipmentdetail' in m_lower:
        friendly_name = 'Shipment Item'
    elif 'shipmentheader' in m_lower:
        friendly_name = 'Shipment'

    if action == 'CREATE':
        if 'detail' in m_lower:
            prod = None
            for pk_name in ['ed_product_id', 'qd_product_id', 'sod_product_id', 'pod_product_id', 'gd_product_id', 'dd_product_id', 'td_product_id', 'product_id', 'sld_product_id']:
                if pk_name in changes:
                    prod = changes[pk_name].get('new')
                    break
            qty = None
            for q_name in ['ed_quantity', 'qd_quantity', 'sod_quantity', 'pod_quantity', 'gd_quantity', 'dd_quantity', 'td_quantity', 'quantity', 'system_stock', 'physical_count']:
                if q_name in changes:
                    qty = changes[q_name].get('new')
                    break
            if prod:
                qty_str = f" (Qty: {qty})" if qty else ""
                return f"Added Item '{prod}'{qty_str}"
        return f"Created {friendly_name}"
    elif action == 'DELETE':
        return f"Removed {friendly_name}"
    elif action == 'SOFT_DELETE':
        return f"Cancelled / Deleted {friendly_name}"
    elif action == 'UPDATE':
        if not changes:
            return f"Updated {friendly_name}"

        diff_snippets = []
        for field, diff in changes.items():
            field_display = field.replace('_', ' ').replace('ed ', '').replace('qd ', '').replace('e ', '').strip().title()
            old_val = diff.get('old')
            new_val = diff.get('new')
            diff_snippets.append(f"{field_display}: '{old_val}' → '{new_val}'")

        if len(diff_snippets) == 1:
            return f"Updated {diff_snippets[0]}"
        else:
            first_two = ", ".join(diff_snippets[:2])
            remaining = len(diff_snippets) - 2
            if remaining > 0:
                first_two += f" and {remaining} other field(s)"
            return f"Updated: {first_two}"

    return f"{action.title()}d {friendly_name}"


def get_object_repr(instance):
    """
    Returns a human-readable representation of the instance.
    For detail records, tries to find the parent header's autogenerated code.
    """
    model_name = instance.__class__.__name__.lower()
    
    if 'detail' in model_name:
        # 1. Custom lookup for sd_pid field (DecimalField representing TblShipmentHeader PK)
        if hasattr(instance, 'sd_pid') and instance.sd_pid:
            try:
                from django.apps import apps
                app_label = instance._meta.app_label
                for model in apps.get_app_config(app_label).get_models():
                    if model.__name__.startswith('TblShipmentHeader'):
                        header_instance = model.objects.filter(pk=instance.sd_pid).first()
                        if header_instance and hasattr(header_instance, 's_code'):
                            val = getattr(header_instance, 's_code')
                            if val:
                                return str(val)
            except Exception:
                pass

        # 2. Inspect ForeignKey fields
        fk_fields = []
        for field in instance._meta.fields:
            if field.is_relation and field.many_to_one:
                fk_fields.append(field.name)

        if fk_fields:
            def get_fk_priority(name):
                name_lower = name.lower()
                if name_lower.endswith('pid'):
                    return 0
                if 'header' in name_lower:
                    return 1
                if 'order' in name_lower or 'po' in name_lower:
                    return 2
                if 'offer' in name_lower:
                    return 3
                if 'shipment' in name_lower:
                    return 4
                if 'schedule' in name_lower:
                    return 5
                if 'despatch' in name_lower:
                    return 6
                if 'gi' in name_lower or 'scn' in name_lower or 'spl' in name_lower or 'it' in name_lower:
                    return 7
                if name_lower.endswith('id') and name_lower != 'id':
                    return 8
                return 9

            fk_fields.sort(key=get_fk_priority)

            for fk_field in fk_fields:
                try:
                    parent_instance = getattr(instance, fk_field)
                    if parent_instance:
                        for code_field in [
                            'e_code', 'q_code', 'so_code', 'offer_code', 'offer_no', 
                            'sh_code', 's_code', 'pl_code', 'gi_code', 'scn_code', 
                            'it_code', 'spl_code', 'dn_code', 'cr_code', 'code', 'task_number'
                        ]:
                            if hasattr(parent_instance, code_field):
                                val = getattr(parent_instance, code_field)
                                if val:
                                    return str(val)
                except Exception:
                    pass

    # For header records, check autogenerated code fields directly
    for code_field in [
        'offer_code', 'offer_no', 'e_code', 'q_code', 'so_code', 
        'sh_code', 's_code', 'rfq_code', 'po_code', 'pl_code', 'gi_code', 'scn_code', 
        'it_code', 'spl_code', 'dn_code', 'cr_code', 'code', 'task_number'
    ]:
        if hasattr(instance, code_field):
            val = getattr(instance, code_field)
            if val:
                return str(val)

    return str(instance)


class AuditLogService:
    @staticmethod
    def create_log(action, instance, changes=None, user=None, user_ip=None, description=None):
        try:
            user = user or get_current_user()
            user_ip = user_ip or get_current_ip()

            model_name = instance.__class__.__name__
            module_name = instance.__class__._meta.app_label

            object_id = str(instance.pk) if instance.pk else ""
            object_repr = get_object_repr(instance)[:255]

            if not description:
                description = generate_intelligent_description(action, instance, changes)

            return AuditLog.objects.create(
                action=action,
                module_name=module_name,
                model_name=model_name,
                object_id=object_id,
                object_repr=object_repr,
                changes=changes,
                description=description,
                user=user,
                user_ip=user_ip,
            )
        except Exception as e:
            import logging
            logger = logging.getLogger(__name__)
            logger.error(f"Error creating audit log for {instance}: {e}")
            return None


def audit_pre_save(sender, instance, **kwargs):
    if instance.pk:
        try:
            old_obj = sender.objects.filter(pk=instance.pk).first()
            if old_obj:
                instance._audit_old_dict = intelligent_model_to_dict(old_obj)
                if hasattr(old_obj, 'deleted'):
                    instance._audit_old_deleted = bool(getattr(old_obj, 'deleted', False))
        except Exception:
            instance._audit_old_dict = None


def extract_all_keys_recursive(data, keys_set=None):
    if keys_set is None:
        keys_set = set()
    if isinstance(data, dict):
        for k, v in data.items():
            keys_set.add(k)
            extract_all_keys_recursive(v, keys_set)
    elif isinstance(data, list):
        for item in data:
            extract_all_keys_recursive(item, keys_set)
    return keys_set


def audit_post_save(sender, instance, created, **kwargs):
    try:
        user = get_current_user()
        user_ip = get_current_ip()

        if created:
            new_dict = intelligent_model_to_dict(instance)
            changes = {k: {"old": None, "new": serialize_value(v)} for k, v in new_dict.items() if v is not None}
            description = generate_intelligent_description('CREATE', instance, changes)
            AuditLogService.create_log(
                action='CREATE',
                instance=instance,
                changes=changes,
                user=user,
                user_ip=user_ip,
                description=description
            )
        else:
            old_dict = getattr(instance, '_audit_old_dict', None)
            new_dict = intelligent_model_to_dict(instance)

            # Store ONLY fields that actually changed
            changes = {}
            if old_dict:
                for k, new_v in new_dict.items():
                    old_v = old_dict.get(k)
                    old_s = serialize_value(old_v)
                    new_s = serialize_value(new_v)
                    if old_s != new_s:
                        changes[k] = {"old": old_s, "new": new_s}

            # Only retain fields explicitly modified by the user request, if present
            request = get_current_request()
            if request:
                request_keys = None
                # Check for DRF request payload keys or standard POST data
                data = getattr(request, 'data', None)
                if isinstance(data, (dict, list)):
                    request_keys = extract_all_keys_recursive(data)
                elif hasattr(request, 'POST') and request.POST:
                    request_keys = set(request.POST.keys())

                if request_keys is not None:
                    # Keep only changes where the key was explicitly in the request
                    filtered_changes = {}
                    for k, diff in changes.items():
                        if k in request_keys:
                            filtered_changes[k] = diff
                    changes = filtered_changes

            # Strip any residual ignored/boolean/approvalflow keys while still detecting soft deletion
            is_soft_delete = (
                hasattr(instance, 'deleted')
                and getattr(instance, 'deleted', False) is True
                and getattr(instance, '_audit_old_deleted', False) is False
            )
            changes = {
                k: diff
                for k, diff in changes.items()
                if not _is_ignored_or_boolean_audit_entry(k, diff.get('old'), diff.get('new'))
            }

            action = 'SOFT_DELETE' if is_soft_delete else 'UPDATE'

            if changes or action == 'SOFT_DELETE':
                description = generate_intelligent_description(action, instance, changes)
                AuditLogService.create_log(
                    action=action,
                    instance=instance,
                    changes=changes,
                    user=user,
                    user_ip=user_ip,
                    description=description
                )
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        logger.error(f"Error in audit_post_save for {instance}: {e}")


def audit_post_delete(sender, instance, **kwargs):
    try:
        user = get_current_user()
        user_ip = get_current_ip()
        old_dict = intelligent_model_to_dict(instance)
        changes = {k: {"old": serialize_value(v), "new": None} for k, v in old_dict.items() if v is not None}
        description = generate_intelligent_description('DELETE', instance, changes)

        AuditLogService.create_log(
            action='DELETE',
            instance=instance,
            changes=changes,
            user=user,
            user_ip=user_ip,
            description=description
        )
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        logger.error(f"Error in audit_post_delete for {instance}: {e}")


def register_audit_signals(model_class):
    """
    Registers pre_save, post_save, and post_delete audit signals for a given model.
    """
    pre_save.connect(audit_pre_save, sender=model_class, weak=False)
    post_save.connect(audit_post_save, sender=model_class, weak=False)
    post_delete.connect(audit_post_delete, sender=model_class, weak=False)


def send_task_assignment_notification(task, recipient_user, assigner_user=None, is_reassignment=False):
    """
    Creates an in-app database Notification record and immediately broadcasts
    a real-time WebSocket notification event to the assigned user's channel group.
    """
    if not recipient_user:
        return None

    try:
        from django.utils import timezone
        from notificationapp.models.notification import Notification
        from channels.layers import get_channel_layer
        from asgiref.sync import async_to_sync

        assigner_name = "System"
        if assigner_user:
            assigner_name = (
                getattr(assigner_user, 'display_name', None) or
                f"{getattr(assigner_user, 'first_name', '')} {getattr(assigner_user, 'last_name', '')}".strip() or
                getattr(assigner_user, 'username', 'System')
            )

        action_label = "Task Reassigned" if is_reassignment else "New Task Assigned"
        title = f"{action_label}: {task.task_number}"

        due_date_str = str(task.due_date) if task.due_date else None
        priority_label = task.priority.capitalize() if task.priority else "Medium"

        msg_parts = [f"{assigner_name} assigned you task '{task.title}'"]
        if priority_label:
            msg_parts.append(f"Priority: {priority_label}")
        if due_date_str:
            msg_parts.append(f"Due: {due_date_str}")
        message = ". ".join(msg_parts) + "."

        tenant_id = getattr(recipient_user, 'tenant_id', None) or getattr(task, 'tenant_id', None)

        notification = Notification.objects.create(
            user=recipient_user,
            title=title,
            message=message,
            notification_type='TASK_ASSIGNED',
            tenant_id=tenant_id
        )

        channel_layer = None
        try:
            channel_layer = get_channel_layer()
        except Exception as cle:
            import logging
            logging.getLogger(__name__).warning(f"Could not retrieve channel layer: {cle}")

        if channel_layer:
            group_name = f"user_{recipient_user.id}"
            now_iso = timezone.now().isoformat()
            payload = {
                "type": "send_notification",
                "notification_id": notification.id,
                "id": notification.id,
                "title": notification.title,
                "message": notification.message,
                "notification_type": "TASK_ASSIGNED",
                "created_at": now_iso,
                "is_read": False,
                "data": {
                    "task_id": task.id,
                    "task_number": task.task_number,
                    "title": task.title,
                    "priority": task.priority,
                    "status": task.status,
                    "due_date": due_date_str,
                    "start_date": str(task.start_date) if task.start_date else None,
                    "assigned_by": assigner_name,
                    "assigned_by_id": getattr(assigner_user, 'id', None),
                    "url": f"/task-management/overview/{task.id}"
                }
            }
            async_to_sync(channel_layer.group_send)(group_name, payload)
            import logging
            logging.getLogger(__name__).info(f"Broadcasted TASK_ASSIGNED WebSocket event to group {group_name} for task {task.task_number}")

        return notification
    except Exception as e:
        import logging
        logging.getLogger(__name__).error(f"Failed to send task assignment notification for task {getattr(task, 'id', 'unknown')}: {str(e)}", exc_info=True)
        return None


def send_task_status_notification(task, actor_user, new_status):
    """
    Notifies the assigner or creator when a task status changes (e.g. Completed).
    """
    recipient_user = task.assigned_by or task.created_by
    if not recipient_user or (actor_user and recipient_user.id == getattr(actor_user, 'id', None)):
        return None

    try:
        from django.utils import timezone
        from notificationapp.models.notification import Notification
        from channels.layers import get_channel_layer
        from asgiref.sync import async_to_sync

        actor_name = "User"
        if actor_user:
            actor_name = (
                getattr(actor_user, 'display_name', None) or
                f"{getattr(actor_user, 'first_name', '')} {getattr(actor_user, 'last_name', '')}".strip() or
                getattr(actor_user, 'username', 'User')
            )

        status_display = str(new_status).replace('_', ' ').title()
        title = f"Task Update: {task.task_number}"
        message = f"{actor_name} updated task '{task.title}' status to '{status_display}'."

        tenant_id = getattr(recipient_user, 'tenant_id', None) or getattr(task, 'tenant_id', None)

        notification = Notification.objects.create(
            user=recipient_user,
            title=title,
            message=message,
            notification_type='TASK_STATUS_CHANGED',
            tenant_id=tenant_id
        )

        channel_layer = None
        try:
            channel_layer = get_channel_layer()
        except Exception as cle:
            import logging
            logging.getLogger(__name__).warning(f"Could not retrieve channel layer: {cle}")

        if channel_layer:
            group_name = f"user_{recipient_user.id}"
            now_iso = timezone.now().isoformat()
            payload = {
                "type": "send_notification",
                "notification_id": notification.id,
                "id": notification.id,
                "title": notification.title,
                "message": notification.message,
                "notification_type": "TASK_STATUS_CHANGED",
                "created_at": now_iso,
                "is_read": False,
                "data": {
                    "task_id": task.id,
                    "task_number": task.task_number,
                    "title": task.title,
                    "status": task.status,
                    "updated_by": actor_name,
                    "url": f"/task-management/overview/{task.id}"
                }
            }
            async_to_sync(channel_layer.group_send)(group_name, payload)

        return notification
    except Exception as e:
        import logging
        logging.getLogger(__name__).error(f"Failed to send task status notification: {str(e)}", exc_info=True)
        return None
