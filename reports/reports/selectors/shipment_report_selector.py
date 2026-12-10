import logging
from datetime import datetime, date
from django.db.models import Q

logger = logging.getLogger(__name__)

def format_date(dt):
    if not dt:
        return "N/A"
    if isinstance(dt, datetime):
        return dt.strftime('%d-%m-%Y')
    if isinstance(dt, date):
        return dt.strftime('%d-%m-%Y')
    return str(dt)

def calculate_transit_time(etd, eta):
    if not etd or not eta:
        return None
    if isinstance(etd, datetime):
        etd = etd.date()
    if isinstance(eta, datetime):
        eta = eta.date()
    days = (eta - etd).days
    return days if days >= 0 else 0


def get_agency_report_data(start_date=None, end_date=None, salesperson_id=None, salesperson_name=None,
                            customer_id=None, customer_name=None, supplier_id=None, supplier_name=None,
                            product_id=None, product_name=None):
    from agencyapp.models import TblSchedule, TblShipmentHeader, TblShipmentDetails, TblCommissionrecieve
    
    # 1. Filter Schedules by Date Range
    sch_qs = TblSchedule.objects.filter(Q(deleted=False) | Q(deleted__isnull=True))
    if start_date and end_date:
        sch_qs = sch_qs.filter(
            Q(sup_sh_date__date__range=[start_date, end_date]) | 
            Q(sup_sh_date__isnull=True, sh_date__date__range=[start_date, end_date])
        )
    elif start_date:
        sch_qs = sch_qs.filter(
            Q(sup_sh_date__date__gte=start_date) | 
            Q(sup_sh_date__isnull=True, sh_date__date__gte=start_date)
        )
    elif end_date:
        sch_qs = sch_qs.filter(
            Q(sup_sh_date__date__lte=end_date) | 
            Q(sup_sh_date__isnull=True, sh_date__date__lte=end_date)
        )
        
    if salesperson_id:
        sch_qs = sch_qs.filter(sh_sales_person_id=salesperson_id)
    elif salesperson_name:
        sch_qs = sch_qs.filter(sh_sales_person__username__icontains=salesperson_name)
        
    if customer_id:
        sch_qs = sch_qs.filter(sh_order_id__so_cutomer_id_id=customer_id)
    elif customer_name:
        sch_qs = sch_qs.filter(sh_order_id__so_cutomer_id__com_name__icontains=customer_name)
        
    if supplier_id:
        sch_qs = sch_qs.filter(sh_supplier_id_id=supplier_id)
    elif supplier_name:
        sch_qs = sch_qs.filter(sh_supplier_id__com_name__icontains=supplier_name)
        
    if product_id:
        sch_qs = sch_qs.filter(sh_product_id_id=product_id)
    elif product_name:
        sch_qs = sch_qs.filter(sh_product_id__p_name__icontains=product_name)
        
    schedules = list(sch_qs.select_related(
        'sh_order_id',
        'sh_order_id__so_sales_person_id',
        'sh_order_id__so_cutomer_id',
        'sh_order_id__so_supplier_id',
        'sh_order_detail_id',
        'sh_product_id',
        'sh_supplier_id',
        'sh_sales_person'
    ))
    
    if not schedules:
        return []
        
    sch_ids = [s.id for s in schedules]
    
    details_qs = TblShipmentDetails.objects.filter(
        sd_schedule_id_id__in=sch_ids,
        sd_type=1
    ).select_related('sd_product_id')
    
    detail_map = {}
    header_ids = set()
    for d in details_qs:
        detail_map[d.sd_schedule_id_id] = d
        if d.sd_pid:
            try:
                header_ids.add(int(d.sd_pid))
            except (ValueError, TypeError):
                pass
                
    headers_dict = {}
    if header_ids:
        headers_dict = {
            h.id: h for h in TblShipmentHeader.objects.filter(id__in=header_ids, s_type=1).select_related(
                's_sales_person', 's_cust_sup', 's_supplier_id', 'forwarder'
            )
        }
        
    comm_map = {}
    if header_ids:
        comm_records = TblCommissionrecieve.objects.filter(
            cr_shipment_id_id__in=header_ids,
            deleted=False
        ).values('cr_shipment_id_id', 'cr_date')
        for cr in comm_records:
            comm_map[cr['cr_shipment_id_id']] = cr['cr_date']
            
    results = []
    for sch in schedules:
        order_header = sch.sh_order_id
        order_detail = sch.sh_order_detail_id
        
        sub_po = None
        if order_header and order_header.so_cus_pono:
            sub_po = order_header.so_cus_pono
        elif order_detail and order_detail.agen_trad_po:
            sub_po = order_detail.agen_trad_po
        if not sub_po:
            sub_po = "YET TO REC"
            
        ertex_etd = sch.sup_sh_date or sch.sh_date
        
        detail = detail_map.get(sch.id)
        header = headers_dict.get(int(detail.sd_pid)) if (detail and detail.sd_pid) else None
        
        if header:
            inv_no = header.s_inv_no or "N/A"
            inv_date = format_date(header.s_inv_date)
            etd = format_date(header.s_etd)
            eta = format_date(header.s_eta)
            transit_time = calculate_transit_time(header.s_etd, header.s_eta)
            container_no = header.s_container_no or "N/A"
            
            liner = "N/A"
            if header.forwarder and getattr(header.forwarder, 'name', None):
                liner = header.forwarder.name
            elif header.s_mother_vessel:
                liner = header.s_mother_vessel
                
            doc_status = "all done" if header.doc_status else "docs pending"
            pay_date = format_date(comm_map.get(header.id))
            pay_status = "RECEIVED" if header.s_commission_recieved_status else "NOT RECEIVED"
            
            shipped_qty = float(detail.sd_quantity or sch.sh_sheduled_quantity or sch.sh_order_quantity or 0.0) if detail else float(sch.sh_sheduled_quantity or sch.sh_order_quantity or 0.0)
            val = float(header.s_inv_amt) if header.s_inv_amt is not None else shipped_qty * float(order_detail.price if order_detail and order_detail.price else 0.0)
        else:
            inv_no = "N/A"
            inv_date = "N/A"
            etd = "N/A"
            eta = "N/A"
            transit_time = None
            container_no = "N/A"
            liner = "N/A"
            doc_status = "docs pending"
            pay_date = "N/A"
            pay_status = "NOT RECEIVED"
            shipped_qty = float(sch.sh_sheduled_quantity or sch.sh_order_quantity or 0.0)
            val = shipped_qty * float(order_detail.price if order_detail and order_detail.price else 0.0)
            
        cust_name = "N/A"
        if header and header.s_cust_sup:
            cust_name = header.s_cust_sup.com_name
        elif order_header and order_header.so_cutomer_id:
            cust_name = order_header.so_cutomer_id.com_name
            
        supp_name = "N/A"
        if header and header.s_supplier_id:
            supp_name = header.s_supplier_id.com_name
        elif sch.sh_supplier_id:
            supp_name = sch.sh_supplier_id.com_name
        elif order_header and order_header.so_supplier_id:
            supp_name = order_header.so_supplier_id.com_name
            
        sp_name = "N/A"
        if header and header.s_sales_person:
            sp_name = header.s_sales_person.username
        elif sch.sh_sales_person:
            sp_name = sch.sh_sales_person.username
        elif order_header and order_header.so_sales_person_id:
            sp_name = order_header.so_sales_person_id.username
            
        prod_name = sch.sh_product_id.p_name if sch.sh_product_id else ((detail.sd_product_id.p_name if detail and detail.sd_product_id else "N/A"))
        
        results.append({
            "business_type": "agency",
            "sub_po": sub_po,
            "ertex_etd": format_date(ertex_etd),
            "inv_no": inv_no,
            "invoice_date": inv_date,
            "etd": etd,
            "eta": eta,
            "transit_time": transit_time,
            "container_no": container_no,
            "liner": liner,
            "quantity": shipped_qty,
            "value": round(val, 2),
            "doc_status": doc_status,
            "payment_date": pay_date,
            "payment_status": pay_status,
            "customer_name": cust_name,
            "supplier_name": supp_name,
            "sales_person": sp_name,
            "product_name": prod_name
        })
        
    return results
