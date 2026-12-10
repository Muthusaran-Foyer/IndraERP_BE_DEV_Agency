import logging
from django.db.models import Q

logger = logging.getLogger(__name__)

def get_currency_map():
    """
    Fetches all currencies to map IDs to Names in memory.
    """
    from configapp.models import TblCurrencyMaster
    try:
        return {c.id: c.currency_name or c.currency_code for c in TblCurrencyMaster.objects.all()}
    except Exception as e:
        logger.error(f"Error fetching currency map: {str(e)}")
        return {}

def get_agency_shipments(start_date=None, end_date=None, salesperson_id=None, customer_id=None, supplier_id=None, product_id=None):
    """
    Optimized selector for Agency Shipment Details (S_Type = 1).
    """
    from agencyapp.models import TblShipmentHeader, TblShipmentDetails
    
    # 1. Filter headers
    headers_qs = TblShipmentHeader.objects.filter(Q(deleted=False) | Q(deleted__isnull=True), s_type=1)
    
    if start_date and end_date:
        headers_qs = headers_qs.filter(s_inv_date__date__range=[start_date, end_date])
    elif start_date:
        headers_qs = headers_qs.filter(s_inv_date__date__gte=start_date)
    elif end_date:
        headers_qs = headers_qs.filter(s_inv_date__date__lte=end_date)

    if salesperson_id:
        headers_qs = headers_qs.filter(s_sales_person_id=salesperson_id)
    if customer_id:
        headers_qs = headers_qs.filter(s_cust_sup_id=customer_id)
    if supplier_id:
        headers_qs = headers_qs.filter(s_supplier_id_id=supplier_id)
        
    header_ids = list(headers_qs.values_list('id', flat=True))
    if not header_ids:
        return []
        
    # 2. Filter details
    details_qs = TblShipmentDetails.objects.filter(sd_type=1, sd_pid__in=header_ids)
    if product_id:
        details_qs = details_qs.filter(sd_product_id_id=product_id)
        
    details_qs = details_qs.select_related(
        'sd_product_id',
        'sd_schedule_id',
        'sd_order_detail_id',
        'sd_order_detail_id__agen_trad_po_id',
        'sd_order_detail_id__agen_trad_po_id__so_sales_person_id',
        'sd_order_detail_id__agen_trad_po_id__so_cutomer_id',
        'sd_order_detail_id__agen_trad_po_id__so_supplier_id',
    )
    
    headers_dict = {h.id: h for h in headers_qs.select_related('s_sales_person', 's_cust_sup', 's_supplier_id')}
    currency_map = get_currency_map()
    
    results = []
    seen_headers = set()
    for detail in details_qs:
        header = headers_dict.get(int(detail.sd_pid))
        if not header or header.id in seen_headers:
            continue
        seen_headers.add(header.id)
            
        order_detail = detail.sd_order_detail_id
        order_header = order_detail.agen_trad_po_id if order_detail else None
        
        # Resolve salesperson
        sp_username = "N/A"
        if header.s_sales_person:
            sp_username = header.s_sales_person.username
        elif order_header and order_header.so_sales_person_id:
            sp_username = order_header.so_sales_person_id.username
            
        # Resolve customer
        cust_name = "N/A"
        if header.s_cust_sup:
            cust_name = header.s_cust_sup.com_name
        elif order_header and order_header.so_cutomer_id:
            cust_name = order_header.so_cutomer_id.com_name
            
        # Resolve supplier
        supp_name = "N/A"
        if header.s_supplier_id:
            supp_name = header.s_supplier_id.com_name
        elif order_header and order_header.so_supplier_id:
            supp_name = order_header.so_supplier_id.com_name
            
        # Resolve currency
        curr_id = order_header.so_cus_currency if order_header else None
        currency_name = currency_map.get(int(curr_id)) if curr_id is not None else "N/A"

        # Resolve schedule info
        sch_obj = detail.sd_schedule_id
        sch_id_val = sch_obj.id if sch_obj else (detail.sd_schedule_id_id or "N/A")
        scheduled_date = (
            sch_obj.sh_date.isoformat() if (sch_obj and getattr(sch_obj, 'sh_date', None))
            else (header.s_inv_date.date().isoformat() if header.s_inv_date else None)
        )
        
        comm_pct = float(order_header.so_commision or 0.0) if order_header else 0.0
        inv_amt = float(header.s_inv_amt or 0.0)
        comm_amt = (inv_amt * comm_pct) / 100.0 if comm_pct else 0.0

        results.append({
            "order_type": 1,
            "shipment_code": header.s_code or "N/A",
            "invoice_number": header.s_inv_no or "N/A",
            "invoice_date": header.s_inv_date.date().isoformat() if header.s_inv_date else None,
            "invoice_amount": inv_amt,
            "bl_number": header.s_bl_no or "N/A",
            "bl_date": header.s_bl_date.date().isoformat() if header.s_bl_date else None,
            "etd": header.s_etd.date().isoformat() if header.s_etd else None,
            "eta": header.s_eta.date().isoformat() if header.s_eta else None,
            "scheduled_date": scheduled_date,
            "schedule_id": sch_id_val,
            "customer_po_number": order_header.so_cus_pono if order_header else "N/A",
            "supplier_sc_number": order_header.so_sup_scno if order_header else "N/A",
            "supplier_sc_date": order_header.so_sup_sc_date.date().isoformat() if order_header and order_header.so_sup_sc_date else None,
            "commission": comm_pct,
            "commission_amount": comm_amt,
            "currency": currency_name,
            "customer": cust_name,
            "supplier": supp_name,
            "salesperson": sp_username,
            "product": detail.sd_product_id.p_name if detail.sd_product_id else "N/A",
            "scheduled_quantity": float(detail.sd_scheduled_quantity or 0.0),
            "shipment_quantity": float(detail.sd_quantity or 0.0),
            "order_code": order_header.so_code if order_header else "N/A",
            "order_date": order_header.so_order_date.isoformat() if order_header and order_header.so_order_date else None,
            "gross_weight": float(header.s_gross_weight or 0.0),
            "container_number": header.s_container_no or "N/A",
            "mother_vessel": header.s_mother_vessel or "N/A",
            "feeder_vessel": header.s_fleeder_vessel or "N/A",
            "departure_port": header.s_departure_port or "N/A",
            "arrival_port": header.s_arrival_port or "N/A",
            "balance_amount": float(header.s_bal_amt or 0.0),
        })
    return results
