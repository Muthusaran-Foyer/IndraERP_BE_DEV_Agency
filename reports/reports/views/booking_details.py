# my api 

import datetime
import logging
from decimal import Decimal

from django.db.models import Q
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication
from drf_spectacular.utils import extend_schema
from drf_spectacular.openapi import OpenApiParameter
from drf_spectacular.types import OpenApiTypes

# Agency models
from agencyapp.models import (
    TblMasterOrder,
    TblOrderDetails,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Table map:  order_type -> (MasterOrder model, OrderDetails model, label)
# ---------------------------------------------------------------------------
_TABLE_MAP = {
    1: (TblMasterOrder,        TblOrderDetails,        "Agency"),
}


class BookingDetailsReportAPI(APIView):
    """
    Booking Details Report API
    ---------------------------
    Returns hierarchical booking data:
        salesperson -> customer -> supplier -> order (scNo) -> products

    Filters (all optional):
        order_type    : 1=Agency, 2=Trading, 3=Store, empty=All combined
        from_date     : YYYY-MM-DD
        to_date       : YYYY-MM-DD
        salesperson_id
        customer_id
        supplier_id
    """

    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name="order_type",
                type=OpenApiTypes.INT,
                required=False,
                description="1 = Agency (default: 1).",
            ),
            OpenApiParameter(
                name="type",
                type=OpenApiTypes.INT,
                required=False,
                description="1 = Agency (default: 1).",
            ),
            OpenApiParameter(
                name="duration",
                type=OpenApiTypes.STR,
                required=False,
                description="Duration filter (e.g. all, this month, last month, last 3 months, last 6 months, last 9 months, last 1 year, custom date)",
            ),
            OpenApiParameter(
                name="start_date",
                type=OpenApiTypes.STR,
                required=False,
                description="Start date for custom date range (YYYY-MM-DD)",
            ),
            OpenApiParameter(
                name="end_date",
                type=OpenApiTypes.STR,
                required=False,
                description="End date for custom date range (YYYY-MM-DD)",
            ),
            OpenApiParameter(
                name="from_date",
                type=OpenApiTypes.STR,
                required=False,
                description="Fallback start date (YYYY-MM-DD)",
            ),
            OpenApiParameter(
                name="to_date",
                type=OpenApiTypes.STR,
                required=False,
                description="Fallback end date (YYYY-MM-DD)",
            ),
            OpenApiParameter(
                name="salesperson_id",
                type=OpenApiTypes.INT,
                required=False,
                description="Filter by Sales Person ID",
            ),
            OpenApiParameter(
                name="customer_id",
                type=OpenApiTypes.INT,
                required=False,
                description="Filter by Customer ID",
            ),
            OpenApiParameter(
                name="supplier_id",
                type=OpenApiTypes.INT,
                required=False,
                description="Filter by Supplier ID",
            ),
        ],
        description=(
            "Returns nested booking details: salesperson > customer > supplier > scNo > products. "
            "All filters are optional. Operates on Agency (order_type=1) only."
        ),
    )
    def get(self, request, *args, **kwargs):
        try:
            # ----------------------------------------------------------------
            # Parse & validate query params
            # ----------------------------------------------------------------
            order_type_str = request.query_params.get("type") or request.query_params.get("order_type")
            order_type = 1
            if order_type_str is not None and order_type_str != "":
                try:
                    order_type = int(order_type_str)
                except (TypeError, ValueError):
                    return Response(
                        {"Error": "order_type or type must be an integer."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

            if order_type != 1:
                return Response(
                    {"Error": "order_type must be 1 (Agency)."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            salesperson_id = self._int_param(request, "salesperson_id")
            customer_id    = self._int_param(request, "customer_id")
            supplier_id    = self._int_param(request, "supplier_id")
            for val in (salesperson_id, customer_id, supplier_id):
                if isinstance(val, Response):
                    return val

            from_date, to_date, date_err = self._parse_duration_and_dates(request)
            if date_err:
                return Response({"Error": date_err}, status=status.HTTP_400_BAD_REQUEST)

            # ----------------------------------------------------------------
            # Determine which table sets to query
            # ----------------------------------------------------------------
            table_keys = [1] if order_type is None else [order_type]

            # ----------------------------------------------------------------
            # Shared state across all table sets
            # ----------------------------------------------------------------
            added_nodes           = set()
            flat_tree             = []
            nodes_by_id           = {}
            order_parent_keys     = {}   # {(type_key, order_id): order_node_id}
            order_meta            = {}   # {(type_key, order_id): {...}}
            parent_chain_by_order = {}   # {(type_key, order_id): (sp_key, cust_key, supp_key, ord_key)}

            for tk in table_keys:
                order_model, detail_model, _ = _TABLE_MAP[tk]
                self._process_orders(
                    order_model=order_model,
                    detail_model=detail_model,
                    type_key=tk,
                    from_date=from_date,
                    to_date=to_date,
                    salesperson_id=salesperson_id,
                    customer_id=customer_id,
                    supplier_id=supplier_id,
                    added_nodes=added_nodes,
                    flat_tree=flat_tree,
                    nodes_by_id=nodes_by_id,
                    order_parent_keys=order_parent_keys,
                    order_meta=order_meta,
                    parent_chain_by_order=parent_chain_by_order,
                )

            return Response(self._nested_report(flat_tree), status=status.HTTP_200_OK)

        except Exception as exc:
            logger.exception("BookingDetailsReportAPI error")
            return Response({"Error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    # =========================================================================
    # Core: query one table set and populate the shared flat_tree
    # =========================================================================

    def _process_orders(
        self,
        order_model, detail_model, type_key,
        from_date, to_date,
        salesperson_id, customer_id, supplier_id,
        added_nodes, flat_tree, nodes_by_id,
        order_parent_keys, order_meta, parent_chain_by_order,
    ):
        tk = type_key

        # Build master-order filter
        q = Q(deleted=False) | Q(deleted__isnull=True)
        if from_date and to_date:
            q &= Q(so_order_date__range=[from_date, to_date])
        elif from_date:
            q &= Q(so_order_date__gte=from_date)
        elif to_date:
            q &= Q(so_order_date__lte=to_date)

        if salesperson_id:
            q &= Q(so_sales_person_id_id=salesperson_id)
        if customer_id:
            q &= Q(so_cutomer_id_id=customer_id)
        if supplier_id:
            q &= Q(so_supplier_id_id=supplier_id)

        orders_qs = (
            order_model.objects
            .filter(q)
            .order_by(
                "so_sales_person_id_id",
                "so_cutomer_id_id",
                "so_supplier_id_id",
                "so_order_date",
                "id",
            )
        )

        order_rows = orders_qs.values(
            "id",
            "so_code",
            "so_order_date",
            "so_cus_pono",
            "so_cus_po_date",
            "so_sup_scno",
            "so_sup_sc_date",
            "so_cus_currency",
            "so_commision",
            "so_approval",
            "so_discount",
            "so_remarks",
            "so_sales_person_id",
            "so_sales_person_id__display_name",
            "so_sales_person_id__first_name",
            "so_sales_person_id__last_name",
            "so_sales_person_id__username",
            "so_cutomer_id",
            "so_cutomer_id__com_displayname",
            "so_cutomer_id__com_name",
            "so_supplier_id",
            "so_supplier_id__com_displayname",
            "so_supplier_id__com_name",
        )

        for order in order_rows.iterator(chunk_size=5000):
            sp_id   = order["so_sales_person_id"] or 0
            cust_id = order["so_cutomer_id"] or 0
            supp_id = order["so_supplier_id"] or 0

            # ---- Sales Person node ----
            sp_key = f"sp_{sp_id}"
            if sp_key not in added_nodes:
                sp_name = self._person_name(order) if order["so_sales_person_id"] else "Unassigned Sales Person"
                flat_tree.append(self._report_node({
                    "id":          sp_key,
                    "parentId":    None,
                    "nodeType":    "sales_person",
                    "displayName": sp_name,
                    "salesPerson": sp_name,
                }))
                nodes_by_id[sp_key] = flat_tree[-1]
                added_nodes.add(sp_key)

            # ---- Customer node ----
            cust_key = f"{sp_key}_cust_{cust_id}"
            if cust_key not in added_nodes:
                cname = (
                    order["so_cutomer_id__com_displayname"]
                    or order["so_cutomer_id__com_name"]
                    or (f"Customer #{cust_id}" if order["so_cutomer_id"] else "Unassigned Customer")
                )
                flat_tree.append(self._report_node({
                    "id":          cust_key,
                    "parentId":    sp_key,
                    "nodeType":    "customer",
                    "displayName": cname,
                    "customer":    cname,
                }))
                nodes_by_id[cust_key] = flat_tree[-1]
                added_nodes.add(cust_key)

            # ---- Supplier node ----
            supp_key = f"{cust_key}_supp_{supp_id}"
            if supp_key not in added_nodes:
                sname = (
                    order["so_supplier_id__com_displayname"]
                    or order["so_supplier_id__com_name"]
                    or (f"Supplier #{supp_id}" if order["so_supplier_id"] else "Unassigned Supplier")
                )
                flat_tree.append(self._report_node({
                    "id":          supp_key,
                    "parentId":    cust_key,
                    "nodeType":    "supplier",
                    "displayName": sname,
                    "supplier":    sname,
                }))
                nodes_by_id[supp_key] = flat_tree[-1]
                added_nodes.add(supp_key)

            # ---- Order (scNo) node ----
            order_id  = order["id"]
            order_key = f"{supp_key}_ord_{tk}_{order_id}"
            if order_key not in added_nodes:
                sc_no = order["so_sup_scno"] or order["so_code"] or f"Order #{order_id}"
                flat_tree.append(self._report_node({
                    "id":             order_key,
                    "parentId":       supp_key,
                    "nodeType":       "order",
                    "displayName":    sc_no,
                    "scNo":           sc_no,
                    "scDate":         self._iso(order["so_sup_sc_date"]),
                    "orderDate":      self._iso(order["so_order_date"]),
                    "customerPoNo":   order["so_cus_pono"] or "",
                    "customerPoDate": self._iso(order["so_cus_po_date"]),
                    "remarks":        order["so_remarks"] or "",
                    "commission":     self._decimal(order["so_commision"]),
                    "commPercent":    self._decimal(order["so_commision"]),
                    "currency":       str(order["so_cus_currency"] or ""),
                    "discount":       self._decimal(order["so_discount"]),
                    "approvalStatus": order["so_approval"],
                }))
                nodes_by_id[order_key] = flat_tree[-1]
                added_nodes.add(order_key)

            order_parent_keys[(tk, order_id)] = order_key
            order_meta[(tk, order_id)] = {
                "scDate":      self._iso(order["so_sup_sc_date"]),
                "currency":    str(order["so_cus_currency"] or ""),
                "commPercent": self._decimal(order["so_commision"]),
            }
            parent_chain_by_order[(tk, order_id)] = (sp_key, cust_key, supp_key, order_key)

        print("order_rows", orders_qs.values("id"))
        print("count_of_order_rows", orders_qs.values("id").count())
        
        # ---- Order Details (product) nodes ----
        detail_rows = (
            detail_model.objects
            .filter(agen_trad_po_id__in=orders_qs.values("id"))
            .order_by("agen_trad_po_id", "id")
            .values(
                "id",
                "agen_trad_po_id",
                "product_id__p_name",
                "category_id__pg_name",
                "quantity",
                "pending_quantity",
                "ship_issued_quantity",
                "return_quantity",
                "close_quantity",
                "price",
                "selling_price",
                "currency_id",
                "uom",
                "packing",
                "customer_des",
                "design_detail",
                "discount_per",
                "pc_catalogue_code",
            )
        )
        # print("detail_rows", detail_rows)
        print("count_of_detail_rows", detail_rows.count())

        for detail in detail_rows.iterator(chunk_size=10000):
            key       = (tk, detail["agen_trad_po_id"])
            order_key = order_parent_keys.get(key)
            if not order_key:
                continue

            meta         = order_meta.get(key, {})
            product_name = detail["product_id__p_name"] or f"Product #{detail['id']}"
            quantity     = self._decimal(detail["quantity"])
            price        = self._decimal(detail["price"])
            amount       = quantity * price
            comm_pct     = meta.get("commPercent", 0.0)
            comm_amount  = amount * comm_pct / 100 if comm_pct else 0.0

            flat_tree.append(self._report_node({
                "id":                  f"prod_{tk}_{detail['id']}",
                "parentId":            order_key,
                "nodeType":            "product",
                "displayName":         product_name,
                "product":             product_name,
                "productName":         product_name,
                "category":            detail["category_id__pg_name"] or "",
                "quantity":            quantity,
                "pendingQuantity":     self._decimal(detail["pending_quantity"]),
                "issuedQuantity":      self._decimal(detail["ship_issued_quantity"]),
                "returnQuantity":      self._decimal(detail["return_quantity"]),
                "closeQuantity":       self._decimal(detail["close_quantity"]),
                "price":               price,
                "sellingPrice":        self._decimal(detail["selling_price"]),
                "amount":              amount,
                "commPercent":         comm_pct,
                "commAmount":          comm_amount,
                "currency":            str(detail["currency_id"] or meta.get("currency", "")),
                "uom":                 detail["uom"] or "",
                "packing":             detail["packing"] or "",
                "customerDescription": detail["customer_des"] or "",
                "designDetails":       detail["design_detail"] or "",
                "discountPer":         self._decimal(detail["discount_per"]),
                "catalogueCode":       detail["pc_catalogue_code"] or "",
                "scDate":              meta.get("scDate"),
            }))

            # Roll totals up the parent chain
            self._add_totals(
                nodes_by_id,
                parent_chain_by_order.get(key, ()),
                quantity, amount, comm_amount,
            )

    # =========================================================================
    # Build nested response  (same structure as the original API)
    # =========================================================================

    def _nested_report(self, flat_tree):
        sales_people    = []
        sales_by_id     = {}
        customers_by_id = {}
        suppliers_by_id = {}
        orders_by_id    = {}

        for node in flat_tree:
            node_type = node.get("nodeType")

            if node_type == "sales_person":
                sales_node = {
                    "salesPerson": node.get("salesPerson") or node.get("displayName", ""),
                    **self._summary_columns(node),
                    "customer": [],
                }
                sales_people.append(sales_node)
                sales_by_id[node["id"]] = sales_node

            elif node_type == "customer":
                parent = sales_by_id.get(node.get("parentId"))
                if not parent:
                    continue
                customer_node = {
                    "Customer": node.get("customer") or node.get("displayName", ""),
                    **self._summary_columns(node),
                    "Supplier": [],
                }
                parent["customer"].append(customer_node)
                customers_by_id[node["id"]] = customer_node

            elif node_type == "supplier":
                parent = customers_by_id.get(node.get("parentId"))
                if not parent:
                    continue
                supplier_node = {
                    "SupplierName": node.get("supplier") or node.get("displayName", ""),
                    **self._summary_columns(node),
                    "scNo": [],
                }
                parent["Supplier"].append(supplier_node)
                suppliers_by_id[node["id"]] = supplier_node

            elif node_type == "order":
                parent = suppliers_by_id.get(node.get("parentId"))
                if not parent:
                    continue
                order_node = {
                    "scNO":           node.get("scNo") or node.get("displayName", ""),
                    "scDate":         node.get("scDate"),
                    "orderDate":      node.get("orderDate"),
                    "customerPoNo":   node.get("customerPoNo", ""),
                    "customerPoDate": node.get("customerPoDate"),
                    "remarks":        node.get("remarks", ""),
                    "commission":     node.get("commission", 0.0),
                    "discount":       node.get("discount", 0.0),
                    "approvalStatus": node.get("approvalStatus"),
                    **self._summary_columns(node),
                    "products": [],
                }
                parent["scNo"].append(order_node)
                orders_by_id[node["id"]] = order_node

            elif node_type == "product":
                parent = orders_by_id.get(node.get("parentId"))
                if not parent:
                    continue
                parent["products"].append({
                    "product":             node.get("product") or node.get("productName") or node.get("displayName", ""),
                    "productName":         node.get("productName", ""),
                    "category":            node.get("category", ""),
                    "quantity":            node.get("quantity", 0.0),
                    "pendingQuantity":     node.get("pendingQuantity", 0.0),
                    "issuedQuantity":      node.get("issuedQuantity", 0.0),
                    "returnQuantity":      node.get("returnQuantity", 0.0),
                    "closeQuantity":       node.get("closeQuantity", 0.0),
                    "uom":                 node.get("uom", ""),
                    "price":               node.get("price", 0.0),
                    "sellingPrice":        node.get("sellingPrice", 0.0),
                    "amount":              node.get("amount", 0.0),
                    "commPercent":         node.get("commPercent", 0.0),
                    "commAmount":          node.get("commAmount", 0.0),
                    "currency":            node.get("currency", ""),
                    "packing":             node.get("packing", ""),
                    "customerDescription": node.get("customerDescription", ""),
                    "designDetails":       node.get("designDetails", ""),
                    "discountPer":         node.get("discountPer", 0.0),
                    "catalogueCode":       node.get("catalogueCode", ""),
                    "scDate":              node.get("scDate"),
                })

        return sales_people

    # =========================================================================
    # Utility methods
    # =========================================================================

    def _int_param(self, request, name, required=False):
        value = request.query_params.get(name)
        if value in (None, ""):
            if required:
                return Response(
                    {"Error": f"{name} is a required parameter."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            return None
        try:
            return int(value)
        except (TypeError, ValueError):
            return Response(
                {"Error": f"{name} must be an integer."},
                status=status.HTTP_400_BAD_REQUEST,
            )

    def _add_months(self, date_value, months):
        month_index = date_value.month - 1 + months
        year = date_value.year + month_index // 12
        month = month_index % 12 + 1
        return date_value.replace(year=year, month=month)

    def _parse_duration_and_dates(self, request):
        duration = request.query_params.get("duration")
        today = datetime.date.today()
        
        from_date_str = request.query_params.get("start_date") or request.query_params.get("from_date")
        to_date_str = request.query_params.get("end_date") or request.query_params.get("to_date")

        # If both dates are provided in query parameters, process custom range directly
        if from_date_str and to_date_str:
            try:
                from_date = datetime.datetime.strptime(from_date_str, "%Y-%m-%d").date()
                to_date = datetime.datetime.strptime(to_date_str, "%Y-%m-%d").date()
            except ValueError:
                return None, None, "Invalid date format. Use YYYY-MM-DD."
            if from_date > to_date:
                return None, None, "start_date/from_date cannot be greater than end_date/to_date."
            return from_date, to_date, None
        
        if not duration:
            duration = "all"
        
        duration = str(duration).lower().strip()
        
        if duration in ("this month", "1"):
            from_date = today.replace(day=1)
            next_month = from_date + datetime.timedelta(days=32)
            to_date = next_month.replace(day=1) - datetime.timedelta(days=1)
            return from_date, to_date, None
            
        elif duration in ("last month", "2"):
            first_of_this_month = today.replace(day=1)
            to_date = first_of_this_month - datetime.timedelta(days=1)
            from_date = to_date.replace(day=1)
            return from_date, to_date, None
            
        elif duration in ("last 3 months", "3"):
            from_date = self._add_months(today.replace(day=1), -3)
            to_date = today
            return from_date, to_date, None
            
        elif duration in ("last 6 months", "4"):
            from_date = self._add_months(today.replace(day=1), -6)
            to_date = today
            return from_date, to_date, None
            
        elif duration in ("last 9 months", "5"):
            from_date = self._add_months(today.replace(day=1), -9)
            to_date = today
            return from_date, to_date, None
            
        elif duration in ("last 1 year", "6"):
            from_date = self._add_months(today.replace(day=1), -12)
            to_date = today
            return from_date, to_date, None
            
        elif duration in ("custom date", "custom", "7"):
            if not from_date_str or not to_date_str:
                return None, None, "start_date/from_date and end_date/to_date must be provided when duration is custom date."
            try:
                from_date = datetime.datetime.strptime(from_date_str, "%Y-%m-%d").date()
                to_date = datetime.datetime.strptime(to_date_str, "%Y-%m-%d").date()
            except ValueError:
                return None, None, "Invalid date format. Use YYYY-MM-DD."
            if from_date > to_date:
                return None, None, "start_date/from_date cannot be greater than end_date/to_date."
            return from_date, to_date, None
            
        elif duration in ("all", "0"):
            return None, None, None
            
        else:
            return None, None, f"Invalid duration option: '{duration}'"

    def _decimal(self, value):
        return float(value) if value is not None else 0.0

    def _iso(self, value):
        return value.isoformat() if value else None

    def _person_name(self, order):
        full_name = (
            f"{order['so_sales_person_id__first_name'] or ''} "
            f"{order['so_sales_person_id__last_name'] or ''}"
        ).strip()
        return (
            order["so_sales_person_id__display_name"]
            or full_name
            or order["so_sales_person_id__username"]
            or f"Sales Person #{order['so_sales_person_id']}"
        )

    def _report_node(self, values):
        node = {
            "salesPerson": "",
            "customer":    "",
            "supplier":    "",
            "scNo":        "",
            "scDate":      None,
            "quantity":    0.0,
            "uom":         "",
            "price":       0.0,
            "amount":      0.0,
            "commPercent": 0.0,
            "commAmount":  0.0,
            "currency":    "",
            "product":     "",
        }
        node.update(values)
        return node

    def _add_totals(self, nodes_by_id, node_ids, quantity, amount, comm_amount):
        for node_id in node_ids:
            node = nodes_by_id.get(node_id)
            if not node:
                continue
            node["quantity"]   = self._decimal(node.get("quantity"))   + quantity
            node["amount"]     = self._decimal(node.get("amount"))     + amount
            node["commAmount"] = self._decimal(node.get("commAmount")) + comm_amount

    def _summary_columns(self, node):
        return {
            "quantity":    node.get("quantity",    0.0),
            "amount":      node.get("amount",      0.0),
            "commPercent": node.get("commPercent", 0.0),
            "commAmount":  node.get("commAmount",  0.0),
        }

