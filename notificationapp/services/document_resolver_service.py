import logging
from decimal import Decimal
from django.apps import apps
from django.contrib.contenttypes.models import ContentType

logger = logging.getLogger(__name__)

# Complete mapping of models to their Auto Generated Code fields and human-readable names
DOCUMENT_CONFIG = [
    # Additional Agency models
    {
        'app': 'agencyapp',
        'model': 'TblEnquiryheader',
        'code_field': 'e_code',
        'doc_type': 'Agency Enquiry',
        'date_field': 'e_date',
        'customer_field': 'e_customer_id',
        'contact_field': 'e_contact_id',
        'sales_person_field': 'e_sales_person',
        'detail_accessor': 'TblEnquiryheaderindetails',
    },
    {
        'app': 'agencyapp',
        'model': 'TblOffersMaster',
        'code_field': 'offer_code',
        'doc_type': 'Agency Supplier Offer',
        'date_field': 'offer_date',
        'supplier_field': 'supplier_id',
        'detail_accessor': 'details',
    },
    {
        'app': 'agencyapp',
        'model': 'TblQuotationheader',
        'code_field': 'q_code',
        'doc_type': 'Agency Customer Offer',
        'date_field': 'q_date',
        'customer_field': 'q_customer_id',
        'detail_accessor': 'TblQuotationheaderinQuotationdetails',
    },
    {
        'app': 'agencyapp',
        'model': 'TblMasterOrder',
        'code_field': 'so_code',
        'doc_type': 'Agency Customer Order',
        'date_field': 'so_order_date',
        'customer_field': 'so_cutomer_id',
        'supplier_field': 'so_supplier_id',
        'detail_accessor': 'agen_trad_po_idFROMTblMasterOrder',
    },
    {
        'app': 'agencyapp',
        'model': 'TblSchedule',
        'code_field': 'sh_code',
        'doc_type': 'Agency Schedule',
        'date_field': 'sh_date',
        'detail_accessor': None,
    },
    {
        'app': 'agencyapp',
        'model': 'TblGeneratedebitnote',
        'code_field': 'dn_code',
        'doc_type': 'Agency Debit Note',
        'date_field': 'dn_date',
        'supplier_field': 'supplier_id',
        'customer_field': 'customer_id',
        'detail_accessor': 'details',
    },
]

AUTO_CODE_FIELDS_PRIORITY = [
    'gi_code', 'd_code', 'otmi_code', 'po_code', 'yep_code', 'it_code',
    'sh_code', 'so_code', 'q_code', 'e_code', 'offer_code', 'otoi_code',
    'dn_code', 'cr_code', 'cn_code', 'reconciliation_no', 'adjustment_no',
    'document_no', 'doc_no', 'c_code', 'code', 'reference_no', 'ref_no',
    'po_no', 'so_no', 'inv_no', 'e_no', 'number'
]

INVALID_CODE_STRINGS = [
    'object (', 'goodsinwardheader', 'despatchheader', 'purchaseorderheader',
    'quotation #', 'schedule store #', 'tbl', '#'
]


def is_valid_auto_code(code_val):
    """Check if the extracted code is a clean auto generated code, not an internal Django object representation."""
    if not code_val:
        return False
    s = str(code_val).strip()
    if not s:
        return False
    lower = s.lower()
    if 'object (' in lower:
        return False
    if 'header store #' in lower or 'header trading #' in lower or 'schedule store #' in lower:
        return False
    # If it is formatted like 'Goodsinwardheader Store #10565', reject it
    if '#' in s and any(k in lower for k in ['goodsinward', 'despatch', 'purchaseorder', 'schedule', 'quotation', 'enquiry', 'tbl']):
        return False
    return True


