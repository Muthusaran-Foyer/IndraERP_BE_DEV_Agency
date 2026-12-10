from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework_simplejwt.authentication import JWTAuthentication
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes

from .serializers import (
    EnquiryKPIRequestSerializer,
    EnquiryKPIResponseSerializer,
    CustomerOrderKPIRequestSerializer,
    CustomerOrderKPIResponseSerializer,
    OfferKPIRequestSerializer,
    CustomerOfferKPIResponseSerializer,
    SupplierOfferKPIResponseSerializer,
    ScheduleKPIRequestSerializer,
    ScheduleKPIResponseSerializer,
    ShipmentKPIRequestSerializer,
    ShipmentKPIResponseSerializer,
    DebitNoteKPIRequestSerializer,
    DebitNoteKPIResponseSerializer,
    PaymentKPIRequestSerializer,
    PaymentKPIResponseSerializer,
    InvoiceKPIRequestSerializer,
    InvoiceKPIResponseSerializer,
    StoreRfqKPIRequestSerializer,
    StoreRfqKPIResponseSerializer,
)
from .services import (
    EnquiryKPIService,
    CustomerOrderKPIService,
    CustomerOfferKPIService,
    SupplierOfferKPIService,
    ScheduleKPIService,
    ShipmentKPIService,
    DebitNoteKPIService,
    PaymentKPIService,
    InvoiceKPIService,
    StoreRfqKPIService,
)


class BaseKPICardAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def _extract_params(self, request):
        data = {}
        if isinstance(request.data, dict):
            data.update(request.data)
        if hasattr(request, 'query_params'):
            for key, val in request.query_params.items():
                if key not in data or not data[key]:
                    data[key] = val

        business_type = data.get('business_type') or data.get('type') or data.get('businessType')
        com_key = data.get('com_key') or data.get('comKey')
        from_date = data.get('from_date') or data.get('from') or data.get('fromDate')
        to_date = data.get('to_date') or data.get('to') or data.get('toDate')

        return business_type, com_key, from_date, to_date, data

    def _validate_business_type(self, business_type):
        if not business_type:
            return None, Response(
                {
                    "error": "Missing required field 'business_type'.",
                    "details": "Please provide 'business_type' in payload/query (allowed: 'agency')."
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        cleaned = str(business_type).strip().lower()
        if cleaned not in ['agency']:
            return None, Response(
                {
                    "error": f"Invalid business_type '{business_type}'.",
                    "details": "Allowed values: 'agency'."
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        return cleaned, None


class EnquiryKPICardAPIView(BaseKPICardAPIView):
    """
    Unified Enquiry KPI API supporting Agency, Trading, and Store business types.

    Cards / Metrics:
      1. Total Enquiry (total_enquiries)
      2. Success Rate - Converted to Offer (success_rate / converted_to_offer)
      3. Pending Enquiry Reply - No Customer Offer (pending_enquiries)
      4. This Month Enquiry (this_month_enquiries)
    """

    def _process_request(self, request):
        b_type, com_key, from_date, to_date, _ = self._extract_params(request)
        business_type, err_resp = self._validate_business_type(b_type)
        if err_resp:
            return err_resp

        try:
            result = EnquiryKPIService.get_enquiry_kpis(
                business_type=business_type,
                com_key=com_key,
                from_date=from_date,
                to_date=to_date
            )
            serializer = EnquiryKPIResponseSerializer(result)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response(
                {"error": "Failed to calculate Enquiry KPIs", "details": str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )

    @extend_schema(
        tags=['KPI'],
        summary="Fetch Enquiry KPI Cards (GET)",
        description="Fetch 4 core enquiry KPI cards (Total Enquiries, Success Rate, Pending Enquiry Reply, This Month Enquiry).",
        parameters=[
            OpenApiParameter(name='business_type', type=OpenApiTypes.STR, required=True, location=OpenApiParameter.QUERY, description="Domain: 'agency'"),
            OpenApiParameter(name='com_key', type=OpenApiTypes.INT, required=False, location=OpenApiParameter.QUERY),
            OpenApiParameter(name='from_date', type=OpenApiTypes.STR, required=False, location=OpenApiParameter.QUERY),
            OpenApiParameter(name='to_date', type=OpenApiTypes.STR, required=False, location=OpenApiParameter.QUERY),
        ],
        responses={200: EnquiryKPIResponseSerializer}
    )
    def get(self, request, *args, **kwargs):
        return self._process_request(request)

    @extend_schema(
        tags=['KPI'],
        summary="Fetch Enquiry KPI Cards (POST)",
        description="Fetch 4 core enquiry KPI cards with payload body.",
        request=EnquiryKPIRequestSerializer,
        responses={200: EnquiryKPIResponseSerializer}
    )
    def post(self, request, *args, **kwargs):
        return self._process_request(request)


class CustomerOrderKPICardAPIView(BaseKPICardAPIView):
    """
    Unified Customer Order KPI API supporting Agency, Trading, and Store business types.

    Cards / Metrics:
      1. Total Orders (total_orders)
      2. Unique Customers (unique_customers)
      3. Total Order Value (total_order_value) - dynamically calculated as per requested currency
      4. This Month Orders (this_month_orders)
    """

    def _process_request(self, request):
        b_type, com_key, from_date, to_date, raw_data = self._extract_params(request)
        business_type, err_resp = self._validate_business_type(b_type)
        if err_resp:
            return err_resp

        currency = raw_data.get('currency') or raw_data.get('currency_type') or raw_data.get('currencyType')

        try:
            result = CustomerOrderKPIService.get_order_kpis(
                business_type=business_type,
                currency=currency,
                com_key=com_key,
                from_date=from_date,
                to_date=to_date
            )
            serializer = CustomerOrderKPIResponseSerializer(result)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response(
                {"error": "Failed to calculate Customer Order KPIs", "details": str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )

    @extend_schema(
        tags=['KPI'],
        summary="Fetch Customer Order KPI Cards (GET)",
        description="Fetch 4 core customer order KPI cards: Total Orders, Unique Customers, Total Order Value (by currency), This Month Orders.",
        parameters=[
            OpenApiParameter(name='business_type', type=OpenApiTypes.STR, required=True, location=OpenApiParameter.QUERY, description="Domain: 'agency'"),
            OpenApiParameter(name='currency', type=OpenApiTypes.STR, required=False, location=OpenApiParameter.QUERY, description="Currency code (e.g., 'USD', 'EUR', 'INR', 'GBP')"),
            OpenApiParameter(name='com_key', type=OpenApiTypes.INT, required=False, location=OpenApiParameter.QUERY),
            OpenApiParameter(name='from_date', type=OpenApiTypes.STR, required=False, location=OpenApiParameter.QUERY),
            OpenApiParameter(name='to_date', type=OpenApiTypes.STR, required=False, location=OpenApiParameter.QUERY),
        ],
        responses={200: CustomerOrderKPIResponseSerializer}
    )
    def get(self, request, *args, **kwargs):
        return self._process_request(request)

    @extend_schema(
        tags=['KPI'],
        summary="Fetch Customer Order KPI Cards (POST)",
        description="Fetch 4 core customer order KPI cards with payload body.",
        request=CustomerOrderKPIRequestSerializer,
        responses={200: CustomerOrderKPIResponseSerializer}
    )
    def post(self, request, *args, **kwargs):
        return self._process_request(request)


class CustomerOfferKPICardAPIView(BaseKPICardAPIView):
    """
    Unified Customer Offer (Quotation) KPI API supporting Agency, Trading, and Store business types.

    Cards / Metrics:
      1. Total Offer (total_offers)
      2. This Month Offer (this_month_offers)
      3. Total Customers (total_customers)
      4. Top Customer Name (top_customer_name)
    """

    def _process_request(self, request):
        b_type, com_key, from_date, to_date, _ = self._extract_params(request)
        business_type, err_resp = self._validate_business_type(b_type)
        if err_resp:
            return err_resp

        try:
            result = CustomerOfferKPIService.get_customer_offer_kpis(
                business_type=business_type,
                com_key=com_key,
                from_date=from_date,
                to_date=to_date
            )
            serializer = CustomerOfferKPIResponseSerializer(result)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response(
                {"error": "Failed to calculate Customer Offer KPIs", "details": str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )

    @extend_schema(
        tags=['KPI'],
        summary="Fetch Customer Offer KPI Cards (GET)",
        description="Fetch 4 core customer offer KPI cards: Total Offers, This Month Offers, Total Customers, Top Customer Name.",
        parameters=[
            OpenApiParameter(name='business_type', type=OpenApiTypes.STR, required=True, location=OpenApiParameter.QUERY, description="Domain: 'agency'"),
            OpenApiParameter(name='com_key', type=OpenApiTypes.INT, required=False, location=OpenApiParameter.QUERY),
            OpenApiParameter(name='from_date', type=OpenApiTypes.STR, required=False, location=OpenApiParameter.QUERY),
            OpenApiParameter(name='to_date', type=OpenApiTypes.STR, required=False, location=OpenApiParameter.QUERY),
        ],
        responses={200: CustomerOfferKPIResponseSerializer}
    )
    def get(self, request, *args, **kwargs):
        return self._process_request(request)

    @extend_schema(
        tags=['KPI'],
        summary="Fetch Customer Offer KPI Cards (POST)",
        description="Fetch 4 core customer offer KPI cards with payload body.",
        request=OfferKPIRequestSerializer,
        responses={200: CustomerOfferKPIResponseSerializer}
    )
    def post(self, request, *args, **kwargs):
        return self._process_request(request)


class SupplierOfferKPICardAPIView(BaseKPICardAPIView):
    """
    Unified Supplier Offer KPI API supporting Agency, Trading, and Store business types.

    Cards / Metrics:
      1. Total Offer (total_offers)
      2. This Month Offer (this_month_offers)
      3. Total Suppliers (total_suppliers)
      4. Top Supplier Name (top_supplier_name)
    """

    def _process_request(self, request):
        b_type, com_key, from_date, to_date, _ = self._extract_params(request)
        business_type, err_resp = self._validate_business_type(b_type)
        if err_resp:
            return err_resp

        try:
            result = SupplierOfferKPIService.get_supplier_offer_kpis(
                business_type=business_type,
                com_key=com_key,
                from_date=from_date,
                to_date=to_date
            )
            serializer = SupplierOfferKPIResponseSerializer(result)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response(
                {"error": "Failed to calculate Supplier Offer KPIs", "details": str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )

    @extend_schema(
        tags=['KPI'],
        summary="Fetch Supplier Offer KPI Cards (GET)",
        description="Fetch 4 core supplier offer KPI cards: Total Offers, This Month Offers, Total Suppliers, Top Supplier Name.",
        parameters=[
            OpenApiParameter(name='business_type', type=OpenApiTypes.STR, required=True, location=OpenApiParameter.QUERY, description="Domain: 'agency'"),
            OpenApiParameter(name='com_key', type=OpenApiTypes.INT, required=False, location=OpenApiParameter.QUERY),
            OpenApiParameter(name='from_date', type=OpenApiTypes.STR, required=False, location=OpenApiParameter.QUERY),
            OpenApiParameter(name='to_date', type=OpenApiTypes.STR, required=False, location=OpenApiParameter.QUERY),
        ],
        responses={200: SupplierOfferKPIResponseSerializer}
    )
    def get(self, request, *args, **kwargs):
        return self._process_request(request)

    @extend_schema(
        tags=['KPI'],
        summary="Fetch Supplier Offer KPI Cards (POST)",
        description="Fetch 4 core supplier offer KPI cards with payload body.",
        request=OfferKPIRequestSerializer,
        responses={200: SupplierOfferKPIResponseSerializer}
    )
    def post(self, request, *args, **kwargs):
        return self._process_request(request)


class ScheduleKPICardAPIView(BaseKPICardAPIView):
    """
    Unified Schedule KPI API supporting Agency, Trading, and Store business types.

    Cards / Metrics:
      1. Total Schedule (total_schedules)
      2. Dispatched Count (dispatched_count)
      3. Pending Shipment (pending_shipment)
      4. Pending Schedule (pending_schedule - orders without schedule)
    """

    def _process_request(self, request):
        b_type, com_key, from_date, to_date, _ = self._extract_params(request)
        business_type, err_resp = self._validate_business_type(b_type)
        if err_resp:
            return err_resp

        try:
            result = ScheduleKPIService.get_schedule_kpis(
                
                business_type=business_type,
                com_key=com_key,
                from_date=from_date,
                to_date=to_date
            )
            serializer = ScheduleKPIResponseSerializer(result)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response(
                {"error": "Failed to calculate Schedule KPIs", "details": str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )

    @extend_schema(
        tags=['KPI'],
        summary="Fetch Schedule KPI Cards (GET)",
        description="Fetch 4 core schedule KPI cards: Total Schedule, Dispatched Count, Pending Shipment, Pending Schedule.",
        parameters=[
            OpenApiParameter(name='business_type', type=OpenApiTypes.STR, required=True, location=OpenApiParameter.QUERY, description="Domain: 'agency'"),
            OpenApiParameter(name='com_key', type=OpenApiTypes.INT, required=False, location=OpenApiParameter.QUERY),
            OpenApiParameter(name='from_date', type=OpenApiTypes.STR, required=False, location=OpenApiParameter.QUERY),
            OpenApiParameter(name='to_date', type=OpenApiTypes.STR, required=False, location=OpenApiParameter.QUERY),
        ],
        responses={200: ScheduleKPIResponseSerializer}
    )
    def get(self, request, *args, **kwargs):
        return self._process_request(request)

    @extend_schema(
        tags=['KPI'],
        summary="Fetch Schedule KPI Cards (POST)",
        description="Fetch 4 core schedule KPI cards with payload body.",
        request=ScheduleKPIRequestSerializer,
        responses={200: ScheduleKPIResponseSerializer}
    )
    def post(self, request, *args, **kwargs):
        return self._process_request(request)


class ShipmentKPICardAPIView(BaseKPICardAPIView):
    """
    Unified Shipment KPI API supporting Agency, Trading, and Store business types.

    Cards / Metrics:
      1. Total Shipments (total_shipments)
      2. Pending Invoice (pending_invoice - shipment created but no invoice yet)
      3. Most Used Mother Vessel (most_used_mother_vessel)
      4. Total Mother Vessel Count (total_mother_vessels)
    """

    def _process_request(self, request):
        b_type, com_key, from_date, to_date, _ = self._extract_params(request)
        business_type, err_resp = self._validate_business_type(b_type)
        if err_resp:
            return err_resp

        try:
            result = ShipmentKPIService.get_shipment_kpis(
                business_type=business_type,
                com_key=com_key,
                from_date=from_date,
                to_date=to_date
            )
            serializer = ShipmentKPIResponseSerializer(result)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response(
                {"error": "Failed to calculate Shipment KPIs", "details": str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )

    @extend_schema(
        tags=['KPI'],
        summary="Fetch Shipment KPI Cards (GET)",
        description="Fetch 4 core shipment KPI cards: Total Shipments, Pending Invoice, Most Used Mother Vessel, Total Mother Vessels.",
        parameters=[
            OpenApiParameter(name='business_type', type=OpenApiTypes.STR, required=True, location=OpenApiParameter.QUERY, description="Domain: 'agency'"),
            OpenApiParameter(name='com_key', type=OpenApiTypes.INT, required=False, location=OpenApiParameter.QUERY),
            OpenApiParameter(name='from_date', type=OpenApiTypes.STR, required=False, location=OpenApiParameter.QUERY),
            OpenApiParameter(name='to_date', type=OpenApiTypes.STR, required=False, location=OpenApiParameter.QUERY),
        ],
        responses={200: ShipmentKPIResponseSerializer}
    )
    def get(self, request, *args, **kwargs):
        return self._process_request(request)

    @extend_schema(
        tags=['KPI'],
        summary="Fetch Shipment KPI Cards (POST)",
        description="Fetch 4 core shipment KPI cards with payload body.",
        request=ShipmentKPIRequestSerializer,
        responses={200: ShipmentKPIResponseSerializer}
    )
    def post(self, request, *args, **kwargs):
        return self._process_request(request)


class DebitNoteKPICardAPIView(BaseKPICardAPIView):
    """
    Unified Debit Note KPI API supporting Agency, Trading, and Store business types.

    Cards / Metrics:
      1. Total Debit Note (total_debit_notes)
      2. Received Count (received_count)
      3. Pending Count (pending_count)
      4. Top Supplier Name (top_supplier_name - based on created debit note count)
    """

    def _process_request(self, request):
        b_type, com_key, from_date, to_date, _ = self._extract_params(request)
        business_type, err_resp = self._validate_business_type(b_type)
        if err_resp:
            return err_resp

        try:
            result = DebitNoteKPIService.get_debit_note_kpis(
                business_type=business_type,
                com_key=com_key,
                from_date=from_date,
                to_date=to_date
            )
            serializer = DebitNoteKPIResponseSerializer(result)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response(
                {"error": "Failed to calculate Debit Note KPIs", "details": str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )

    @extend_schema(
        tags=['KPI'],
        summary="Fetch Debit Note KPI Cards (GET)",
        description="Fetch 4 core debit note KPI cards: Total Debit Note, Received Count, Pending Count, Top Supplier Name.",
        parameters=[
            OpenApiParameter(name='business_type', type=OpenApiTypes.STR, required=True, location=OpenApiParameter.QUERY, description="Domain: 'agency'"),
            OpenApiParameter(name='com_key', type=OpenApiTypes.INT, required=False, location=OpenApiParameter.QUERY),
            OpenApiParameter(name='from_date', type=OpenApiTypes.STR, required=False, location=OpenApiParameter.QUERY),
            OpenApiParameter(name='to_date', type=OpenApiTypes.STR, required=False, location=OpenApiParameter.QUERY),
        ],
        responses={200: DebitNoteKPIResponseSerializer}
    )
    def get(self, request, *args, **kwargs):
        return self._process_request(request)

    @extend_schema(
        tags=['KPI'],
        summary="Fetch Debit Note KPI Cards (POST)",
        description="Fetch 4 core debit note KPI cards with payload body.",
        request=DebitNoteKPIRequestSerializer,
        responses={200: DebitNoteKPIResponseSerializer}
    )
    def post(self, request, *args, **kwargs):
        return self._process_request(request)


class PaymentKPICardAPIView(BaseKPICardAPIView):
    """
    Agency Payment KPI API.

    Cards / Metrics:
      1. Total Payment Count (total_payments)
      2. Total Amount Received (total_amount_received) - dynamically calculated as per requested currency
      3. Unique Customer Count (unique_customers)
      4. Top Customer Who Paid Most (top_paying_customer)
    """

    def _process_request(self, request):
        b_type, com_key, from_date, to_date, raw_data = self._extract_params(request)
        business_type, err_resp = self._validate_business_type(b_type)
        if err_resp:
            return err_resp

        currency = raw_data.get('currency') or raw_data.get('currency_type') or raw_data.get('currencyType')

        try:
            result = PaymentKPIService.get_payment_kpis(
                business_type=business_type,
                currency=currency,
                com_key=com_key,
                from_date=from_date,
                to_date=to_date
            )
            serializer = PaymentKPIResponseSerializer(result)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response(
                {"error": "Failed to calculate Payment KPIs", "details": str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )

    @extend_schema(
        tags=['KPI'],
        summary="Fetch Payment KPI Cards (GET)",
        description="Fetch 4 core payment KPI cards: Total Payment Count, Total Amount Received (by currency), Unique Customer Count, Top Paying Customer.",
        parameters=[
            OpenApiParameter(name='business_type', type=OpenApiTypes.STR, required=True, location=OpenApiParameter.QUERY, description="Domain: 'agency'"),
            OpenApiParameter(name='currency', type=OpenApiTypes.STR, required=False, location=OpenApiParameter.QUERY, description="Currency code (e.g. 'INR', 'USD', 'EUR', 'EURO', 'GBP') or ID (1, 2, 3, 4)"),
            OpenApiParameter(name='com_key', type=OpenApiTypes.INT, required=False, location=OpenApiParameter.QUERY),
            OpenApiParameter(name='from_date', type=OpenApiTypes.STR, required=False, location=OpenApiParameter.QUERY),
            OpenApiParameter(name='to_date', type=OpenApiTypes.STR, required=False, location=OpenApiParameter.QUERY),
        ],
        responses={200: PaymentKPIResponseSerializer}
    )
    def get(self, request, *args, **kwargs):
        return self._process_request(request)

    @extend_schema(
        tags=['KPI'],
        summary="Fetch Payment KPI Cards (POST)",
        description="Fetch 4 core payment KPI cards with payload body.",
        request=PaymentKPIRequestSerializer,
        responses={200: PaymentKPIResponseSerializer}
    )
    def post(self, request, *args, **kwargs):
        return self._process_request(request)


class InvoiceKPICardAPIView(BaseKPICardAPIView):
    """
    Unified Customer Invoice KPI API supporting Trading, Store, and Agency business types.

    Cards / Metrics (matches UI layout):
      1. Total Invoices (total_invoices) -> "REGISTERED CUSTOMER INVOICES"
      2. Revenue Pipeline (revenue_pipeline) -> "TOTAL INVOICED REVENUE" (dynamically converted by requested currency)
      3. Pending Invoices (pending_invoices) -> "AWAITING PAYMENT / APPROVAL"
      4. Active Customers (active_customers) -> "CUSTOMERS INVOICED"
    """

    def _process_request(self, request):
        b_type, com_key, from_date, to_date, raw_data = self._extract_params(request)
        business_type, err_resp = self._validate_business_type(b_type)
        if err_resp:
            return err_resp

        currency = raw_data.get('currency') or raw_data.get('currency_type') or raw_data.get('currencyType')

        try:
            result = InvoiceKPIService.get_invoice_kpis(
                business_type=business_type,
                currency=currency,
                com_key=com_key,
                from_date=from_date,
                to_date=to_date
            )
            serializer = InvoiceKPIResponseSerializer(result)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response(
                {"error": "Failed to calculate Invoice KPIs", "details": str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )

    @extend_schema(
        tags=['KPI'],
        summary="Fetch Customer Invoice KPI Cards (GET)",
        description="Fetch 4 core customer invoice KPI cards: Total Invoices, Revenue Pipeline (by currency), Pending Invoices, Active Customers.",
        parameters=[
            OpenApiParameter(name='business_type', type=OpenApiTypes.STR, required=True, location=OpenApiParameter.QUERY, description="Domain: 'agency'"),
            OpenApiParameter(name='currency', type=OpenApiTypes.STR, required=False, location=OpenApiParameter.QUERY, description="Currency code (e.g. 'INR', 'USD', 'EUR', 'EURO', 'GBP') or ID (1, 2, 3, 4)"),
            OpenApiParameter(name='com_key', type=OpenApiTypes.INT, required=False, location=OpenApiParameter.QUERY),
            OpenApiParameter(name='from_date', type=OpenApiTypes.STR, required=False, location=OpenApiParameter.QUERY),
            OpenApiParameter(name='to_date', type=OpenApiTypes.STR, required=False, location=OpenApiParameter.QUERY),
        ],
        responses={200: InvoiceKPIResponseSerializer}
    )
    def get(self, request, *args, **kwargs):
        return self._process_request(request)

    @extend_schema(
        tags=['KPI'],
        summary="Fetch Customer Invoice KPI Cards (POST)",
        description="Fetch 4 core customer invoice KPI cards with payload body.",
        request=InvoiceKPIRequestSerializer,
        responses={200: InvoiceKPIResponseSerializer}
    )
    def post(self, request, *args, **kwargs):
        return self._process_request(request)


class StoreRfqKPICardAPIView(BaseKPICardAPIView):
    """
    Agency RFQ KPI Card API.

    Cards / Metrics:
      1. TOTAL AGENCY RFQS (total_rfqs) -> RECORDS GENERATED
      2. SUPPLIERS CONTACTED (suppliers_contacted) -> 1 RECORD / SUPPLIER
      3. AGENCY ENQUIRIES (store_enquiries) -> SOURCE ENQUIRIES
      4. MAILS DISPATCHED (mails_dispatched) -> SUPPLIER NOTIFICATIONS
    """

    def _process_request(self, request):
        b_type, com_key, from_date, to_date, _ = self._extract_params(request)
        business_type, err_resp = self._validate_business_type(b_type or 'agency')
        if err_resp:
            return err_resp

        try:
            result = StoreRfqKPIService.get_rfq_kpis(
                business_type=business_type,
                com_key=com_key,
                from_date=from_date,
                to_date=to_date
            )
            serializer = StoreRfqKPIResponseSerializer(result)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response(
                {"error": "Failed to calculate RFQ KPIs", "details": str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )

    @extend_schema(
        tags=['KPI'],
        summary="Fetch Agency RFQ KPI Cards (GET)",
        description="Fetch 4 core Agency RFQ KPI cards: Total RFQs, Suppliers Contacted, Source Enquiries, Mails Dispatched.",
        parameters=[
            OpenApiParameter(name='business_type', type=OpenApiTypes.STR, required=False, default='agency', location=OpenApiParameter.QUERY, description="Domain: 'agency'"),
            OpenApiParameter(name='com_key', type=OpenApiTypes.INT, required=False, location=OpenApiParameter.QUERY),
            OpenApiParameter(name='from_date', type=OpenApiTypes.STR, required=False, location=OpenApiParameter.QUERY),
            OpenApiParameter(name='to_date', type=OpenApiTypes.STR, required=False, location=OpenApiParameter.QUERY),
        ],
        responses={200: StoreRfqKPIResponseSerializer}
    )
    def get(self, request, *args, **kwargs):
        return self._process_request(request)

    @extend_schema(
        tags=['KPI'],
        summary="Fetch Agency RFQ KPI Cards (POST)",
        description="Fetch 4 core Agency RFQ KPI cards with payload body.",
        request=StoreRfqKPIRequestSerializer,
        responses={200: StoreRfqKPIResponseSerializer}
    )
    def post(self, request, *args, **kwargs):
        return self._process_request(request)

