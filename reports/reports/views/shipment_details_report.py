import json
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal

from django.utils import timezone
from django.db.models import Prefetch, Q
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication
from drf_spectacular.utils import extend_schema

from agencyapp.models import TblShipmentHeader, TblShipmentDetails
from configapp.models import TblCurrencyMaster


class ShipmentDetailsReportRequestSerializer(serializers.Serializer):
    order_type = serializers.IntegerField(required=False, default=1)
    salesperson = serializers.IntegerField(required=False, allow_null=True)
    customer = serializers.IntegerField(required=False, allow_null=True)
    supplier = serializers.IntegerField(required=False, allow_null=True)
    product = serializers.IntegerField(required=False, allow_null=True)
    duration = serializers.IntegerField(required=False, allow_null=True)
    from_date = serializers.DateField(required=False, allow_null=True)
    to_date = serializers.DateField(required=False, allow_null=True)
    page = serializers.IntegerField(required=False, default=1)
    page_size = serializers.IntegerField(required=False, default=100)


class ShipmentDetailsReportResponseSerializer(serializers.Serializer):
    success = serializers.BooleanField(default=True)
    message = serializers.CharField(default="Shipment Details Report generated successfully.")
    summary = serializers.DictField()
    data = serializers.ListField()


class ShipmentDetailsReportAPIView(APIView):
    authentication_classes = []  # JWTAuthentication
    permission_classes = []  # IsAuthenticated

    @extend_schema(
        request=ShipmentDetailsReportRequestSerializer,
        responses={200: ShipmentDetailsReportResponseSerializer},
        description="Shipment Details Report API"
    )
    def get(self, request, *args, **kwargs):
        return self.post(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        """
        Shipment Details Report API
        """
        try:
            from ..services.shipment_details_service import ShipmentDetailsService, NoDataFoundError
            from ..serializers.shipment_details import ShipmentDetailsRequestSerializer

            raw_data = {}
            if isinstance(getattr(request, 'data', None), dict):
                raw_data.update(request.data)
            params = getattr(request, 'query_params', getattr(request, 'GET', {}))
            for k, v in params.items():
                if k not in raw_data or raw_data[k] in (None, ""):
                    raw_data[k] = v

            serializer = ShipmentDetailsRequestSerializer(data=raw_data)
            if not serializer.is_valid():
                return Response(
                    {
                        "success": False,
                        "message": "Validation failed",
                        "errors": serializer.errors
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

            service = ShipmentDetailsService()
            report_data = service.get_shipment_details_report(serializer.validated_data)
            return Response(report_data, status=status.HTTP_200_OK)

        except NoDataFoundError as e:
            return Response(
                {
                    "success": True,
                    "message": str(e),
                    "summary": {
                        "total_shipments": 0,
                        "invoice_amount": 0.0,
                        "commission_amount": 0.0
                    },
                    "data": []
                },
                status=status.HTTP_200_OK
            )
        except Exception as ex:
            return Response(
                {
                    "success": False,
                    "message": str(ex),
                    "summary": {},
                    "data": [],
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    ####################################################################
    ## Main Dispatcher
    ####################################################################

    def generate_report(self, validated_data):
        """
        Dispatch report generation based on Order Type.
        """

        order_type = validated_data.get("order_type")

        # Pre-fetch all currencies to avoid N+1 query loops
        currency_map = {}
        try:
            currency_map = {
                c.id: c.currency_name or c.currency_code
                for c in TblCurrencyMaster.objects.all()
            }
        except Exception:
            pass

        if order_type == 1:

            queryset = self.get_agency_queryset(validated_data)

            rows = self.build_agency_report(queryset, currency_map=currency_map)

            tree = self.build_tree(rows, order_type)

        else:

            raise ValueError("Invalid Order Type.")

        summary = self.calculate_summary(rows)

        return {
            "summary": summary,
            "data": tree,
        }

    ##########################################################################
    # Agency Query
    ##########################################################################

    def get_agency_queryset(self, filters):

        queryset = (
            TblShipmentHeader.objects
            .filter(
                s_type=1,
                deleted=False
            )
            .select_related(
                "s_sales_person",
                "s_cust_sup",
                "s_supplier_id",
            )
        )

        queryset = self.apply_common_filters(
            queryset,
            filters,
            report_type="agency"
        )

        return queryset

    ##########################################################################
    # Agency Report Builder
    ##########################################################################

    def build_agency_report(self, queryset, currency_map=None):

        report = []

        currency_cache = {}

        shipment_ids = [s.id for s in queryset]
        details_qs = TblShipmentDetails.objects.filter(
            sd_type=1,
            sd_pid__in=shipment_ids
        ).select_related(
            "sd_product_id",
            "sd_order_detail_id",
            "sd_order_detail_id__agen_trad_po_id",
        )

        details_by_shipment = defaultdict(list)
        for detail in details_qs:
            if detail.sd_pid is not None:
                details_by_shipment[int(detail.sd_pid)].append(detail)

        for shipment in queryset:

            shipment_details = details_by_shipment.get(shipment.id, [])

            for detail in shipment_details:

                order_detail = detail.sd_order_detail_id

                if not order_detail:
                    continue

                order = order_detail.agen_trad_po_id

                if not order:
                    continue

                currency_id = order.so_cus_currency
                if currency_map and currency_id in currency_map:
                    currency_name = currency_map[currency_id]
                else:
                    currency_name = self.get_currency_name(
                        currency_id,
                        currency_cache
                    )

                report.append({

                    "shipment_id": shipment.id,

                    "shipment_code": shipment.s_code,

                    "invoice_no": shipment.s_inv_no,

                    "invoice_date": shipment.s_inv_date,

                    "invoice_amount": shipment.s_inv_amt,

                    "balance_amount": shipment.s_bal_amt,

                    "bl_no": shipment.s_bl_no,

                    "bl_date": shipment.s_bl_date,

                    "etd": shipment.s_etd,

                    "eta": shipment.s_eta,

                    "departure_port": shipment.s_departure_port,

                    "arrival_port": shipment.s_arrival_port,

                    "gross_weight": shipment.s_gross_weight,

                    "container_no": shipment.s_container_no,

                    "mother_vessel": shipment.s_mother_vessel,

                    "feeder_vessel": shipment.s_fleeder_vessel,

                    "customer_id": shipment.s_cust_sup_id,

                    "customer_name": shipment.s_cust_sup.com_name if shipment.s_cust_sup else "",

                    "supplier_id": shipment.s_supplier_id_id,

                    "supplier_name": shipment.s_supplier_id.com_name if shipment.s_supplier_id else "",

                    "salesperson_id": shipment.s_sales_person_id,

                    "salesperson_name": shipment.s_sales_person.username if shipment.s_sales_person else "",

                    "product_id": detail.sd_product_id_id,

                    "product_name": detail.sd_product_id.p_name if detail.sd_product_id else "",

                    "scheduled_qty": detail.sd_scheduled_quantity,

                    "shipment_qty": detail.sd_quantity,

                    "order_code": order.so_code,

                    "order_date": order.so_order_date,

                    "customer_po": order.so_cus_pono,

                    "supplier_sc": order.so_sup_scno,

                    "supplier_sc_date": order.so_sup_sc_date,

                    "commission": order.so_commision,

                    "commission_amount": ((float(shipment.s_inv_amt or 0.0) * float(order.so_commision or 0.0)) / 100.0) if order.so_commision else 0.0,

                    "currency": currency_name

                })

        return report

    # ==========================================================
    # Dynamic Filters
    # ==========================================================

    def apply_common_filters(self, queryset, filters, report_type="agency"):
        """
        Apply common filters to Agency / Trading / Store reports.
        """

        salesperson = filters.get("salesperson")
        customer = filters.get("customer")
        supplier = filters.get("supplier")
        product = filters.get("product")
        duration = filters.get("duration")
        from_date = filters.get("from_date")
        to_date = filters.get("to_date")

        # -----------------------------
        # Salesperson
        # -----------------------------
        if salesperson:
            queryset = queryset.filter(s_sales_person_id=salesperson)

        # -----------------------------
        # Customer
        # -----------------------------
        if customer:
            queryset = queryset.filter(s_cust_sup_id=customer)

        # -----------------------------
        # Supplier
        # -----------------------------
        if supplier:
            queryset = queryset.filter(s_supplier_id=supplier)

        # -----------------------------
        # Product
        # -----------------------------
        if product:
            shipment_ids = TblShipmentDetails.objects.filter(
                sd_product_id=product,
                sd_type=1
            ).values_list('sd_pid', flat=True)
            queryset = queryset.filter(id__in=shipment_ids)

        # -----------------------------
        # Date Filter
        # -----------------------------
        queryset = self.apply_duration_filter(
            queryset=queryset,
            duration=duration,
            from_date=from_date,
            to_date=to_date,
            report_type=report_type,
        )

        return queryset

    # ==========================================================
    # Duration Filter
    # ==========================================================

    def apply_duration_filter(self, queryset, duration, from_date=None, to_date=None, report_type="agency"):
        """
        Duration

        1 = This Month
        2 = Last Month
        3 = Last 3 Months
        4 = Last 6 Months
        5 = Last 9 Months
        6 = Last 12 Months
        7 = Custom Date
        """

        if not duration:
            if from_date and to_date:
                duration = 7
            else:
                return queryset

        today = timezone.now().date()

        date_field = (
            "d_despatch_date"
            if report_type == "store"
            else "s_inv_date__date"
        )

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

    # ==========================================================
    # Order Mapping
    # ==========================================================

    def get_order_information(self, order_detail):
        """
        Fetch Order Header from Order Detail.
        """

        if not order_detail:
            return None

        return order_detail.agen_trad_po_id

    def get_currency_name(self, currency_id, cache=None):
        """
        Return Currency Name.
        """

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

    # ==========================================================
    # Tree Builder
    # ==========================================================

    def build_tree(self, rows, order_type):
        """
        Build hierarchy

        Agency / Trading

        Salesperson
            Customer
                Supplier
                    Shipment

        Store

        Salesperson
            Customer
                Dispatch
        """

        tree = []

        salesperson_map = {}

        for row in rows:

            salesperson_node = self.add_salesperson_node(
                tree,
                salesperson_map,
                row
            )

            customer_node = self.add_customer_node(
                salesperson_node,
                row
            )

            if order_type == 3:

                self.add_shipment_node(
                    customer_node,
                    row
                )

            else:

                supplier_node = self.add_supplier_node(
                    customer_node,
                    row
                )

                self.add_shipment_node(
                    supplier_node,
                    row
                )

        return tree

    # ==========================================================
    # Salesperson
    # ==========================================================

    def add_salesperson_node(self, tree, salesperson_map, row):

        salesperson_id = row["salesperson_id"]

        if salesperson_id not in salesperson_map:

            node = {

                "id": salesperson_id,

                "type": "salesperson",

                "salesperson_name": row["salesperson_name"],

                "invoice_amount": 0,

                "commission_amount": 0,

                "shipment_count": 0,

                "children": [],

                "_customer_map": {}

            }

            salesperson_map[salesperson_id] = node

            tree.append(node)

        node = salesperson_map[salesperson_id]

        node["invoice_amount"] += row["invoice_amount"] or 0
        node["commission_amount"] += row.get("commission_amount") or 0
        node["shipment_count"] += 1

        return node

    # ==========================================================
    # Customer
    # ==========================================================

    def add_customer_node(self, salesperson_node, row):

        customer_map = salesperson_node["_customer_map"]

        customer_id = row["customer_id"]

        if customer_id not in customer_map:

            node = {

                "id": customer_id,

                "type": "customer",

                "customer_name": row["customer_name"],

                "invoice_amount": 0,

                "commission_amount": 0,

                "shipment_count": 0,

                "children": [],

                "_supplier_map": {}

            }

            customer_map[customer_id] = node

            salesperson_node["children"].append(node)

        node = customer_map[customer_id]

        node["invoice_amount"] += row["invoice_amount"] or 0
        node["commission_amount"] += row.get("commission_amount") or 0
        node["shipment_count"] += 1

        return node

    # ==========================================================
    # Supplier
    # ==========================================================

    def add_supplier_node(self, customer_node, row):

        supplier_map = customer_node["_supplier_map"]

        supplier_id = row["supplier_id"]

        if supplier_id not in supplier_map:

            node = {

                "id": supplier_id,

                "type": "supplier",

                "supplier_name": row["supplier_name"],

                "invoice_amount": 0,

                "commission_amount": 0,

                "shipment_count": 0,

                "children": []

            }

            supplier_map[supplier_id] = node

            customer_node["children"].append(node)

        node = supplier_map[supplier_id]

        node["invoice_amount"] += row["invoice_amount"] or 0
        node["commission_amount"] += row.get("commission_amount") or 0
        node["shipment_count"] += 1

        return node

    # ==========================================================
    # Shipment
    # ==========================================================

    def add_shipment_node(self, parent_node, row):

        shipment = {

            "id": row.get("shipment_id", row.get("dispatch_id")),

            "type": "shipment",

            "shipment_code": row.get("shipment_code", row.get("dispatch_code")),

            "invoice_no": row["invoice_no"],

            "invoice_date": row["invoice_date"],

            "invoice_amount": row["invoice_amount"],

            "balance_amount": row["balance_amount"],

            "currency": row["currency"],

            "commission": row["commission"],

            "commission_amount": row.get("commission_amount"),

            "customer_po": row["customer_po"],

            "supplier_sc": row.get("supplier_sc"),

            "supplier_sc_date": row.get("supplier_sc_date"),

            "order_code": row["order_code"],

            "order_date": row["order_date"],

            "product_name": row["product_name"],

            "scheduled_qty": row["scheduled_qty"],

            "shipment_qty": row.get("shipment_qty", row.get("dispatch_qty")),

            "bl_no": row["bl_no"],

            "bl_date": row["bl_date"],

            "etd": row["etd"],

            "eta": row["eta"],

            "gross_weight": row["gross_weight"],

            "container_no": row["container_no"],

            "mother_vessel": row["mother_vessel"],

            "feeder_vessel": row["feeder_vessel"],

            "departure_port": row["departure_port"],

            "arrival_port": row["arrival_port"]

        }

        parent_node["children"].append(shipment)

    # ==========================================================
    # Aggregation
    # ==========================================================

    def calculate_summary(self, rows):
        """
        Overall Report Summary
        """

        return {

            "shipment_count": len(rows),

            "invoice_amount": sum(
                (row.get("invoice_amount") or 0)
                for row in rows
            ),

            "commission_amount": sum(
                (row.get("commission_amount") or 0)
                for row in rows
            ),

            "gross_weight": sum(
                (row.get("gross_weight") or 0)
                for row in rows
            )

        }

    # ==========================================================
    # Salesperson Totals
    # ==========================================================

    def calculate_salesperson_totals(self, node):

        invoice_amount = 0
        commission_amount = 0
        shipment_count = 0

        for customer in node["children"]:

            invoice_amount += customer["invoice_amount"]
            commission_amount += customer["commission_amount"]
            shipment_count += customer["shipment_count"]

        node["invoice_amount"] = invoice_amount
        node["commission_amount"] = commission_amount
        node["shipment_count"] = shipment_count

        return node

    # ==========================================================
    # Customer Totals
    # ==========================================================

    def calculate_customer_totals(self, node):

        invoice_amount = 0
        commission_amount = 0
        shipment_count = 0

        for child in node["children"]:

            if child["type"] == "shipment":

                invoice_amount += child["invoice_amount"]
                commission_amount += child.get("commission_amount") or 0
                shipment_count += 1

            else:

                invoice_amount += child["invoice_amount"]
                commission_amount += child["commission_amount"]
                shipment_count += child["shipment_count"]

        node["invoice_amount"] = invoice_amount
        node["commission_amount"] = commission_amount
        node["shipment_count"] = shipment_count

        return node

    # ==========================================================
    # Supplier Totals
    # ==========================================================

    def calculate_supplier_totals(self, node):

        invoice_amount = 0
        commission_amount = 0
        shipment_count = 0

        for shipment in node["children"]:

            invoice_amount += shipment["invoice_amount"] or 0
            commission_amount += shipment.get("commission_amount") or 0
            shipment_count += 1

        node["invoice_amount"] = invoice_amount
        node["commission_amount"] = commission_amount
        node["shipment_count"] = shipment_count

        return node

    # ==========================================================
    # Pagination
    # ==========================================================

    def paginate_rows(self, rows, page=1, page_size=100):
        """
        Paginate Report Rows
        """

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
            "total_pages": (
                (total_records + page_size - 1) // page_size
            ),
            "results": paginated_rows
        }

    # ==========================================================
    # Response
    # ==========================================================

    def success_response(self, summary, data):
        """
        Success Response
        """

        return Response(
            {
                "success": True,
                "message": "Shipment Details Report Generated Successfully.",
                "summary": summary,
                "data": data
            },
            status=status.HTTP_200_OK
        )

    def error_response(self, message, status_code=400):
        """
        Error Response
        """

        return Response(
            {
                "success": False,
                "message": message,
                "summary": {},
                "data": []
            },
            status=status_code
        )

    # ==========================================================
    # Utilities
    # ==========================================================
    def decimal_to_float(self, value):
        """
        Convert Decimal to Float
        """

        if value is None:
            return 0.0

        if isinstance(value, Decimal):
            return float(value)

        return value

    def format_date(self, value):
        """
        Format Date
        """

        if value is None:
            return ""

        if isinstance(value, (datetime, date)):
            return value.strftime("%d-%m-%Y")

        return str(value)

    def safe_value(self, value, default=""):
        """
        Handle Null Values
        """

        if value is None:
            return default

        return value
