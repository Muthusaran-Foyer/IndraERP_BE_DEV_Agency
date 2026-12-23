"""
Two-API lazy-drilldown backend for Agency Customer & Supplier Open Order Status reports.

API 1 (Summary): one row per (Order x Product) with aggregated quantities (no KPI bloat).
API 2 (Details): lazy-loaded schedule -> shipment -> invoice rows, strictly deduplicated.
"""
from collections import defaultdict
from datetime import datetime, date

from django.db.models import Q

from agencyapp.models import (
    TblMasterOrder,
    TblOrderDetails,
    TblSchedule,
    TblShipmentHeader,
    TblShipmentDetails,
    TblGeneratedebitnote,
)
from configapp.models import TblCurrencyMaster, TblMasterUom

EPS = 1e-3

CURRENCY_SYMBOLS = {
    "INR": "₹",
    "USD": "$",
    "EUR": "€",
    "EURO": "€",
    "GBP": "£",
    "AED": "AED ",
    "JPY": "¥",
    "CHF": "CHF ",
    "CAD": "C$",
    "AUD": "A$",
    "SGD": "S$",
    "CNY": "¥",
}


def _not_deleted(qs):
    return qs.filter(Q(deleted=False) | Q(deleted__isnull=True))


def _parse_date(val):
    if not val:
        return None
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    try:
        return datetime.strptime(str(val)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _fmt_date(val):
    d = _parse_date(val)
    return d.strftime("%Y-%m-%d") if d else ""


def _fmt_money(amount, code):
    c = (code or "").strip().upper()
    sym = CURRENCY_SYMBOLS.get(c, f"{c} " if c else "")
    v = float(amount or 0.0)
    sign = "-" if v < 0 else ""
    return f"{sign}{sym}{abs(v):,.2f}", sym.strip() or c


def _load_lookups():
    uom_map = {str(u.id): (u.uom_name or "").strip() for u in TblMasterUom.objects.all() if u.uom_name}
    curr_map = {}
    for c in TblCurrencyMaster.objects.all():
        code = (c.currency_code or "").strip().upper()
        if code == "EURO":
            code = "EUR"
        curr_map[str(c.id)] = code
        try:
            curr_map[str(int(c.id))] = code
        except (TypeError, ValueError):
            pass
    return uom_map, curr_map


def _resolve_uom(raw, uom_map):
    s = str(raw or "").strip()
    return uom_map.get(s, s) or "-"


def _resolve_currency(raw, curr_map):
    if raw is None:
        return ""
    s = str(raw).strip()
    if s in curr_map:
        return curr_map[s]
    try:
        return curr_map.get(str(int(float(s))), "")
    except (TypeError, ValueError):
        return s.upper() if not s.replace(".", "", 1).isdigit() else ""


def _search_matching_order_ids(search):
    """
    Matches orders across Order No (ORD...), Supplier PO/SC No (PPO.../so_sup_scno),
    Customer PO No, Schedule No (SCH...), Shipment No (SHP...), Invoice No, or Product.
    """
    s = (search or "").strip()
    if not s:
        return None

    ids = set()

    # 1. Direct order header match
    ids.update(
        _not_deleted(TblMasterOrder.objects.all())
        .filter(
            Q(so_code__icontains=s)
            | Q(so_sup_scno__icontains=s)
            | Q(so_cus_pono__icontains=s)
        )
        .values_list("id", flat=True)
    )

    # 2. Product match via order details
    ids.update(
        TblOrderDetails.objects.filter(
            Q(product_id__p_name__icontains=s) | Q(product_id__p_code__icontains=s)
        ).values_list("agen_trad_po_id_id", flat=True)
    )

    # 3. Schedule No / Supplier PO No match
    ids.update(
        _not_deleted(TblSchedule.objects.all())
        .filter(Q(sh_code__icontains=s) | Q(sh_supplier_po_no__icontains=s))
        .values_list("sh_order_id_id", flat=True)
    )

    # 4. Shipment No / Invoice No match (header + debit notes)
    ship_ids = set(
        _not_deleted(TblShipmentHeader.objects.filter(s_type=1))
        .filter(Q(s_code__icontains=s) | Q(s_inv_no__icontains=s))
        .values_list("id", flat=True)
    )
    ship_ids.update(
        _not_deleted(TblGeneratedebitnote.objects.all())
        .filter(dn_code__icontains=s)
        .values_list("dn_shipment_id_id", flat=True)
    )

    if ship_ids:
        # Via shipment details -> schedule / order detail
        for sch_oid, od_oid in (
            TblShipmentDetails.objects.filter(sd_type=1, sd_pid__in=list(ship_ids))
            .values_list("sd_schedule_id__sh_order_id_id", "sd_order_detail_id__agen_trad_po_id_id")
        ):
            if sch_oid:
                ids.add(sch_oid)
            if od_oid:
                ids.add(od_oid)

        # Via shipment header M2M schedules & s_order_code
        for m2m_oid, code in (
            TblShipmentHeader.objects.filter(id__in=list(ship_ids))
            .values_list("s_schedules__sh_order_id_id", "s_order_code")
        ):
            if m2m_oid:
                ids.add(m2m_oid)
            if code:
                ids.update(
                    TblMasterOrder.objects.filter(so_code=code).values_list("id", flat=True)
                )

    ids.discard(None)
    return ids


def _compute_order_product_quantities(order_ids):
    """Returns {(order_id, product_id): {scheduled_qty, shipment_qty, invoice_qty}} without double counting."""
    stats = defaultdict(lambda: {"scheduled_qty": 0.0, "shipment_qty": 0.0, "invoice_qty": 0.0})
    if not order_ids:
        return stats

    schedules = list(
        _not_deleted(TblSchedule.objects.filter(sh_order_id_id__in=order_ids))
        .values("id", "sh_order_id_id", "sh_product_id_id", "sh_order_detail_id__product_id_id", "sh_sheduled_quantity")
    )
    sched_to_key = {}
    for sch in schedules:
        pid = sch["sh_product_id_id"] or sch["sh_order_detail_id__product_id_id"]
        key = (sch["sh_order_id_id"], pid)
        sched_to_key[sch["id"]] = key
        stats[key]["scheduled_qty"] += float(sch["sh_sheduled_quantity"] or 0.0)

    detail_to_key = {}
    for did, oid, pid in TblOrderDetails.objects.filter(agen_trad_po_id_id__in=order_ids).values_list(
        "id", "agen_trad_po_id_id", "product_id_id"
    ):
        detail_to_key[did] = (oid, pid)

    # Deduplicate shipment detail rows by sd.id
    sd_qs = TblShipmentDetails.objects.filter(sd_type=1).filter(
        Q(sd_schedule_id_id__in=list(sched_to_key)) | Q(sd_order_detail_id_id__in=list(detail_to_key))
    ).values("id", "sd_pid", "sd_schedule_id_id", "sd_order_detail_id_id", "sd_quantity")

    sd_rows = []
    seen_sd = set()
    ship_ids = set()
    for sd in sd_qs:
        if sd["id"] in seen_sd:
            continue
        seen_sd.add(sd["id"])
        sd_rows.append(sd)
        if sd["sd_pid"] is not None:
            ship_ids.add(int(sd["sd_pid"]))

    valid_ships = {}
    if ship_ids:
        for h in _not_deleted(TblShipmentHeader.objects.filter(id__in=list(ship_ids), s_type=1)).values(
            "id", "s_inv_no"
        ):
            valid_ships[h["id"]] = bool((h["s_inv_no"] or "").strip())

        dn_ship_ids = set(
            _not_deleted(TblGeneratedebitnote.objects.filter(dn_shipment_id_id__in=list(valid_ships)))
            .values_list("dn_shipment_id_id", flat=True)
        )
        for sid in dn_ship_ids:
            valid_ships[sid] = True

    for sd in sd_rows:
        if sd["sd_pid"] is None:
            continue
        sid = int(sd["sd_pid"])
        if sid not in valid_ships:
            continue
        key = sched_to_key.get(sd["sd_schedule_id_id"]) or detail_to_key.get(sd["sd_order_detail_id_id"])
        if not key:
            continue
        qty = float(sd["sd_quantity"] or 0.0)
        stats[key]["shipment_qty"] += qty
        if valid_ships[sid]:
            stats[key]["invoice_qty"] += qty

    return stats


def get_open_order_summary(params, perspective="customer"):
    """
    API 1: Lightweight paginated summary list, one row per (Order x Product).
    No KPI cards or heavy nested payloads.
    """
    uom_map, curr_map = _load_lookups()
    search = (params.get("search") or "").strip()
    from_date = _parse_date(params.get("from_date") or params.get("start_date"))
    to_date = _parse_date(params.get("to_date") or params.get("end_date"))
    customer_id = params.get("customer_id")
    supplier_id = params.get("supplier_id")
    order_status_filter = str(params.get("order_status") or "ALL").strip().upper()
    if order_status_filter not in ("OPEN", "CLOSED", "ALL"):
        order_status_filter = "ALL"

    try:
        page = max(1, int(params.get("page") or 1))
    except (TypeError, ValueError):
        page = 1
    try:
        page_size = max(1, min(200, int(params.get("page_size") or 20)))
    except (TypeError, ValueError):
        page_size = 20

    orders_qs = _not_deleted(
        TblMasterOrder.objects.select_related("so_cutomer_id", "so_supplier_id")
    )
    if from_date:
        orders_qs = orders_qs.filter(so_order_date__gte=from_date)
    if to_date:
        orders_qs = orders_qs.filter(so_order_date__lte=to_date)
    if customer_id not in (None, "", "ALL", "all"):
        try:
            orders_qs = orders_qs.filter(so_cutomer_id_id=int(customer_id))
        except (TypeError, ValueError):
            orders_qs = orders_qs.filter(so_cutomer_id__com_name__icontains=str(customer_id))
    if supplier_id not in (None, "", "ALL", "all"):
        try:
            orders_qs = orders_qs.filter(so_supplier_id_id=int(supplier_id))
        except (TypeError, ValueError):
            orders_qs = orders_qs.filter(so_supplier_id__com_name__icontains=str(supplier_id))

    matched_ids = _search_matching_order_ids(search)
    if matched_ids is not None:
        if not matched_ids:
            return {
                "success": True,
                "perspective": perspective,
                "pagination": {"page": page, "page_size": page_size, "total_pages": 1, "total_records": 0, "has_next": False, "has_previous": False},
                "data": [],
            }
        orders_qs = orders_qs.filter(id__in=list(matched_ids))

    orders_qs = orders_qs.order_by("-so_order_date", "-id")
    order_list = list(orders_qs)
    order_ids = [o.id for o in order_list]
    order_map = {o.id: o for o in order_list}

    # Aggregate order lines per (order_id, product_id)
    grouped = {}
    ordered_keys = []
    if order_ids:
        details = (
            TblOrderDetails.objects.filter(agen_trad_po_id_id__in=order_ids)
            .select_related("product_id")
            .order_by("id")
        )
        for d in details:
            oid = d.agen_trad_po_id_id
            pid = d.product_id_id
            key = (oid, pid)
            if key not in grouped:
                grouped[key] = {
                    "order_id": oid,
                    "product_id": pid,
                    "product_name": (d.product_id.p_name if d.product_id else "") or d.order_description or d.customer_des or "-",
                    "product_code": (d.product_id.p_code if d.product_id else "") or "-",
                    "uom": _resolve_uom(d.uom, uom_map),
                    "ordered_qty": 0.0,
                }
                ordered_keys.append(key)
            grouped[key]["ordered_qty"] += float(d.quantity or 0.0)

    # Sort keys by order recency (preserving orders_qs order)
    order_rank = {oid: i for i, oid in enumerate(order_ids)}
    ordered_keys.sort(key=lambda k: (order_rank.get(k[0], 999999), grouped[k]["product_name"].lower()))

    qty_stats = _compute_order_product_quantities(order_ids)

    # Build filtered rows
    all_rows = []
    for key in ordered_keys:
        g = grouped[key]
        o = order_map[g["order_id"]]
        st = qty_stats.get(key, {"scheduled_qty": 0.0, "shipment_qty": 0.0, "invoice_qty": 0.0})
        ordered_qty = round(g["ordered_qty"], 3)
        scheduled_qty = round(st["scheduled_qty"], 3)
        shipment_qty = round(st["shipment_qty"], 3)
        invoice_qty = round(st["invoice_qty"], 3)

        is_closed = ordered_qty > 0 and (invoice_qty + EPS >= ordered_qty or shipment_qty + EPS >= ordered_qty)
        status_label = "Closed" if is_closed else "Open"
        if order_status_filter == "OPEN" and is_closed:
            continue
        if order_status_filter == "CLOSED" and not is_closed:
            continue

        curr_code = _resolve_currency(o.so_cus_currency, curr_map)
        supplier_po_no = (o.so_sup_scno or "").strip() or (o.so_code or "-")

        all_rows.append({
            "row_key": f"{o.id}:{g['product_id'] or 0}",
            "order_id": o.id,
            "product_id": g["product_id"],
            "our_po_no": o.so_code or "-",
            "supplier_po_no": supplier_po_no,
            "customer_po_no": o.so_cus_pono or "-",
            "customer_po_date": _fmt_date(o.so_cus_po_date),
            "order_date": _fmt_date(o.so_order_date),
            "customer_id": o.so_cutomer_id_id,
            "customer_name": (o.so_cutomer_id.com_name if o.so_cutomer_id else "") or "-",
            "supplier_id": o.so_supplier_id_id,
            "supplier_name": (o.so_supplier_id.com_name if o.so_supplier_id else "") or "-",
            "product_name": g["product_name"],
            "product_code": g["product_code"],
            "uom": g["uom"],
            "ordered_qty": ordered_qty,
            "overall_scheduled_qty": scheduled_qty,
            "overall_shipment_qty": shipment_qty,
            "overall_invoice_qty": invoice_qty,
            "currency": curr_code,
            "business_type": "Agency",
            "order_status": status_label,
        })

    total_records = len(all_rows)
    total_pages = max(1, -(-total_records // page_size))
    page = min(page, total_pages)
    start = (page - 1) * page_size
    page_rows = all_rows[start:start + page_size]

    return {
        "success": True,
        "perspective": perspective,
        "pagination": {
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
            "total_records": total_records,
            "has_next": page < total_pages,
            "has_previous": page > 1,
        },
        "data": page_rows,
    }


def get_open_order_details(params):
    """
    API 2: Lazy-loaded schedule-level drilldown for a single (order_id, product_id).
    Returns deduplicated Schedule -> Shipment -> Invoice rows.
    """
    order_id = params.get("order_id")
    product_id = params.get("product_id")
    if not order_id:
        raise ValueError("order_id is required.")
    order = _not_deleted(
        TblMasterOrder.objects.select_related("so_cutomer_id", "so_supplier_id")
    ).filter(pk=int(order_id)).first()
    if not order:
        return {"success": True, "order_id": int(order_id), "product_id": product_id, "data": []}

    uom_map, curr_map = _load_lookups()
    order_currency = _resolve_currency(order.so_cus_currency, curr_map)

    od_qs = TblOrderDetails.objects.filter(agen_trad_po_id=order).select_related("product_id")
    if product_id not in (None, "", "0", 0):
        od_qs = od_qs.filter(product_id_id=int(product_id))
    else:
        od_qs = od_qs.filter(product_id__isnull=True)

    order_details = list(od_qs)
    detail_ids = [d.id for d in order_details]
    detail_map = {d.id: d for d in order_details}
    default_price = float(order_details[0].price or 0.0) if order_details else 0.0
    default_uom = _resolve_uom(order_details[0].uom, uom_map) if order_details else "-"
    default_pname = (order_details[0].product_id.p_name if order_details and order_details[0].product_id else "-")
    default_pcode = (order_details[0].product_id.p_code if order_details and order_details[0].product_id else "-")

    # Schedules matching this order + product
    sch_qs = _not_deleted(TblSchedule.objects.filter(sh_order_id=order)).select_related("sh_product_id", "sh_order_detail_id")
    if product_id not in (None, "", "0", 0):
        sch_qs = sch_qs.filter(Q(sh_product_id_id=int(product_id)) | Q(sh_order_detail_id_id__in=detail_ids))
    else:
        sch_qs = sch_qs.filter(Q(sh_order_detail_id_id__in=detail_ids))
    schedules = list(sch_qs.order_by("sh_date", "id").distinct())
    schedule_ids = [s.id for s in schedules]

    # Shipment details (Agency sd_type=1) linked to those schedules or order details
    sd_qs = TblShipmentDetails.objects.filter(sd_type=1).filter(
        Q(sd_schedule_id_id__in=schedule_ids) | Q(sd_order_detail_id_id__in=detail_ids)
    ).select_related("sd_product_id", "sd_order_detail_id")

    seen_sd = set()
    sd_by_schedule = defaultdict(list)
    orphan_sds = []
    ship_ids = set()
    for sd in sd_qs:
        if sd.id in seen_sd:
            continue
        seen_sd.add(sd.id)
        if sd.sd_pid is None:
            continue
        ship_ids.add(int(sd.sd_pid))
        if sd.sd_schedule_id_id in schedule_ids:
            sd_by_schedule[sd.sd_schedule_id_id].append(sd)
        else:
            orphan_sds.append(sd)

    ship_map = {}
    dn_by_ship = {}
    if ship_ids:
        for h in _not_deleted(TblShipmentHeader.objects.filter(id__in=list(ship_ids), s_type=1)):
            ship_map[h.id] = h
        for dn in _not_deleted(TblGeneratedebitnote.objects.filter(dn_shipment_id_id__in=list(ship_map))).order_by("id"):
            if dn.dn_shipment_id_id not in dn_by_ship:
                dn_by_ship[dn.dn_shipment_id_id] = dn

    def build_row(sch, sd):
        p_obj = (sch.sh_product_id if sch else None) or (sd.sd_product_id if sd else None)
        od = (sd.sd_order_detail_id if sd and sd.sd_order_detail_id_id in detail_map else None) or (sch.sh_order_detail_id if sch else None)
        p_name = (p_obj.p_name if p_obj else "") or default_pname
        p_code = (p_obj.p_code if p_obj else "") or default_pcode
        uom = _resolve_uom(od.uom, uom_map) if od else default_uom
        unit_price = float(od.price or 0.0) if od else default_price
        supplier_po_id = ((sch.sh_supplier_po_no if sch else "") or "").strip() or (order.so_sup_scno or "").strip() or "-"

        ship = ship_map.get(int(sd.sd_pid)) if sd and sd.sd_pid is not None else None
        dn = dn_by_ship.get(ship.id) if ship else None

        ship_qty = round(float(sd.sd_quantity or 0.0), 3) if ship else 0.0
        inv_id = ""
        if ship:
            inv_id = (ship.s_inv_no or "").strip() or (dn.dn_code if dn else "") or ""

        has_inv = bool(inv_id)
        inv_qty = ship_qty if has_inv else 0.0
        curr_code = _resolve_currency(dn.dn_currency, curr_map) if (dn and dn.dn_currency is not None) else order_currency
        inv_val = round(ship_qty * unit_price, 2) if has_inv else 0.0
        inv_val_fmt, curr_sym = _fmt_money(inv_val, curr_code) if has_inv else ("-", "")

        return {
            "product_name": p_name,
            "product_code": p_code,
            "uom": uom,
            "supplier_po_id": supplier_po_id,
            "schedule_id": (sch.sh_code if sch else "") or "-",
            "schedule_qty": round(float(sch.sh_sheduled_quantity or 0.0), 3) if sch else 0.0,
            "shipment_id": (ship.s_code if ship else "") or "-",
            "shipment_qty": ship_qty,
            "invoice_id": inv_id or "-",
            "invoice_qty": inv_qty,
            "invoice_value": inv_val,
            "invoice_value_formatted": inv_val_fmt,
            "currency": curr_code,
            "currency_symbol": curr_sym,
        }

    # Build strictly deduplicated rows
    rows = []
    seen_keys = set()

    def push(sch, sd):
        r = build_row(sch, sd)
        dedup_key = (r["schedule_id"], r["shipment_id"], r["invoice_id"], r["product_code"])
        if dedup_key in seen_keys:
            # If the same (schedule, shipment, invoice, product) had multiple split SD lines, sum qty/value instead of duplicating
            for existing in rows:
                if (existing["schedule_id"], existing["shipment_id"], existing["invoice_id"], existing["product_code"]) == dedup_key:
                    existing["shipment_qty"] = round(existing["shipment_qty"] + r["shipment_qty"], 3)
                    existing["invoice_qty"] = round(existing["invoice_qty"] + r["invoice_qty"], 3)
                    existing["invoice_value"] = round(existing["invoice_value"] + r["invoice_value"], 2)
                    if existing["invoice_id"] != "-":
                        existing["invoice_value_formatted"], _ = _fmt_money(existing["invoice_value"], existing["currency"])
                    break
            return
        seen_keys.add(dedup_key)
        rows.append(r)

    for sch in schedules:
        sds = [sd for sd in sd_by_schedule.get(sch.id, []) if int(sd.sd_pid) in ship_map]
        if not sds:
            push(sch, None)
        else:
            for sd in sds:
                push(sch, sd)

    for sd in orphan_sds:
        if int(sd.sd_pid) in ship_map:
            push(None, sd)

    return {
        "success": True,
        "order_id": order.id,
        "order_no": order.so_code or "-",
        "product_id": int(product_id) if product_id not in (None, "", "0", 0) else None,
        "data": rows,
    }
