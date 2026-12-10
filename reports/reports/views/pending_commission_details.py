import logging
from datetime import date, datetime, timedelta
from decimal import Decimal
from django.conf import settings
from django.db.models import Q, Value, Subquery, OuterRef, F, ExpressionWrapper, DecimalField
from django.db.models.functions import Coalesce
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication
from drf_spectacular.utils import extend_schema

# Model imports
from agencyapp.models import (
    TblShipmentHeader,
    TblShipmentDetails,
    TblMasterOrder,
    TblOrderDetails,
    TblGeneratedebitnote,
    TblCommissionrecieve
)
from configapp.models import TblCurrencyMaster

logger = logging.getLogger(__name__)

class PendingCommissionDetailsReportRequestSerializer(serializers.Serializer):
    order_type = serializers.IntegerField(required=False, allow_null=True, default=1)
    customer = serializers.IntegerField(required=False, allow_null=True)
    supplier = serializers.IntegerField(required=False, allow_null=True)
    duration = serializers.IntegerField(required=False, allow_null=True)
    from_date = serializers.DateField(required=False, allow_null=True)
    to_date = serializers.DateField(required=False, allow_null=True)

    def validate(self, attrs):
        duration = attrs.get('duration')
        if duration == 7:
            from_date = attrs.get('from_date')
            to_date = attrs.get('to_date')
            if not from_date or not to_date:
                raise serializers.ValidationError(
                    "from_date and to_date are required when duration is 7 (Custom Date)."
                )
        return attrs

class PendingCommissionDetailsReportResponseSerializer(serializers.Serializer):
    success = serializers.BooleanField(default=True)
    message = serializers.CharField(default="Pending Commission Details Report generated successfully.")
    summary = serializers.DictField()
    data = serializers.ListField()

class PendingCommissionDetailsReportAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=PendingCommissionDetailsReportRequestSerializer,
        responses={200: PendingCommissionDetailsReportResponseSerializer},
        description="Pending Commission Details Report API View"
    )
    def post(self, request, *args, **kwargs):
        serializer = PendingCommissionDetailsReportRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            report = self.generate_report(serializer.validated_data)
            return self.success_response(report["summary"], report["data"])
        except Exception as ex:
            logger.error(f"Error generating pending commission details report: {ex}", exc_info=True)
            return self.error_response(str(ex), status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def generate_report(self, validated_data):
        order_type = validated_data.get("order_type")
        if order_type in (None, "", 0):
            order_type = 1
        currency_map = self.load_currency_cache()

        if order_type == 1:
            queryset = self.get_agency_queryset(validated_data).distinct()
            summary = self.calculate_agency_db_summary(queryset)
            rows = self.build_agency_report(queryset, currency_map=currency_map)
            for r in rows:
                r["order_type"] = 1
        else:
            raise ValueError("Invalid Order Type.")

        for r in rows:
            r.pop('_sort_date', None)

        tree = self.build_tree(rows, order_type)
        return {"summary": summary, "data": tree}


    def get_agency_queryset(self, filters):
        # Exclude shipments that already have commission received
        received_shipment_ids = TblCommissionrecieve.objects.filter(
            Q(deleted=False) | Q(deleted__isnull=True)
        ).values_list("cr_shipment_id_id", flat=True).distinct()

        # Shipments with Debit Notes raised in TblGeneratedebitnote (Old App rule)
        debit_note_shipment_ids = TblGeneratedebitnote.objects.filter(
            Q(deleted=False) | Q(deleted__isnull=True)
        ).values_list("dn_shipment_id_id", flat=True).distinct()

        queryset = TblShipmentHeader.objects.filter(
            Q(deleted=False) | Q(deleted__isnull=True),
            s_type=1,
            id__in=debit_note_shipment_ids,
        ).exclude(
            id__in=received_shipment_ids
        ).select_related(
            "s_sales_person",
            "s_cust_sup",
            "s_supplier_id",
        ).only(
            "id",
            "s_code",
            "s_inv_no",
            "s_inv_date",
            "s_inv_amt",
            "s_bl_no",
            "s_bl_date",
            "s_etd",
            "s_eta",
            "s_gross_weight",
            "s_container_no",
            "s_departure_port",
            "s_arrival_port",
            "s_mother_vessel",
            "s_fleeder_vessel",
            "s_sales_person__id",
            "s_sales_person__username",
            "s_cust_sup__id",
            "s_cust_sup__com_name",
            "s_supplier_id__id",
            "s_supplier_id__com_name",
        )

        # Subquery to fetch order commission rate
        order_commission_subquery = TblShipmentDetails.objects.filter(
            sd_pid=OuterRef('pk')
        ).values('sd_order_detail_id__agen_trad_po_id__so_commision')[:1]

        queryset = queryset.annotate(
            commission_rate=Subquery(order_commission_subquery)
        ).annotate(
            commission_amt=Coalesce(
                ExpressionWrapper(
                    F('s_inv_amt') * Coalesce(F('commission_rate'), Value(Decimal('0.0'))) / Value(Decimal('100.0')),
                    output_field=DecimalField(max_digits=18, decimal_places=3)
                ),
                Value(Decimal('0.0'))
            )
        )

        queryset = self.apply_agency_filters(queryset, filters)
        return queryset.order_by("-s_inv_date", "-id")

    def build_agency_report(self, queryset, currency_map=None):
        report = []
        currency_map = currency_map or {}

        shipment_ids = [s.id for s in queryset]

        # Step 4: Joins via Shipment Details -> Order Details -> Master Order
        shipment_details = TblShipmentDetails.objects.filter(
            sd_pid__in=shipment_ids
        ).select_related(
            "sd_order_detail_id",
            "sd_order_detail_id__agen_trad_po_id",
        )

        order_by_shipment = {}
        for sd in shipment_details:
            if sd.sd_pid is not None:
                try:
                    pid_val = int(sd.sd_pid)
                    if pid_val not in order_by_shipment:
                        if sd.sd_order_detail_id and sd.sd_order_detail_id.agen_trad_po_id:
                            order_by_shipment[pid_val] = sd.sd_order_detail_id.agen_trad_po_id
                except (ValueError, TypeError):
                    pass

        # Fallback Order lookup by s_order_code
        order_codes = set()
        for shipment in queryset:
            if shipment.id not in order_by_shipment and getattr(shipment, 's_order_code', None):
                order_codes.add(shipment.s_order_code)

        orders_by_code = {}
        if order_codes:
            for ord_obj in TblMasterOrder.objects.filter(so_code__in=list(order_codes)):
                orders_by_code[ord_obj.so_code] = ord_obj

        # Prefetch Debit Notes
        debit_notes = TblGeneratedebitnote.objects.filter(
            dn_shipment_id__in=shipment_ids,
            deleted=False
        )
        dn_by_shipment = {dn.dn_shipment_id_id: dn for dn in debit_notes}

        for shipment in queryset:
            order = order_by_shipment.get(shipment.id)
            if not order and getattr(shipment, 's_order_code', None):
                order = orders_by_code.get(shipment.s_order_code)
            dn = dn_by_shipment.get(shipment.id)

            currency_name = ""
            if order and order.so_cus_currency:
                try:
                    currency_name = currency_map.get(int(order.so_cus_currency), "")
                except (ValueError, TypeError):
                    pass

            invoice_no = shipment.s_inv_no or ""
            invoice_date = self.format_date(shipment.s_inv_date)
            invoice_amt = self.decimal_to_float(shipment.s_inv_amt)
            commission_percent = self.decimal_to_float(getattr(shipment, "commission_rate", None) or 0.0)
            commission_amount = self.decimal_to_float(getattr(shipment, "commission_amt", 0.0))
            commission_received = 0.0
            pending_commission = commission_amount

            debit_note_no = dn.dn_code if dn else ""
            debit_note_date = self.format_date(dn.created_date) if dn else ""

            report.append({
                "id": shipment.id,
                "salesperson_name": shipment.s_sales_person.username if shipment.s_sales_person else "",
                "salesperson_id": shipment.s_sales_person_id or 0,
                "customer_name": shipment.s_cust_sup.com_name if shipment.s_cust_sup else "",
                "customer_id": shipment.s_cust_sup_id or 0,
                "supplier_name": shipment.s_supplier_id.com_name if shipment.s_supplier_id else "",
                "supplier_id": shipment.s_supplier_id_id or 0,
                "shipment_code": shipment.s_code or "",
                "schipment_no": shipment.s_code or "",
                "shipment_no": shipment.s_code or "",
                "invoice_no": invoice_no,
                "invoice_date": invoice_date,
                "inv_date": invoice_date,
                "inv_no_date": f"{invoice_no} & {invoice_date}" if invoice_no or invoice_date else "",
                "invoice_amount": invoice_amt,
                "customer_po": order.so_cus_pono if order else "",
                "supplier_sc_no": order.so_sup_scno if order else "",
                "sc_date": self.format_date(order.so_sup_sc_date) if order else "",
                "currency": currency_name,
                "commission_percent": commission_percent,
                "commission_amount": commission_amount,
                "commission_received": commission_received,
                "pending_commission": pending_commission,
                "debit_note_no": debit_note_no,
                "debit_note_date": debit_note_date,
                "order_code": order.so_code if order else "",
                "order_date": self.format_date(order.so_order_date) if order else "",
                "bl_no": shipment.s_bl_no or "",
                "bl_date": self.format_date(shipment.s_bl_date),
                "etd": self.format_date(shipment.s_etd),
                "eta": self.format_date(shipment.s_eta),
                "gross_weight": self.decimal_to_float(shipment.s_gross_weight),
                "container_no": shipment.s_container_no or "",
                "departure_port": shipment.s_departure_port or "",
                "arrival_port": shipment.s_arrival_port or "",
                "mother_vessel": shipment.s_mother_vessel or "",
                "feeder_vessel": shipment.s_fleeder_vessel or "",
                "_sort_date": shipment.s_inv_date.date() if hasattr(shipment.s_inv_date, "date") else shipment.s_inv_date,
            })

        return report

    def apply_agency_filters(self, queryset, filters):
        customer = filters.get("customer")
        supplier = filters.get("supplier")
        salesperson = filters.get("salesperson")
        if customer:
            queryset = queryset.filter(s_cust_sup_id=customer)
        if supplier:
            queryset = queryset.filter(s_supplier_id_id=supplier)
        if salesperson:
            queryset = queryset.filter(s_sales_person_id=salesperson)
        queryset = self._apply_duration_filter(queryset, filters, "s_inv_date")
        return queryset

    # Kept for backward compat
    def apply_common_filters(self, queryset, filters):
        return self.apply_agency_filters(queryset, filters)

    def _apply_duration_filter(self, queryset, filters, date_field):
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
        elif duration == 3:  # Last 3 months
            start_date = today - timedelta(days=90)
        elif duration == 4:  # Last 6 months
            start_date = today - timedelta(days=180)
        elif duration == 5:  # Last 9 months
            start_date = today - timedelta(days=270)
        elif duration == 6:  # Last 1 year
            start_date = today - timedelta(days=365)
        elif duration == 7:  # Custom date range
            from_date = filters.get("from_date")
            to_date = filters.get("to_date")
            if from_date and to_date:
                return queryset.filter(**{f"{date_field}__range": (from_date, to_date)})
            return queryset
        else:
            return queryset
        return queryset.filter(**{f"{date_field}__gte": start_date})

    # ─── TRADING queryset & builder ───────────────────────────────
    def load_currency_cache(self):
        currency_map = {}
        try:
            currency_map = {
                c.id: c.currency_name or c.currency_code
                for c in TblCurrencyMaster.objects.all()
            }
        except Exception:
            pass
        return currency_map

    def build_tree(self, rows, order_type=None):
        tree = []
        salesperson_map = {}

        for row in rows:
            salesperson_node = self.add_salesperson_node(tree, salesperson_map, row)
            # Agency: Salesperson -> Supplier -> Customer -> Record
            supplier_node = self.add_supplier_node(salesperson_node, row)
            customer_node = self.add_customer_node(supplier_node, row)
            self.add_record_node(customer_node, row)

        for sp in tree:
            sp_invoice = 0.0
            sp_commission = 0.0
            sp_pending = 0.0
            sp_shipments = 0

            for child in sp["children"]:
                if child["type"] == "customer":
                    cust = child
                    cust_invoice = sum((r["invoice_amount"] or 0.0) for r in cust["children"])
                    cust_commission = sum((r["commission_amount"] or 0.0) for r in cust["children"])
                    cust_pending = sum((r["pending_commission"] or 0.0) for r in cust["children"])
                    cust_shipments = len(cust["children"])
                    cust["invoice_amount"] = cust_invoice
                    cust["commission_amount"] = cust_commission
                    cust["pending_commission"] = cust_pending
                    cust["shipment_count"] = cust_shipments
                    sp_invoice += cust_invoice
                    sp_commission += cust_commission
                    sp_pending += cust_pending
                    sp_shipments += cust_shipments
                elif child["type"] == "supplier":
                    supp = child
                    supp_invoice = 0.0
                    supp_commission = 0.0
                    supp_pending = 0.0
                    supp_shipments = 0
                    for cust in supp["children"]:
                        cust_invoice = sum((r["invoice_amount"] or 0.0) for r in cust["children"])
                        cust_commission = sum((r["commission_amount"] or 0.0) for r in cust["children"])
                        cust_pending = sum((r["pending_commission"] or 0.0) for r in cust["children"])
                        cust_shipments = len(cust["children"])
                        cust["invoice_amount"] = cust_invoice
                        cust["commission_amount"] = cust_commission
                        cust["pending_commission"] = cust_pending
                        cust["shipment_count"] = cust_shipments
                        supp_invoice += cust_invoice
                        supp_commission += cust_commission
                        supp_pending += cust_pending
                        supp_shipments += cust_shipments
                    supp["invoice_amount"] = supp_invoice
                    supp["commission_amount"] = supp_commission
                    supp["pending_commission"] = supp_pending
                    supp["shipment_count"] = supp_shipments
                    sp_invoice += supp_invoice
                    sp_commission += supp_commission
                    sp_pending += supp_pending
                    sp_shipments += supp_shipments

            sp["invoice_amount"] = sp_invoice
            sp["commission_amount"] = sp_commission
            sp["pending_commission"] = sp_pending
            sp["shipment_count"] = sp_shipments

        self.clean_tree(tree)
        return tree

    def add_salesperson_node(self, tree, salesperson_map, row):
        salesperson_id = row["salesperson_id"]

        if salesperson_id not in salesperson_map:
            node = {
                "id": salesperson_id,
                "type": "salesperson",
                "salesperson_name": row["salesperson_name"],
                "invoice_amount": 0.0,
                "commission_amount": 0.0,
                "pending_commission": 0.0,
                "shipment_count": 0,
                "children": [],
                "_supplier_map": {}
            }
            salesperson_map[salesperson_id] = node
            tree.append(node)

        return salesperson_map[salesperson_id]

    def add_supplier_node(self, parent_node, row):
        supplier_id = row["supplier_id"]
        supplier_map = parent_node["_supplier_map"]

        if supplier_id not in supplier_map:
            node = {
                "id": supplier_id,
                "type": "supplier",
                "supplier_name": row["supplier_name"],
                "invoice_amount": 0.0,
                "commission_amount": 0.0,
                "pending_commission": 0.0,
                "shipment_count": 0,
                "children": [],
                "_customer_map": {}
            }
            supplier_map[supplier_id] = node
            parent_node["children"].append(node)

        return supplier_map[supplier_id]

    def add_customer_node(self, parent_node, row):
        customer_id = row["customer_id"]
        customer_map = parent_node.setdefault("_customer_map", {})

        if customer_id not in customer_map:
            node = {
                "id": customer_id,
                "type": "customer",
                "customer_name": row["customer_name"],
                "invoice_amount": 0.0,
                "commission_amount": 0.0,
                "pending_commission": 0.0,
                "shipment_count": 0,
                "children": []
            }
            customer_map[customer_id] = node
            parent_node["children"].append(node)

        return customer_map[customer_id]

    def add_record_node(self, parent_node, row):
        record = {
            "id": row["id"],
            "type": "record",
            "salesperson_name": row["salesperson_name"],
            "customer_name": row["customer_name"],
            "supplier_name": row["supplier_name"],
            "shipment_code": row["shipment_code"],
            "schipment_no": row.get("schipment_no", ""),
            "shipment_no": row.get("shipment_no", ""),
            "invoice_no": row["invoice_no"],
            "invoice_date": row["invoice_date"],
            "inv_date": row.get("inv_date", ""),
            "inv_no_date": row.get("inv_no_date", ""),
            "invoice_amount": row["invoice_amount"],
            "customer_po": row["customer_po"],
            "supplier_sc_no": row["supplier_sc_no"],
            "sc_date": row.get("sc_date", ""),
            "currency": row["currency"],
            "commission_percent": row.get("commission_percent", 0.0),
            "commission_amount": row["commission_amount"],
            "commission_received": row["commission_received"],
            "pending_commission": row["pending_commission"],
            "debit_note_no": row["debit_note_no"],
            "debit_note_date": row["debit_note_date"],
            "order_code": row["order_code"],
            "order_date": row["order_date"],
            "bl_no": row["bl_no"],
            "bl_date": row["bl_date"],
            "etd": row["etd"],
            "eta": row["eta"],
            "gross_weight": row["gross_weight"],
            "container_no": row["container_no"],
            "departure_port": row["departure_port"],
            "arrival_port": row["arrival_port"],
            "mother_vessel": row["mother_vessel"],
            "feeder_vessel": row["feeder_vessel"],
        }
        parent_node["children"].append(record)

    def calculate_agency_db_summary(self, queryset):
        from django.db.models import Sum
        total_records = queryset.count()
        aggs = queryset.aggregate(
            total_invoice=Sum('s_inv_amt'),
            total_commission=Sum('commission_amt')
        )
        return {
            "total_shipments": total_records,
            "invoice_amount": float(aggs['total_invoice'] or 0.0),
            "commission_amount": float(aggs['total_commission'] or 0.0),
            "commission_received": 0.0,
            "pending_commission": float(aggs['total_commission'] or 0.0)
        }

    # Alias kept for backward compatibility
    def calculate_db_summary(self, queryset):
        return self.calculate_agency_db_summary(queryset)

    def calculate_rows_summary(self, rows):
        return {
            "total_shipments": len(rows),
            "invoice_amount": sum((row.get("invoice_amount") or 0.0) for row in rows),
            "commission_amount": sum((row.get("commission_amount") or 0.0) for row in rows),
            "commission_received": sum((row.get("commission_received") or 0.0) for row in rows),
            "pending_commission": sum((row.get("pending_commission") or 0.0) for row in rows),
        }

    def calculate_summary(self, rows):
        return self.calculate_rows_summary(rows)

    def safe_value(self, value, default=""):
        if value is None:
            return default
        return value

    def success_response(self, summary, data):
        return Response(
            {
                "success": True,
                "message": "Pending Commission Details Report Generated Successfully.",
                "summary": summary,
                "data": data
            },
            status=status.HTTP_200_OK
        )

    def error_response(self, message, status_code=400):
        return Response(
            {
                "success": False,
                "message": message,
                "summary": {},
                "data": []
            },
            status=status_code
        )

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

    def clean_tree(self, tree):
        for sp in tree:
            sp.pop("_supplier_map", None)
            for child in sp.get("children", []):
                child.pop("_customer_map", None)
                for cust in child.get("children", []):
                    cust.pop("_customer_map", None)
        return tree
