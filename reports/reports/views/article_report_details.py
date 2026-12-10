import logging
from datetime import date, datetime, timedelta
from decimal import Decimal
from django.db.models import Sum, Q, F, DecimalField
from django.apps import apps
from django.utils import timezone
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework_simplejwt.authentication import JWTAuthentication
from drf_spectacular.utils import extend_schema

# Model imports from configapp
from configapp.models import TblStoremaster, TblStoredetails, TblProductMaster, TblCurrencyMaster, TblMasterCompanydetails

# Agencyapp models
from agencyapp.models import (
    TblSchedule,
    TblShipmentHeader,
    TblShipmentDetails,
    TblMasterOrder,
    TblOrderDetails
)

# Optional dynamic imports
try:
    from agencyapp.models import TblGoodsinwardheader, TblGoodsinwarddetail
except ImportError:
    TblGoodsinwardheader = None
    TblGoodsinwarddetail = None

try:
    from agencyapp.models import TblPurchaseorderheader, TblPurchaseorderdetails
except ImportError:
    TblPurchaseorderheader = None
    TblPurchaseorderdetails = None

logger = logging.getLogger(__name__)


class ArticleReportDetailsRequestSerializer(serializers.Serializer):
    product_id = serializers.IntegerField(required=False, allow_null=True)
    product = serializers.IntegerField(required=False, allow_null=True)
    article_id = serializers.IntegerField(required=False, allow_null=True)
    article = serializers.IntegerField(required=False, allow_null=True)
    store_id = serializers.IntegerField(required=False, allow_null=True)
    store = serializers.IntegerField(required=False, allow_null=True)
    category_id = serializers.IntegerField(required=False, allow_null=True)
    category = serializers.IntegerField(required=False, allow_null=True)
    productcategory = serializers.IntegerField(required=False, allow_null=True)
    product_category = serializers.IntegerField(required=False, allow_null=True)
    subcategory_id = serializers.IntegerField(required=False, allow_null=True)
    subcategory = serializers.IntegerField(required=False, allow_null=True)
    productsubcategory = serializers.IntegerField(required=False, allow_null=True)
    product_subcategory = serializers.IntegerField(required=False, allow_null=True)
    product_sub_category = serializers.IntegerField(required=False, allow_null=True)
    group_id = serializers.IntegerField(required=False, allow_null=True)
    duration = serializers.IntegerField(required=False, allow_null=True)
    from_date = serializers.DateField(required=False, allow_null=True)
    to_date = serializers.DateField(required=False, allow_null=True)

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


class ArticleReportDetailsResponseSerializer(serializers.Serializer):
    success = serializers.BooleanField(default=True)
    message = serializers.CharField(default="Article Report Details")
    order_list = serializers.ListField()
    customer_summary = serializers.ListField()
    stock_ledger = serializers.ListField()
    supplier_list = serializers.ListField()
    reservation_list = serializers.ListField()


class ArticleReportDetailsAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=ArticleReportDetailsRequestSerializer,
        responses={200: ArticleReportDetailsResponseSerializer},
        description="Generates consolidated Article Details Report including orders, customer summary, stock ledger, suppliers, and reservations."
    )
    def post(self, request, *args, **kwargs):
        serializer = ArticleReportDetailsRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        validated_data = serializer.validated_data
        store_id = validated_data.get("store_id") or validated_data.get("store")

        if store_id and not TblStoremaster.objects.filter(pk=store_id, sm_delete_status=False).exists():
            return self.error_response(f"Store with ID {store_id} does not exist or is deleted.", status_code=status.HTTP_404_NOT_FOUND)

        try:
            report_data = self.generate_report(validated_data)
            return self.success_response(report_data)
        except Exception as e:
            logger.error(f"Error generating Article Report Details: {e}", exc_info=True)
            return self.error_response(f"An error occurred: {str(e)}", status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def generate_report(self, validated_data):
        product_id = (
            validated_data.get("product_id") or 
            validated_data.get("product") or 
            validated_data.get("article_id") or 
            validated_data.get("article")
        )
        store_id = validated_data.get("store_id") or validated_data.get("store")
        duration = validated_data.get("duration")
        from_date = validated_data.get("from_date")
        to_date = validated_data.get("to_date")

        start_date, end_date = self._get_date_range(duration, from_date, to_date)

        if not product_id:
            # If no product_id is passed, try to find the first matching product from products filter
            products = self.get_products(validated_data)
            if products.exists():
                product_id = products.first().sd_itemcode_id

        if not product_id:
            return {
                "order_list": [],
                "customer_summary": [],
                "stock_ledger": [],
                "supplier_list": [],
                "reservation_list": []
            }

        currency_map = self.load_currency_cache()

        order_list = self.get_order_list(product_id, store_id, start_date, end_date, currency_map)
        customer_summary = self.get_customer_summary(product_id, store_id, start_date, end_date)
        stock_ledger = self.get_stock_ledger(product_id, store_id, start_date, end_date)
        supplier_list = self.get_supplier_list(product_id, store_id, start_date, end_date)
        reservation_list = self.get_reservation_list(product_id, store_id, start_date, end_date)

        return {
            "order_list": order_list,
            "customer_summary": customer_summary,
            "stock_ledger": stock_ledger,
            "supplier_list": supplier_list,
            "reservation_list": reservation_list
        }

    def get_products(self, filters):
        queryset = TblStoredetails.objects.filter(sd_itemcode__deleted=False).select_related(
            "sd_itemcode",
            "sd_itemcode__p_category_id",
            "sd_itemcode__p_subcategory_id",
            "sd_itemcode__p_uom",
            "sd_sm_id",
        )
        queryset = self.apply_filters(queryset, filters)
        return queryset

    def apply_filters(self, queryset, filters):
        category_id = filters.get("category_id") or filters.get("category") or filters.get("productcategory") or filters.get("product_category")
        subcategory_id = (
            filters.get("subcategory_id") or 
            filters.get("subcategory") or 
            filters.get("productsubcategory") or 
            filters.get("product_subcategory") or 
            filters.get("product_sub_category") or
            filters.get("group_id")
        )
        if category_id is not None:
            queryset = queryset.filter(sd_itemcode__p_category_id_id=category_id)
        if subcategory_id is not None:
            queryset = queryset.filter(sd_itemcode__p_subcategory_id_id=subcategory_id)
        return queryset

    def _store_filter(self, store_id, field):
        return {field: store_id} if store_id else {}

    def get_order_list(self, product_id, store_id, start_date, end_date, currency_map):
        # 1. Agency Orders
        agency_qs = TblOrderDetails.objects.filter(
            product_id_id=product_id,
            agen_trad_po_id__deleted=False,
        )
        if start_date and end_date:
            agency_qs = agency_qs.filter(agen_trad_po_id__so_order_date__range=[start_date, end_date])
            
        agency_qs = agency_qs.select_related(
            'agen_trad_po_id',
            'agen_trad_po_id__so_cutomer_id'
        ).distinct()

        agency_orders = list(agency_qs)
        agency_ids = [od.id for od in agency_orders]
        agency_ship_details = TblShipmentDetails.objects.filter(sd_order_detail_id__in=agency_ids)
        agency_sd_pids = list(set([sd.sd_pid for sd in agency_ship_details if sd.sd_pid]))
        agency_headers = TblShipmentHeader.objects.filter(id__in=agency_sd_pids, deleted=False).only('id', 's_inv_no')
        agency_header_inv_map = {sh.id: sh.s_inv_no for sh in agency_headers}

        agency_sd_inv_map = {}
        for sd in agency_ship_details:
            inv_no = agency_header_inv_map.get(sd.sd_pid)
            if inv_no:
                agency_sd_inv_map.setdefault(sd.sd_order_detail_id_id, set()).add(inv_no)

        # Merge results
        merged_orders = []

        # Agency
        for od in agency_orders:
            inv_nos = ", ".join(sorted(list(agency_sd_inv_map.get(od.id, set()))))
            curr_id = od.agen_trad_po_id.so_cus_currency
            currency_name = ""
            if curr_id:
                try:
                    currency_name = currency_map.get(int(curr_id), str(curr_id))
                except (ValueError, TypeError):
                    currency_name = str(curr_id)

            qty = self.decimal_to_float(od.quantity)
            price = self.decimal_to_float(od.price)
            od_date = od.agen_trad_po_id.so_order_date
            sort_date = od_date.date() if isinstance(od_date, datetime) else od_date
            merged_orders.append({
                "date": self.format_date(od_date),
                "order_date": self.format_date(od_date),
                "_date_for_sort": sort_date,
                "customer_code": self.safe_value(od.agen_trad_po_id.so_cutomer_id.com_code) if od.agen_trad_po_id.so_cutomer_id else "",
                "customer_name": self.safe_value(od.agen_trad_po_id.so_cutomer_id.com_name) if od.agen_trad_po_id.so_cutomer_id else "",
                "quantity": qty,
                "ordered_quantity": qty,
                "type": "Agency",
                "source_module": "Agency",
                "document_no": self.safe_value(od.agen_trad_po_id.so_code),
                "order_number": self.safe_value(od.agen_trad_po_id.so_code),
                "invoice_number": inv_nos,
                "currency": currency_name,
                "unit_price": price,
                "amount": qty * price,
            })

        # Sort by Order Date DESC
        merged_orders.sort(key=lambda x: x["_date_for_sort"] if x["_date_for_sort"] else date.min, reverse=True)

        for item in merged_orders:
            item.pop("_date_for_sort", None)

        return merged_orders

    def get_customer_summary(self, product_id, store_id, start_date, end_date):
        summary_list = []

        # Agency
        agency_qs = TblOrderDetails.objects.filter(
            product_id_id=product_id,
            agen_trad_po_id__deleted=False,
        )
        if start_date and end_date:
            agency_qs = agency_qs.filter(agen_trad_po_id__so_order_date__range=[start_date, end_date])
            
        agency_cust = agency_qs.values(
            customer_id=F('agen_trad_po_id__so_cutomer_id__com_code'),
            customer_name=F('agen_trad_po_id__so_cutomer_id__com_name')
        ).annotate(
            ordered_qty=Sum('quantity'),
        )

        for row in agency_cust:
            summary_list.append({
                "CustomerId": self.safe_value(row["customer_id"]),
                "customer_id": self.safe_value(row["customer_id"]),
                "customer_code": self.safe_value(row["customer_id"]),
                "customer_name": self.safe_value(row["customer_name"]),
                "Total Qty": self.decimal_to_float(row["ordered_qty"]),
                "total_qty": self.decimal_to_float(row["ordered_qty"]),
                "ordered_quantity": self.decimal_to_float(row["ordered_qty"]),
                "source_module": "Agency"
            })

        # Aggregate across modules if same customer
        aggregated = {}
        for item in summary_list:
            cid = item["customer_id"] or item["customer_name"]
            if not cid:
                continue
            if cid not in aggregated:
                aggregated[cid] = {
                    "CustomerId": item["CustomerId"],
                    "customer_id": item["customer_id"],
                    "customer_code": item["customer_code"],
                    "customer_name": item["customer_name"],
                    "Total Qty": 0.0,
                    "total_qty": 0.0,
                    "ordered_quantity": 0.0,
                    "source_module": item["source_module"]
                }
            aggregated[cid]["Total Qty"] += item["Total Qty"]
            aggregated[cid]["total_qty"] += item["total_qty"]
            aggregated[cid]["ordered_quantity"] += item["ordered_quantity"]
            if aggregated[cid]["source_module"] != item["source_module"]:
                aggregated[cid]["source_module"] = "Multiple"

        return list(aggregated.values())

    def get_stock_ledger(self, product_id, store_id, start_date, end_date):
        initial_stock = self.calculate_initial_stock(product_id, store_id, start_date)

        ledger_transactions = []

        # Agency Goods Inward (if exists in model registry)
        if TblGoodsinwarddetail:
            try:
                agency_gi_qs = TblGoodsinwarddetail.objects.filter(
                    gd_product_id_id=product_id,
                    gd_pid__deleted=False,
                )
                if store_id:
                    agency_gi_qs = agency_gi_qs.filter(gd_pid__gi_store_code_id=store_id)
                if start_date and end_date:
                    agency_gi_qs = agency_gi_qs.filter(gd_pid__gi_date__date__range=[start_date, end_date])
                    
                agency_gi = agency_gi_qs.select_related('gd_pid')
                agency_sup_codes = list(set([g.gd_pid.gi_supplier_code for g in agency_gi if g.gd_pid and g.gd_pid.gi_supplier_code]))
                agency_sup_map = {c.com_code: c.com_name for c in TblMasterCompanydetails.objects.filter(com_code__in=agency_sup_codes, deleted=False)}

                for gd in agency_gi:
                    t_date = gd.gd_pid.gi_date
                    ledger_transactions.append({
                        "date": self.format_date(t_date),
                        "transaction_date": self.format_date(t_date),
                        "_date_for_sort": t_date.date() if isinstance(t_date, datetime) else t_date,
                        "transaction_type": "Goods Inward",
                        "code": self.safe_value(gd.gd_pid.gi_code),
                        "document_number": self.safe_value(gd.gd_pid.gi_code),
                        "customer": self.safe_value(agency_sup_map.get(gd.gd_pid.gi_supplier_code, gd.gd_pid.gi_supplier_code)),
                        "customer_supplier": self.safe_value(agency_sup_map.get(gd.gd_pid.gi_supplier_code, gd.gd_pid.gi_supplier_code)),
                        "quantity": self.decimal_to_float(gd.gd_gi_quantity),
                        "transaction_qty": self.decimal_to_float(gd.gd_gi_quantity),
                        "pending_qty": 0.0,
                        "stock": 0.0,
                        "running_stock": 0.0,
                        "source_module": "Agency"
                    })
            except Exception:
                pass

        # 2. Agency Shipments
        agency_shipment_headers_qs = TblShipmentHeader.objects.filter(deleted=False)
        if start_date and end_date:
            agency_shipment_headers_qs = agency_shipment_headers_qs.filter(s_inv_date__date__range=[start_date, end_date])
            
        agency_shipment_headers = list(agency_shipment_headers_qs.select_related('s_cust_sup'))
        agency_header_map = {h.id: h for h in agency_shipment_headers}

        agency_shipments = TblShipmentDetails.objects.filter(
            sd_product_id_id=product_id,
            sd_pid__in=agency_header_map.keys()
        )
        if store_id:
            agency_shipments = agency_shipments.filter(sd_schedule_id__sh_store_code_id=store_id)

        for sd in agency_shipments:
            header = agency_header_map.get(int(sd.sd_pid))
            if header:
                t_date = header.s_inv_date
                ledger_transactions.append({
                    "date": self.format_date(t_date),
                    "transaction_date": self.format_date(t_date),
                    "_date_for_sort": t_date.date() if isinstance(t_date, datetime) else t_date,
                    "transaction_type": "Shipment",
                    "code": self.safe_value(header.s_code),
                    "document_number": self.safe_value(header.s_code),
                    "customer": self.safe_value(header.s_cust_sup.com_name) if header.s_cust_sup else "",
                    "customer_supplier": self.safe_value(header.s_cust_sup.com_name) if header.s_cust_sup else "",
                    "quantity": self.decimal_to_float(sd.sd_quantity),
                    "transaction_qty": self.decimal_to_float(sd.sd_quantity),
                    "pending_qty": 0.0,
                    "stock": 0.0,
                    "running_stock": 0.0,
                    "source_module": "Agency"
                })

        # Merge and sort transactions chronologically ASC
        ledger_transactions = self.merge_stock_transactions(ledger_transactions)
        ledger_transactions = self.calculate_running_stock(ledger_transactions, initial_stock)

        for tx in ledger_transactions:
            tx.pop("_date_for_sort", None)

        return ledger_transactions

    def calculate_initial_stock(self, product_id, store_id, start_date):
        total_inward = 0.0
        total_outward = 0.0

        # Store Details base opening stock
        try:
            sd_qs = TblStoredetails.objects.filter(sd_itemcode_id=product_id)
            if store_id:
                sd_qs = sd_qs.filter(sd_sm_id_id=store_id)
            total_inward += sum(self.decimal_to_float(s.sd_opening_stock) for s in sd_qs)
        except Exception:
            pass

        if not start_date:
            return total_inward

        # Agency Goods Inward before start_date
        if TblGoodsinwarddetail:
            try:
                agency_inward_qs = TblGoodsinwarddetail.objects.filter(
                    gd_product_id_id=product_id,
                    gd_pid__deleted=False,
                    gd_pid__gi_date__date__lt=start_date
                )
                if store_id:
                    agency_inward_qs = agency_inward_qs.filter(gd_pid__gi_store_code_id=store_id)
                agency_inward_qty = agency_inward_qs.aggregate(total=Sum('gd_gi_quantity'))['total'] or 0.0
                total_inward += self.decimal_to_float(agency_inward_qty)
            except Exception:
                pass

        # Agency shipment before start_date
        agency_shipment_header_ids = TblShipmentHeader.objects.filter(
            deleted=False,
            s_inv_date__date__lt=start_date
        ).values_list('id', flat=True)
        agency_outward_qs = TblShipmentDetails.objects.filter(
            sd_product_id_id=product_id,
            sd_pid__in=agency_shipment_header_ids
        )
        if store_id:
            agency_outward_qs = agency_outward_qs.filter(sd_schedule_id__sh_store_code_id=store_id)
        agency_outward_qty = agency_outward_qs.aggregate(total=Sum('sd_quantity'))['total'] or 0.0
        total_outward += self.decimal_to_float(agency_outward_qty)

        return total_inward - total_outward

    def merge_stock_transactions(self, transactions_list):
        transactions_list.sort(key=lambda x: x["_date_for_sort"] if x["_date_for_sort"] else date.min)
        return transactions_list

    def calculate_running_stock(self, merged_transactions, initial_stock):
        running_stock = initial_stock
        for tx in merged_transactions:
            qty = tx["quantity"]
            tx_type = tx["transaction_type"]
            if tx_type in ["Goods Inward", "Stock Adjustment"]:
                running_stock += qty
            elif tx_type in ["Shipment", "Dispatch", "Transfer", "Debit Note"]:
                running_stock -= qty
            tx["running_stock"] = running_stock
            tx["stock"] = running_stock
        return merged_transactions

    def get_supplier_list(self, product_id, store_id, start_date, end_date):
        supplier_pos = []

        # 3. Agency POs (if exists in model registry)
        if TblPurchaseorderdetails:
            try:
                agency_po_qs = TblPurchaseorderdetails.objects.filter(
                    pd_product_id_id=product_id,
                    pd_pid__deleted=False
                )
                if store_id:
                    agency_po_qs = agency_po_qs.filter(pd_pid__po_sm_id_id=store_id)
                if start_date and end_date:
                    agency_po_qs = agency_po_qs.filter(pd_pid__po_date__date__range=[start_date, end_date])
                    
                agency_po_details = agency_po_qs.select_related('pd_pid', 'pd_pid__po_supplierkey', 'pd_uom')

                agency_po_ids = [d.pd_pid_id for d in agency_po_details]
                agency_received_map = {}
                if TblGoodsinwarddetail:
                    agency_received_qs = TblGoodsinwarddetail.objects.filter(
                        gd_pid__gi_po_code_id__in=agency_po_ids,
                        gd_product_id_id=product_id,
                        gd_pid__deleted=False
                    ).values('gd_pid__gi_po_code_id').annotate(total=Sum('gd_gi_quantity'))
                    agency_received_map = {item['gd_pid__gi_po_code_id']: item['total'] for item in agency_received_qs}

                for pd in agency_po_details:
                    ordered_qty = self.decimal_to_float(pd.pd_quantity)
                    received_qty = self.decimal_to_float(agency_received_map.get(pd.pd_pid_id, 0.0))
                    pending_qty = ordered_qty - received_qty

                    supplier_pos.append({
                        "Supplier Name": self.safe_value(pd.pd_pid.po_supplierkey.com_name) if pd.pd_pid.po_supplierkey else "",
                        "supplier_name": self.safe_value(pd.pd_pid.po_supplierkey.com_name) if pd.pd_pid.po_supplierkey else "",
                        "Supplier No": self.safe_value(pd.pd_pid.po_supplierkey.com_code) if pd.pd_pid.po_supplierkey else "",
                        "supplier_code": self.safe_value(pd.pd_pid.po_supplierkey.com_code) if pd.pd_pid.po_supplierkey else "",
                        "Order No": self.safe_value(pd.pd_pid.po_code),
                        "order_number": self.safe_value(pd.pd_pid.po_code),
                        "purchase_order_number": self.safe_value(pd.pd_pid.po_code),
                        "Order Qty": ordered_qty,
                        "ordered_quantity": ordered_qty,
                        "Pending Qty": pending_qty,
                        "pending_quantity": pending_qty,
                        "Received Qty": received_qty,
                        "received_quantity": received_qty,
                        "Delivery time": self.format_date(pd.pd_delivery_date),
                        "delivery_date": self.format_date(pd.pd_delivery_date),
                        "Units": self.safe_value(pd.pd_uom.uom_name) if pd.pd_uom else "",
                        "uom": self.safe_value(pd.pd_uom.uom_name) if pd.pd_uom else "",
                        "Purchasing price": self.decimal_to_float(pd.pd_unit_price),
                        "purchase_price": self.decimal_to_float(pd.pd_unit_price),
                        "total_amount": self.decimal_to_float(pd.pd_unit_price),
                        "source_module": "Agency"
                    })
            except Exception:
                pass

        return supplier_pos

    def get_reservation_list(self, product_id, store_id, start_date, end_date):
        reservations = []

        # 1. Agency
        agency_res_qs = TblSchedule.objects.filter(
            sh_product_id_id=product_id,
            sh_status=False,
            deleted=False
        )
        if store_id:
            agency_res_qs = agency_res_qs.filter(sh_store_code_id=store_id)
        if start_date and end_date:
            agency_res_qs = agency_res_qs.filter(sh_date__date__range=[start_date, end_date])
            
        agency_res = agency_res_qs.select_related('sh_sales_person')

        for item in agency_res:
            reservations.append({
                "Date": self.format_date(item.sh_date),
                "date": self.format_date(item.sh_date),
                "reservation_date": self.format_date(item.sh_date),
                "Schedule No": self.safe_value(item.sh_code),
                "schedule_no": self.safe_value(item.sh_code),
                "schedule_number": self.safe_value(item.sh_code),
                "Reserved Qty": self.decimal_to_float(item.sh_sheduled_quantity),
                "reserved_quantity": self.decimal_to_float(item.sh_sheduled_quantity),
                "booking_qty": self.decimal_to_float(item.sh_sheduled_quantity),
                "Schedule date": self.format_date(item.sh_date),
                "schedule_date": self.format_date(item.sh_date),
                "User": self.safe_value(item.sh_sales_person.username) if item.sh_sales_person else "",
                "user": self.safe_value(item.sh_sales_person.username) if item.sh_sales_person else "",
                "salesperson": self.safe_value(item.sh_sales_person.username) if item.sh_sales_person else "",
                "source_module": "Agency"
            })

        return reservations

    def success_response(self, data):
        return Response(
            {
                "success": True,
                "message": "Article Report Details",
                "order_list": data.get("order_list", []),
                "customer_summary": data.get("customer_summary", []),
                "stock_ledger": data.get("stock_ledger", []),
                "supplier_list": data.get("supplier_list", []),
                "reservation_list": data.get("reservation_list", [])
            },
            status=status.HTTP_200_OK
        )

    def error_response(self, message, errors=None, status_code=status.HTTP_400_BAD_REQUEST):
        response_data = {
            "success": False,
            "message": message,
            "order_list": [],
            "customer_summary": [],
            "stock_ledger": [],
            "supplier_list": [],
            "reservation_list": []
        }
        if errors:
            response_data["errors"] = errors
        return Response(response_data, status=status_code)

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

    def _get_date_range(self, duration, from_date, to_date):
        if not duration:
            if from_date and to_date:
                return from_date, to_date
            return None, None

        today = timezone.now().date()
        if duration == 1:   # This month
            start_date = today.replace(day=1)
            return start_date, today
        elif duration == 2:  # Last month
            first_day_this_month = today.replace(day=1)
            last_day_last_month = first_day_this_month - timedelta(days=1)
            start_date = last_day_last_month.replace(day=1)
            return start_date, last_day_last_month
        elif duration == 3:  # Last 3 months
            start_date = today - timedelta(days=90)
            return start_date, today
        elif duration == 4:  # Last 6 months
            start_date = today - timedelta(days=180)
            return start_date, today
        elif duration == 5:  # Last 9 months
            start_date = today - timedelta(days=270)
            return start_date, today
        elif duration == 6:  # Last 1 year
            start_date = today - timedelta(days=365)
            return start_date, today
        elif duration == 7:  # Custom
            return from_date, to_date
        return None, None

    def safe_value(self, value, default=""):
        if value is None:
            return default
        return value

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
