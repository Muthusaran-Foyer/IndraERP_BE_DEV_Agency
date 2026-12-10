import logging
from datetime import date, datetime
from django.db.models import Q
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication
from drf_spectacular.utils import extend_schema

# Model imports
from agencyapp.models import TblShipmentHeader

logger = logging.getLogger(__name__)

class ShipmentCalendarRequestSerializer(serializers.Serializer):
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


class ShipmentCalendarResponseSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    module = serializers.CharField()
    shipment_id = serializers.IntegerField()
    title = serializers.CharField()
    start = serializers.CharField()
    end = serializers.CharField()
    status = serializers.CharField()
    color = serializers.CharField()


class ShipmentCalendarAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=ShipmentCalendarRequestSerializer,
        responses={200: ShipmentCalendarResponseSerializer(many=True)},
        description="Shipment Calendar API for FullCalendar events."
    )
    def post(self, request, *args, **kwargs):
        serializer = ShipmentCalendarRequestSerializer(data=request.data)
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
            logger.error(f"Error generating shipment calendar: {e}", exc_info=True)
            return self.error_response(str(e), status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def generate_calendar(self, from_date, to_date, type_val):
        events = []

        # Agency (type = 1)
        if type_val in [0, 1]:
            agency_shipments = self.get_agency_events(from_date, to_date)
            for item in agency_shipments:
                events.append(self.build_event(item, "Agency"))

        return events

    def get_agency_events(self, from_date, to_date):
        queryset = TblShipmentHeader.objects.filter(
            Q(deleted=False) | Q(deleted__isnull=True),
            s_type=1
        ).select_related('s_supplier_id').only(
            'id', 's_code', 's_inv_no', 's_inv_date', 's_status', 's_etd', 's_eta', 's_supplier_id__com_name'
        )

        if from_date and to_date:
            queryset = queryset.filter(s_eta__date__range=(from_date, to_date))

        return queryset

    def build_event(self, item, module_name):
        inv_no = self.safe_value(item.s_inv_no).strip()
        supp_name = ""
        if item.s_supplier_id:
            supp_name = self.safe_value(item.s_supplier_id.com_name).strip()
        s_code = self.safe_value(item.s_code).strip()

        title = f"{inv_no} {supp_name} {s_code}".replace("  ", " ").strip() or "Unnamed Shipment"
        event_date = self.format_date(item.s_eta)

        event_status = self.get_event_status(item, module_name)
        color = self.get_event_color(event_status)

        return {
            "id": item.id,
            "module": module_name,
            "shipment_id": item.id,
            "title": title,
            "start": event_date,
            "end": event_date,
            "status": event_status,
            "color": color
        }

    def get_event_status(self, item, module_name):
        today = timezone.now().date()

        # Check completed: S_STATUS == 1 AND Invoice Number exists AND Invoice Date exists
        s_status = item.s_status
        s_inv_no = self.safe_value(item.s_inv_no).strip()
        s_inv_date = item.s_inv_date

        if s_status == 1 and s_inv_no != "" and s_inv_date is not None:
            return "Completed"

        # Check alert: S_STATUS == 1 and s_inv_no exists and s_inv_date is null OR s_etd < Today
        s_etd = item.s_etd
        is_etd_overdue = False
        if s_etd:
            sched_etd = s_etd.date() if isinstance(s_etd, datetime) else s_etd
            if sched_etd < today:
                is_etd_overdue = True

        if (s_status == 1 and s_inv_no != "" and s_inv_date is None) or is_etd_overdue:
            return "Alert"

        return "Pending"

    def get_event_color(self, status_str):
        if status_str == "Completed":
            return "#28a745"  # Green
        elif status_str == "Pending":
            return "#ffc107"  # Yellow
        elif status_str == "Alert":
            return "#dc3545"  # Red
        return "#ffc107"  # Default Yellow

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
