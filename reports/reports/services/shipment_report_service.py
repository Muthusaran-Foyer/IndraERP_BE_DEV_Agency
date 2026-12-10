import math
import logging
from ..filters.shipment_filter import ShipmentFilter
from ..selectors import shipment_report_selector as selector

logger = logging.getLogger(__name__)

class InvalidPayloadError(Exception):
    """Exception raised when required payload fields are missing or invalid."""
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


class ShipmentReportService:
    def get_shipment_report(self, payload):
        """
        Processes shipment report request based on duration (required),
        business_type (optional, defaults to 'agency'), customer, supplier, sales person, and product filters.
        """
        duration = payload.get('duration')
        from_date = payload.get('from_date') or payload.get('start_date')
        to_date = payload.get('to_date') or payload.get('end_date')
        
        # 1. Duration Validation (Mandatory)
        if duration is None and not (from_date and to_date):
            raise InvalidPayloadError("Duration filter (duration or start_date & end_date) is required in the payload.")
            
        try:
            start_date, end_date = ShipmentFilter.get_date_range(duration, from_date, to_date)
        except ValueError as ve:
            raise InvalidPayloadError(str(ve))
            
        business_type = str(payload.get('business_type') or 'agency').strip().lower()
        
        salesperson_id = payload.get('sales_person_id') or payload.get('salesperson_id') or payload.get('sales_person')
        salesperson_name = payload.get('sales_person_name') or payload.get('salesperson_name')
        
        customer_id = payload.get('customer_id') or payload.get('customer')
        customer_name = payload.get('customer_name')
        
        supplier_id = payload.get('supplier_id') or payload.get('supplier')
        supplier_name = payload.get('supplier_name')
        
        product_id = payload.get('product_id') or payload.get('product')
        product_name = payload.get('product_name')
        
        filter_kwargs = {
            'start_date': start_date,
            'end_date': end_date,
            'salesperson_id': salesperson_id,
            'salesperson_name': salesperson_name,
            'customer_id': customer_id,
            'customer_name': customer_name,
            'supplier_id': supplier_id,
            'supplier_name': supplier_name,
            'product_id': product_id,
            'product_name': product_name
        }
        
        results = []
        if business_type in ('agency', '', 'none', 'null'):
            business_type = 'agency'
            results = selector.get_agency_report_data(**filter_kwargs)
        else:
            raise InvalidPayloadError(f"Invalid business_type '{business_type}'. Valid choice is 'agency'.")
            
        total_records = len(results)
        total_quantity = sum(r.get('quantity', 0.0) for r in results)
        total_value = sum(r.get('value', 0.0) for r in results)
        
        page = payload.get('page', 1)
        page_size = payload.get('page_size', 10)
        pagination_res = paginate_list(results, page=page, page_size=page_size)

        return {
            "success": True,
            "message": "Shipment Report generated successfully.",
            "summary": {
                "total_records": total_records,
                "total_quantity": round(total_quantity, 3),
                "total_value": round(total_value, 2),
                "business_type": business_type
            },
            "pagination": pagination_res["pagination"],
            "data": pagination_res["paginated_data"]
        }
