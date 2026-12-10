import math
import logging
from ..filters.shipment_filter import ShipmentFilter
from ..selectors import open_order_status_selector as selector

logger = logging.getLogger(__name__)

class InvalidPayloadError(Exception):
    pass


def paginate_list(data_list, page=1, page_size=10):
    total_records = len(data_list)
    if page_size is None or (isinstance(page_size, int) and page_size <= 0):
        return {
            "paginated_data": data_list,
            "pagination": {
                "total_records": total_records,
                "page": 1,
                "page_size": total_records,
                "total_pages": 1 if total_records > 0 else 0,
                "has_next": False,
                "has_previous": False
            }
        }

    try:
        page = int(page) if page is not None else 1
    except (ValueError, TypeError):
        page = 1

    try:
        page_size = int(page_size) if page_size is not None else 10
    except (ValueError, TypeError):
        page_size = 10

    if page_size <= 0:
        page_size = total_records or 10

    total_pages = math.ceil(total_records / page_size) if total_records > 0 else 0
    if total_pages > 0:
        page = max(1, min(page, total_pages))
    else:
        page = 1

    start_idx = (page - 1) * page_size
    end_idx = start_idx + page_size
    paginated_data = data_list[start_idx:end_idx]

    return {
        "paginated_data": paginated_data,
        "pagination": {
            "total_records": total_records,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
            "has_next": page < total_pages,
            "has_previous": page > 1
        }
    }


class OpenOrderStatusService:
    def get_open_order_status_report(self, payload, report_perspective="customer"):
        duration = payload.get('duration')
        from_date = payload.get('from_date') or payload.get('start_date')
        to_date = payload.get('to_date') or payload.get('end_date')

        try:
            start_date, end_date = ShipmentFilter.get_date_range(duration, from_date, to_date)
        except ValueError as ve:
            raise InvalidPayloadError(str(ve))

        business_type = str(payload.get('business_type') or 'agency').strip().lower()
        customer_id = payload.get('customer_id') or payload.get('customer')
        customer_name = payload.get('customer_name')
        supplier_id = payload.get('supplier_id') or payload.get('supplier')
        supplier_name = payload.get('supplier_name')
        
        # Enforce order status filter: "OPEN", "CLOSED", or "ALL" (default: "OPEN")
        raw_status = payload.get('order_status')
        if not raw_status or str(raw_status).strip().upper() in ("OPEN", "OPEN_ONLY"):
            status_filter = "OPEN"
        elif str(raw_status).strip().upper() in ("CLOSED", "CLOSED_ONLY"):
            status_filter = "CLOSED"
        elif str(raw_status).strip().upper() in ("ALL", "BOTH"):
            status_filter = "ALL"
        else:
            status_filter = "OPEN"

        filter_kwargs = {
            'start_date': start_date,
            'end_date': end_date,
            'customer_id': customer_id,
            'customer_name': customer_name,
            'supplier_id': supplier_id,
            'supplier_name': supplier_name,
            'report_perspective': report_perspective,
            'status_filter': status_filter
        }

        results = []
        if business_type in ('agency', '', 'none', 'null'):
            business_type = 'agency'
            results = selector.get_agency_open_order_status(**filter_kwargs)
        else:
            raise InvalidPayloadError(f"Invalid business_type '{business_type}'. Valid choice is 'agency'.")

        total_records = len(results)
        total_prod_qty = sum(r['main']['product_qty'] for r in results)
        total_sch_qty = sum(r['main']['schedule_qty'] for r in results)
        total_ship_qty = sum(r['main']['shipment_qty'] for r in results)
        total_bal_qty = sum(r['main']['balance_qty'] for r in results)

        page = payload.get('page', 1)
        page_size = payload.get('page_size', 10)
        pagination_res = paginate_list(results, page=page, page_size=page_size)

        perspective_title = "Customer" if report_perspective == "customer" else "Supplier"

        return {
            "success": True,
            "message": f"{perspective_title} Open Order Status Report generated successfully.",
            "summary": {
                "total_records": total_records,
                "total_product_quantity": round(total_prod_qty, 3),
                "total_scheduled_quantity": round(total_sch_qty, 3),
                "total_shipment_quantity": round(total_ship_qty, 3),
                "total_balance_quantity": round(total_bal_qty, 3),
                "business_type": business_type
            },
            "pagination": pagination_res["pagination"],
            "data": pagination_res["paginated_data"]
        }