def find_document_by_code(code: str):
    """
    Search for a document instance using its globally unique Auto Generated Code.
    Returns (model_instance, config_dict, human_readable_type) or (None, None, None).
    """
    if not code:
        return None, None, None
    clean_code = str(code).strip()
    if not clean_code:
        return None, None, None

    for cfg in DOCUMENT_CONFIG:
        try:
            ModelClass = apps.get_model(cfg['app'], cfg['model'])
            if ModelClass:
                kwargs = {cfg['code_field']: clean_code}
                obj = ModelClass.objects.filter(**kwargs).first()
                if obj:
                    return obj, cfg, cfg['doc_type']
        except Exception as e:
            logger.debug(f"find_document_by_code: Error checking {cfg['model']} for {clean_code}: {e}")
            continue

    return None, None, None


def resolve_approval_target(approval_request):
    """
    Safely resolves the target model instance for an ApprovalRequest.
    Handles legacy mismatched ContentType/ObjectId collisions across Store, Trading, and Agency modules.
    """
    target = getattr(approval_request, 'content_object', None)
    if target is not None:
        return target

    obj_id = approval_request.object_id
    if not obj_id:
        return None

    wf_name = (
        getattr(approval_request.workflow, 'workflow_name', '') or ''
    ).lower()

    # Prioritize candidate models based on workflow name
    candidate_cfgs = []
    for cfg in DOCUMENT_CONFIG:
        model_name_lower = cfg['model'].lower()
        doc_type_lower = cfg['doc_type'].lower()
        if any(term in wf_name for term in doc_type_lower.split()):
            candidate_cfgs.insert(0, cfg)
        else:
            candidate_cfgs.append(cfg)

    for cfg in candidate_cfgs:
        try:
            ModelClass = apps.get_model(cfg['app'], cfg['model'])
            if ModelClass:
                obj = ModelClass.objects.filter(id=obj_id).first()
                if obj:
                    # Verify if auto_code exists on this object
                    code = getattr(obj, cfg['code_field'], None)
                    if code and is_valid_auto_code(code):
                        return obj
        except Exception:
            continue

    return None


