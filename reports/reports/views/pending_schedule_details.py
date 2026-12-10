import datetime as dt
import logging
from django.db.models import Q
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes

# Agency models
from agencyapp.models import (
    TblMasterOrder,
    TblOrderDetails,
    TblSchedule,
)

from configapp import models as config_models

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Table map: order_type -> (MasterOrder, OrderDetails, Schedule)
# ---------------------------------------------------------------------------
_TABLE_MAP = {
    1: (TblMasterOrder,        TblOrderDetails,        TblSchedule),
}


class PendingScheduleForOrderDetailsReportAPI(APIView):
    """
    Pending Schedule For The Order Details Report API.
    Returns orders and items that do not have any schedule.
    Supports combined order types if none is specified (Agency + Trading + Store).

    Filters (all optional):
        - type / order_type: 1=Agency (default: 1)
        - customer_id / customer: Customer ID filter
        - supplier_id / supplier: Supplier ID filter
        - product_id / product: Product ID filter
        - duration: all, this month, last month, last 3 months, last 6 months, last 9 months, last 1 year, custom date (or 0..7)
        - start_date / from_date & end_date / to_date: Custom date range (YYYY-MM-DD)
    """

    authentication_classes = [JWTAuthentication]
    permission_classes     = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(name='order_type', type=OpenApiTypes.INT, required=False, description="1 = Agency (default: 1)"),
            OpenApiParameter(name='type', type=OpenApiTypes.INT, required=False, description="1 = Agency (default: 1)"),
            OpenApiParameter(name='duration', type=OpenApiTypes.STR, required=False, description="Duration filter (all, this month, last month, last 3 months, last 6 months, last 9 months, last 1 year, custom date)"),
            OpenApiParameter(name='start_date', type=OpenApiTypes.STR, required=False, description="Start date for custom range (YYYY-MM-DD)"),
            OpenApiParameter(name='end_date', type=OpenApiTypes.STR, required=False, description="End date for custom range (YYYY-MM-DD)"),
            OpenApiParameter(name='from_date', type=OpenApiTypes.STR, required=False, description="Fallback start date (YYYY-MM-DD)"),
            OpenApiParameter(name='to_date', type=OpenApiTypes.STR, required=False, description="Fallback end date (YYYY-MM-DD)"),
            OpenApiParameter(name='customer_id', type=OpenApiTypes.INT, required=False, description="Filter by Customer ID"),
            OpenApiParameter(name='customer', type=OpenApiTypes.INT, required=False, description="Filter by Customer ID"),
            OpenApiParameter(name='supplier_id', type=OpenApiTypes.INT, required=False, description="Filter by Supplier ID"),
            OpenApiParameter(name='supplier', type=OpenApiTypes.INT, required=False, description="Filter by Supplier ID"),
            OpenApiParameter(name='product_id', type=OpenApiTypes.INT, required=False, description="Filter by Product ID"),
            OpenApiParameter(name='product', type=OpenApiTypes.INT, required=False, description="Filter by Product ID"),
            OpenApiParameter(name='response_format', type=OpenApiTypes.STR, required=False, description="Use 'flat' for id/parentId tree rows"),
        ],
        description="Returns Pending Schedule For The Order Details Report data grouped hierarchically."
    )
    def get(self, request, *args, **kwargs):
        try:
            # ----------------------------------------------------------------
            # Parse query params (safely handling empty/null/undefined values)
            # ----------------------------------------------------------------
            order_type = self._parse_order_type(request)
            if isinstance(order_type, Response):
                return order_type

            customer_id = self._parse_int_param(request, ["customer_id", "customer"])
            if isinstance(customer_id, Response):
                return customer_id

            supplier_id = self._parse_int_param(request, ["supplier_id", "supplier"])
            if isinstance(supplier_id, Response):
                return supplier_id

            product_id = self._parse_int_param(request, ["product_id", "product"])
            if isinstance(product_id, Response):
                return product_id

            from_date, to_date, date_err = self._parse_duration_and_dates(request)
            if date_err:
                return Response({"Error": date_err}, status=status.HTTP_400_BAD_REQUEST)

            # ----------------------------------------------------------------
            # Determine which types to query
            # ----------------------------------------------------------------
            types_to_query = [1] if order_type is None else [order_type]

            # Map UOMs for descriptions
            uoms = config_models.TblMasterUom.objects.filter(deleted=False)
            uom_map = {str(u.id): u.uom_name for u in uoms}

            flat_tree   = []
            added_nodes = set()
            nodes_by_id = {}

            # ----------------------------------------------------------------
            # Query each order type and aggregate into flat_tree
            # ----------------------------------------------------------------
            for tk in types_to_query:
                master_order_model, order_detail_model, schedule_model = _TABLE_MAP[tk]

                # 1a. Primary scheduled quantity map by order detail ID
                from django.db.models import Sum
                scheduled_qty_map = dict(
                    schedule_model.objects
                    .filter(~Q(deleted=True), sh_order_detail_id__isnull=False)
                    .values('sh_order_detail_id')
                    .annotate(total_scheduled=Sum('sh_sheduled_quantity'))
                    .values_list('sh_order_detail_id', 'total_scheduled')
                )

                # 1b. Fallback scheduled quantity map by (order_id, product_id) for legacy unlinked schedules
                legacy_scheduled_qs = (
                    schedule_model.objects
                    .filter(~Q(deleted=True), sh_order_detail_id__isnull=True, sh_order_id__isnull=False, sh_product_id__isnull=False)
                    .values('sh_order_id', 'sh_product_id')
                    .annotate(total_scheduled=Sum('sh_sheduled_quantity'))
                )
                legacy_scheduled_qty_map = {
                    (item['sh_order_id'], item['sh_product_id']): item['total_scheduled']
                    for item in legacy_scheduled_qs
                }

                # 2. Build filters for order headers
                orders_filter = ~Q(deleted=True)
                if from_date and to_date:
                    orders_filter &= Q(so_order_date__range=[from_date, to_date])
                elif from_date:
                    orders_filter &= Q(so_order_date__gte=from_date)
                elif to_date:
                    orders_filter &= Q(so_order_date__lte=to_date)

                if customer_id:
                    orders_filter &= Q(so_cutomer_id_id=customer_id)
                if supplier_id:
                    orders_filter &= Q(so_supplier_id_id=supplier_id)

                all_orders = master_order_model.objects.filter(orders_filter)

                # 3. Query ALL order details for matching orders (not just unscheduled)
                details_filter = Q(agen_trad_po_id__in=all_orders)
                if product_id:
                    details_filter &= Q(product_id_id=product_id)

                details_qs = (
                    order_detail_model.objects.filter(details_filter)
                    .select_related(
                        'agen_trad_po_id',
                        'agen_trad_po_id__so_cutomer_id',
                        'agen_trad_po_id__so_supplier_id',
                        'product_id'
                    )
                    .order_by(
                        'agen_trad_po_id__so_cutomer_id__com_displayname',
                        'agen_trad_po_id__so_cutomer_id__com_name',
                        'agen_trad_po_id__so_supplier_id__com_displayname',
                        'agen_trad_po_id__so_supplier_id__com_name',
                        'agen_trad_po_id__so_order_date',
                        'id'
                    )
                )

                # 4. Populate hierarchy tree
                for detail in details_qs.iterator(chunk_size=5000):
                    header = detail.agen_trad_po_id
                    if not header or not header.so_cutomer_id:
                        continue

                    cust = header.so_cutomer_id
                    cust_id = cust.id
                    cust_name = cust.com_displayname or cust.com_name or f"Customer #{cust_id}"

                    supp = header.so_supplier_id
                    supp_id = supp.id if supp else None
                    supp_name = (supp.com_displayname or supp.com_name) if supp else ""

                    order_id = header.id
                    order_code = header.so_code or f"Order #{order_id}"
                    currency_code = header.so_cus_currency

                    # Level 1 & 2 keys (nodes added later only if pending_qty > 0)
                    cust_key = f"customer_{cust_id}"
                    if tk == 1:
                        l2_key = f"customer_{cust_id}_supplier_{supp_id}"
                    else:
                        l2_key = f"customer_{cust_id}_t{tk}_order_{order_id}"

                    # Level 3: Leaf (Product Item)
                    prod_name  = detail.product_id.p_name if detail.product_id else f"Product #{detail.id}"
                    order_qty  = self._decimal(detail.quantity)

                    # Scheduled qty lookup with legacy fallback
                    sched_val  = scheduled_qty_map.get(detail.id)
                    if sched_val is None and detail.product_id_id:
                        sched_val = legacy_scheduled_qty_map.get((order_id, detail.product_id_id), 0)
                    scheduled  = self._decimal(sched_val or 0)
                    pending_qty = max(order_qty - scheduled, 0.0)

                    # Skip fully-scheduled order details
                    if pending_qty <= 0:
                        continue

                    price            = self._decimal(getattr(detail, 'price', 0.0) or getattr(detail, 'selling_price', 0.0))
                    open_qty_amount  = pending_qty * price
                    order_qty_amount = order_qty * price
                    uom_desc         = uom_map.get(str(detail.uom), detail.uom or "")
                    design_no        = getattr(detail, 'design_detail', '') or ""

                    # Ensure customer/supplier nodes are added only when we have pending items
                    if cust_key not in added_nodes:
                        cust_node = self._report_node({
                            "id": cust_key,
                            "parentId": "0",
                            "nodeType": "customer",
                            "displayName": cust_name,
                            "customer": cust_name,
                        })
                        flat_tree.append(cust_node)
                        nodes_by_id[cust_key] = cust_node
                        added_nodes.add(cust_key)

                    if l2_key not in added_nodes:
                        if tk == 1:
                            l2_node = self._report_node({
                                "id": l2_key,
                                "parentId": cust_key,
                                "nodeType": "supplier",
                                "displayName": supp_name,
                                "supplier": supp_name,
                                "currencyCode": currency_code,
                            })
                        else:
                            l2_node = self._report_node({
                                "id": l2_key,
                                "parentId": cust_key,
                                "nodeType": "order",
                                "displayName": f"{supp_name} / {order_code}" if supp_name else order_code,
                                "supplier": supp_name,
                                "order_id": order_code,
                                "currencyCode": currency_code,
                            })
                        flat_tree.append(l2_node)
                        nodes_by_id[l2_key] = l2_node
                        added_nodes.add(l2_key)

                    prod_node = self._report_node({
                        "id": f"detail_t{tk}_{detail.id}",
                        "parentId": l2_key,
                        "nodeType": "product",
                        "displayName": prod_name,
                        "customer_po_number": header.so_cus_pono or "",
                        "sc_no": header.so_sup_scno or "",
                        "sc_date": self._iso_date(header.so_sup_sc_date),
                        "product_name": prod_name,
                        "design_no": design_no,
                        "open_quantity": pending_qty,
                        "order_qty": order_qty,
                        "open_qty_amount": open_qty_amount,
                        "uom": uom_desc,
                        "unit_price": price,
                        "order_qty_amount": order_qty_amount,
                        "order_id": order_code,
                        "currencyCode": currency_code,
                        "order_date": self._iso_date(header.so_order_date),
                        "customer_po_date": self._iso_date(header.so_cus_po_date),
                    })
                    flat_tree.append(prod_node)

                    # Aggregate totals to Level 1 and Level 2
                    self._add_totals(nodes_by_id[cust_key], pending_qty, order_qty, open_qty_amount, order_qty_amount)
                    self._add_totals(nodes_by_id[l2_key], pending_qty, order_qty, open_qty_amount, order_qty_amount)


            if self._get_param_val(request, 'response_format') == 'flat':
                return Response(flat_tree, status=status.HTTP_200_OK)
            return Response(self._nested_pending_report(flat_tree, order_type), status=status.HTTP_200_OK)

        except Exception as e:
            logger.exception("PendingScheduleForOrderDetailsReportAPI error")
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    # =========================================================================
    # Utility & Helper methods
    # =========================================================================

    def _get_param_val(self, request, name):
        params = getattr(request, 'query_params', getattr(request, 'GET', {}))
        return params.get(name)

    def _parse_order_type(self, request):
        val = self._get_param_val(request, "type") or self._get_param_val(request, "order_type")
        if val in (None, "") or str(val).strip().lower() in ("null", "undefined", "none", "all", "0", "nan", "select", ""):
            return 1
        try:
            order_type = int(val)
        except (TypeError, ValueError):
            return 1
        if order_type != 1:
            return Response({"Error": "Invalid order_type. Only 1 (Agency) is supported."}, status=status.HTTP_400_BAD_REQUEST)
        return 1

    def _parse_int_param(self, request, names):
        for name in names:
            val = self._get_param_val(request, name)
            if val in (None, "") or str(val).strip().lower() in ("null", "undefined", "none", "all", "0", "nan", "select", ""):
                continue
            try:
                return int(val)
            except (TypeError, ValueError):
                continue
        return None

    def _add_months(self, date_value, months):
        month_index = date_value.month - 1 + months
        year = date_value.year + month_index // 12
        month = month_index % 12 + 1
        return date_value.replace(year=year, month=month)

    def _parse_duration_and_dates(self, request):
        duration = self._get_param_val(request, "duration")
        today = dt.date.today()

        from_date_str = (
            self._get_param_val(request, "start_date")
            or self._get_param_val(request, "from_date")
        )
        to_date_str = (
            self._get_param_val(request, "end_date")
            or self._get_param_val(request, "to_date")
        )

        if from_date_str in ("null", "undefined", "none", ""):
            from_date_str = None
        if to_date_str in ("null", "undefined", "none", ""):
            to_date_str = None

        if not duration or str(duration).strip().lower() in ("all", "0", "none", "null", "undefined", "nan", "select", ""):
            if from_date_str or to_date_str:
                duration_str = "custom date"
            else:
                return None, None, None
        else:
            duration_str = str(duration).lower().strip()

        if duration_str in ("this month", "this_month", "1"):
            from_date = today.replace(day=1)
            next_month = from_date + dt.timedelta(days=32)
            to_date = next_month.replace(day=1) - dt.timedelta(days=1)
            return from_date, to_date, None

        elif duration_str in ("last month", "last_month", "2"):
            first_of_this_month = today.replace(day=1)
            to_date = first_of_this_month - dt.timedelta(days=1)
            from_date = to_date.replace(day=1)
            return from_date, to_date, None

        elif duration_str in ("last 3 months", "last_3_months", "3"):
            from_date = self._add_months(today.replace(day=1), -3)
            to_date = today
            return from_date, to_date, None

        elif duration_str in ("last 6 months", "last_6_months", "4"):
            from_date = self._add_months(today.replace(day=1), -6)
            to_date = today
            return from_date, to_date, None

        elif duration_str in ("last 9 months", "last_9_months", "5"):
            from_date = self._add_months(today.replace(day=1), -9)
            to_date = today
            return from_date, to_date, None

        elif duration_str in ("last 1 year", "last_1_year", "6"):
            from_date = self._add_months(today.replace(day=1), -12)
            to_date = today
            return from_date, to_date, None

        elif duration_str in ("custom date", "custom_date", "custom", "7"):
            if not from_date_str and not to_date_str:
                return None, None, None
            if not from_date_str or not to_date_str:
                return (
                    None,
                    None,
                    "Both start_date/from_date and end_date/to_date must be provided for custom date range.",
                )
            try:
                from_date = dt.datetime.strptime(from_date_str, "%Y-%m-%d").date()
                to_date = dt.datetime.strptime(to_date_str, "%Y-%m-%d").date()
            except ValueError:
                return None, None, "Invalid date format. Use YYYY-MM-DD."
            if from_date > to_date:
                return (
                    None,
                    None,
                    "start_date/from_date cannot be greater than end_date/to_date.",
                )
            return from_date, to_date, None

        elif duration_str in ("all", "0"):
            return None, None, None

        else:
            return None, None, None

    def _decimal(self, value):
        return float(value) if value is not None else 0.0

    def _iso_date(self, value):
        if value is None:
            return None
        if hasattr(value, "date"):
            return value.date().isoformat()
        return value.isoformat()

    def _report_node(self, values):
        node = {
            "id": "",
            "parentId": "0",
            "nodeType": "",
            "displayName": "",
            "customer": "",
            "supplier": "",
            "customer_po_number": "",
            "sc_no": "",
            "sc_date": None,
            "product_name": "",
            "design_no": "",
            "open_quantity": 0.0,
            "order_qty": 0.0,
            "open_qty_amount": 0.0,
            "uom": "",
            "unit_price": 0.0,
            "order_qty_amount": 0.0,
            "order_id": "",
            "currencyCode": None,
            "order_date": None,
            "customer_po_date": None,
        }
        node.update(values)
        return node

    def _add_totals(self, node, open_quantity, order_qty, open_qty_amount, order_qty_amount):
        node["open_quantity"] = self._decimal(node.get("open_quantity")) + open_quantity
        node["order_qty"] = self._decimal(node.get("order_qty")) + order_qty
        node["open_qty_amount"] = self._decimal(node.get("open_qty_amount")) + open_qty_amount
        node["order_qty_amount"] = self._decimal(node.get("order_qty_amount")) + order_qty_amount

    def _nested_pending_report(self, flat_tree, order_type):
        customers = []
        customers_by_id = {}
        level2_by_id = {}

        for node in flat_tree:
            node_type = node.get("nodeType")
            if node_type == "customer":
                customer_node = {
                    "Customer": node.get("customer") or node.get("displayName", ""),
                    "open_quantity": node.get("open_quantity", 0.0),
                    "order_qty": node.get("order_qty", 0.0),
                    "open_qty_amount": node.get("open_qty_amount", 0.0),
                    "order_qty_amount": node.get("order_qty_amount", 0.0),
                }
                # Initialize lists dynamically based on order_type parameter
                if order_type == 1:
                    customer_node["suppliers"] = []
                elif order_type in (2, 3):
                    customer_node["orders"] = []
                else:
                    customer_node["suppliers"] = []
                    customer_node["orders"] = []

                customers.append(customer_node)
                customers_by_id[node["id"]] = customer_node

            elif node_type in ("supplier", "order"):
                parent = customers_by_id.get(node.get("parentId"))
                if not parent:
                    continue
                if node_type == "supplier":
                    l2_node = {
                        "SupplierName": node.get("supplier") or node.get("displayName", ""),
                        "currencyCode": node.get("currencyCode"),
                        "open_quantity": node.get("open_quantity", 0.0),
                        "order_qty": node.get("order_qty", 0.0),
                        "open_qty_amount": node.get("open_qty_amount", 0.0),
                        "order_qty_amount": node.get("order_qty_amount", 0.0),
                        "products": [],
                    }
                    if "suppliers" not in parent:
                        parent["suppliers"] = []
                    parent["suppliers"].append(l2_node)
                else: # order
                    l2_node = {
                        "SupplierName": node.get("supplier", ""),
                        "OrderCode": node.get("order_id") or node.get("displayName", ""),
                        "currencyCode": node.get("currencyCode"),
                        "open_quantity": node.get("open_quantity", 0.0),
                        "order_qty": node.get("order_qty", 0.0),
                        "open_qty_amount": node.get("open_qty_amount", 0.0),
                        "order_qty_amount": node.get("order_qty_amount", 0.0),
                        "products": [],
                    }
                    if "orders" not in parent:
                        parent["orders"] = []
                    parent["orders"].append(l2_node)
                level2_by_id[node["id"]] = l2_node

            elif node_type == "product":
                parent = level2_by_id.get(node.get("parentId"))
                if not parent:
                    continue
                parent["products"].append({
                    "product": node.get("product_name") or node.get("displayName", ""),
                    "productName": node.get("product_name", ""),
                    "designNo": node.get("design_no", ""),
                    "customerPoNo": node.get("customer_po_number", ""),
                    "scNo": node.get("sc_no", ""),
                    "scDate": node.get("sc_date"),
                    "openQuantity": node.get("open_quantity", 0.0),
                    "orderQty": node.get("order_qty", 0.0),
                    "openQtyAmount": node.get("open_qty_amount", 0.0),
                    "uom": node.get("uom", ""),
                    "price": node.get("unit_price", 0.0),
                    "orderQtyAmount": node.get("order_qty_amount", 0.0),
                    "orderId": node.get("order_id", ""),
                    "currencyCode": node.get("currencyCode"),
                    "orderDate": node.get("order_date"),
                    "customerPoDate": node.get("customer_po_date"),
                })

        customers.sort(key=lambda c: (c.get("Customer") or "").lower())
        return customers
