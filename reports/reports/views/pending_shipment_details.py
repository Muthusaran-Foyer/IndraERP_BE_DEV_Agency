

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

# Model imports
from agencyapp.models import (
    TblSchedule,
    TblShipmentHeader,
    TblShipmentDetails,
    TblMasterOrder,
    TblOrderDetails
)
from configapp.models import TblCurrencyMaster

logger = logging.getLogger(__name__)

class PendingShipmentDetailsReportRequestSerializer(serializers.Serializer):
    order_type = serializers.CharField(required=False, allow_null=True, allow_blank=True, default=None)
    salesperson = serializers.CharField(required=False, allow_null=True, allow_blank=True, default=None)
    customer = serializers.CharField(required=False, allow_null=True, allow_blank=True, default=None)
    supplier = serializers.CharField(required=False, allow_null=True, allow_blank=True, default=None)
    product = serializers.CharField(required=False, allow_null=True, allow_blank=True, default=None)
    duration = serializers.CharField(required=False, allow_null=True, allow_blank=True, default=None)
    from_date = serializers.CharField(required=False, allow_null=True, allow_blank=True, default=None)
    to_date = serializers.CharField(required=False, allow_null=True, allow_blank=True, default=None)
    start_date = serializers.CharField(required=False, allow_null=True, allow_blank=True, default=None)
    end_date = serializers.CharField(required=False, allow_null=True, allow_blank=True, default=None)
    page = serializers.IntegerField(required=False, default=1)
    page_size = serializers.IntegerField(required=False, default=100)

    def _sanitize_int(self, val):
        if val in (None, "") or str(val).strip().lower() in ("null", "undefined", "none", "all", "0", "nan", "select", ""):
            return None
        try:
            return int(val)
        except (ValueError, TypeError):
            return None

    def validate(self, attrs):
        order_type = self._sanitize_int(attrs.get('order_type'))
        attrs['order_type'] = 1 if order_type is None else order_type
        attrs['salesperson'] = self._sanitize_int(attrs.get('salesperson'))
        attrs['customer'] = self._sanitize_int(attrs.get('customer'))
        attrs['supplier'] = self._sanitize_int(attrs.get('supplier'))
        attrs['product'] = self._sanitize_int(attrs.get('product'))

        from_date = attrs.get('from_date') or attrs.get('start_date')
        to_date = attrs.get('to_date') or attrs.get('end_date')

        if from_date in ("null", "undefined", "none", ""):
            from_date = None
        if to_date in ("null", "undefined", "none", ""):
            to_date = None

        attrs['from_date'] = from_date
        attrs['to_date'] = to_date

        duration = attrs.get('duration')
        if duration in ("null", "undefined", "none", ""):
            duration = None
        attrs['duration'] = duration

        return attrs

class PendingShipmentDetailsReportResponseSerializer(serializers.Serializer):
    success = serializers.BooleanField(default=True)
    message = serializers.CharField(default="Pending Shipment Details Report generated successfully.")
    summary = serializers.DictField()
    data = serializers.ListField()

class PendingShipmentDetailsReportAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=PendingShipmentDetailsReportRequestSerializer,
        responses={200: PendingShipmentDetailsReportResponseSerializer},
        description="Pending Shipment Details Report API"
    )
    def get(self, request, *args, **kwargs):
        return self._process_report(request)

    def post(self, request, *args, **kwargs):
        return self._process_report(request)

    def _extract_params(self, request):
        params = getattr(request, 'query_params', getattr(request, 'GET', {}))
        data = {}
        if isinstance(getattr(request, 'data', None), dict):
            data.update(request.data)
        for k, v in params.items():
            if k not in data or data[k] in (None, ""):
                data[k] = v

        if 'type' in data and not data.get('order_type'):
            data['order_type'] = data['type']
        if 'salesperson_id' in data and not data.get('salesperson'):
            data['salesperson'] = data['salesperson_id']
        if 'customer_id' in data and not data.get('customer'):
            data['customer'] = data['customer_id']
        if 'supplier_id' in data and not data.get('supplier'):
            data['supplier'] = data['supplier_id']
        if 'product_id' in data and not data.get('product'):
            data['product'] = data['product_id']
        if 'start_date' in data and not data.get('from_date'):
            data['from_date'] = data['start_date']
        if 'end_date' in data and not data.get('to_date'):
            data['to_date'] = data['end_date']

        return data

    def _process_report(self, request):
        raw_data = self._extract_params(request)
        serializer = PendingShipmentDetailsReportRequestSerializer(data=raw_data)
        if not serializer.is_valid():
            return self.error_response(
                f"Validation failed: {serializer.errors}",
                status_code=status.HTTP_400_BAD_REQUEST
            )
        try:
            report = self.generate_report(serializer.validated_data)
            return self.success_response(report["summary"], report["data"])
        except Exception as ex:
            logger.error(f"Error generating pending shipment report: {ex}", exc_info=True)
            return self.error_response(str(ex), status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def generate_report(self, validated_data):
        order_type = validated_data.get("order_type")
        currency_map = self.load_currency_cache()

        if order_type in (1, None):
            queryset = self.get_agency_queryset(validated_data)
            rows = self.build_agency_report(queryset, currency_map=currency_map)
            for r in rows:
                r["order_type"] = 1
            tree = self.build_tree(rows, 1)
        else:
            raise ValueError("Invalid Order Type.")

        summary = self.calculate_summary(rows)

        return {
            "summary": summary,
            "data": tree,
        }

    def get_agency_queryset(self, filters):
        queryset = TblSchedule.objects.filter(
            deleted=False,
            sh_type=1
        ).select_related(
            "sh_sales_person",
            "sh_order_detail_id",
            "sh_order_detail_id__agen_trad_po_id",
            "sh_order_detail_id__agen_trad_po_id__so_cutomer_id",
            "sh_order_detail_id__agen_trad_po_id__so_supplier_id",
            "sh_product_id",
        )

        queryset = self.apply_common_filters(queryset, filters, report_type="agency")
        return queryset

    def build_agency_report(self, queryset, currency_map=None):
        report = []
        currency_cache = {}

        # Pre-map shipped quantities by schedule ID for agency (s_type=1)
        shipment_header_ids = TblShipmentHeader.objects.filter(
            s_type=1,
            deleted=False
        ).values_list("id", flat=True)

        shipped_map = {}
        sh_details = TblShipmentDetails.objects.filter(
            sd_type=1,
            sd_pid__in=shipment_header_ids
        ).exclude(sd_schedule_id__isnull=True)
        for sd in sh_details:
            sch_id = sd.sd_schedule_id_id
            shipped_map[sch_id] = shipped_map.get(sch_id, Decimal("0")) + Decimal(str(sd.sd_quantity or 0.0))

        for sch in queryset:
            order_detail = sch.sh_order_detail_id
            if not order_detail:
                continue
            order = order_detail.agen_trad_po_id
            if not order:
                continue

            currency_id = order.so_cus_currency
            if currency_map and currency_id in currency_map:
                currency_name = currency_map[currency_id]
            else:
                currency_name = self.get_currency_name(currency_id, currency_cache)

            order_qty = sch.sh_order_quantity or Decimal("0")
            scheduled_qty = sch.sh_sheduled_quantity or Decimal("0")
            shipped_qty = shipped_map.get(sch.id, Decimal("0"))
            base_qty = scheduled_qty if scheduled_qty > Decimal("0") else order_qty
            open_qty = max(base_qty - shipped_qty, Decimal("0"))

            # Skip fully shipped schedules
            if open_qty <= Decimal("0.001"):
                continue

            price = Decimal(str(getattr(order_detail, 'price', 0.0) or getattr(order_detail, 'selling_price', 0.0) or 0.0))
            open_qty_amount = open_qty * price
            scheduled_qty_amount = scheduled_qty * price
            order_amount = order_qty * price

            comm_pct = Decimal(str(order.so_commision or 0.0))
            comm_amount = (open_qty_amount * comm_pct) / Decimal("100") if comm_pct else Decimal("0")

            sp_user = sch.sh_sales_person
            sp_name = getattr(sp_user, 'display_name', '') or getattr(sp_user, 'first_name', '') or (sp_user.username if sp_user else "Unknown Salesperson")

            report.append({
                "schedule_id": sch.id,
                "schedule_code": self.safe_value(sch.sh_code),
                "schedule_date": self.format_date(sch.sh_date),
                "salesperson_id": sch.sh_sales_person_id or 0,
                "salesperson_name": sp_name,
                "customer_id": order.so_cutomer_id_id or 0,
                "customer_name": order.so_cutomer_id.com_name if order.so_cutomer_id else "Unknown Customer",
                "supplier_id": order.so_supplier_id_id or 0,
                "supplier_name": order.so_supplier_id.com_name if order.so_supplier_id else "Unknown Supplier",
                "customer_po": self.safe_value(order.so_cus_pono),
                "supplier_sc": self.safe_value(order.so_sup_scno),
                "supplier_sc_date": self.format_date(order.so_sup_sc_date),
                "product_name": sch.sh_product_id.p_name if sch.sh_product_id else "Unknown Product",
                "order_qty": self.decimal_to_float(order_qty),
                "scheduled_qty": self.decimal_to_float(scheduled_qty),
                "open_qty": self.decimal_to_float(open_qty),
                "open_qty_amount": self.decimal_to_float(open_qty_amount),
                "scheduled_qty_amount": self.decimal_to_float(scheduled_qty_amount),
                "order_amount": self.decimal_to_float(order_amount),
                "commission": self.decimal_to_float(comm_pct),
                "commission_amount": self.decimal_to_float(comm_amount),
                "currency": currency_name,
                "order_code": self.safe_value(order.so_code),
                "order_date": self.format_date(order.so_order_date),
                "remarks": self.safe_value(sch.sh_remarks),
            })

        return report

    def apply_common_filters(self, queryset, filters, report_type="agency"):
        salesperson = filters.get("salesperson")
        customer = filters.get("customer")
        supplier = filters.get("supplier")
        product = filters.get("product")
        duration = filters.get("duration")
        from_date = filters.get("from_date")
        to_date = filters.get("to_date")

        if salesperson:
            queryset = queryset.filter(sh_sales_person_id=salesperson)

        if customer:
            queryset = queryset.filter(sh_order_id__so_cutomer_id=customer)

        if supplier and report_type != "store":
            queryset = queryset.filter(sh_order_id__so_supplier_id=supplier)

        if product:
            queryset = queryset.filter(sh_product_id_id=product)

        queryset = self.apply_duration_filter(
            queryset=queryset,
            duration=duration,
            from_date=from_date,
            to_date=to_date,
            report_type=report_type,
        )

        return queryset

    def apply_duration_filter(self, queryset, duration, from_date=None, to_date=None, report_type="agency"):
        today = timezone.now().date()
        date_field = "sh_date"

        if from_date in ("null", "undefined", "none", ""):
            from_date = None
        if to_date in ("null", "undefined", "none", ""):
            to_date = None

        if not duration or str(duration).strip().lower() in ("all", "0", "none", "null", "undefined", "nan", "select", ""):
            if from_date or to_date:
                duration_str = "7"
            else:
                return queryset
        else:
            duration_str = str(duration).strip().lower()

        if duration_str in ("1", "this month", "this_month"):
            start_date = today.replace(day=1)
            return queryset.filter(**{f"{date_field}__date__range": (start_date, today)})
        elif duration_str in ("2", "last month", "last_month"):
            first_day_this_month = today.replace(day=1)
            last_day_last_month = first_day_this_month - timedelta(days=1)
            start_date = last_day_last_month.replace(day=1)
            return queryset.filter(**{f"{date_field}__date__range": (start_date, last_day_last_month)})
        elif duration_str in ("3", "last 3 months", "last_3_months"):
            start_date = today - timedelta(days=90)
            return queryset.filter(**{f"{date_field}__date__range": (start_date, today)})
        elif duration_str in ("4", "last 6 months", "last_6_months"):
            start_date = today - timedelta(days=180)
            return queryset.filter(**{f"{date_field}__date__range": (start_date, today)})
        elif duration_str in ("5", "last 9 months", "last_9_months"):
            start_date = today - timedelta(days=270)
            return queryset.filter(**{f"{date_field}__date__range": (start_date, today)})
        elif duration_str in ("6", "last 1 year", "last 12 months", "last_1_year", "last_12_months"):
            start_date = today - timedelta(days=365)
            return queryset.filter(**{f"{date_field}__date__range": (start_date, today)})
        elif duration_str in ("7", "custom date", "custom_date", "custom"):
            if from_date and to_date:
                try:
                    f_d = datetime.strptime(str(from_date)[:10], "%Y-%m-%d").date()
                    t_d = datetime.strptime(str(to_date)[:10], "%Y-%m-%d").date()
                    return queryset.filter(**{f"{date_field}__date__range": (f_d, t_d)})
                except ValueError:
                    pass
            elif from_date:
                try:
                    f_d = datetime.strptime(str(from_date)[:10], "%Y-%m-%d").date()
                    return queryset.filter(**{f"{date_field}__date__gte": f_d})
                except ValueError:
                    pass
            elif to_date:
                try:
                    t_d = datetime.strptime(str(to_date)[:10], "%Y-%m-%d").date()
                    return queryset.filter(**{f"{date_field}__date__lte": t_d})
                except ValueError:
                    pass
            return queryset
        else:
            return queryset

    def get_order_information(self, order_detail):
        if not order_detail:
            return None
        return order_detail.agen_trad_po_id

    def get_currency_name(self, currency_id, cache=None):
        if not currency_id:
            return ""
        if cache is not None and currency_id in cache:
            return cache[currency_id]

        currency = (
            TblCurrencyMaster.objects
            .filter(pk=currency_id)
            .only("currency_name")
            .first()
        )
        currency_name = currency.currency_name if currency else ""
        if cache is not None:
            cache[currency_id] = currency_name
        return currency_name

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

    def build_tree(self, rows, order_type):
        tree = []
        salesperson_map = {}

        for row in rows:
            salesperson_node = self.add_salesperson_node(tree, salesperson_map, row)
            customer_node = self.add_customer_node(salesperson_node, row)
            supplier_node = self.add_supplier_node(customer_node, row)
            self.add_schedule_node(supplier_node, row)

        for sp in tree:
            for cust in sp["children"]:
                # If combined or not store, calculate supplier totals
                # A combined report has supplier nodes under customer node
                for child in cust["children"]:
                    if child.get("type") == "supplier":
                        self.calculate_supplier_totals(child)
                self.calculate_customer_totals(cust)
            self.calculate_salesperson_totals(sp)

        self.clean_tree(tree)
        return tree

    def add_salesperson_node(self, tree, salesperson_map, row):
        salesperson_id = row["salesperson_id"]

        if salesperson_id not in salesperson_map:
            node = {
                "id": salesperson_id,
                "type": "salesperson",
                "salesperson_name": row["salesperson_name"],
                "schedule_count": 0,
                "total_quantity": 0.0,
                "total_amount": 0.0,
                "children": [],
                "_customer_map": {}
            }
            salesperson_map[salesperson_id] = node
            tree.append(node)

        return salesperson_map[salesperson_id]

    def add_customer_node(self, salesperson_node, row):
        customer_map = salesperson_node["_customer_map"]
        customer_id = row["customer_id"]

        if customer_id not in customer_map:
            node = {
                "id": customer_id,
                "type": "customer",
                "customer_name": row["customer_name"],
                "schedule_count": 0,
                "total_quantity": 0.0,
                "total_amount": 0.0,
                "children": [],
                "_supplier_map": {}
            }
            customer_map[customer_id] = node
            salesperson_node["children"].append(node)

        return customer_map[customer_id]

    def add_supplier_node(self, customer_node, row):
        supplier_map = customer_node["_supplier_map"]
        supplier_id = row["supplier_id"]

        if supplier_id not in supplier_map:
            node = {
                "id": supplier_id,
                "type": "supplier",
                "supplier_name": row["supplier_name"],
                "schedule_count": 0,
                "total_quantity": 0.0,
                "total_amount": 0.0,
                "children": []
            }
            supplier_map[supplier_id] = node
            customer_node["children"].append(node)

        return supplier_map[supplier_id]

    def add_schedule_node(self, parent_node, row):
        schedule = {
            "id": row["schedule_id"],
            "type": "schedule",
            "schedule_code": row["schedule_code"],
            "schedule_date": row["schedule_date"],
            "salesperson_name": row["salesperson_name"],
            "customer_name": row["customer_name"],
            "supplier_name": row.get("supplier_name", ""),
            "customer_po": row["customer_po"],
            "supplier_sc": row.get("supplier_sc", ""),
            "supplier_sc_date": row.get("supplier_sc_date", ""),
            "product_name": row["product_name"],
            "order_qty": row["order_qty"],
            "scheduled_qty": row["scheduled_qty"],
            "open_qty": row.get("open_qty", 0.0),
            "open_qty_amount": row.get("open_qty_amount", 0.0),
            "scheduled_qty_amount": row.get("scheduled_qty_amount", 0.0),
            "order_amount": row["order_amount"],
            "commission": row.get("commission", 0.0),
            "commission_amount": row.get("commission_amount", 0.0),
            "currency": row["currency"],
            "order_code": row["order_code"],
            "order_date": row["order_date"],
            "remarks": row["remarks"],
            "order_type": row.get("order_type"),
        }
        parent_node["children"].append(schedule)

    def calculate_supplier_totals(self, node):
        total_quantity = 0.0
        total_amount = 0.0
        total_open_qty = 0.0
        total_open_amount = 0.0
        total_scheduled_amount = 0.0
        total_commission_amount = 0.0
        schedule_count = 0

        for child in node["children"]:
            total_quantity += child["scheduled_qty"] or 0.0
            total_amount += child["order_amount"] or 0.0
            total_open_qty += child.get("open_qty") or 0.0
            total_open_amount += child.get("open_qty_amount") or 0.0
            total_scheduled_amount += child.get("scheduled_qty_amount") or 0.0
            total_commission_amount += child.get("commission_amount") or 0.0
            schedule_count += 1

        node["total_quantity"] = total_quantity
        node["total_amount"] = total_amount
        node["total_open_qty"] = total_open_qty
        node["total_open_amount"] = total_open_amount
        node["total_scheduled_amount"] = total_scheduled_amount
        node["total_commission_amount"] = total_commission_amount
        node["schedule_count"] = schedule_count
        return node

    def calculate_customer_totals(self, node):
        total_quantity = 0.0
        total_amount = 0.0
        total_open_qty = 0.0
        total_open_amount = 0.0
        total_scheduled_amount = 0.0
        total_commission_amount = 0.0
        schedule_count = 0

        for child in node["children"]:
            if child["type"] == "schedule":
                total_quantity += child["scheduled_qty"] or 0.0
                total_amount += child["order_amount"] or 0.0
                total_open_qty += child.get("open_qty") or 0.0
                total_open_amount += child.get("open_qty_amount") or 0.0
                total_scheduled_amount += child.get("scheduled_qty_amount") or 0.0
                total_commission_amount += child.get("commission_amount") or 0.0
                schedule_count += 1
            else:
                total_quantity += child["total_quantity"] or 0.0
                total_amount += child["total_amount"] or 0.0
                total_open_qty += child.get("total_open_qty") or 0.0
                total_open_amount += child.get("total_open_amount") or 0.0
                total_scheduled_amount += child.get("total_scheduled_amount") or 0.0
                total_commission_amount += child.get("total_commission_amount") or 0.0
                schedule_count += child["schedule_count"] or 0

        node["total_quantity"] = total_quantity
        node["total_amount"] = total_amount
        node["total_open_qty"] = total_open_qty
        node["total_open_amount"] = total_open_amount
        node["total_scheduled_amount"] = total_scheduled_amount
        node["total_commission_amount"] = total_commission_amount
        node["schedule_count"] = schedule_count
        return node

    def calculate_salesperson_totals(self, node):
        total_quantity = 0.0
        total_amount = 0.0
        total_open_qty = 0.0
        total_open_amount = 0.0
        total_scheduled_amount = 0.0
        total_commission_amount = 0.0
        schedule_count = 0

        for customer in node["children"]:
            total_quantity += customer["total_quantity"] or 0.0
            total_amount += customer["total_amount"] or 0.0
            total_open_qty += customer.get("total_open_qty") or 0.0
            total_open_amount += customer.get("total_open_amount") or 0.0
            total_scheduled_amount += customer.get("total_scheduled_amount") or 0.0
            total_commission_amount += customer.get("total_commission_amount") or 0.0
            schedule_count += customer["schedule_count"] or 0

        node["total_quantity"] = total_quantity
        node["total_amount"] = total_amount
        node["total_open_qty"] = total_open_qty
        node["total_open_amount"] = total_open_amount
        node["total_scheduled_amount"] = total_scheduled_amount
        node["total_commission_amount"] = total_commission_amount
        node["schedule_count"] = schedule_count
        return node

    def calculate_summary(self, rows):
        return {
            "schedule_count": len(rows),
            "total_quantity": sum((row.get("scheduled_qty") or 0.0) for row in rows),
            "total_amount": sum((row.get("order_amount") or 0.0) for row in rows),
            "total_open_qty": sum((row.get("open_qty") or 0.0) for row in rows),
            "total_open_qty_amount": sum((row.get("open_qty_amount") or 0.0) for row in rows),
            "total_scheduled_amount": sum((row.get("scheduled_qty_amount") or 0.0) for row in rows),
            "total_commission_amount": sum((row.get("commission_amount") or 0.0) for row in rows),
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

    def success_response(self, summary, data):
        return Response(
            {
                "success": True,
                "message": "Pending Shipment Details Report Generated Successfully.",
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

    def safe_value(self, value, default=""):
        if value is None:
            return default
        return value

    def clean_tree(self, tree):
        for sp in tree:
            sp.pop("_customer_map", None)
            for cust in sp.get("children", []):
                cust.pop("_supplier_map", None)
        return tree



# muthu code

# import logging
# from datetime import date, datetime, timedelta
# from decimal import Decimal
# from django.conf import settings
# from django.db.models import Q
# from django.utils import timezone
# from rest_framework import serializers, status
# from rest_framework.permissions import IsAuthenticated
# from rest_framework.response import Response
# from rest_framework.views import APIView
# from rest_framework_simplejwt.authentication import JWTAuthentication
# from drf_spectacular.utils import extend_schema

# # Model imports
