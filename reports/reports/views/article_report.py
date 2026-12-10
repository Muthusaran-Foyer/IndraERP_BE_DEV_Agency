import logging
from datetime import date, datetime, timedelta
from decimal import Decimal
from django.db.models import Sum, Q
from django.apps import apps
from django.utils import timezone
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework_simplejwt.authentication import JWTAuthentication
from drf_spectacular.utils import extend_schema

# Core models from configapp
from configapp.models import TblStoremaster, TblStoredetails, TblProductMaster

# Agencyapp models
from agencyapp.models import TblSchedule, TblShipmentHeader, TblShipmentDetails, TblMasterOrder, TblOrderDetails

logger = logging.getLogger(__name__)


class ArticleReportRequestSerializer(serializers.Serializer):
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
    product_id = serializers.IntegerField(required=False, allow_null=True)
    product = serializers.IntegerField(required=False, allow_null=True)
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


class ArticleReportResponseSerializer(serializers.Serializer):
    success = serializers.BooleanField(default=True)
    message = serializers.CharField(default="Article Report")
    summary = serializers.DictField()
    data = serializers.ListField()


class ArticleReportAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=ArticleReportRequestSerializer,
        responses={200: ArticleReportResponseSerializer},
        description="Generates the consolidated Article Overview Report"
    )
    def post(self, request, *args, **kwargs):
        serializer = ArticleReportRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        validated_data = serializer.validated_data
        store_id = validated_data.get("store_id") or validated_data.get("store")

        if store_id and not TblStoremaster.objects.filter(pk=store_id, sm_delete_status=False).exists():
            return self.error_response(f"Store with ID {store_id} does not exist or is deleted.")

        try:
            report = self.generate_report(validated_data)
            return self.success_response(report["summary"], report["data"])
        except Exception as e:
            logger.error(f"Error generating Article Overview Report: {e}", exc_info=True)
            return self.error_response(f"Internal server error: {str(e)}")

    def generate_report(self, validated_data):
        store_id = validated_data.get("store_id") or validated_data.get("store")
        duration = validated_data.get("duration")
        from_date = validated_data.get("from_date")
        to_date = validated_data.get("to_date")

        start_date, end_date = self._get_date_range(duration, from_date, to_date)

        # 1. Fetch filtered products starting from TblStoredetails
        products = self.get_products(validated_data)
        product_ids = [p.sd_itemcode_id for p in products if p.sd_itemcode_id]

        if not product_ids:
            return {
                "summary": self.calculate_summary([]),
                "data": []
            }

        # 2. Bulk fetch transactions for Agency sector
        agency_tx = self.get_agency_transactions(product_ids, store_id, start_date, end_date)

        # 3. Merge transactions
        merged_tx = self.merge_transactions(agency_tx)

        # 4. Construct report rows
        report_data = self.build_report(products, merged_tx)

        # 5. Calculate consolidated summary metrics
        summary = self.calculate_summary(report_data)

        # 6. Clean up temporary fields used in summary calculations
        for row in report_data:
            row.pop("goods_inward", None)
            row.pop("dispatch_qty", None)
            row.pop("transfer_qty", None)
            row.pop("debit_note", None)

        return {
            "summary": summary,
            "data": report_data
        }

    def get_products(self, filters):
        store_id = filters.get("store_id") or filters.get("store")
        queryset = TblStoredetails.objects.filter(sd_itemcode__deleted=False).select_related(
            "sd_itemcode",
            "sd_itemcode__p_category_id",
            "sd_itemcode__p_subcategory_id",
            "sd_itemcode__p_uom"
        )
        if store_id:
            queryset = queryset.filter(sd_sm_id_id=store_id)
            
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
        product_id = filters.get("product_id") or filters.get("product")

        if category_id is not None:
            queryset = queryset.filter(sd_itemcode__p_category_id_id=category_id)
        if subcategory_id is not None:
            queryset = queryset.filter(sd_itemcode__p_subcategory_id_id=subcategory_id)
        if product_id is not None:
            queryset = queryset.filter(sd_itemcode_id=product_id)
        return queryset

    def calculate_module_ordered_qty(self, detail_model, product_ids, start_date, end_date):
        qs = detail_model.objects.filter(
            product_id__in=product_ids,
            agen_trad_po_id__deleted=False,
        )
        if start_date and end_date:
            qs = qs.filter(agen_trad_po_id__so_order_date__range=[start_date, end_date])
        return qs.values('product_id').annotate(total=Sum('quantity'))

    def calculate_shipment_dispatch_qty(self, detail_model, header_model, product_ids, store_id, start_date, end_date):
        h_qs = header_model.objects.filter(deleted=False)
        if start_date and end_date:
            h_qs = h_qs.filter(s_inv_date__date__range=[start_date, end_date])
            
        headers = h_qs.values_list('id', flat=True)

        qs = detail_model.objects.filter(
            product_id__in=product_ids,
            sd_pid__in=headers
        )
        if store_id:
            qs = qs.filter(sd_schedule_id__sh_store_code_id=store_id)
            
        return qs.values('sd_product_id').annotate(total=Sum('sd_quantity'))

    def get_agency_transactions(self, product_ids, store_id, start_date, end_date):
        tx = {
            "goods_inward": {},
            "dispatch": {},
            "transfer": {},
            "orders": {},
            "reserved": {},
            "debit_note": {},
            "adjustment_increase": {}
        }

        # 1. Goods Inward
        gi_detail_model = self._get_model('agencyapp', 'TblGoodsInwardDetail')
        if gi_detail_model:
            try:
                gi_qs = gi_detail_model.objects.filter(
                    gd_pid__deleted=False,
                    gd_product_id__in=product_ids,
                )
                if store_id:
                    gi_qs = gi_qs.filter(gd_pid__gi_storecode=store_id)
                if start_date and end_date:
                    gi_qs = gi_qs.filter(gd_pid__gi_date__date__range=[start_date, end_date])
                
                gi_data = gi_qs.values('gd_product_id').annotate(total=Sum('gd_gi_quantity'))
                for item in gi_data:
                    tx["goods_inward"][item['gd_product_id']] = self.decimal_to_float(item['total'])
            except Exception:
                pass

        # 2. Dispatch
        try:
            ship_qs = self.calculate_shipment_dispatch_qty(
                TblShipmentDetails, TblShipmentHeader, product_ids, store_id, start_date, end_date
            )
            for item in ship_qs:
                tx["dispatch"][item['sd_product_id']] = self.decimal_to_float(item['total'])
        except Exception:
            pass
        
        # 3. Transfers
        it_detail_model = self._get_model('agencyapp', 'TblItemtransfersdetails')
        if it_detail_model:
            try:
                it_qs = it_detail_model.objects.filter(
                    td_pid__deleted=False,
                    td_product_id__in=product_ids,
                )
                if store_id:
                    it_qs = it_qs.filter(td_pid__it_transfer_from_store_id=store_id)
                if start_date and end_date:
                    it_qs = it_qs.filter(td_pid__it_transfer_date__date__range=[start_date, end_date])
                    
                it_data = it_qs.values('td_product_id').annotate(total=Sum('gd_transfer_qty'))
                for item in it_data:
                    tx["transfer"][item['td_product_id']] = self.decimal_to_float(item['total'])
            except Exception:
                pass

        # 4. Orders
        try:
            orders_qs = self.calculate_module_ordered_qty(
                TblOrderDetails, product_ids, start_date, end_date
            )
            for item in orders_qs:
                tx["orders"][item['product_id']] = self.decimal_to_float(item['total'])
        except Exception:
            pass
        
        # 5. Reserved Quantity
        try:
            res_qs = TblSchedule.objects.filter(
                deleted=False,
                sh_status=False,
                sh_product_id__in=product_ids
            )
            if store_id:
                res_qs = res_qs.filter(sh_store_code_id=store_id)
            if start_date and end_date:
                res_qs = res_qs.filter(sh_date__date__range=[start_date, end_date])
                
            res_data = res_qs.values('sh_product_id').annotate(total=Sum('sh_sheduled_quantity'))
            for item in res_data:
                tx["reserved"][item['sh_product_id']] = self.decimal_to_float(item['total'])
        except Exception:
            pass

        return tx
        
    def merge_transactions(self, agency_tx):
        merged = {
            "goods_inward": {},
            "dispatch": {},
            "transfer": {},
            "orders": {},
            "reserved": {},
            "debit_note": {},
            "adjustment_increase": {}
        }
        
        keys = ["goods_inward", "dispatch", "transfer", "orders", "reserved", "debit_note", "adjustment_increase"]
        for key in keys:
            merged[key] = dict(agency_tx.get(key, {}))
            
        return merged

    def calculate_goods_inward(self, product_id, merged_tx):
        return merged_tx["goods_inward"].get(product_id, 0.0)

    def calculate_dispatch(self, product_id, merged_tx):
        return merged_tx["dispatch"].get(product_id, 0.0)

    def calculate_transfer(self, product_id, merged_tx):
        return merged_tx["transfer"].get(product_id, 0.0)

    def calculate_orders(self, product_id, merged_tx):
        return merged_tx["orders"].get(product_id, 0.0)

    def calculate_reserved(self, product_id, merged_tx):
        return merged_tx["reserved"].get(product_id, 0.0)

    def calculate_debit_note(self, product_id, merged_tx):
        return merged_tx["debit_note"].get(product_id, 0.0)

    def calculate_adjustment_increase(self, product_id, merged_tx):
        return merged_tx["adjustment_increase"].get(product_id, 0.0)

    def build_report(self, products, merged_tx):
        data = []
        seen_products = set()
        for sd in products:
            prod = sd.sd_itemcode
            if not prod or prod.id in seen_products:
                continue
            seen_products.add(prod.id)
                
            pid = prod.id
            article_no = prod.p_article_no or ""
            article_name = prod.p_name or ""
            unit = sd.sd_uom or (prod.p_uom.uom_name if prod.p_uom else "")
            opening_stock = self.decimal_to_float(sd.sd_opening_stock)
            
            gi = self.calculate_goods_inward(pid, merged_tx)
            disp = self.calculate_dispatch(pid, merged_tx)
            trans = self.calculate_transfer(pid, merged_tx)
            ord_qty = self.calculate_orders(pid, merged_tx)
            res_qty = self.calculate_reserved(pid, merged_tx)
            debit_note_qty = self.calculate_debit_note(pid, merged_tx)
            adj_inc_qty = self.calculate_adjustment_increase(pid, merged_tx)
            
            # Stock In Hand = Opening Stock + Goods Inward - Dispatch - Transfers - Debit Notes + Stock Increases
            stock_in_hand = opening_stock + gi - disp - trans - debit_note_qty + adj_inc_qty
            # Available Stock = Stock in Hand - Reserved Qty
            avail_stock = stock_in_hand - res_qty
            # Closing Stock
            closing_stock = stock_in_hand - res_qty
            
            pending_order_qty = ord_qty - disp
            
            data.append({
                "product_id": pid,
                "id": pid,
                "article_no": article_no,
                "article_name": article_name,
                "opening_stock": opening_stock,
                "stock": opening_stock,
                "available_stock": avail_stock,
                "closing_stock": closing_stock,
                "ordered_qty": ord_qty,
                "pending_order_qty": pending_order_qty,
                "PendingOrderQty": pending_order_qty,
                "stock_in_hand": stock_in_hand,
                "reserved_qty": res_qty,
                "reserved_order_qty": res_qty,
                "debit_note_qty": debit_note_qty,
                "units": unit,
                "unit": unit,
                # Temporary keys to assist with summary aggregates
                "goods_inward": gi,
                "dispatch_qty": disp,
                "transfer_qty": trans,
                "debit_note": debit_note_qty
            })
        return data

    def calculate_summary(self, data):
        return {
            "total_products": len(data),
            "opening_stock": sum(row["opening_stock"] for row in data),
            "goods_inward": sum(row.get("goods_inward", 0.0) for row in data),
            "dispatch_qty": sum(row.get("dispatch_qty", 0.0) for row in data),
            "transfer_qty": sum(row.get("transfer_qty", 0.0) for row in data),
            "reserved_qty": sum(row["reserved_qty"] for row in data),
            "debit_note_qty": sum(row.get("debit_note", 0.0) for row in data),
            "available_stock": sum(row["available_stock"] for row in data),
            "closing_stock": sum(row["closing_stock"] for row in data)
        }

    def success_response(self, summary, data):
        return Response(
            {
                "success": True,
                "message": "Article Report",
                "summary": summary,
                "data": data
            },
            status=status.HTTP_200_OK
        )

    def error_response(self, message):
        return Response(
            {
                "success": False,
                "message": message,
                "summary": {},
                "data": []
            },
            status=status.HTTP_400_BAD_REQUEST
        )

    def decimal_to_float(self, value):
        if value is None:
            return 0.0
        try:
            return float(value)
        except Exception:
            return 0.0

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

    def _get_model(self, app_label, model_name):
        try:
            return apps.get_model(app_label, model_name)
        except LookupError:
            return None
