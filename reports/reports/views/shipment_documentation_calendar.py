import logging
from datetime import date, datetime, timedelta
from django.db.models import Q
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication
from drf_spectacular.utils import extend_schema

# Model imports
from adminapp.models import TblSystemsetup
from agencyapp.models import TblShipmentHeader
from configapp.models import TblMasterCompanydetails

logger = logging.getLogger(__name__)

class DocumentationCalendarRequestSerializer(serializers.Serializer):
    type = serializers.IntegerField(
        required=False,
        default=0,
        min_value=0,
        max_value=1,
        help_text="0 = All (Agency), 1 = Agency"
    )
    from_date = serializers.DateField(
        required=False,
        allow_null=True,
        help_text="Start date format YYYY-MM-DD"
    )
    to_date = serializers.DateField(
        required=False,
        allow_null=True,
        help_text="End date format YYYY-MM-DD"
    )


class DocumentationCalendarResponseSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    module = serializers.CharField()
    shipment_id = serializers.IntegerField()
    title = serializers.CharField()
    start = serializers.CharField()
    end = serializers.CharField()
    status = serializers.CharField()
    color = serializers.CharField()
    document_due_date = serializers.CharField()


class DocumentationCalendarAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=DocumentationCalendarRequestSerializer,
        responses={200: DocumentationCalendarResponseSerializer(many=True)},
        description="Shipment Documentation Due Date Calendar API for FullCalendar events."
    )
    def post(self, request, *args, **kwargs):
        serializer = DocumentationCalendarRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return self.error_response(serializer.errors, status_code=status.HTTP_400_BAD_REQUEST)

        validated_data = serializer.validated_data
        type_val = validated_data.get("type", 0)
        from_date = validated_data.get("from_date")
        to_date = validated_data.get("to_date")

        try:
            events = self.generate_calendar(from_date, to_date, type_val)
            return self.success_response(events)
        except Exception as e:
            logger.error(f"Error generating documentation calendar: {e}", exc_info=True)
            return self.error_response(str(e), status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def generate_calendar(self, from_date, to_date, type_val):
        events = []
        days = self.get_document_days()

        # Agency (type = 1)
        if type_val in [0, 1]:
            agency_shipments = self.get_agency_events(from_date, to_date, days)
            for item in agency_shipments:
                events.append(self.build_event(item, "Agency", days))

        return events

    def get_document_days(self):
        try:
            setup = TblSystemsetup.objects.first()
            if setup and setup.documentdays is not None:
                return int(setup.documentdays)
        except Exception as e:
            logger.warning(f"Error reading TblSystemsetup: {e}")
        return 20

    def get_agency_events(self, from_date, to_date, days):
        queryset = TblShipmentHeader.objects.filter(
            Q(deleted=False) | Q(deleted__isnull=True),
            s_type=1,
            s_status=1
        ).select_related('s_cust_sup').only(
            'id', 's_code', 's_etd', 'doc_status', 's_cust_sup__com_name'
        )

        if from_date and to_date:
            from_date_minus = from_date - timedelta(days=days)
            to_date_minus = to_date - timedelta(days=days)
            queryset = queryset.filter(s_etd__date__range=(from_date_minus, to_date_minus))

        return queryset

    def calculate_due_date(self, base_date, document_days):
        if not base_date:
            return None
        if isinstance(base_date, datetime):
            b_date = base_date.date()
        elif isinstance(base_date, date):
            b_date = base_date
        else:
            try:
                b_date = datetime.strptime(str(base_date)[:10], "%Y-%m-%d").date()
            except ValueError:
                return None
        return b_date + timedelta(days=document_days)

    def build_event(self, item, module_name, days):
        s_code = self.safe_value(item.s_code).strip()
        cust_name = ""
        if item.s_cust_sup:
            cust_name = self.safe_value(item.s_cust_sup.com_name).strip()

        title = f"{s_code} {cust_name}".replace("  ", " ").strip() or "Unnamed Shipment"
        base_date = item.s_etd

        due_date = self.calculate_due_date(base_date, days)
        due_date_str = self.format_date(due_date)

        event_status = self.get_document_status(item, module_name)
        color = self.get_event_color(event_status)

        return {
            "id": item.id,
            "module": module_name,
            "shipment_id": item.id,
            "title": title,
            "start": due_date_str,
            "end": due_date_str,
            "status": event_status,
            "color": color,
            "document_due_date": due_date_str
        }

    def get_document_status(self, item, module_name):
        return "Completed" if item.doc_status else "Pending"

    def get_event_color(self, status_str):
        if status_str == "Completed":
            return "#28a745"  # Green
        return "#dc3545"  # Red (Pending)

    def success_response(self, events):
        return Response(events, status=status.HTTP_200_OK)

    def error_response(self, message, status_code=status.HTTP_400_BAD_REQUEST):
        if isinstance(message, dict):
            return Response(message, status=status_code)
        return Response({"error": message}, status=status_code)

    def format_date(self, date_val):
        if date_val is None:
            return ""
        if isinstance(date_val, (datetime, date)):
            return date_val.strftime("%Y-%m-%d")
        return str(date_val)

    def safe_value(self, value, default=""):
        if value is None:
            return default
        return str(value)
