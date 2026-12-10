import logging
from ..filters.shipment_filter import ShipmentFilter
from ..selectors import shipment_details_selector as selector
from ..utils.tree_builder import TreeBuilder

logger = logging.getLogger(__name__)

class NoDataFoundError(Exception):
    """Exception raised when no data matches the report filters."""
    pass

class ShipmentDetailsService:
    def get_shipment_details_report(self, validated_data):
        """
        Coordinates filters, selects appropriate selector based on order_type,
        calculates summary over all records, paginates records, and builds the hierarchy tree.
        """
        order_type = validated_data.get('order_type')
        salesperson = validated_data.get('salesperson')
        customer = validated_data.get('customer')
        supplier = validated_data.get('supplier')
        product = validated_data.get('product')
        duration = validated_data.get('duration')
        from_date = validated_data.get('from_date')
        to_date = validated_data.get('to_date')
        page = validated_data.get('page', 1)
        page_size = validated_data.get('page_size', 100)

        # 1. Resolve date range from duration
        start_date, end_date = ShipmentFilter.get_date_range(duration, from_date, to_date)

        # 2. Select matching selector (Agency only)
        if order_type in (1, None):
            all_records = selector.get_agency_shipments(
                start_date=start_date,
                end_date=end_date,
                salesperson_id=salesperson,
                customer_id=customer,
                supplier_id=supplier,
                product_id=product
            )
            is_store = False
        else:
            raise ValueError("Invalid order type.")

        if not all_records:
            raise NoDataFoundError("No data found matching the selected filters.")

        # 3. Calculate summary BEFORE pagination
        total_shipments = len(all_records)
        salespersons_set = set(r.get("salesperson") for r in all_records if r.get("salesperson"))
        total_salespersons = len(salespersons_set)
        total_invoice_amount = sum(float(r.get("invoice_amount") or 0.0) for r in all_records)
        total_commission_amount = sum(
            float(r.get("commission_amount") if r.get("commission_amount") is not None else ((float(r.get("invoice_amount") or 0.0) * float(r.get("commission") or 0.0)) / 100.0))
            for r in all_records
        )

        # 4. Paginate records if page and page_size parameters are explicitly requesting a sub-slice
        # For tree reports, build tree over all records unless specific small page requested
        if 'page' in validated_data and 'page_size' in validated_data and validated_data.get('page_size') != 100:
            offset = (page - 1) * page_size
            limit = offset + page_size
            records_for_tree = all_records[offset:limit]
        else:
            records_for_tree = all_records

        # 5. Build tree from record set
        tree_data = TreeBuilder.build_tree(records_for_tree, is_store=is_store)

        return {
            "success": True,
            "message": "Shipment Details Report",
            "summary": {
                "total_salespersons": total_salespersons,
                "total_shipments": total_shipments,
                "invoice_amount": total_invoice_amount,
                "commission_amount": total_commission_amount
            },
            "data": tree_data
        }
