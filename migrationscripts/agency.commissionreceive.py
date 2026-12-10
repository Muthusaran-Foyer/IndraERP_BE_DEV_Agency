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


from django.contrib.auth import get_user_model

from agencyapp.models import (
    TblCommissionrecieve,
    TblShipmentHeader
)

User = get_user_model()


# ---------------------------------
# Cache Foreign Keys
# ---------------------------------
user_cache = User.objects.in_bulk()
tblshipmentheader_cache = TblShipmentHeader.objects.in_bulk()
existing_ids = set(TblCommissionrecieve.objects.values_list('id', flat=True))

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
count_cursor.execute("""SELECT COUNT(*) FROM Tbl_CommissionRecieve
""")
total_records = count_cursor.fetchone()[0]
count_cursor.close()

cursor.execute("""
SELECT *
FROM Tbl_CommissionRecieve
ORDER BY CR_ID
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

            row_data = dict(zip(columns, row))

            try:

                cr_id = int(row_data["CR_ID"])

                if cr_id in existing_ids:

                    print(
                        f"Already Exists : {cr_id}"
                    )

                    skipped += 1
                    continue

                data = {
                    "id": cr_id
                }

                # =====================================
                # Dynamic Fields
                # =====================================

                skip_fields = [
                    "id",
                    "cr_shipment_id",
                    "created_by",
                    "last_updated_by",
                    "deleted_by",
                ]

                for field in TblCommissionrecieve._meta.fields:

                    if field.name in skip_fields:
                        continue

                    if field.column in row_data:

                        data[field.name] = row_data[field.column]

                # =====================================
                # Shipment FK
                # =====================================

                shipment_obj = None

                shipment_value = row_data.get("CR_ShipmentID")

                if shipment_value not in [None, "", 0, "0"]:

                    shipment_obj = tblshipmentheader_cache.get(int(shipment_value))


                    if shipment_obj is None:
                        print(
                            f"Shipment Not Found : {shipment_value}"
                        )

                data["cr_shipment_id"] = shipment_obj

                # =====================================
                # Created By
                # =====================================

                created_by_obj = None

                created_value = row_data.get("CREATED_BY")

                if created_value not in [None, "", 0, "0"]:

                    created_by_obj = user_cache.get(int(created_value))

                data["created_by"] = created_by_obj

                # =====================================
                # Last Updated By
                # =====================================

                updated_by_obj = None

                updated_value = row_data.get("LAST_UPDATED_BY")

                if updated_value not in [None, "", 0, "0"]:

                    updated_by_obj = user_cache.get(int(updated_value))

                data["last_updated_by"] = updated_by_obj

                # =====================================
                # Deleted By
                # =====================================

                deleted_by_obj = None

                deleted_value = row_data.get("DELETED_BY")

                if deleted_value not in [None, "", 0, "0"]:

                    deleted_by_obj = user_cache.get(int(deleted_value))

                data["deleted_by"] = deleted_by_obj

                # =====================================
                # Insert
                # =====================================

                obj = TblCommissionrecieve(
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
                    f"Inserted CR_ID : {cr_id}"
                )

            except Exception as e:

                skipped += 1

                print(
                    f"\nERROR : {e}"
                )

                print(
                    f"CR_ID : "
                    f"{row_data.get('CR_ID')}"
                )

        if objects:
            try:
                TblCommissionrecieve.objects.bulk_create(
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
    f"{TblCommissionrecieve.objects.count()}"
)
print("==========================")