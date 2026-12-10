import logging
from datetime import date, datetime, timedelta
from decimal import Decimal
from django.conf import settings
from django.db.models import Q
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication
from drf_spectacular.utils import extend_schema


# old api
# Model imports
from agencyapp.models import (
    TblCommissionrecieve,
    TblShipmentHeader,
    TblShipmentDetails,
    TblMasterOrder,
    TblOrderDetails,
    TblGeneratedebitnote
)
from configapp.models import TblCurrencyMaster

logger = logging.getLogger(__name__)

class CommissionReceiptDetailsReportRequestSerializer(serializers.Serializer):
    order_type = serializers.IntegerField(required=False, allow_null=True, default=1)
    register_type = serializers.IntegerField(required=False, default=1)
    salesperson = serializers.IntegerField(required=False, allow_null=True)
    customer = serializers.IntegerField(required=False, allow_null=True)
    supplier = serializers.IntegerField(required=False, allow_null=True)
    duration = serializers.IntegerField(required=False, allow_null=True)
    from_date = serializers.DateField(required=False, allow_null=True)
    to_date = serializers.DateField(required=False, allow_null=True)
    page = serializers.IntegerField(required=False, default=1)
    page_size = serializers.IntegerField(required=False, default=100)

    def validate(self, attrs):
        duration = attrs.get('duration')
        if duration == 7:
            from_date = attrs.get('from_date')
            to_date = attrs.get('to_date')
            if not from_date or not to_date:
                raise serializers.ValidationError("from_date and to_date are required when duration is 7 (Custom Date).")
        return attrs

class CommissionReceiptDetailsReportResponseSerializer(serializers.Serializer):
    success = serializers.BooleanField(default=True)
    message = serializers.CharField(default="Commission Receipt Details Report generated successfully.")
    summary = serializers.DictField()
    data = serializers.ListField()

class CommissionReceiptDetailsReportAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=CommissionReceiptDetailsReportRequestSerializer,
        responses={200: CommissionReceiptDetailsReportResponseSerializer},
        description="Commission Receipt Details Report API View"
    )
    def post(self, request, *args, **kwargs):
        serializer = CommissionReceiptDetailsReportRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            report = self.generate_report(serializer.validated_data)
            return self.success_response(report["data"], summary=report.get("summary"))
        except Exception as ex:
            logger.error(f"Error generating commission receipt details report: {ex}", exc_info=True)
            return self.error_response(str(ex), status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def generate_report(self, validated_data):
        order_type = validated_data.get("order_type")
        if order_type in (None, "", 0):
            order_type = 1
        register_type = validated_data.get("register_type")
        page = validated_data.get("page", 1)
        page_size = validated_data.get("page_size", 100)

        currency_map = self.load_currency_cache()

        if order_type == 1:
            queryset = self.get_agency_queryset(validated_data).distinct()
            summary = self.calculate_db_summary(queryset, 1)
            rows = self.build_agency_report(queryset, currency_map=currency_map)
            for r in rows:
                r["order_type"] = 1
        else:
            raise ValueError("Invalid Order Type.")

        # Remove the temporary _sort_date key from rows to keep output clean
        for r in rows:
            r.pop('_sort_date', None)

        if register_type == 1:
            tree = self.build_sales_tree(rows, order_type)
        elif register_type == 2:
            tree = self.build_purchase_tree(rows, order_type)
        else:
            raise ValueError("Invalid Register Type.")

        return {
            "summary": summary,
            "data": tree
        }

    def get_agency_queryset(self, filters):
        queryset = TblCommissionrecieve.objects.filter(
            Q(deleted=False) | Q(deleted__isnull=True)
        ).select_related(
            "cr_shipment_id",
            "cr_shipment_id__s_sales_person",
            "cr_shipment_id__s_cust_sup",
            "cr_shipment_id__s_supplier_id",
        ).only(
            "id",
            "cr_shipment_amount",
            "cr_commission_amount",
            "cr_commission_recieved",
            "cr_date",
            "cr_shipment_id__id",
            "cr_shipment_id__s_code",
            "cr_shipment_id__s_inv_no",
            "cr_shipment_id__s_inv_date",
            "cr_shipment_id__s_sales_person__id",
            "cr_shipment_id__s_sales_person__username",
            "cr_shipment_id__s_cust_sup__id",
            "cr_shipment_id__s_cust_sup__com_name",
            "cr_shipment_id__s_supplier_id__id",
            "cr_shipment_id__s_supplier_id__com_name",
        )
        queryset = self.apply_common_filters(queryset, filters, report_type="agency")
        return queryset.order_by("-cr_date", "-id")

    def build_agency_report(self, queryset, currency_map=None):
        report = []
        from collections import defaultdict
        currency_map = currency_map or {}
        
        # Prefetch Shipment Details to build Order relation efficiently
        shipment_ids = [cr.cr_shipment_id_id for cr in queryset if cr.cr_shipment_id_id]
        shipment_details = TblShipmentDetails.objects.filter(
            sd_pid__in=shipment_ids
        ).select_related(
            "sd_order_detail_id",
            "sd_order_detail_id__agen_trad_po_id"
        )
        
        # Map Shipment ID to Order Details
        order_by_shipment = {}
        for sd in shipment_details:
            if sd.sd_pid is not None:
                try:
                    pid_val = int(sd.sd_pid)
                    if pid_val not in order_by_shipment and sd.sd_order_detail_id and sd.sd_order_detail_id.agen_trad_po_id:
                        order_by_shipment[pid_val] = sd.sd_order_detail_id.agen_trad_po_id
                except (ValueError, TypeError):
                    pass

        # Fallback Order lookup by s_order_code for shipments not matched via shipment details
        order_codes = set()
        for cr in queryset:
            shipment = cr.cr_shipment_id
            if shipment and cr.cr_shipment_id_id not in order_by_shipment and getattr(shipment, 's_order_code', None):
                order_codes.add(shipment.s_order_code)
        
        orders_by_code = {}
        if order_codes:
            for ord_obj in TblMasterOrder.objects.filter(so_code__in=list(order_codes)):
                orders_by_code[ord_obj.so_code] = ord_obj

        # Prefetch Debit Notes
        debit_notes = TblGeneratedebitnote.objects.filter(
            Q(deleted=False) | Q(deleted__isnull=True),
            dn_shipment_id__in=shipment_ids
        )
        dn_by_shipment = {dn.dn_shipment_id_id: dn for dn in debit_notes}

        for cr in queryset:
            shipment = cr.cr_shipment_id
            order = order_by_shipment.get(cr.cr_shipment_id_id) if shipment else None
            if not order and shipment and getattr(shipment, 's_order_code', None):
                order = orders_by_code.get(shipment.s_order_code)
            dn = dn_by_shipment.get(cr.cr_shipment_id_id) if shipment else None

            currency_name = ""
            if order and order.so_cus_currency:
                try:
                    currency_name = currency_map.get(int(order.so_cus_currency), "")
                except (ValueError, TypeError):
                    pass

            debit_note_amt = self.decimal_to_float(dn.dn_shipment_amount) if dn else 0.0
            debit_note_code = dn.dn_code if dn else ""

            invoice_no = shipment.s_inv_no if shipment else ""
            invoice_date = self.format_date(shipment.s_inv_date) if shipment else ""
            commission_percent = self.decimal_to_float(order.so_commision) if order else 0.0

            report.append({
                "id": cr.id,
                "shipment_code": shipment.s_code if shipment else "",
                "schipment_no": shipment.s_code if shipment else "",
                "shipment_no": shipment.s_code if shipment else "",
                "invoice_no": invoice_no,
                "invoice_date": invoice_date,
                "inv_date": invoice_date,
                "inv_no_date": f"{invoice_no} & {invoice_date}" if invoice_no or invoice_date else "",
                "customer_po": order.so_cus_pono if order else "",
                "supplier_sc": order.so_sup_scno if order else "",
                "sc_date": self.format_date(order.so_sup_sc_date) if order else "",
                "currency": currency_name,
                "invoice_amount": self.decimal_to_float(cr.cr_shipment_amount),
                "commission_percent": commission_percent,
                "commission_amount": self.decimal_to_float(cr.cr_commission_amount),
                "commission_received": self.decimal_to_float(cr.cr_commission_recieved),
                "commission_received_date": self.format_date(cr.cr_date),
                "debit_note_amount": debit_note_amt,
                "debit_note_code": debit_note_code,
                "debit_note_no": debit_note_code,
                "debit_note_date": self.format_date(dn.created_date) if dn else "",
                "salesperson_id": shipment.s_sales_person_id if shipment else 0,
                "salesperson_name": shipment.s_sales_person.username if (shipment and shipment.s_sales_person) else "",
                "customer_id": shipment.s_cust_sup_id if shipment else 0,
                "customer_name": shipment.s_cust_sup.com_name if (shipment and shipment.s_cust_sup) else "",
                "supplier_id": shipment.s_supplier_id_id if shipment else 0,
                "supplier_name": shipment.s_supplier_id.com_name if (shipment and shipment.s_supplier_id) else "",
                "_sort_date": cr.cr_date.date() if hasattr(cr.cr_date, "date") else cr.cr_date,
            })

        return report

    def apply_common_filters(self, queryset, filters, report_type="agency"):
        salesperson = filters.get("salesperson")
        customer = filters.get("customer")
        supplier = filters.get("supplier")
        duration = filters.get("duration")
        from_date = filters.get("from_date")
        to_date = filters.get("to_date")

        if salesperson:
            if report_type == "agency":
                queryset = queryset.filter(cr_shipment_id__s_sales_person_id=salesperson)
            elif report_type == "trading":
                queryset = queryset.filter(otoi_sales_person_id=salesperson)
            elif report_type == "store":
                queryset = queryset.filter(otmi_sales_person_id=salesperson)

        if customer:
            if report_type == "agency":
                queryset = queryset.filter(cr_shipment_id__s_cust_sup_id=customer)
            elif report_type == "trading":
                queryset = queryset.filter(otoi_customer_id_id=customer)
            elif report_type == "store":
                queryset = queryset.filter(otmi_customer_id_id=customer)

        if supplier:
            if report_type == "agency":
                queryset = queryset.filter(cr_shipment_id__s_supplier_id=supplier)
            elif report_type == "trading":
                queryset = queryset.filter(otoi_shipment_id__s_supplier_id=supplier)
            elif report_type == "store":
                despatch_ids = TblDespatchdetailsStore.objects.filter(
                    dd_order_id__so_supplier_id_id=supplier
                ).values_list('dd_pid_id', flat=True)
                queryset = queryset.filter(otmi_despatch_i_ds_id__in=list(despatch_ids))

        queryset = self.apply_duration_filter(
            queryset=queryset,
            duration=duration,
            from_date=from_date,
            to_date=to_date,
            report_type=report_type,
        )

        return queryset

    def apply_duration_filter(self, queryset, duration, from_date=None, to_date=None, report_type="agency"):
        if not duration:
            if from_date and to_date:
                duration = 7
            else:
                return queryset

        today = timezone.now().date()
        
        if report_type == "agency":
            date_field = "cr_date__date"
        elif report_type == "trading":
            date_field = "otoi_invoice_date"
        elif report_type == "store":
            date_field = "otmi_invoice_date"
        else:
            return queryset

        if duration == 1:
            start_date = today.replace(day=1)
        elif duration == 2:
            first_day_this_month = today.replace(day=1)
            last_day_last_month = first_day_this_month - timedelta(days=1)
            start_date = last_day_last_month.replace(day=1)
            return queryset.filter(**{
                f"{date_field}__range": (
                    start_date,
                    last_day_last_month
                )
            })
        elif duration == 3:
            start_date = today - timedelta(days=90)
        elif duration == 4:
            start_date = today - timedelta(days=180)
        elif duration == 5:
            start_date = today - timedelta(days=270)
        elif duration == 6:
            start_date = today - timedelta(days=365)
        elif duration == 7:
            if from_date and to_date:
                return queryset.filter(**{
                    f"{date_field}__range": (
                        from_date,
                        to_date
                    )
                })
            return queryset
        else:
            return queryset

        return queryset.filter(**{
            f"{date_field}__range": (
                start_date,
                today
            )
        })

    def get_order_information(self, order_detail):
        if not order_detail:
            return None
        return order_detail.agen_trad_po_id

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

    def build_sales_tree(self, rows, order_type):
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
            sp_received = 0.0
            sp_debit = 0.0

            for child in sp["children"]:
                if child["type"] == "customer":
                    cust = child
                    cust_invoice = sum((r["invoice_amount"] or 0.0) for r in cust["children"])
                    cust_commission = sum((r["commission_amount"] or 0.0) for r in cust["children"])
                    cust_received = sum((r["commission_received"] or 0.0) for r in cust["children"])
                    cust_debit = sum((r["debit_note_amount"] or 0.0) for r in cust["children"])

                    cust["invoice_amount"] = cust_invoice
                    cust["commission_amount"] = cust_commission
                    cust["commission_received"] = cust_received
                    cust["debit_note_amount"] = cust_debit

                    sp_invoice += cust_invoice
                    sp_commission += cust_commission
                    sp_received += cust_received
                    sp_debit += cust_debit
                elif child["type"] == "supplier":
                    supp = child
                    supp_invoice = 0.0
                    supp_commission = 0.0
                    supp_received = 0.0
                    supp_debit = 0.0

                    for cust in supp["children"]:
                        cust_invoice = sum((r["invoice_amount"] or 0.0) for r in cust["children"])
                        cust_commission = sum((r["commission_amount"] or 0.0) for r in cust["children"])
                        cust_received = sum((r["commission_received"] or 0.0) for r in cust["children"])
                        cust_debit = sum((r["debit_note_amount"] or 0.0) for r in cust["children"])

                        cust["invoice_amount"] = cust_invoice
                        cust["commission_amount"] = cust_commission
                        cust["commission_received"] = cust_received
                        cust["debit_note_amount"] = cust_debit

                        supp_invoice += cust_invoice
                        supp_commission += cust_commission
                        supp_received += cust_received
                        supp_debit += cust_debit

                    supp["invoice_amount"] = supp_invoice
                    supp["commission_amount"] = supp_commission
                    supp["commission_received"] = supp_received
                    supp["debit_note_amount"] = supp_debit

                    sp_invoice += supp_invoice
                    sp_commission += supp_commission
                    sp_received += supp_received
                    sp_debit += supp_debit

            sp["invoice_amount"] = sp_invoice
            sp["commission_amount"] = sp_commission
            sp["commission_received"] = sp_received
            sp["debit_note_amount"] = sp_debit

        self.clean_tree(tree)
        return tree

    def build_purchase_tree(self, rows, order_type):
        tree = []
        supplier_map = {}

        for row in rows:
            supplier_node = self.add_supplier_node(tree, row, supplier_map=supplier_map)
            self.add_record_node(supplier_node, row)

        for supp in tree:
            supp["invoice_amount"] = sum((r["invoice_amount"] or 0.0) for r in supp["children"])
            supp["commission_amount"] = sum((r["commission_amount"] or 0.0) for r in supp["children"])
            supp["commission_received"] = sum((r["commission_received"] or 0.0) for r in supp["children"])
            supp["debit_note_amount"] = sum((r["debit_note_amount"] or 0.0) for r in supp["children"])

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
                "commission_received": 0.0,
                "debit_note_amount": 0.0,
                "children": [],
                "_supplier_map": {},
                "_customer_map": {}
            }
            salesperson_map[salesperson_id] = node
            tree.append(node)

        return salesperson_map[salesperson_id]

    def add_supplier_node(self, parent, row, supplier_map=None):
        supplier_id = row["supplier_id"]

        if isinstance(parent, list):
            target_map = supplier_map
            target_list = parent
        else:
            if "_supplier_map" not in parent:
                parent["_supplier_map"] = {}
            target_map = parent["_supplier_map"]
            target_list = parent["children"]

        if supplier_id not in target_map:
            node = {
                "id": supplier_id,
                "type": "supplier",
                "supplier_name": row["supplier_name"],
                "invoice_amount": 0.0,
                "commission_amount": 0.0,
                "commission_received": 0.0,
                "debit_note_amount": 0.0,
                "children": [],
                "_customer_map": {}
            }
            target_map[supplier_id] = node
            target_list.append(node)

        return target_map[supplier_id]

    def add_customer_node(self, parent, row, customer_map=None):
        customer_id = row["customer_id"]

        if isinstance(parent, list):
            target_map = customer_map
            target_list = parent
        else:
            if "_customer_map" not in parent:
                parent["_customer_map"] = {}
            target_map = parent["_customer_map"]
            target_list = parent["children"]

        if customer_id not in target_map:
            node = {
                "id": customer_id,
                "type": "customer",
                "customer_name": row["customer_name"],
                "invoice_amount": 0.0,
                "commission_amount": 0.0,
                "commission_received": 0.0,
                "debit_note_amount": 0.0,
                "children": []
            }
            target_map[customer_id] = node
            target_list.append(node)

        return target_map[customer_id]

    def add_record_node(self, parent_node, row):
        record = {
            "id": row["id"],
            "type": "record",
            "shipment_code": row["shipment_code"],
            "schipment_no": row.get("schipment_no", ""),
            "shipment_no": row.get("shipment_no", ""),
            "invoice_no": row["invoice_no"],
            "invoice_date": row["invoice_date"],
            "inv_date": row.get("inv_date", ""),
            "inv_no_date": row.get("inv_no_date", ""),
            "customer_po": row["customer_po"],
            "supplier_sc": row.get("supplier_sc", ""),
            "sc_date": row.get("sc_date", ""),
            "currency": row["currency"],
            "invoice_amount": row["invoice_amount"],
            "commission_percent": row.get("commission_percent", 0.0),
            "commission_amount": row["commission_amount"],
            "commission_received": row["commission_received"],
            "commission_received_date": row.get("commission_received_date", ""),
            "debit_note_amount": row["debit_note_amount"],
            "debit_note_code": row.get("debit_note_code", ""),
            "debit_note_no": row.get("debit_note_no", ""),
            "debit_note_date": row.get("debit_note_date", ""),
            "order_amount": row.get("order_amount", 0.0),
            "salesperson_name": row["salesperson_name"],
            "customer_name": row["customer_name"],
            "supplier_name": row["supplier_name"],
        }
        parent_node["children"].append(record)

    def calculate_summary(self, rows):
        return {
            "invoice_amount": sum((row.get("invoice_amount") or 0.0) for row in rows),
            "commission_amount": sum((row.get("commission_amount") or 0.0) for row in rows),
            "commission_received": sum((row.get("commission_received") or 0.0) for row in rows),
            "debit_note_amount": sum((row.get("debit_note_amount") or 0.0) for row in rows),
            "total_records": len(rows)
        }

    def calculate_combined_summary(self, combined_rows):
        total_invoice = sum(row.get("invoice_amount") or 0.0 for row in combined_rows)
        total_commission = sum(row.get("commission_amount") or 0.0 for row in combined_rows)
        total_commission_received = sum(row.get("commission_received") or 0.0 for row in combined_rows)
        total_debit_note = sum(row.get("debit_note_amount") or 0.0 for row in combined_rows)
        return {
            "total_invoice_amount": float(total_invoice),
            "total_commission_amount": float(total_commission),
            "total_commission_received": float(total_commission_received),
            "total_debit_note_amount": float(total_debit_note),
            "total_records": len(combined_rows)
        }

    def calculate_db_summary(self, queryset, order_type):
        from django.db.models import Sum
        
        total_records = queryset.count()
        
        if order_type == 1:
            aggs = queryset.aggregate(
                total_invoice=Sum('cr_shipment_amount'),
                total_commission=Sum('cr_commission_amount'),
                total_commission_received=Sum('cr_commission_recieved'),
                total_debit_note=Sum('cr_shipment_id__DN_ShipmentID_inTblShipmentHeader__dn_shipment_amount')
            )
            return {
                "total_invoice_amount": float(aggs['total_invoice'] or 0.0),
                "total_commission_amount": float(aggs['total_commission'] or 0.0),
                "total_commission_received": float(aggs['total_commission_received'] or 0.0),
                "total_debit_note_amount": float(aggs['total_debit_note'] or 0.0),
                "total_records": total_records
            }
        return {
            "total_invoice_amount": 0.0,
            "total_commission_amount": 0.0,
            "total_commission_received": 0.0,
            "total_debit_note_amount": 0.0,
            "total_records": 0
        }

    def paginate_rows(self, rows, page=1, page_size=100):
        page = max(int(page), 1)
        page_size = max(int(page_size), 1)
        total_records = len(rows)
        start = (page - 1) * page_size
        end = start + page_size
        paginated_rows = rows[start:end]
        return {
            "page": page,
            "page_size": page_size,
            "total_records": total_records,
            "total_pages": (total_records + page_size - 1) // page_size,
            "results": paginated_rows
        }

    def success_response(self, data, summary=None):
        res = {
            "success": True,
            "message": "Commission Receipt Details Report Generated Successfully.",
            "data": data
        }
        if summary is not None:
            res["summary"] = summary
        return Response(res, status=status.HTTP_200_OK)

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

    def safe_value(self, value, default=""):
        if value is None:
            return default
        return value

    def clean_tree(self, tree):
        for node in tree:
            node.pop("_supplier_map", None)
            node.pop("_customer_map", None)
            for child in node.get("children", []):
                child.pop("_supplier_map", None)
                child.pop("_customer_map", None)
                for gchild in child.get("children", []):
                    gchild.pop("_supplier_map", None)
                    gchild.pop("_customer_map", None)
        return tree



# ###################################


# 