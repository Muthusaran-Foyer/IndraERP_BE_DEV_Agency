import os
import sys
import datetime
import django
import pyodbc

BASE_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..")
)
sys.path.insert(0, BASE_DIR)

os.environ.setdefault(
    "DJANGO_SETTINGS_MODULE",
    "core.settings"
)

django.setup()

from django.apps import apps
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

User = get_user_model()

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

# ---------------------------------
# Find Model
# ---------------------------------
Model = None

for model in apps.get_models():

    if model._meta.db_table == "Tbl_Payment_Terms":
        Model = model
        break

if not Model:
    raise Exception(
        "Tbl_Payment_Terms model not found"
    )

print("Using Model :", Model)

# ---------------------------------
# Cache Users
# ---------------------------------
user_cache = User.objects.in_bulk()

print(
    "Cached Users :",
    len(user_cache)
)

# ---------------------------------
# MSSQL Connection
# ---------------------------------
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

cursor.execute(
    "SELECT * FROM Tbl_Payment_Terms"
)

columns = [
    column[0]
    for column in cursor.description
]

BATCH_SIZE = 5000

inserted = 0
skipped = 0

print("\nStarting Migration...\n")

with transaction.atomic():

    while True:

        rows = cursor.fetchmany(BATCH_SIZE)

        if not rows:
            break

        objects = []

        for row in rows:

            try:

                row_data = dict(
                    zip(columns, row)
                )

                data = {}

                # Primary Key
                if row_data.get("PT_ID") is not None:

                    data["id"] = int(
                        row_data["PT_ID"]
                    )

                data["pt_code"] = row_data.get(
                    "PT_Code"
                )

                data["pt_name"] = row_data.get(
                    "PT_Name"
                )

                data["pt_credit_days"] = row_data.get(
                    "PT_CreditDays"
                )

                data["pt_discount_type"] = row_data.get(
                    "PT_DiscountType"
                )

                data["pt_discount_per"] = row_data.get(
                    "PT_DiscountPer"
                )

                data["pt_discount_amount"] = row_data.get(
                    "PT_DiscountAmount"
                )

                data["pt_discount_days"] = row_data.get(
                    "PT_DiscountDays"
                )

                data["pt_is_advance"] = row_data.get(
                    "PT_IsAdvance"
                )

                data["pt_advance_type"] = row_data.get(
                    "PT_AdvanceType"
                )

                data["pt_advance_per"] = row_data.get(
                    "PT_AdvancePer"
                )

                data["pt_advance_amount"] = row_data.get(
                    "PT_AdvanceAmount"
                )

                data["pt_details"] = row_data.get(
                    "PT_Details"
                )

                data["created_date"] = make_aware(
                    row_data.get("CREATED_DATE")
                )

                data["last_updated_date"] = make_aware(
                    row_data.get("LAST_UPDATED_DATE")
                )

                data["deleted"] = row_data.get(
                    "DELETED"
                )

                data["com_key"] = row_data.get(
                    "COM_KEY"
                )

                # CREATED_BY
                data["created_by"] = (
                    user_cache.get(
                        int(row_data["CREATED_BY"])
                    )
                    if row_data.get("CREATED_BY")
                    else None
                )

                # LAST_UPDATED_BY
                data["last_updated_by"] = (
                    user_cache.get(
                        int(row_data["LAST_UPDATED_BY"])
                    )
                    if row_data.get("LAST_UPDATED_BY")
                    else None
                )

                objects.append(
                    Model(**data)
                )

            except Exception as e:

                skipped += 1

                print(
                    f"Row Error (PT_ID={row_data.get('PT_ID')}) : {e}"
                )

        if objects:

            try:

                Model.objects.bulk_create(
                    objects,
                    batch_size=BATCH_SIZE,
                    ignore_conflicts=True
                )

                inserted += len(objects)

                print(
                    f"Batch Inserted : {len(objects)} | Total : {inserted}"
                )

                objects.clear()

            except Exception as e:

                skipped += len(objects)

                print(
                    "Bulk Insert Error :",
                    e
                )
cursor.close()
conn.close()

print("\n======================")
print("Migration Completed")
print("======================")
print("Inserted :", inserted)
print("Skipped  :", skipped)
print(
    "Current Count :",
    Model.objects.count()
)
print("======================")