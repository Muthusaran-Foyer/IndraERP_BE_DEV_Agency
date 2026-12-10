import logging
from datetime import datetime, date
from collections import defaultdict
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


def apply_date_filter(qs, field_name, start_date, end_date):
    if not start_date and not end_date:
        return qs
    try:
        model_field = qs.model._meta.get_field(field_name)
        is_datetime = model_field.get_internal_type() == 'DateTimeField'
    except Exception:
        is_datetime = False

    prefix = f"{field_name}__date__" if is_datetime else f"{field_name}__"

    if start_date and end_date:
        return qs.filter(**{f"{prefix}range": [start_date, end_date]})
    elif start_date:
        return qs.filter(**{f"{prefix}gte": start_date})
    elif end_date:
        return qs.filter(**{f"{prefix}lte": end_date})
    return qs


def get_agency_open_order_status(start_date=None, end_date=None,
                                 customer_id=None, customer_name=None,
                                 supplier_id=None, supplier_name=None,
                                 report_perspective="customer",
                                 status_filter="OPEN"):
    from agencyapp.models import (
        TblMasterOrder,
        TblOrderDetails,
        TblSchedule,
        TblShipmentHeader,
        TblShipmentDetails,
        TblCommissionrecieve
    )

    # 1. Base Query for Master Orders
    order_qs = TblMasterOrder.objects.filter(Q(deleted=False) | Q(deleted__isnull=True))
    order_qs = apply_date_filter(order_qs, 'so_order_date', start_date, end_date)

    if customer_id:
        order_qs = order_qs.filter(so_cutomer_id_id=customer_id)
    elif customer_name:
        order_qs = order_qs.filter(so_cutomer_id__com_name__icontains=customer_name)

    if supplier_id:
        order_qs = order_qs.filter(so_supplier_id_id=supplier_id)
    elif supplier_name:
        order_qs = order_qs.filter(so_supplier_id__com_name__icontains=supplier_name)

    orders = list(order_qs.select_related('so_cutomer_id', 'so_supplier_id'))
    if not orders:
        return []

    order_ids = [o.id for o in orders]
    order_dict = {o.id: o for o in orders}

    # Fetch Order Details
    details_qs = TblOrderDetails.objects.filter(
        agen_trad_po_id__in=order_ids
    ).select_related('product_id', 'category_id', 'agen_trad_po_id')

    # Fetch Schedules
    schedules_qs = TblSchedule.objects.filter(
        sh_order_id__in=order_ids,
        deleted=False
    ).select_related('sh_product_id')

    schedules_by_detail = defaultdict(list)
    schedules_by_order = defaultdict(list)
    sch_ids = []
    for s in schedules_qs:
        sch_ids.append(s.id)
        schedules_by_order[s.sh_order_id_id].append(s)
        if s.sh_order_detail_id_id:
            schedules_by_detail[s.sh_order_detail_id_id].append(s)

    # Fetch Shipment Details & Headers
    shipment_details_qs = TblShipmentDetails.objects.filter(
        sd_schedule_id_id__in=sch_ids,
        sd_type=1
    )

    shipment_details_by_sch = defaultdict(list)
    header_ids = set()
    for sd in shipment_details_qs:
        shipment_details_by_sch[sd.sd_schedule_id_id].append(sd)
        if sd.sd_pid:
            try:
                header_ids.add(int(sd.sd_pid))
            except (ValueError, TypeError):
                pass

    headers_dict = {}
    if header_ids:
        headers_dict = {
            h.id: h for h in TblShipmentHeader.objects.filter(id__in=header_ids, s_type=1).select_related('forwarder')
        }

    # Fetch Commission Payments
    comm_map = defaultdict(list)
    if header_ids:
        comm_records = TblCommissionrecieve.objects.filter(
            cr_shipment_id_id__in=header_ids,
            deleted=False
        )
        for cr in comm_records:
            comm_map[cr.cr_shipment_id_id].append(cr)

    results = []

    for d in details_qs:
        order = order_dict.get(d.agen_trad_po_id_id)
        if not order:
            continue

        cust_name = order.so_cutomer_id.com_name if order.so_cutomer_id else "N/A"
        supp_name = order.so_supplier_id.com_name if order.so_supplier_id else "N/A"
        prod_name = d.product_id.p_name if d.product_id else "N/A"
        item_code = d.product_id.p_code if d.product_id and getattr(d.product_id, 'p_code', None) else (getattr(d, 'agen_trad_po', '') or "N/A")
        uom_str = d.uom or "N/A"

        prod_qty = float(d.quantity or 0.0)
        sch_list = schedules_by_detail.get(d.id, [])
        sch_qty = sum(float(s.sh_sheduled_quantity or 0.0) for s in sch_list)

        schedule_items = []
        invoice_nos = set()
        invoice_dates = set()
        total_shipped_qty = 0.0

        for sch in sch_list:
            shipment_items_for_sch = []
            sd_list = shipment_details_by_sch.get(sch.id, [])
            sch_shipped_qty = 0.0

            for sd in sd_list:
                qty = float(sd.sd_quantity or 0.0)
                sch_shipped_qty += qty
                total_shipped_qty += qty
                
                hdr = headers_dict.get(int(sd.sd_pid)) if sd.sd_pid else None
                inv_no = hdr.s_inv_no if (hdr and hdr.s_inv_no) else "N/A"
                inv_dt = format_date(hdr.s_inv_date) if (hdr and hdr.s_inv_date) else "N/A"

                if inv_no != "N/A":
                    invoice_nos.add(inv_no)
                if inv_dt != "N/A":
                    invoice_dates.add(inv_dt)

                pay_records = comm_map.get(hdr.id, []) if hdr else []
                payments = []
                for p in pay_records:
                    payments.append({
                        "payment_id": p.id,
                        "payment_no": f"CR-{p.id}",
                        "payment_date": format_date(p.cr_date),
                        "paid_amount": float(getattr(p, 'cr_commission_recieved', None) or getattr(p, 'cr_commission_amount', 0.0) or 0.0),
                        "payment_status": "RECEIVED" if getattr(p, 'cr_status', True) else "PENDING"
                    })

                invoices = [{
                    "invoice_id": hdr.id if hdr else 0,
                    "invoice_no": inv_no,
                    "invoice_date": inv_dt,
                    "invoice_amount": float(hdr.s_inv_amt or 0.0) if hdr else 0.0,
                    "status": "BILLED" if (hdr and hdr.s_inv_no) else "PENDING",
                    "payments": payments
                }] if hdr else []

                # Dynamic Shipment Status (Approach 2A)
                has_payment = any(p["payment_status"] == "RECEIVED" for p in payments)
                if has_payment:
                    shipment_status = "COMPLETED"
                elif inv_no != "N/A":
                    shipment_status = "BILLED"
                else:
                    shipment_status = "SHIPPED"

                shipment_items_for_sch.append({
                    "shipment_id": sd.id,
                    "shipment_no": inv_no if inv_no != "N/A" else f"SH-{sd.id}",
                    "shipment_date": format_date(hdr.s_etd) if hdr else "N/A",
                    "shipped_qty": qty,
                    "container_no": hdr.s_container_no if (hdr and hdr.s_container_no) else "N/A",
                    "vessel_liner": hdr.forwarder.name if (hdr and hdr.forwarder and getattr(hdr.forwarder, 'name', None)) else (hdr.s_mother_vessel if hdr else "N/A"),
                    "status": shipment_status,
                    "invoices": invoices
                })

            sch_target_qty = float(sch.sh_sheduled_quantity or 0.0)
            if sch_shipped_qty == 0:
                sch_status = "PENDING"
            elif sch_shipped_qty < sch_target_qty:
                sch_status = "PARTIALLY_SHIPPED"
            else:
                sch_status = "COMPLETED"

            schedule_items.append({
                "schedule_id": sch.id,
                "schedule_no": f"SCH-{sch.id}",
                "scheduled_date": format_date(sch.sup_sh_date or sch.sh_date),
                "scheduled_qty": sch_target_qty,
                "status": sch_status,
                "shipments": shipment_items_for_sch
            })

        balance_qty = max(0.0, prod_qty - total_shipped_qty)
        order_status = "OPEN" if balance_qty > 0 else "CLOSED"

        if status_filter and status_filter.upper() not in ("ALL", "BOTH", ""):
            if order_status != status_filter.upper():
                continue

        cust_po_no = order.so_cus_pono or order.so_code or "N/A"
        supp_po_no = order.so_sup_scno or order.so_code or "N/A"
        cust_po_dt = format_date(order.so_cus_po_date or order.so_order_date)
        supp_po_dt = format_date(order.so_sup_sc_date or order.so_order_date)

        po_no = cust_po_no if report_perspective == "customer" else supp_po_no
        po_dt = cust_po_dt if report_perspective == "customer" else supp_po_dt

        inv_no_str = ", ".join(sorted(invoice_nos)) if invoice_nos else "N/A"
        inv_dt_str = ", ".join(sorted(invoice_dates)) if invoice_dates else "N/A"

        main_data = {
            "po_no": po_no,
            "po_date": po_dt,
            "customer_po_no": cust_po_no,
            "supplier_po_no": supp_po_no,
            "invoice_no": inv_no_str,
            "inv_date": inv_dt_str,
            "product": prod_name,
            "items": item_code,
            "product_qty": round(prod_qty, 3),
            "schedule_qty": round(sch_qty, 3),
            "shipment_qty": round(total_shipped_qty, 3),
            "balance_qty": round(balance_qty, 3),
            "uom": uom_str,
            "customer_name": cust_name,
            "supplier_name": supp_name,
            "business_type": "agency",
            "order_status": order_status
        }

        sub_data = {
            "po": {
                "po_id": order.id,
                "po_no": po_no,
                "po_date": po_dt,
                "customer_po_no": cust_po_no,
                "supplier_po_no": supp_po_no,
                "customer_name": cust_name,
                "supplier_name": supp_name,
                "ordered_qty": round(prod_qty, 3),
                "unit_price": float(d.price or 0.0),
                "total_value": round(prod_qty * float(d.price or 0.0), 2),
                "uom": uom_str
            },
            "schedules": schedule_items
        }

        results.append({
            "main": main_data,
            "sub": sub_data
        })

    return results