def extract_document_full_data(target, approval_request=None):
    """
    Extracts complete, normalized document data and line items for any document model across all 12 forms.
    Returns a unified dict with auto_code, header fields, store, customer, supplier, contact, sales person,
    totals, and normalized line items.
    """
    if not target:
        if approval_request:
            return {
                'id': approval_request.object_id,
                'status': getattr(approval_request, 'status', 'PENDING'),
                'document_no': f"REQ-{approval_request.id}",
                'auto_code': f"REQ-{approval_request.id}",
                'items': [],
                'total_items': 0,
            }
        return {}

    details = {'id': getattr(target, 'pk', None)}

    # 1. Resolve Auto Generated Code
    auto_code = None
    matched_field = None
    for f in AUTO_CODE_FIELDS_PRIORITY:
        if hasattr(target, f):
            val = getattr(target, f)
            if is_valid_auto_code(val):
                auto_code = str(val).strip()
                matched_field = f
                details[f] = auto_code
                break

    # Deep scan any attribute ending in _code if not found
    if not auto_code:
        for f in dir(target):
            if (f.endswith('_code') or f.endswith('_no')) and not f.startswith('_'):
                val = getattr(target, f, None)
                if is_valid_auto_code(val):
                    auto_code = str(val).strip()
                    matched_field = f
                    details[f] = auto_code
                    break

    if auto_code:
        display_code = auto_code.split('_DEL_')[0] if '_DEL_' in auto_code else auto_code
        details['document_no'] = display_code
        details['auto_code'] = display_code
        details['document_code'] = display_code
        if matched_field:
            details[matched_field] = display_code
    else:
        fallback_no = f"DOC-{getattr(target, 'pk', '0')}"
        details['document_no'] = fallback_no
        details['auto_code'] = fallback_no
        details['document_code'] = fallback_no

    # 2. Extract Document Dates
    for df in [
        'gi_date', 'd_despatch_date', 'sh_date', 'otmi_invoice_date', 'e_date',
        'po_date', 'q_date', 'it_transfer_date', 'audit_closing_date', 'so_order_date',
        'otoi_invoice_date', 'offer_date', 'dn_date', 'reconciliation_date',
        'adjustment_date', 'created_date', 'created_at', 'date'
    ]:
        if hasattr(target, df):
            v = getattr(target, df)
            if v:
                details['date'] = str(v)
                details['document_date'] = str(v)
                break

    # 3. Extract Initiator / Created By
    for uf in ['created_by', 'gi_received_by', 'auditor_user', 'prepared_by_auditor', 'user', 'author']:
        if hasattr(target, uf):
            v = getattr(target, uf)
            if v:
                details['created_by'] = (
                    getattr(v, 'display_name', None) or
                    (v.get_full_name() if hasattr(v, 'get_full_name') and v.get_full_name() else getattr(v, 'username', str(v)))
                )
                break

    # 4. Extract Status
    for sf in ['status', 'approvalstatus', 'audit_status', 'po_status', 'q_status', 'sh_status']:
        if hasattr(target, sf):
            v = getattr(target, sf)
            if v:
                details['target_status'] = str(v)
                break

    # 5. Extract Store Master Information
    for stf in [
        'gi_store_code', 'gi_transfer_store_code', 'd_store_id', 'sh_store_code',
        'it_transfer_from_store', 'store_id', 'store', 'po_sm_id'
    ]:
        if hasattr(target, stf):
            st = getattr(target, stf)
            if st:
                details['store'] = {
                    'id': getattr(st, 'id', None),
                    'name': getattr(st, 'sm_name', getattr(st, 'name', str(st))),
                    'code': getattr(st, 'sm_code', getattr(st, 'code', '')),
                    'city': getattr(st, 'sm_city', ''),
                    'state': getattr(st, 'sm_state', ''),
                    'location': f"{getattr(st, 'sm_city', '')}, {getattr(st, 'sm_state', '')}".strip(', ')
                }
                break

    # 6. Extract Customer / Client Information
    for cf in [
        'e_customer_id', 'q_customer_id', 'so_customer_id', 'so_cutomer_id',
        'd_customer_id', 'otmi_customer_id', 'otoi_customer_id', 'customer',
        'customer_id'
    ]:
        if hasattr(target, cf):
            c = getattr(target, cf)
            if c:
                details['customer'] = {
                    'id': getattr(c, 'id', None),
                    'name': getattr(c, 'com_name', getattr(c, 'name', str(c))),
                    'code': getattr(c, 'com_code', getattr(c, 'code', '')),
                    'city': getattr(c, 'com_city', getattr(c, 'city', '')),
                    'country': getattr(c, 'com_country', getattr(c, 'country', '')),
                    'email': getattr(c, 'com_email', getattr(c, 'email', '')),
                    'phone': getattr(c, 'com_phone', getattr(c, 'com_mobile', getattr(c, 'phone', ''))),
                }
                break

    # Resolve Customer from linked Order for Schedules (Agency, Store, Trading)
    if 'customer' not in details and hasattr(target, 'sh_order_id') and target.sh_order_id:
        ord_obj = target.sh_order_id
        c = getattr(ord_obj, 'so_cutomer_id', getattr(ord_obj, 'so_customer_id', None))
        if c:
            details['customer'] = {
                'id': getattr(c, 'id', None),
                'name': getattr(c, 'com_name', getattr(c, 'name', str(c))),
                'code': getattr(c, 'com_code', getattr(c, 'code', '')),
                'city': getattr(c, 'com_city', getattr(c, 'city', '')),
                'country': getattr(c, 'com_country', getattr(c, 'country', '')),
                'email': getattr(c, 'com_email', getattr(c, 'email', '')),
                'phone': getattr(c, 'com_phone', getattr(c, 'com_mobile', getattr(c, 'phone', ''))),
            }
        details['order_no'] = getattr(ord_obj, 'so_code', getattr(ord_obj, 'code', str(ord_obj)))

    # 7. Extract Supplier / Vendor Information
    for spf in [
        'po_supplierkey', 'gi_supplier_code', 'supplier_id', 'vendor',
        'supplier', 'so_supplier_id', 'sh_supplier_id'
    ]:
        if hasattr(target, spf):
            s = getattr(target, spf)
            if s:
                details['supplier'] = {
                    'id': getattr(s, 'id', None),
                    'name': getattr(s, 'com_name', getattr(s, 'name', str(s))),
                    'code': getattr(s, 'com_code', getattr(s, 'code', '')),
                    'city': getattr(s, 'com_city', getattr(s, 'city', '')),
                    'country': getattr(s, 'com_country', getattr(s, 'country', '')),
                    'email': getattr(s, 'com_email', getattr(s, 'email', '')),
                    'phone': getattr(s, 'com_phone', getattr(s, 'com_mobile', getattr(s, 'phone', ''))),
                }
                break

    if 'supplier' not in details and hasattr(target, 'sh_order_id') and target.sh_order_id:
        s = getattr(target.sh_order_id, 'so_supplier_id', None)
        if s:
            details['supplier'] = {
                'id': getattr(s, 'id', None),
                'name': getattr(s, 'com_name', getattr(s, 'name', str(s))),
                'code': getattr(s, 'com_code', getattr(s, 'code', '')),
                'city': getattr(s, 'com_city', getattr(s, 'city', '')),
                'country': getattr(s, 'com_country', getattr(s, 'country', '')),
                'email': getattr(s, 'com_email', getattr(s, 'email', '')),
                'phone': getattr(s, 'com_phone', getattr(s, 'com_mobile', getattr(s, 'phone', ''))),
            }

    if 'customer' not in details and 'supplier' in details:
        details['customer'] = details['supplier']

    if 'sales_person' not in details and hasattr(target, 'sh_sales_person') and target.sh_sales_person:
        sp = target.sh_sales_person
        details['sales_person'] = getattr(sp, 'display_name', None) or (sp.get_full_name() if hasattr(sp, 'get_full_name') and sp.get_full_name() else getattr(sp, 'username', str(sp)))

    # 8. Contact Person
    for ctf in ['e_contact_id', 'q_contact_id', 'contact', 'contact_id', 'it_transfer_received_by', 'gi_received_by']:
        if hasattr(target, ctf):
            contact = getattr(target, ctf)
            if contact:
                fn = f"{getattr(contact, 'first_name', '')} {getattr(contact, 'last_name', '')}".strip() or str(contact)
                details['contact'] = {
                    'name': fn,
                    'job_title': getattr(contact, 'job_title', getattr(contact, 'designation', '')),
                    'phone': getattr(contact, 'mobile', getattr(contact, 'phone', '')),
                    'email': getattr(contact, 'email', ''),
                }
                break

    # 9. Sales Person
    for sp in ['e_sales_person', 'q_sales_person', 'so_sales_person_id', 'otmi_sales_person', 'sales_person']:
        if hasattr(target, sp):
            p = getattr(target, sp)
            if p:
                details['sales_person'] = {
                    'name': getattr(p, 'display_name', None) or f"{getattr(p, 'first_name', '')} {getattr(p, 'last_name', '')}".strip() or getattr(p, 'username', str(p)),
                    'email': getattr(p, 'email', ''),
                }
                break

    # 10. Financial Totals & Header Attributes
    for num_fld in [
        'po_total_amount', 'q_total_value', 'otmi_invoice_amount', 'otmi_order_amount',
        'otmi_tax_amount', 'total_closing_stock_value', 'total_variance_value',
        'total_adjustment_value', 'total_increase_qty', 'total_decrease_qty',
        'total_variance_qty', 'otmi_total_meters', 'otmi_total_pcs', 'otmi_total_weight',
        'sh_order_quantity', 'sh_sheduled_quantity'
    ]:
        if hasattr(target, num_fld):
            val = getattr(target, num_fld)
            if val is not None:
                try:
                    details[num_fld] = float(val) if isinstance(val, (int, float, Decimal)) else str(val)
                except Exception:
                    details[num_fld] = str(val)

    if 'po_total_amount' in details:
        details['total_amount'] = details['po_total_amount']
    elif 'q_total_value' in details:
        details['total_amount'] = details['q_total_value']
    elif 'otmi_invoice_amount' in details:
        details['total_amount'] = details['otmi_invoice_amount']

    # Transport & Shipping Info
    for trf in ['forwarder', 'forwarder_url', 'd_mode_of_transport', 'd_vechile_no', 'd_transporter_name', 'd_delivery_from', 'd_delivery_to']:
        if hasattr(target, trf):
            v = getattr(target, trf)
            if v:
                details[trf] = str(v)

    # 11. Extract Line Items
    items = []
    total_qty = 0.0

    # A. Special case: Schedule (Agency, Trading, or Store) - fetch ALL line items sharing Auto Generated Code
    if hasattr(target, 'sh_code') and (hasattr(target, 'sh_order_quantity') or hasattr(target, 'sh_sheduled_quantity')):
        ModelClass = target.__class__
        filter_kwargs = {'sh_code': target.sh_code}
        if hasattr(target, 'deleted'):
            filter_kwargs['deleted'] = False
        schedule_rows = list(ModelClass.objects.filter(**filter_kwargs).select_related('sh_product_id', 'sh_product_id__p_uom').order_by('id'))
        if not schedule_rows:
            schedule_rows = [target]

        for idx, s_row in enumerate(schedule_rows, start=1):
            prod = getattr(s_row, 'sh_product_id', None)
            p_name = getattr(prod, 'p_name', getattr(prod, 'name', str(prod) if prod else f'Scheduled Item #{idx}'))
            p_code = getattr(prod, 'p_code', getattr(prod, 'code', ''))
            p_article = getattr(prod, 'p_article_no', getattr(prod, 'article_no', ''))
            
            uom_obj = getattr(prod, 'p_uom', None)
            uom_str = getattr(uom_obj, 'uom_name', getattr(uom_obj, 'name', str(uom_obj) if uom_obj else 'Kgs.'))
            
            s_qty = float(getattr(s_row, 'sh_sheduled_quantity', 0) or 0)
            o_qty = float(getattr(s_row, 'sh_order_quantity', 0) or 0)
            qty = s_qty if s_qty > 0 else o_qty
            total_qty += qty

            items.append({
                'id': getattr(s_row, 'id', idx),
                'product_id': getattr(prod, 'id', None),
                'product_name': p_name,
                'product_code': p_code or p_article or f"ITM-{idx}",
                'article_no': p_article or '',
                'quantity': f"{qty:g}",
                'uom': uom_str or 'Kgs.',
                'order_quantity': f"{o_qty:g}",
                'scheduled_quantity': f"{s_qty:g}",
                'unit_price': 0.0,
                'total_amount': 0.0,
                'description': getattr(s_row, 'sh_remarks', '') or f"Schedule Delivery Item #{idx}",
            })

    # B. Special case: Store One-Many Invoice linked Despatch
    if not items and hasattr(target, 'otmi_despatch_i_ds'):
        desp = getattr(target, 'otmi_despatch_i_ds', None)
        if desp and hasattr(desp, 'TblMasterProductinTblDespatchdetailsStore'):
            try:
                for dit in desp.TblMasterProductinTblDespatchdetailsStore.all()[:150]:
                    prod = getattr(dit, 'dd_product_id', None)
                    p_name = getattr(prod, 'p_name', getattr(prod, 'name', str(prod) if prod else ''))
                    p_code = getattr(prod, 'p_code', getattr(prod, 'code', ''))
                    p_article = getattr(prod, 'p_article_no', getattr(prod, 'article_no', ''))
                    q_val = float(getattr(dit, 'dd_despatch_quantity', getattr(dit, 'dd_order_quantity', 0)) or 0)
                    total_qty += q_val
                    items.append({
                        'id': getattr(dit, 'id', len(items) + 1),
                        'product_id': getattr(prod, 'id', None),
                        'product_name': p_name,
                        'product_code': p_code or p_article or f"ITM-{len(items)+1}",
                        'article_no': p_article,
                        'quantity': f"{q_val:g}",
                        'uom': str(getattr(dit, 'dd_uom', 'Pcs')),
                        'unit_price': 0.0,
                        'total_amount': 0.0,
                        'description': getattr(dit, 'dd_order_code', '') or '',
                    })
            except Exception as e:
                logger.debug(f"Error fetching one-many invoice items: {e}")

    # C. General related line item managers
    if not items:
        for rel in target._meta.get_fields():
            if rel.is_relation and (rel.one_to_many or rel.many_to_many):
                accessor = getattr(rel, 'get_accessor_name', lambda: getattr(rel, 'name', None))()
                if accessor and hasattr(target, accessor):
                    # Check for all possible detail manager patterns
                    if any(k in accessor.lower() for k in [
                        'detail', 'item', 'line', 'product', 'yep_details',
                        'agen_trad_po_idfrom', 'tbloffersmasterdetails'
                    ]):
                        mgr = getattr(target, accessor)
                        try:
                            for it in mgr.all()[:150]:
                                prod = (
                                    getattr(it, 'product_id', None) or
                                    getattr(it, 'product', None) or
                                    getattr(it, 'ed_product_id', None) or
                                    getattr(it, 'qd_product_id', None) or
                                    getattr(it, 'p_product_id', None) or
                                    getattr(it, 'dd_product_id', None) or
                                    getattr(it, 'gi_product_id', None) or
                                    getattr(it, 'it_product_id', None)
                                )
                                p_name = getattr(prod, 'p_name', getattr(prod, 'name', str(prod) if prod else ''))
                                p_code = getattr(prod, 'p_code', getattr(prod, 'code', ''))
                                p_article = getattr(prod, 'p_article_no', getattr(prod, 'article_no', ''))

                                uom_obj = getattr(it, 'uom_id', None) or getattr(it, 'uom', None) or getattr(it, 'gi_uom', None) or getattr(it, 'dd_uom', None) or getattr(it, 'qd_uom', None) or getattr(it, 'it_uom', None)
                                uom_str = getattr(uom_obj, 'uom_name', None) or getattr(uom_obj, 'name', None) or str(uom_obj or 'Pcs')

                                qty_raw = (
                                    getattr(it, 'quantity', None) or
                                    getattr(it, 'qty', None) or
                                    getattr(it, 'ed_quantity', None) or
                                    getattr(it, 'qd_quantity', None) or
                                    getattr(it, 'gi_received_qty', None) or
                                    getattr(it, 'dd_despatch_quantity', None) or
                                    getattr(it, 'dd_order_quantity', None) or
                                    getattr(it, 'it_transfer_qty', None) or
                                    getattr(it, 'closing_stock_qty', None) or
                                    getattr(it, 'difference_qty', None) or
                                    getattr(it, 'variance_qty', None) or
                                    0
                                )

                                rate_raw = (
                                    getattr(it, 'rate', None) or
                                    getattr(it, 'price', None) or
                                    getattr(it, 'selling_price', None) or
                                    getattr(it, 'unit_price', None) or
                                    getattr(it, 'qd_unit_price', None) or
                                    getattr(it, 'unit_cost', None) or
                                    getattr(it, 'cost', 0)
                                )

                                amt_raw = (
                                    getattr(it, 'amount', None) or
                                    getattr(it, 'total_amount', None) or
                                    getattr(it, 'qd_amount', None) or
                                    getattr(it, 'line_total', None) or
                                    getattr(it, 'variance_value', None) or
                                    getattr(it, 'adjustment_value', None)
                                )

                                desc = (
                                    getattr(it, 'description', '') or
                                    getattr(it, 'ed_description', '') or
                                    getattr(it, 'qd_description', '') or
                                    getattr(it, 'order_description', '') or
                                    getattr(it, 'item_remarks', '') or
                                    getattr(it, 'remarks', '') or
                                    getattr(it, 'it_remarks', '') or
                                    ''
                                )

                                try:
                                    qty_f = float(qty_raw or 0)
                                except Exception:
                                    qty_f = 0.0

                                try:
                                    rate_f = float(rate_raw or 0)
                                except Exception:
                                    rate_f = 0.0

                                if amt_raw is not None:
                                    try:
                                        amt_f = float(amt_raw)
                                    except Exception:
                                        amt_f = qty_f * rate_f
                                else:
                                    amt_f = qty_f * rate_f

                                total_qty += abs(qty_f)

                                item_dict = {
                                    'id': getattr(it, 'id', len(items) + 1),
                                    'product_id': getattr(prod, 'id', None),
                                    'product_name': p_name or f"Item #{len(items)+1}",
                                    'product_code': p_code or p_article or f"ITM-{len(items)+1}",
                                    'article_no': p_article or '',
                                    'quantity': f"{qty_f:g}",
                                    'uom': uom_str,
                                    'unit_price': rate_f,
                                    'total_amount': amt_f,
                                    'description': str(desc),
                                }

                                # Add specialized audit/adjustment fields if present
                                for extra_f in ['system_stock', 'physical_count', 'variance_qty', 'variance_percent', 'unit_cost', 'variance_value', 'opening_stock_qty', 'closing_stock_qty']:
                                    if hasattr(it, extra_f):
                                        val = getattr(it, extra_f)
                                        if val is not None:
                                            try:
                                                item_dict[extra_f] = float(val)
                                            except Exception:
                                                item_dict[extra_f] = str(val)

                                items.append(item_dict)

                            if items:
                                break
                        except Exception as e:
                            logger.debug(f"Error extracting items from {accessor}: {e}")

    details['items'] = items
    details['total_items'] = len(items)
    details['total_quantity'] = f"{total_qty:g}"

    return details


