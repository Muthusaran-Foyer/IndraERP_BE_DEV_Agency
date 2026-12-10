import datetime
from collections import defaultdict
from django.db.models import Q
from rest_framework import status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework_simplejwt.authentication import JWTAuthentication
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes

from agencyapp import models as agency_models
from configapp import models as config_models


def format_date_str(val):
    if not val:
        return None
    if isinstance(val, (datetime.datetime, datetime.date)):
        return val.strftime("%Y-%m-%d")
    return str(val)[:10]


def format_datetime_str(val):
    if not val:
        return None
    if isinstance(val, datetime.datetime):
        return val.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(val, datetime.date):
        return val.strftime("%Y-%m-%d 00:00:00")
    return str(val)


def get_company_representation(company_instance):
    if not company_instance:
        return None
    return {
        "id": company_instance.id,
        "com_name": getattr(company_instance, "com_name", None),
        "com_displayname": getattr(company_instance, "com_displayname", None),
        "com_code": getattr(company_instance, "com_code", None),
        "com_email": getattr(company_instance, "com_email", None),
        "com_phone": getattr(company_instance, "com_phone", None),
        "com_city": getattr(company_instance, "com_city", None),
        "com_country": getattr(company_instance, "com_country", None),
    }


def get_currency_representation(currency_val):
    if currency_val is None:
        return None
    try:
        if isinstance(currency_val, config_models.TblCurrencyMaster):
            curr = currency_val
        else:
            curr = config_models.TblCurrencyMaster.objects.filter(id=int(currency_val)).first()
        if curr:
            return {
                "id": curr.id,
                "currency_code": curr.currency_code,
                "currency_name": curr.currency_name,
            }
        return {"id": int(currency_val), "currency_code": "", "currency_name": ""}
    except Exception:
        return None


def get_user_representation(user_instance):
    if not user_instance:
        return None
    display_name = getattr(user_instance, "display_name", None)
    if not display_name:
        full = f"{getattr(user_instance, 'first_name', '') or ''} {getattr(user_instance, 'last_name', '') or ''}".strip()
        display_name = full if full else getattr(user_instance, "username", "")
    return {
        "id": user_instance.id,
        "username": getattr(user_instance, "username", ""),
        "display_name": display_name,
        "email": getattr(user_instance, "email", None),
    }


