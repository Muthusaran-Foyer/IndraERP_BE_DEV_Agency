import datetime
from django.db.models import Q
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes

from agencyapp import models as app_models
from configapp import models as config_models


class PendingScheduleForOrderDetailsReportAPI(APIView):
    """
    Pending Schedule For The Order Details Report API.
    Returns orders and items that do not have any schedule.
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(name='order_type', type=OpenApiTypes.INT, required=True, description="1 = Agency, 2 = Trading, 3 = Store"),
            OpenApiParameter(name='duration', type=OpenApiTypes.INT, required=False, description="1 = This Month, 2 = Last Month, 3 = Last 3 Months, 4 = Last 6 Months, 5 = Last 9 Months, 6 = Last 1 Year, 7 = Custom Date"),
            OpenApiParameter(name='from_date', type=OpenApiTypes.STR, required=False, description="Required when duration = 7 (format: YYYY-MM-DD)"),
            OpenApiParameter(name='to_date', type=OpenApiTypes.STR, required=False, description="Required when duration = 7 (format: YYYY-MM-DD)"),
            OpenApiParameter(name='customer_id', type=OpenApiTypes.INT, required=False, description="Filter by Customer ID"),
            OpenApiParameter(name='supplier_id', type=OpenApiTypes.INT, required=False, description="Filter by Supplier ID"),
            OpenApiParameter(name='product_id', type=OpenApiTypes.INT, required=False, description="Filter by Product ID"),
            OpenApiParameter(name='response_format', type=OpenApiTypes.STR, required=False, description="Use 'flat' for id/parentId tree rows"),
        ],
        responses={200: OpenApiTypes.OBJECT},
        description="Returns Pending Schedule For The Order Details Report data grouped hierarchically."
    )
    def get(self, request, *args, **kwargs):
        try:
            order_type = self._int_param(request, "order_type", required=False)
            if isinstance(order_type, Response):
                return order_type
            if order_type and order_type not in (1, 2, 3):
                return Response({"Error": "order_type must be one of 1, 2, or 3."}, status=status.HTTP_400_BAD_REQUEST)

            duration = self._int_param(request, "duration")
            if isinstance(duration, Response):
                return duration
            from_date, to_date, date_error = self._date_range(
                duration,
                request.query_params.get('from_date'),
                request.query_params.get('to_date')
            )
            if date_error:
                return Response({"Error": date_error}, status=status.HTTP_400_BAD_REQUEST)

            customer_id = self._int_param(request, "customer_id")
            supplier_id = self._int_param(request, "supplier_id")
            product_id = self._int_param(request, "product_id")
            for value in (customer_id, supplier_id, product_id):
                if isinstance(value, Response):
                    return value

            # 1. Get scheduled order IDs (exclusion list)
            scheduled_order_ids = set(
                app_models.TblSchedule.objects.filter(deleted=False, sh_order_id__isnull=False)
                .values_list('sh_order_id_id', flat=True)
            )

            # 2. Build filters for order headers
            orders_filter = Q(so_order_type=order_type, deleted=False)
            if from_date and to_date:
                orders_filter &= Q(so_order_date__range=[from_date, to_date])
            if customer_id:
                orders_filter &= Q(so_cutomer_id_id=customer_id)
            if supplier_id:
                orders_filter &= Q(so_supplier_id_id=supplier_id)

            unscheduled_orders = (
                app_models.TblMasterOrder.objects.filter(orders_filter)
                .exclude(id__in=scheduled_order_ids)
            )

            # 3. Query details
            details_filter = Q(agen_trad_po_id__in=unscheduled_orders)
            if product_id:
                details_filter &= Q(product_id_id=product_id)

            details_qs = (
                app_models.TblOrderDetails.objects.filter(details_filter)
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

            # 4. Map UOMs
            uoms = config_models.TblMasterUom.objects.filter(deleted=False)
            uom_map = {str(u.id): u.uom_name for u in uoms}

            flat_tree = []
            added_nodes = set()
            nodes_by_id = {}

            # 5. Populate and shape the tree hierarchy
            for detail in details_qs.iterator(chunk_size=5000):
                header = detail.agen_trad_po_id
                if not header or not header.so_cutomer_id or not header.so_supplier_id:
                    continue

                cust = header.so_cutomer_id
                cust_id = cust.id
                cust_name = cust.com_displayname or cust.com_name or f"Customer #{cust_id}"

                supp = header.so_supplier_id
                supp_id = supp.id
                supp_name = supp.com_displayname or supp.com_name or f"Supplier #{supp_id}"

                order_id = header.id
                order_code = header.so_code or f"Order #{order_id}"

                # Level 1: Customer Grouping
                cust_key = f"customer_{cust_id}"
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

                # Level 2: Grouping (Supplier or Order based on type)
                if order_type == 1:
                    # Agency
                    l2_key = f"customer_{cust_id}_supplier_{supp_id}"
                    if l2_key not in added_nodes:
                        l2_node = self._report_node({
                            "id": l2_key,
                            "parentId": cust_key,
                            "nodeType": "supplier",
                            "displayName": supp_name,
                            "supplier": supp_name,
                        })
                        flat_tree.append(l2_node)
                        nodes_by_id[l2_key] = l2_node
                        added_nodes.add(l2_key)
                else:
                    # Trading or Store
                    l2_key = f"customer_{cust_id}_order_{order_id}"
                    if l2_key not in added_nodes:
                        l2_node = self._report_node({
                            "id": l2_key,
                            "parentId": cust_key,
                            "nodeType": "order",
                            "displayName": f"{supp_name} / {order_code}",
                            "supplier": supp_name,
                            "order_id": order_code,
                        })
                        flat_tree.append(l2_node)
                        nodes_by_id[l2_key] = l2_node
                        added_nodes.add(l2_key)

                # Level 3: Leaf (Product Item)
                prod_name = detail.product_id.p_name if detail.product_id else f"Product #{detail.id}"
                open_quantity = self._decimal(detail.pending_quantity)
                order_qty = self._decimal(detail.quantity)
                price = self._decimal(detail.price)
                open_qty_amount = open_quantity * price
                order_qty_amount = order_qty * price
                uom_desc = uom_map.get(str(detail.uom), detail.uom or "")

                prod_node = self._report_node({
                    "id": f"general_{detail.id}",
                    "parentId": l2_key,
                    "nodeType": "product",
                    "displayName": prod_name,
                    "customer_po_number": header.so_cus_pono or "",
                    "sc_no": header.so_sup_scno or "",
                    "sc_date": self._iso_date(header.so_sup_sc_date),
                    "product_name": prod_name,
                    "open_quantity": open_quantity,
                    "order_qty": order_qty,
                    "open_qty_amount": open_qty_amount,
                    "uom": uom_desc,
                    "unit_price": price,
                    "order_qty_amount": order_qty_amount,
                    "order_id": order_code,
                    "order_date": self._iso_date(header.so_order_date),
                    "customer_po_date": self._iso_date(header.so_cus_po_date),
                })
                flat_tree.append(prod_node)

                # Aggregate totals to Level 1 and Level 2
                self._add_totals(nodes_by_id[cust_key], open_quantity, order_qty, open_qty_amount, order_qty_amount)
                self._add_totals(nodes_by_id[l2_key], open_quantity, order_qty, open_qty_amount, order_qty_amount)

            if request.query_params.get('response_format') == 'flat':
                return Response(flat_tree, status=status.HTTP_200_OK)
            return Response(self._nested_pending_report(flat_tree, order_type), status=status.HTTP_200_OK)

        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    def _int_param(self, request, name, required=False):
        value = request.query_params.get(name)
        if value in (None, ""):
            if required:
                return Response({"Error": f"{name} is a required parameter."}, status=status.HTTP_400_BAD_REQUEST)
            return None
        try:
            return int(value)
        except (TypeError, ValueError):
            return Response({"Error": f"{name} must be an integer."}, status=status.HTTP_400_BAD_REQUEST)

    def _date_range(self, duration, from_date_str, to_date_str):
        if duration is None:
            return None, None, None
        if duration not in (1, 2, 3, 4, 5, 6, 7):
            return None, None, "duration must be one of 1, 2, 3, 4, 5, 6, or 7."

        today = datetime.date.today()
        if duration == 1:
            return today.replace(day=1), today, None
        if duration == 2:
            last_month_end = today.replace(day=1) - datetime.timedelta(days=1)
            return last_month_end.replace(day=1), last_month_end, None
        if duration in (3, 4, 5):
            return self._add_months(today.replace(day=1), -duration), today, None
        if duration == 6:
            return self._add_months(today.replace(day=1), -12), today, None

        if not from_date_str or not to_date_str:
            return None, None, "from_date and to_date are required when duration = 7."
        try:
            from_date = datetime.datetime.strptime(from_date_str, "%Y-%m-%d").date()
            to_date = datetime.datetime.strptime(to_date_str, "%Y-%m-%d").date()
        except ValueError:
            return None, None, "Invalid from_date or to_date format. Use YYYY-MM-DD."
        if from_date > to_date:
            return None, None, "from_date cannot be greater than to_date."
        return from_date, to_date, None

    def _add_months(self, date_value, months):
        month_index = date_value.month - 1 + months
        year = date_value.year + month_index // 12
        month = month_index % 12 + 1
        return date_value.replace(year=year, month=month)

    def _decimal(self, value):
        return float(value) if value is not None else 0.0

    def _iso_date(self, value):
        return value.date().isoformat() if hasattr(value, "date") else (value.isoformat() if value else None)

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
            "open_quantity": 0.0,
            "order_qty": 0.0,
            "open_qty_amount": 0.0,
            "uom": "",
            "unit_price": 0.0,
            "order_qty_amount": 0.0,
            "order_id": "",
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
                    "suppliers" if order_type == 1 else "orders": [],
                }
                customers.append(customer_node)
                customers_by_id[node["id"]] = customer_node

            elif node_type in ("supplier", "order"):
                parent = customers_by_id.get(node.get("parentId"))
                if not parent:
                    continue
                if node_type == "supplier":
                    l2_node = {
                        "SupplierName": node.get("supplier") or node.get("displayName", ""),
                        "open_quantity": node.get("open_quantity", 0.0),
                        "order_qty": node.get("order_qty", 0.0),
                        "open_qty_amount": node.get("open_qty_amount", 0.0),
                        "order_qty_amount": node.get("order_qty_amount", 0.0),
                        "products": [],
                    }
                    parent["suppliers"].append(l2_node)
                else: # order
                    l2_node = {
                        "SupplierName": node.get("supplier", ""),
                        "OrderCode": node.get("order_id") or node.get("displayName", ""),
                        "open_quantity": node.get("open_quantity", 0.0),
                        "order_qty": node.get("order_qty", 0.0),
                        "open_qty_amount": node.get("open_qty_amount", 0.0),
                        "order_qty_amount": node.get("order_qty_amount", 0.0),
                        "products": [],
                    }
                    parent["orders"].append(l2_node)
                level2_by_id[node["id"]] = l2_node

            elif node_type == "product":
                parent = level2_by_id.get(node.get("parentId"))
                if not parent:
                    continue
                parent["products"].append({
                    "product": node.get("product_name") or node.get("displayName", ""),
                    "productName": node.get("product_name", ""),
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
                    "orderDate": node.get("order_date"),
                    "customerPoDate": node.get("customer_po_date"),
                })

        return customers
