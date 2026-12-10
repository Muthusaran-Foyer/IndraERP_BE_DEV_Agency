import os
import datetime
import sys
import django
from django.utils import timezone
from django.db import transaction
import pyodbc

BASE_DIR = os.path.dirname(
    os.path.dirname(
        os.path.abspath(__file__)
    )
)

sys.path.insert(0, BASE_DIR)

os.environ.setdefault(
    "DJANGO_SETTINGS_MODULE",
    "core.settings"
)

django.setup()

# ---------------------------------
# Helper
# ---------------------------------
def make_aware(dt):
    if dt is None:
        return None
    if isinstance(dt, datetime.datetime):
        if timezone.is_naive(dt):
            return timezone.make_aware(
                dt,
                timezone.get_current_timezone()
            )
    return dt


from agencyapp.models import (
    TblShipmentDetails,
    TblSchedule,
    TblOrderDetails
)

from configapp.models import (
    TblProductMaster
)


# ---------------------------------
# Cache Foreign Keys
# ---------------------------------
tblorderdetails_cache = TblOrderDetails.objects.in_bulk()
tblproductmaster_cache = TblProductMaster.objects.in_bulk()
tblschedule_cache = TblSchedule.objects.in_bulk()
existing_ids = set(TblShipmentDetails.objects.values_list('id', flat=True))

conn = pyodbc.connect(
    "DRIVER={ODBC Driver 18 for SQL Server};"
    "SERVER=38.242.253.231;"
    "DATABASE=EutoTextileLive;"
    "UID=sa;"
    "PWD=Foyer$2022;"
    "TrustServerCertificate=yes;"
    "Encrypt=no;"
    "MARS_Connection=Yes;"
)

cursor = conn.cursor()


count_cursor = conn.cursor()
count_cursor.execute("""SELECT COUNT(*) FROM Tbl_Shipment_Details
""")
total_records = count_cursor.fetchone()[0]
count_cursor.close()

cursor.execute("""
SELECT *
FROM Tbl_Shipment_Details
ORDER BY SD_ID
""")

columns = [column[0] for column in cursor.description]

rows = []

print(f"\nTotal MSSQL Rows : {total_records}")

inserted = 0
skipped = 0

BATCH_SIZE = 5000
with transaction.atomic():
    while True:
        rows = cursor.fetchmany(BATCH_SIZE)
        if not rows:
            break
        objects = []
        for row in rows:

            row_data = dict(
                zip(columns, row)
            )

            try:

                shipment_detail_id = int(
                    row_data["SD_ID"]
                )

                if shipment_detail_id in existing_ids:

                    print(
                        f"Already Exists : "
                        f"{shipment_detail_id}"
                    )

                    skipped += 1
                    continue

                data = {
                    "id": shipment_detail_id
                }

                # ==================================
                # Dynamic Fields
                # ==================================

                skip_fields = [
                    "id",
                    "sd_schedule_id",
                    "sd_order_detail_id",
                    "sd_product_id",
                ]

                for field in TblShipmentDetails._meta.fields:

                    if field.name in skip_fields:
                        continue

                    if field.column in row_data:

                        data[field.name] = (
                            row_data[field.column]
                        )

                # ==================================
                # Schedule FK
                # ==================================

                schedule = None

                schedule_id = row_data.get("SD_ScheduleID")
                if schedule_id not in [None, "", 0, "0"]:
                    try:
                        schedule = tblschedule_cache.get(int(schedule_id))
                    except (ValueError, TypeError):
                        schedule = None
                    if schedule is None:
                        print(f"Schedule Not Found : {schedule_id}")

                data["sd_schedule_id"] = schedule

                # ==================================
                # Order Detail FK
                # ==================================

                order_detail = None

                order_detail_id = row_data.get("SD_OrderDetailID")
                if order_detail_id not in [None, "", 0, "0"]:
                    try:
                        order_detail = tblorderdetails_cache.get(int(order_detail_id))
                    except (ValueError, TypeError):
                        order_detail = None
                    if order_detail is None:
                        print(f"Order Detail Not Found : {order_detail_id}")

                data["sd_order_detail_id"] = order_detail

                # ==================================
                # Product FK
                # ==================================

                product = None

                product_id = row_data.get("SD_ProductID")
                if product_id not in [None, "", 0, "0"]:
                    try:
                        product = tblproductmaster_cache.get(int(product_id))
                    except (ValueError, TypeError):
                        product = None
                    if product is None:
                        print(f"Product Not Found : {product_id}")

                data["sd_product_id"] = product

                # ==================================
                # Insert
                # ==================================

                obj = TblShipmentDetails(
                    **data
                )
                for field in obj._meta.fields:
                    try:
                        if field.get_internal_type() == 'DateTimeField':
                            val = getattr(obj, field.name)
                            if val is not None:
                                setattr(obj, field.name, make_aware(val))
                    except Exception:
                        pass
                objects.append(obj)


                print(
                    f"Inserted SD_ID : "
                    f"{shipment_detail_id}"
                )

            except Exception as e:

                skipped += 1

                print(
                    f"\nERROR : {e}"
                )

                print(
                    f"SD_ID : "
                    f"{row_data.get('SD_ID')}"
                )

        if objects:
            try:
                TblShipmentDetails.objects.bulk_create(
                    objects,
                    batch_size=BATCH_SIZE,
                    ignore_conflicts=True
                )
                inserted += len(objects)
                print(f"Batch Inserted : {len(objects)} | Total : {inserted}")
                objects.clear()
            except Exception as e:
                skipped += len(objects)
                print("Bulk Insert Error :", e)
print("\n==========================")
print(f"Inserted : {inserted}")
print(f"Skipped : {skipped}")
print(
    f"Current Count : "
    f"{TblShipmentDetails.objects.count()}"
)
print("==========================")