def filter_approval_requests_by_search(qs, search_term):
    """
    Filters ApprovalRequest queryset across:
    1. Workflow Name (e.g. "Store Customer Order", "Agency Schedule")
    2. Document Auto Generated Code across all registered models (e.g. "ORD2021030", "GIW000006", "DES2021006", "QTN000021")
    3. Initiator / Creator / Approver user details (e.g. "Admin", "Kavitha")
    4. Status (e.g. "PENDING", "APPROVED", "REJECTED")
    5. Approval Request ID or Target Object ID
    """
    if not search_term:
        return qs
    search_term = str(search_term).strip()
    if not search_term:
        return qs

    from django.db.models import Q
    from django.contrib.contenttypes.models import ContentType
    from django.apps import apps

    q_filter = (
        Q(workflow__workflow_name__icontains=search_term) |
        Q(workflow__recipients__user__username__icontains=search_term) |
        Q(workflow__recipients__user__first_name__icontains=search_term) |
        Q(workflow__recipients__user__last_name__icontains=search_term) |
        Q(workflow__recipients__user__email__icontains=search_term) |
        Q(status__iexact=search_term)
    )

    if search_term.isdigit():
        q_filter |= Q(id=int(search_term)) | Q(object_id=int(search_term))

    ct_q = Q()
    for cfg in DOCUMENT_CONFIG:
        app_label = cfg['app']
        model_name = cfg['model']
        code_field = cfg.get('code_field')
        if not code_field:
            continue
        try:
            model_cls = apps.get_model(app_label, model_name)
            sub_q = Q(**{f'{code_field}__icontains': search_term})

            field_names = [f.name for f in model_cls._meta.fields]
            if 'created_by' in field_names:
                sub_q |= (
                    Q(created_by__username__icontains=search_term) |
                    Q(created_by__first_name__icontains=search_term) |
                    Q(created_by__last_name__icontains=search_term)
                )
            elif 'created_user' in field_names:
                sub_q |= Q(created_user__username__icontains=search_term)

            matching_ids = list(model_cls.objects.filter(sub_q).values_list('pk', flat=True)[:100])
            if matching_ids:
                ct = ContentType.objects.get_for_model(model_cls)
                ct_q |= Q(content_type=ct, object_id__in=matching_ids)
        except Exception as e:
            logger.debug(f"Search matching error for {app_label}.{model_name}: {e}")

    return qs.filter(q_filter | ct_q).distinct()

