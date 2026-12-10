import os
import django
import sys

# Setup Django Environment
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "core.settings")
django.setup()

from django.db import transaction
from agencyapp.models import TblShipmentHeader, TblSchedule


def migrate_agency_shipments():
    print("--- Migrating Agency Shipments ---")
    shipments = TblShipmentHeader.objects.all()
    count = 0
    
    with transaction.atomic():
        for shp in shipments:
            if not shp.s_schedule_id:
                continue
            
            # Split comma-separated values (e.g. "SCH0000003, SCH0000004" or "1,2")
            raw_codes = [x.strip() for x in shp.s_schedule_id.split(",") if x.strip()]
            for raw_val in raw_codes:
                schedule = None
                
                # 1. Try finding by PK if it's numeric
                if raw_val.isdigit():
                    schedule = TblSchedule.objects.filter(pk=int(raw_val)).first()
                
                # 2. Try finding by sh_code
                if not schedule:
                    schedule = TblSchedule.objects.filter(sh_code=raw_val, deleted=False).first()
                
                if schedule:
                    shp.s_schedules.add(schedule)
                    count += 1
                else:
                    print(f"Warning: Agency Schedule '{raw_val}' not found for Shipment ID {shp.id} ({shp.s_code})")
                    
    print(f"Completed! Associated {count} schedule(s) to Agency Shipments.\n")


if __name__ == "__main__":
    migrate_agency_shipments()