class CustomerOrderScheduleAnalyticsAPIView(APIView):
    """
    Customer Order Schedule Analytics API.
    Analyzes how schedules were raised from a given Customer Order (Master Order),
    and calculates the ordered quantity, scheduled quantity, and pending schedule quantity
    for each and every product item in the order across Agency, Trading, and Store business types.
    """
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    # Optional default business type if mounted under domain specific url
    default_business_type = None

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name="business_type",
                type=OpenApiTypes.STR,
                required=True,
                description="Business type: 'agency', 'trading', or 'store' (or 1, 2, 3)",
            ),
            OpenApiParameter(
                name="customer_order_id",
                type=OpenApiTypes.STR,
                required=True,
                description="Customer Order ID (primary key) or Order Code (so_code)",
            ),
            OpenApiParameter(
                name="product_id",
                type=OpenApiTypes.INT,
                required=False,
                description="Optional filter by specific product item ID",
            ),
            OpenApiParameter(
                name="status",
                type=OpenApiTypes.STR,
                required=False,
                description="Filter items by schedule status: 'all' (default), 'pending', 'fully_scheduled', 'not_scheduled'",
            ),
        ],
        responses={200: OpenApiTypes.OBJECT},
        description="Analyzes schedule breakdown and pending schedule quantities per product item for a Customer Order.",
    )
    def get(self, request, customer_order_id=None, *args, **kwargs):
        return self._process_request(request, customer_order_id)

    def post(self, request, customer_order_id=None, *args, **kwargs):
        return self._process_request(request, customer_order_id)

    def _process_request(self, request, customer_order_id=None):
        try:
            # 1. Extract params from query params and body
            params = {}
            if hasattr(request, "query_params") and request.query_params:
                params.update(request.query_params.dict() if hasattr(request.query_params, "dict") else dict(request.query_params))
            if hasattr(request, "data") and isinstance(request.data, dict) and request.data:
                params.update(request.data)

            # Resolve business type
            raw_btype = (
                params.get("business_type")
                or params.get("bussiness_type")
                or params.get("order_type")
                or params.get("type")
                or self.default_business_type
            )
            if not raw_btype:
                return Response(
                    {
                        "Error": "business_type parameter is required. Supported values: 'agency', 'trading', 'store' (or 1, 2, 3)."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            btype_normalized = str(raw_btype).strip().lower()
            if btype_normalized in ("1", "agency"):
                business_type = "agency"
                business_type_id = 1
            else:
                return Response(
                    {
                        "Error": f"Invalid business_type '{raw_btype}'. Supported values are 'agency' (or 1)."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Resolve customer order id/code
            raw_order_id = (
                customer_order_id
                or params.get("customer_order_id")
                or params.get("order_id")
                or params.get("so_id")
                or params.get("customer_order_code")
                or params.get("order_code")
                or params.get("so_code")
            )
            if not raw_order_id:
                return Response(
                    {
                        "Error": "customer_order_id parameter is required.",
                        "required_parameters": ["business_type", "customer_order_id"],
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Optional filters
            product_filter_id = params.get("product_id")
            if product_filter_id is not None and str(product_filter_id).strip() != "":
                try:
                    product_filter_id = int(product_filter_id)
                except (ValueError, TypeError):
                    product_filter_id = None
            else:
                product_filter_id = None

            status_filter = str(params.get("status", "all")).strip().lower()
            options = {
                "as_list": str(params.get("as_list", "")).lower() in ("true", "1") or str(params.get("flat", "")).lower() in ("true", "1"),
                "group_by_product": str(params.get("group_by", "")).strip().lower() in ("product", "product_id"),
                "detailed": str(params.get("detailed", "")).lower() in ("true", "1") or str(params.get("analytics", "")).lower() in ("true", "1"),
            }

            # 2. Query data for the requested business type (Agency only)
            data = self._get_agency_analytics(
                raw_order_id, product_filter_id, status_filter, business_type, business_type_id, options
            )

            if isinstance(data, Response):
                return data

            return Response(data, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({"Error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    # =========================================================================
    # AGENCY ANALYTICS
    # =========================================================================
    def _get_agency_analytics(self, raw_order_id, product_filter_id, status_filter, btype, btype_id, options=None):
        order_qs = agency_models.TblMasterOrder.objects.select_related(
            "so_cutomer_id", "so_supplier_id", "so_sales_person_id", "so_cus_payment_term_id"
        ).filter(Q(deleted=False) | Q(deleted__isnull=True))

        order = self._find_order(order_qs, raw_order_id, model=agency_models.TblMasterOrder)
        if not order:
            return Response(
                {"Error": f"Customer order '{raw_order_id}' not found in agency."},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Order Details (Line Items)
        items_qs = agency_models.TblOrderDetails.objects.filter(
            agen_trad_po_id=order
        ).select_related("product_id", "product_id__p_uom", "category_id")

        if product_filter_id:
            items_qs = items_qs.filter(product_id_id=product_filter_id)

        items = list(items_qs)

        # Schedules raised for this order
        schedules_qs = agency_models.TblSchedule.objects.filter(
            sh_order_id=order
        ).filter(
            Q(deleted=False) | Q(deleted__isnull=True)
        ).select_related(
            "sh_order_detail_id", "sh_product_id", "sh_supplier_id", "sh_store_code", "sh_sales_person", "created_by"
        ).order_by("sh_date", "id")

        schedules = list(schedules_qs)

        return self._build_analytics_response(order, items, schedules, btype, btype_id, status_filter, options=options)

    # =========================================================================
    # HELPER: ORDER LOOKUP
    # =========================================================================
    def _find_order(self, qs, raw_order_id, model=None):
        str_val = str(raw_order_id).strip()
        if str_val.isdigit():
            order = qs.filter(id=int(str_val)).first()
            if order:
                return order

        # Look up by code
        order = qs.filter(so_code__iexact=str_val).first()
        if order:
            return order

        # Look up by Customer PO Number
        order = qs.filter(so_cus_pono__iexact=str_val).first()
        if order:
            return order

        # Fallback to model without deleted filter
        if model:
            if str_val.isdigit():
                order = model.objects.filter(id=int(str_val)).first()
                if order:
                    return order
            order = model.objects.filter(so_code__iexact=str_val).first()
            if order:
                return order
            order = model.objects.filter(so_cus_pono__iexact=str_val).first()
            if order:
                return order

        return None

    # =========================================================================
    # ANALYTICS ENGINE: BUILD RESPONSE
    # =========================================================================
    def _build_analytics_response(self, order, items, schedules, btype, btype_id, status_filter, options=None):
        options = options or {}
        detailed = options.get("detailed", False)
        as_list = options.get("as_list", False)
        group_by_product = options.get("group_by_product", False)

        # 1. Map schedules to line items
        schedules_by_detail_id = defaultdict(float)
        schedules_by_product_id = defaultdict(float)
        all_schedules_raised = []

        for sch in schedules:
            detail_id = sch.sh_order_detail_id_id
            product_id = sch.sh_product_id_id
            sch_qty = float(sch.sh_sheduled_quantity or 0.0)

            if detail_id:
                schedules_by_detail_id[detail_id] += sch_qty
            elif product_id:
                schedules_by_product_id[product_id] += sch_qty

            if detailed:
                sch_info = {
                    "schedule_id": sch.id,
                    "schedule_code": getattr(sch, "sh_code", ""),
                    "schedule_date": format_date_str(sch.sh_date),
                    "schedule_datetime": format_datetime_str(sch.sh_date),
                    "supplier_schedule_date": format_date_str(sch.sup_sh_date),
                    "scheduled_quantity": round(sch_qty, 3),
                    "order_quantity_recorded": round(float(sch.sh_order_quantity or 0.0), 3),
                    "supplier_po_no": getattr(sch, "sh_supplier_po_no", None),
                    "supplier": get_company_representation(getattr(sch, "sh_supplier_id", None)),
                    "store": {
                        "id": sch.sh_store_code.id,
                        "store_name": getattr(sch.sh_store_code, "sm_name", getattr(sch.sh_store_code, "name", "")),
                        "store_code": getattr(sch.sh_store_code, "sm_code", getattr(sch.sh_store_code, "code", "")),
                    } if getattr(sch, "sh_store_code", None) else None,
                    "sales_person": get_user_representation(getattr(sch, "sh_sales_person", None)),
                    "status": getattr(sch, "sh_record_status", None) or ("Active" if getattr(sch, "sh_status", True) else "Inactive"),
                    "remarks": getattr(sch, "sh_remarks", None) or "",
                    "created_date": format_datetime_str(sch.created_date),
                    "created_by": get_user_representation(sch.created_by),
                    "product": {
                        "id": sch.sh_product_id.id,
                        "code": getattr(sch.sh_product_id, "p_code", ""),
                        "name": getattr(sch.sh_product_id, "p_name", ""),
                    } if sch.sh_product_id else None,
                }
                all_schedules_raised.append(sch_info)

        # 2. Simple product items list
        product_items_result = []
        total_order_qty = 0.0
        total_scheduled_qty = 0.0
        total_unscheduled_qty = 0.0

        for item in items:
            product = item.product_id
            product_id = product.id if product else None
            order_qty = float(item.quantity or 0.0)

            # Gather schedules for this line item
            if item.id in schedules_by_detail_id:
                scheduled_qty = schedules_by_detail_id[item.id]
            elif product_id and product_id in schedules_by_product_id:
                scheduled_qty = schedules_by_product_id[product_id]
            else:
                scheduled_qty = 0.0

            unscheduled_qty = max(0.0, order_qty - scheduled_qty)

            # Status filtering
            if status_filter in ("pending", "partially_scheduled"):
                if scheduled_qty >= order_qty:
                    continue
            elif status_filter in ("completed", "fully_scheduled"):
                if scheduled_qty < order_qty:
                    continue
            elif status_filter in ("not_scheduled", "unscheduled"):
                if scheduled_qty > 0:
                    continue

            total_order_qty += order_qty
            total_scheduled_qty += scheduled_qty
            total_unscheduled_qty += unscheduled_qty

            uom_str = item.uom or (getattr(product.p_uom, "uom_name", getattr(product.p_uom, "name", "")) if product and getattr(product, "p_uom", None) else "")

            product_items_result.append({
                "order_detail_id": item.id,
                "product_id": product_id,
                "product_code": getattr(product, "p_code", "") if product else "",
                "product_name": getattr(product, "p_name", "") if product else "",
                "article_no": getattr(item, "agen_trad_po", "") or (getattr(product, "p_code", "") if product else ""),
                "uom": uom_str or "",
                "ordered_qty": round(order_qty, 3),
                "scheduled_qty": round(scheduled_qty, 3),
                "unscheduled_qty": round(unscheduled_qty, 3),
            })

        # Group by product if requested
        if group_by_product:
            grouped = {}
            for row in product_items_result:
                pid = row["product_id"]
                if pid not in grouped:
                    grouped[pid] = {
                        "product_id": pid,
                        "product_code": row["product_code"],
                        "product_name": row["product_name"],
                        "uom": row["uom"],
                        "ordered_qty": 0.0,
                        "scheduled_qty": 0.0,
                        "unscheduled_qty": 0.0,
                    }
                grouped[pid]["ordered_qty"] = round(grouped[pid]["ordered_qty"] + row["ordered_qty"], 3)
                grouped[pid]["scheduled_qty"] = round(grouped[pid]["scheduled_qty"] + row["scheduled_qty"], 3)
                grouped[pid]["unscheduled_qty"] = round(grouped[pid]["unscheduled_qty"] + row["unscheduled_qty"], 3)
            product_items_result = list(grouped.values())

        if as_list:
            return product_items_result

        # Detailed breakdown if explicitly requested
        if detailed:
            return {
                "order_id": order.id,
                "order_code": getattr(order, "so_code", ""),
                "business_type": btype,
                "business_type_id": btype_id,
                "products": product_items_result,
                "schedules_raised": all_schedules_raised,
            }

        # Default: clean, simple product list with ordered, scheduled, and unscheduled quantities
        return {
            "order_id": order.id,
            "order_code": getattr(order, "so_code", ""),
            "business_type": btype,
            "products": product_items_result,
        }
