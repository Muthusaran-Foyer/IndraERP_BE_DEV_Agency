# my api

import datetime as dt
import logging

from django.db.models import Q
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication
from drf_spectacular.utils import extend_schema
from drf_spectacular.openapi import OpenApiParameter
from drf_spectacular.types import OpenApiTypes

# Agency
from agencyapp.models import TblSchedule, TblOrderDetails

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Table map: order_type -> Schedule model & OrderDetails model
# ---------------------------------------------------------------------------
_SCHEDULE_MODEL = {
    1: TblSchedule,
}

_ORDER_DETAILS_MODEL = {
    1: TblOrderDetails,
}



class AllScheduleDetailsReportAPI(APIView):
    """
    All Schedule Details Report API
    ---------------------------------
    Multi-type support:
        order_type / type empty / not passed -> combines Agency + Trading + Store
        1  -> Agency   (TblSchedule)
        2  -> Trading  (TblScheduleTrading)
        3  -> Store    (TblScheduleStore)

    Filters (all optional):
        - type / order_type: 1=Agency (default: 1)
        - customer_id / customer: Customer ID filter
        - supplier_id / supplier: Supplier ID filter
        - product_id / product: Product ID filter
        - duration: all, this month, last month, last 3 months, last 6 months, last 9 months, last 1 year, custom date (or 0..7)
        - start_date / from_date & end_date / to_date: Custom date range (YYYY-MM-DD)

    Response structure (nested):
        Customer -> Schedule -> Product
    """

    authentication_classes = [JWTAuthentication]
    permission_classes     = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name="order_type", type=OpenApiTypes.INT, required=False,
                description="1=Agency (default: 1).",
            ),
            OpenApiParameter(
                name="type", type=OpenApiTypes.INT, required=False,
                description="1=Agency (default: 1).",
            ),
            OpenApiParameter(
                name="duration", type=OpenApiTypes.STR, required=False,
                description="Duration filter (all, this month, last month, last 3 months, last 6 months, last 9 months, last 1 year, custom date)",
            ),
            OpenApiParameter(
                name="start_date", type=OpenApiTypes.STR, required=False,
                description="Start date for custom date range (YYYY-MM-DD)",
            ),
            OpenApiParameter(
                name="end_date", type=OpenApiTypes.STR, required=False,
                description="End date for custom date range (YYYY-MM-DD)",
            ),
            OpenApiParameter(
                name="from_date", type=OpenApiTypes.STR, required=False,
                description="Fallback start date (YYYY-MM-DD)",
            ),
            OpenApiParameter(
                name="to_date", type=OpenApiTypes.STR, required=False,
                description="Fallback end date (YYYY-MM-DD)",
            ),
            OpenApiParameter(
                name="customer_id", type=OpenApiTypes.INT, required=False,
                description="Filter by Customer ID",
            ),
            OpenApiParameter(
                name="customer", type=OpenApiTypes.INT, required=False,
                description="Filter by Customer ID",
            ),
            OpenApiParameter(
                name="supplier_id", type=OpenApiTypes.INT, required=False,
                description="Filter by Supplier ID",
            ),
            OpenApiParameter(
                name="supplier", type=OpenApiTypes.INT, required=False,
                description="Filter by Supplier ID",
            ),
            OpenApiParameter(
                name="product_id", type=OpenApiTypes.INT, required=False,
                description="Filter by Product ID",
            ),
            OpenApiParameter(
                name="product", type=OpenApiTypes.INT, required=False,
                description="Filter by Product ID",
            ),
        ],
        description="Returns All Schedule Details grouped as Customer -> Schedule -> Product.",
    )
    def get(self, request, *args, **kwargs):
        try:
            # ----------------------------------------------------------------
            # Parse params (with fallback aliases for flexible frontend usage)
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
            type_keys = [1] if order_type is None else [order_type]

            # ----------------------------------------------------------------
            # Collect rows from all selected types into flat_tree
            # ----------------------------------------------------------------
            flat_tree      = []
            nodes_by_id    = {}
            schedule_nodes = {}

            for tk in type_keys:
                self._process_type(
                    type_key       = tk,
                    from_date      = from_date,
                    to_date        = to_date,
                    customer_id    = customer_id,
                    supplier_id    = supplier_id,
                    product_id     = product_id,
                    flat_tree      = flat_tree,
                    nodes_by_id    = nodes_by_id,
                    schedule_nodes = schedule_nodes,
                )

            data = self._nested_schedule_report(flat_tree)
            return Response(
                {"success": True, "message": "Success", "data": data},
                status=status.HTTP_200_OK,
            )

        except Exception as exc:
            logger.exception("AllScheduleDetailsReportAPI error")
            return Response(
                {"success": False, "message": str(exc), "data": []},
                status=status.HTTP_400_BAD_REQUEST,
            )

    # =========================================================================
    # Core: query one type and populate the shared flat_tree
    # =========================================================================

    def _process_type(
        self, type_key,
        from_date, to_date,
        customer_id, supplier_id, product_id,
        flat_tree, nodes_by_id, schedule_nodes,
    ):
        tk             = type_key
        schedule_model = _SCHEDULE_MODEL[tk]

        schedule_filter = ~Q(deleted=True) & ~Q(sh_order_id__deleted=True)
        if from_date and to_date:
            schedule_filter &= (
                Q(sup_sh_date__date__range=[from_date, to_date]) |
                Q(sup_sh_date__isnull=True, sh_date__date__range=[from_date, to_date])
            )
        elif from_date:
            schedule_filter &= (
                Q(sup_sh_date__date__gte=from_date) |
                Q(sup_sh_date__isnull=True, sh_date__date__gte=from_date)
            )
        elif to_date:
            schedule_filter &= (
                Q(sup_sh_date__date__lte=to_date) |
                Q(sup_sh_date__isnull=True, sh_date__date__lte=to_date)
            )
        if customer_id:
            schedule_filter &= Q(sh_order_id__so_cutomer_id_id=customer_id)
        if supplier_id:
            schedule_filter &= (
                Q(sh_order_id__so_supplier_id_id=supplier_id) |
                Q(sh_supplier_id_id=supplier_id)
            )
        if product_id:
            schedule_filter &= Q(sh_product_id_id=product_id)

        schedules = (
            schedule_model.objects
            .filter(schedule_filter)
            .order_by(
                "sh_order_id__so_cutomer_id__com_displayname",
                "sh_order_id__so_cutomer_id__com_name",
                "sh_code",
                "sh_date",
                "id",
            )
            .values(
                "id",
                "sh_code",
                "sh_sheduled_quantity",
                "sh_order_quantity",
                "sh_date",
                "sup_sh_date",
                "sh_order_id",
                "sh_order_id__so_cus_pono",
                "sh_order_id__so_sup_scno",
                "sh_order_id__so_sup_sc_date",
                "sh_order_id__so_cus_currency",
                "sh_order_id__so_cutomer_id",
                "sh_order_id__so_cutomer_id__com_displayname",
                "sh_order_id__so_cutomer_id__com_name",
                "sh_order_id__so_supplier_id",
                "sh_order_id__so_supplier_id__com_displayname",
                "sh_order_id__so_supplier_id__com_name",
                "sh_order_detail_id",
                "sh_order_detail_id__price",
                "sh_order_detail_id__selling_price",
                "sh_product_id",
                "sh_product_id__p_name",
            )
        )

        for row in schedules.iterator(chunk_size=10000):
            cust_id = row["sh_order_id__so_cutomer_id"]
            if not cust_id:
                continue

            customer_name = (
                row["sh_order_id__so_cutomer_id__com_displayname"]
                or row["sh_order_id__so_cutomer_id__com_name"]
                or f"Customer #{cust_id}"
            )

            customer_key = f"cust_{cust_id}"
            if customer_key not in nodes_by_id:
                customer_node = self._schedule_report_node({
                    "id":          customer_key,
                    "parentId":    None,
                    "nodeType":    "customer",
                    "displayName": customer_name,
                    "customer":    customer_name,
                })
                flat_tree.append(customer_node)
                nodes_by_id[customer_key] = customer_node

            schedule_key = self._schedule_key(customer_key, row, tk)
            if schedule_key not in schedule_nodes:
                supplier_name  = (
                    row["sh_order_id__so_supplier_id__com_displayname"]
                    or row["sh_order_id__so_supplier_id__com_name"]
                    or ""
                )
                sc_date = self._iso_date(row["sup_sh_date"] or row["sh_date"])
                schedule_node = self._schedule_report_node({
                    "id":                       schedule_key,
                    "parentId":                 customer_key,
                    "nodeType":                 "schedule",
                    "displayName":              "",
                    "scheduleNoAndQtyAndScDate": "",
                    "supplier":                 supplier_name,
                    "customerPO":               row["sh_order_id__so_cus_pono"] or "",
                    "scNo":                     row["sh_order_id__so_sup_scno"] or "",
                    "orderId":                  row["sh_order_id"],
                    "currencyCode":             row["sh_order_id__so_cus_currency"],
                    "_sh_code":                 row["sh_code"],
                    "_sc_date":                 sc_date,
                })
                flat_tree.append(schedule_node)
                nodes_by_id[schedule_key]    = schedule_node
                schedule_nodes[schedule_key] = schedule_node

            quantity = self._decimal(row["sh_sheduled_quantity"])
            price    = self._decimal(
                row["sh_order_detail_id__price"] or row["sh_order_detail_id__selling_price"]
            )
            # Fallback lookup if price is 0.0 and sh_order_detail_id was missing/unlinked
            if price == 0.0 and row["sh_order_id"] and row["sh_product_id"]:
                order_details_model = _ORDER_DETAILS_MODEL.get(tk)
                if order_details_model:
                    od = order_details_model.objects.filter(
                        agen_trad_po_id=row["sh_order_id"],
                        product_id=row["sh_product_id"],
                    ).first()
                    if od:
                        price = self._decimal(getattr(od, 'price', None) or getattr(od, 'selling_price', None))

            amount       = quantity * price
            product_name = (
                row["sh_product_id__p_name"]
                or f"Product #{row['sh_product_id'] or row['id']}"
            )

            detail_node = self._schedule_report_node({
                "id":                 f"schedule_detail_{tk}_{row['id']}",
                "parentId":           schedule_key,
                "nodeType":           "product",
                "displayName":        product_name,
                "product":            product_name,
                "scheduleQty":        quantity,
                "scheduleDate":       self._iso_date(row["sup_sh_date"] or row["sh_date"]),
                "scheduleQtyAmount":  amount,
            })
            flat_tree.append(detail_node)

            self._add_schedule_totals(nodes_by_id[customer_key], quantity, amount)
            self._add_schedule_totals(schedule_nodes[schedule_key], quantity, amount)

            # Update the schedule label with the running total qty so the final label
            # reflects the sum of all products (matching live behaviour)
            snode = schedule_nodes[schedule_key]
            updated_label = self._schedule_label(
                snode["_sh_code"], snode["scheduleQty"], snode["_sc_date"]
            )
            snode["displayName"]              = updated_label
            snode["scheduleNoAndQtyAndScDate"] = updated_label

    # =========================================================================
    # Build nested response
    # =========================================================================

    def _nested_schedule_report(self, flat_tree):
        customers        = []
        customers_by_id  = {}
        schedules_by_id  = {}

        for node in flat_tree:
            node_type = node.get("nodeType")

            if node_type == "customer":
                customer_node = {
                    "Customer":           node.get("customer") or node.get("displayName", ""),
                    "scheduleQty":        node.get("scheduleQty", 0.0),
                    "scheduleQtyAmount":  node.get("scheduleQtyAmount", 0.0),
                    "schedules":          [],
                }
                customers.append(customer_node)
                customers_by_id[node["id"]] = customer_node

            elif node_type == "schedule":
                parent = customers_by_id.get(node.get("parentId"))
                if not parent:
                    continue
                schedule_node = {
                    "ScheduleNoScheduleQtySCDate": node.get("scheduleNoAndQtyAndScDate", ""),
                    "Supplier":                    node.get("supplier", ""),
                    "CustomerPO":                  node.get("customerPO", ""),
                    "ScNo":                        node.get("scNo", ""),
                    "orderId":                     node.get("orderId"),
                    "currencyCode":                node.get("currencyCode"),
                    "scheduleQty":                 node.get("scheduleQty", 0.0),
                    "scheduleQtyAmount":           node.get("scheduleQtyAmount", 0.0),
                    "products":                    [],
                }
                parent["schedules"].append(schedule_node)
                schedules_by_id[node["id"]] = schedule_node

            elif node_type == "product":
                parent = schedules_by_id.get(node.get("parentId"))
                if not parent:
                    continue
                parent["products"].append({
                    "Product":            node.get("product") or node.get("displayName", ""),
                    "ScheduleQty":        node.get("scheduleQty", 0.0),
                    "ScheduleDate":       node.get("scheduleDate"),
                    "ScheduleQtyAmount":  node.get("scheduleQtyAmount", 0.0),
                })

        customers.sort(key=lambda c: (c.get("Customer") or "").lower())
        return customers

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

    def _schedule_report_node(self, values):
        node = {
            "customer":                 "",
            "scheduleNoAndQtyAndScDate": "",
            "supplier":                 "",
            "customerPO":               "",
            "scNo":                     "",
            "product":                  "",
            "scheduleQty":              0.0,
            "scheduleDate":             None,
            "scheduleQtyAmount":        0.0,
        }
        node.update(values)
        return node

    def _schedule_key(self, customer_key, row, type_key):
        return (
            f"{customer_key}_t{type_key}_schedule_"
            f"{row['sh_code'] or 'no_code'}_"
            f"{row['sh_order_id'] or 'no_order'}"
        )

    def _schedule_label(self, schedule_code, schedule_qty, sc_date):
        parts = [schedule_code or ""]
        parts.append(str(schedule_qty).rstrip("0").rstrip(".") if schedule_qty else "0")
        parts.append(sc_date or "")
        return "&".join(parts)

    def _add_schedule_totals(self, node, quantity, amount):
        node["scheduleQty"]       = self._decimal(node.get("scheduleQty"))       + quantity
        node["scheduleQtyAmount"] = self._decimal(node.get("scheduleQtyAmount")) + amount
