import logging
from datetime import date, datetime
from django.db.models import Q, Exists, OuterRef, Case, When, Value, CharField
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication
from drf_spectacular.utils import extend_schema

# Model imports
from agencyapp.models import TblSchedule, TblShipmentHeader, TblShipmentDetails
from configapp.models import TblMasterCompanydetails

logger = logging.getLogger(__name__)

class ShipmentScheduleCalendarRequestSerializer(serializers.Serializer):
    type = serializers.IntegerField(
        required=True,
        min_value=0,
        max_value=1,
        help_text="0 = All (Agency), 1 = Agency"
    )
    from_date = serializers.DateField(required=True, help_text="Start date format YYYY-MM-DD")
    to_date = serializers.DateField(required=True, help_text="End date format YYYY-MM-DD")


class ShipmentScheduleCalendarResponseSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    title = serializers.CharField()
    start = serializers.CharField()
    end = serializers.CharField()
    color = serializers.CharField()
    status = serializers.CharField()
    module = serializers.CharField()
    schedule_id = serializers.IntegerField()


class ShipmentScheduleCalendarAPIView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=ShipmentScheduleCalendarRequestSerializer,
        responses={200: ShipmentScheduleCalendarResponseSerializer(many=True)},
        description="Shipment Schedule Calendar API for FullCalendar events."
    )
    def post(self, request, *args, **kwargs):
        serializer = ShipmentScheduleCalendarRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return self.error_response(serializer.errors, status_code=status.HTTP_400_BAD_REQUEST)

        validated_data = serializer.validated_data
        type_val = validated_data["type"]
        from_date = validated_data["from_date"]
        to_date = validated_data["to_date"]

        try:
            events = self.generate_events(from_date, to_date, type_val)
            return self.success_response(events)
        except Exception as e:
            logger.error(f"Error generating shipment schedule calendar: {e}", exc_info=True)
            return self.error_response(str(e), status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def generate_events(self, from_date, to_date, type_val):
        events = []

        # Agency
        if type_val in [0, 1]:
            agency_schedules = self.get_agency_events(from_date, to_date)
            for sch in agency_schedules:
                events.append(self.build_event(sch, "Agency"))

        return events

    def get_agency_events(self, from_date, to_date):
        shipment_exists = Exists(
            TblShipmentDetails.objects.filter(
                sd_schedule_id=OuterRef('pk'),
                sd_type=1,
                sd_pid__in=TblShipmentHeader.objects.filter(s_type=1, deleted=False).values('id')
            )
        )

        queryset = TblSchedule.objects.filter(
            sh_date__date__range=(from_date, to_date),
            deleted=False,
            sh_type=1
        ).select_related(
            'sh_order_id__so_cutomer_id',
            'sh_order_detail_id__agen_trad_po_id__so_cutomer_id'
        ).annotate(
            is_completed=shipment_exists
        )
        return queryset

    def build_event(self, schedule, module_name):
        customer_name = ""
        if schedule.sh_order_id and schedule.sh_order_id.so_cutomer_id:
            customer_name = schedule.sh_order_id.so_cutomer_id.com_name
        elif (schedule.sh_order_detail_id and 
              schedule.sh_order_detail_id.agen_trad_po_id and 
              schedule.sh_order_detail_id.agen_trad_po_id.so_cutomer_id):
            customer_name = schedule.sh_order_detail_id.agen_trad_po_id.so_cutomer_id.com_name

        sh_code = schedule.sh_code or ""
        title = f"{sh_code.strip()} {customer_name.strip()}".strip() or "Unnamed Schedule"

        start_date_str = schedule.sh_date.strftime("%Y-%m-%d") if schedule.sh_date else ""
        end_date_str = start_date_str

        is_completed = schedule.is_completed
        color = self.get_event_color(is_completed, schedule.sh_date)

        if is_completed:
            status_str = "Completed"
        else:
            today = timezone.now().date()
            sched_date = schedule.sh_date.date() if isinstance(schedule.sh_date, datetime) else schedule.sh_date
            if sched_date and sched_date < today:
                status_str = "Overdue"
            else:
                status_str = "Upcoming"

        return {
            "id": schedule.id,
            "title": title,
            "start": start_date_str,
            "end": end_date_str,
            "color": color,
            "status": status_str,
            "module": module_name,
            "schedule_id": schedule.id
        }

    def get_event_color(self, is_completed, schedule_date):
        if is_completed:
            return "#28a745"  # Green

        today = timezone.now().date()
        sched_date = schedule_date.date() if isinstance(schedule_date, datetime) else schedule_date

        if sched_date and sched_date < today:
            return "#dc3545"  # Red
        else:
            return "#ffc107"  # Yellow

    def success_response(self, events):
        return Response(events, status=status.HTTP_200_OK)

    def error_response(self, message, status_code=status.HTTP_400_BAD_REQUEST):
        # Allow passing dict of errors directly or string message
        if isinstance(message, dict):
            return Response(message, status=status_code)
        return Response({"error": message}, status=status_code)
