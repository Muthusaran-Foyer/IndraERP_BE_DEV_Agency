import logging
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal

from django.db.models import Q, Sum
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication
from drf_spectacular.utils import extend_schema

# Agency has no dedicated PO header — agency orders are tracked via TblMasterOrder directly
from agencyapp.models import TblMasterOrder

logger = logging.getLogger(__name__)


class SupplierPOStatusReportRequestSerializer(serializers.Serializer):
    order_type = serializers.IntegerField(required=False, allow_null=True, default=1)
    supplier = serializers.IntegerField(required=False, allow_null=True)
    po_number = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    duration = serializers.IntegerField(required=False, allow_null=True)
    from_date = serializers.DateField(required=False, allow_null=True)
    to_date = serializers.DateField(required=False, allow_null=True)
    po_status_filter = serializers.CharField(required=False, allow_null=True, allow_blank=True, default="all")

    def validate(self, attrs):
        duration = attrs.get("duration")
        if duration == 7:
            from_date = attrs.get("from_date")
            to_date = attrs.get("to_date")
            if not from_date or not to_date:
                raise serializers.ValidationError(
                    "from_date and to_date are required when duration is 7 (Custom Date)."
                )
        return attrs


class SupplierPOStatusReportResponseSerializer(serializers.Serializer):
    success = serializers.BooleanField(default=True)
    message = serializers.CharField(default="Supplier PO Status Report")
    summary = serializers.DictField()
    data = serializers.ListField()


class SupplierPOStatusReportAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=SupplierPOStatusReportRequestSerializer,
        responses={200: SupplierPOStatusReportResponseSerializer},
        description="Supplier Purchase Order Status Report"
    )
    def post(self, request, *args, **kwargs):
        serializer = SupplierPOStatusReportRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            report = self.generate_report(serializer.validated_data)
            return self.success_response(report["summary"], report["data"])
        except Exception as ex:
            logger.error(f"Error generating Supplier PO Status report: {ex}", exc_info=True)
            return self.error_response(str(ex), status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)

    # ─────────────────────────────────────────────────────────────────────────
    # Report entry point
    # ─────────────────────────────────────────────────────────────────────────
    def generate_report(self, validated_data):
        order_type = validated_data.get("order_type")
        if order_type in (None, "", 0):
            order_type = 1
        po_status_filter = (validated_data.get("po_status_filter") or "all").lower().strip()

        if order_type == 1:
            rows = self.build_agency_rows(validated_data)
            for r in rows:
                r["order_type"] = 1
        else:
            raise ValueError("Invalid Order Type.")

        # Apply PO Status Filter (all / open / closed)
        if po_status_filter in ("open", "open_only"):
            rows = [r for r in rows if (r.get("balance_quantity") or 0.0) > 0]
        elif po_status_filter in ("closed", "closed_only"):
            rows = [r for r in rows if (r.get("balance_quantity") or 0.0) <= 0]

        summary = self.calculate_summary(rows)
        tree = self.build_tree(rows)
        return {"summary": summary, "data": tree}

    # ─────────────────────────────────────────────────────────────────────────
    # AGENCY  (TblMasterOrder — no dedicated PO table)
    # ─────────────────────────────────────────────────────────────────────────
    def build_agency_rows(self, filters):
        """
        Agency does not have a dedicated PO header table.
        We expose Master Orders (so_order_type=1) as the PO equivalent.
        Supplier PO No → so_sup_scno, Supplier PO Date → so_sup_sc_date,
        Customer Order No → so_cus_pono (fallback so_code), Customer Order Date → so_order_date.
        """
        qs = TblMasterOrder.objects.filter(
            Q(deleted=False) | Q(deleted__isnull=True),
            so_order_type=1,
        ).select_related(
            "so_supplier_id",
            "so_cutomer_id",
        ).order_by("so_supplier_id__com_name", "-so_order_date")

        # Filters
        supplier = filters.get("supplier")
        po_number = filters.get("po_number")
        if supplier:
            qs = qs.filter(so_supplier_id_id=supplier)
        if po_number:
            qs = qs.filter(so_sup_scno__icontains=po_number)
        qs = self._apply_duration(qs, filters, "so_order_date")

        from agencyapp.models import TblOrderDetails
        rows = []
        order_ids = [o.id for o in qs]

        # Fetch order details (products)
        details_qs = TblOrderDetails.objects.filter(
            agen_trad_po_id__in=order_ids
        ).select_related("agen_trad_po_id", "product_id")

        details_by_order = defaultdict(list)
        for d in details_qs:
            details_by_order[d.agen_trad_po_id_id].append(d)

        for order in qs:
            supplier_name = order.so_supplier_id.com_name if order.so_supplier_id else ""
            customer_name = order.so_cutomer_id.com_name if order.so_cutomer_id else ""
            customer_order_no = getattr(order, "so_cus_pono", None) or order.so_code or ""

            details = details_by_order.get(order.id, [])
            if not details:
                rows.append({
                    "id": order.id,
                    "po_id": order.id,
                    "supplier": supplier_name,
                    "supplier_id": order.so_supplier_id_id or 0,
                    "customer": customer_name,
                    "po_number": order.so_sup_scno or "",
                    "supplier_po_no": order.so_sup_scno or "",
                    "supplier_po_date": self.format_date(order.so_sup_sc_date),
                    "customer_order_no": customer_order_no,
                    "customer_order_date": self.format_date(order.so_order_date),
                    "supplier_sc_no": order.so_sup_scno or "",
                    "product_name": "",
                    "product_code": "",
                    "article_no": "",
                    "uom": "",
                    "po_quantity": 0.0,
                    "received_quantity": 0.0,
                    "balance_quantity": 0.0,
                    "unit_price": 0.0,
                    "balance_amount": 0.0,
                    "_sort_date": order.so_order_date,
                })
                continue

            for d in details:
                prod_name = d.product_id.p_name if d.product_id else ""
                prod_code = getattr(d.product_id, "p_code", "") if d.product_id else ""
                article_no = getattr(d, "pd_article_no", "") or getattr(d, "article_no", "") or ""
                uom_name = d.uom or ""
                po_qty = self.decimal_to_float(d.quantity)
                unit_price = self.decimal_to_float(d.price)

                balance_qty = po_qty  # no GI for agency
                balance_amount = balance_qty * unit_price

                rows.append({
                    "id": d.id,
                    "po_id": order.id,
                    "supplier": supplier_name,
                    "supplier_id": order.so_supplier_id_id or 0,
                    "customer": customer_name,
                    "po_number": order.so_sup_scno or "",
                    "supplier_po_no": order.so_sup_scno or "",
                    "supplier_po_date": self.format_date(order.so_sup_sc_date),
                    "customer_order_no": customer_order_no,
                    "customer_order_date": self.format_date(order.so_order_date),
                    "supplier_sc_no": order.so_sup_scno or "",
                    "product_name": prod_name,
                    "product_code": prod_code,
                    "article_no": article_no,
                    "uom": uom_name,
                    "po_quantity": po_qty,
                    "received_quantity": 0.0,
                    "balance_quantity": balance_qty,
                    "unit_price": unit_price,
                    "balance_amount": balance_amount,
                    "_sort_date": order.so_order_date,
                })

        return rows

    # ─────────────────────────────────────────────────────────────────────────
    # TRADING  (TblPurchaseorderheaderTrading)
    # ─────────────────────────────────────────────────────────────────────────
    def _apply_duration(self, queryset, filters, date_field):
        duration = filters.get("duration")
        if not duration:
            return queryset
        today = timezone.now().date()
        if duration == 1:   # This month
            start_date = today.replace(day=1)
            return queryset.filter(**{f"{date_field}__gte": start_date})
        elif duration == 2:  # Last month
            first_day_this_month = today.replace(day=1)
            last_day_last_month = first_day_this_month - timedelta(days=1)
            start_date = last_day_last_month.replace(day=1)
            return queryset.filter(**{f"{date_field}__range": (start_date, last_day_last_month)})
        elif duration == 3:
            start_date = today - timedelta(days=90)
        elif duration == 4:
            start_date = today - timedelta(days=180)
        elif duration == 5:
            start_date = today - timedelta(days=270)
        elif duration == 6:
            start_date = today - timedelta(days=365)
        elif duration == 7:
            from_date = filters.get("from_date")
            to_date = filters.get("to_date")
            if from_date and to_date:
                return queryset.filter(**{f"{date_field}__range": (from_date, to_date)})
            return queryset
        else:
            return queryset
        return queryset.filter(**{f"{date_field}__gte": start_date})

    # ─────────────────────────────────────────────────────────────────────────
    # Tree builder  (Supplier → PO → Product)
    # ─────────────────────────────────────────────────────────────────────────
    def build_tree(self, rows):
        tree = []
        supplier_map = {}

        for row in rows:
            supplier_node = self._get_or_create_supplier_node(tree, supplier_map, row)
            po_node = self._get_or_create_po_node(supplier_node, row)
            self._add_product_node(po_node, row)

        # Roll up totals
        for supp in tree:
            supp_po_qty = supp_rcv = supp_bal = supp_amt = 0.0
            for po in supp["children"]:
                po_qty = sum(p["po_quantity"] or 0.0 for p in po["children"])
                po_rcv = sum(p["received_quantity"] or 0.0 for p in po["children"])
                po_bal = sum(p["balance_quantity"] or 0.0 for p in po["children"])
                po_amt = sum(p["balance_amount"] or 0.0 for p in po["children"])
                po["po_quantity"] = po_qty
                po["received_quantity"] = po_rcv
                po["balance_quantity"] = po_bal
                po["balance_amount"] = po_amt
                supp_po_qty += po_qty
                supp_rcv += po_rcv
                supp_bal += po_bal
                supp_amt += po_amt
            supp["po_quantity"] = supp_po_qty
            supp["received_quantity"] = supp_rcv
            supp["balance_quantity"] = supp_bal
            supp["balance_amount"] = supp_amt

        self._clean_tree(tree)
        return tree

    def _get_or_create_supplier_node(self, tree, supplier_map, row):
        supplier_id = row["supplier_id"]
        key = f"supp_{supplier_id}"
        if key not in supplier_map:
            node = {
                "id": key,
                "parent_id": "0",
                "type": "supplier",
                "supplier": row["supplier"],
                "supplier_name": row["supplier"],
                "po_quantity": 0.0,
                "received_quantity": 0.0,
                "balance_quantity": 0.0,
                "balance_amount": 0.0,
                "children": [],
                "_po_map": {},
            }
            supplier_map[key] = node
            tree.append(node)
        return supplier_map[key]

    def _get_or_create_po_node(self, supplier_node, row):
        po_id = row["po_id"]
        key = f"po_{po_id}"
        po_map = supplier_node["_po_map"]
        if key not in po_map:
            node = {
                "id": key,
                "parent_id": supplier_node["id"],
                "type": "po",
                "po_number": row["po_number"],
                "supplier_po_no": row["supplier_po_no"],
                "supplier_po_date": row["supplier_po_date"],
                "customer_order_no": row["customer_order_no"],
                "customer_order_date": row["customer_order_date"],
                "supplier_sc_no": row["supplier_sc_no"],
                "po_quantity": 0.0,
                "received_quantity": 0.0,
                "balance_quantity": 0.0,
                "balance_amount": 0.0,
                "children": [],
            }
            po_map[key] = node
            supplier_node["children"].append(node)
        return po_map[key]

    def _add_product_node(self, po_node, row):
        node = {
            "id": f"prod_{row['id']}",
            "parent_id": po_node["id"],
            "type": "product",
            "supplier": row["supplier"],
            "customer": row["customer"],
            "po_number": row["po_number"],
            "supplier_po_no": row["supplier_po_no"],
            "supplier_po_date": row["supplier_po_date"],
            "customer_order_no": row["customer_order_no"],
            "customer_order_date": row["customer_order_date"],
            "supplier_sc_no": row["supplier_sc_no"],
            "product_name": row["product_name"],
            "product_code": row.get("product_code", ""),
            "article_no": row.get("article_no", ""),
            "uom": row["uom"],
            "po_quantity": row["po_quantity"],
            "received_quantity": row["received_quantity"],
            "balance_quantity": row["balance_quantity"],
            "unit_price": row["unit_price"],
            "balance_amount": row["balance_amount"],
        }
        po_node["children"].append(node)

    def _clean_tree(self, tree):
        for supp in tree:
            supp.pop("_po_map", None)
        return tree

    # ─────────────────────────────────────────────────────────────────────────
    # Summary
    # ─────────────────────────────────────────────────────────────────────────
    def calculate_summary(self, rows):
        unique_pos = set(row["po_id"] for row in rows)
        open_pos = set(row["po_id"] for row in rows if (row.get("balance_quantity") or 0.0) > 0)
        unique_suppliers = set(row["supplier_id"] for row in rows if row.get("supplier_id"))
        return {
            "po_count": len(unique_pos),
            "open_po_count": len(open_pos),
            "supplier_count": len(unique_suppliers),
            "po_quantity": sum(row.get("po_quantity") or 0.0 for row in rows),
            "received_quantity": sum(row.get("received_quantity") or 0.0 for row in rows),
            "balance_quantity": sum(row.get("balance_quantity") or 0.0 for row in rows),
            "balance_amount": sum(row.get("balance_amount") or 0.0 for row in rows),
        }

    # ─────────────────────────────────────────────────────────────────────────
    # Response helpers
    # ─────────────────────────────────────────────────────────────────────────
    def success_response(self, summary, data):
        return Response(
            {
                "success": True,
                "message": "Supplier PO Status Report",
                "summary": summary,
                "data": data,
            },
            status=status.HTTP_200_OK,
        )

    def error_response(self, message, status_code=400):
        return Response(
            {
                "success": False,
                "message": message,
                "summary": {},
                "data": [],
            },
            status=status_code,
        )

    # ─────────────────────────────────────────────────────────────────────────
    # Utilities
    # ─────────────────────────────────────────────────────────────────────────
    def decimal_to_float(self, value):
        if value is None:
            return 0.0
        try:
            return float(value)
        except Exception:
            return 0.0

    def format_date(self, value):
        if value is None:
            return ""
        if isinstance(value, (datetime, date)):
            return value.strftime("%d-%m-%Y")
        return str(value)
