import os
import sys
import datetime
import django
import pyodbc

from django.apps import apps
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

# ---------------------------------
# Django Setup
# ---------------------------------
BASE_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..")
)
sys.path.insert(0, BASE_DIR)

os.environ.setdefault(
    "DJANGO_SETTINGS_MODULE",
    "core.settings"
)

django.setup()

# ---------------------------------
# Helper Function
# ---------------------------------
def make_aware(dt):
    """
    Convert naive datetime from MSSQL to timezone-aware datetime.
    """
    if dt and isinstance(dt, datetime.datetime):
        if timezone.is_naive(dt):
            return timezone.make_aware(
                dt,
                timezone.get_current_timezone()
            )
    return dt

# ---------------------------------
# Configuration
# ---------------------------------
TABLE_NAME = "TblProductCategory"
PRIMARY_KEY = "PG_ID"
BATCH_SIZE = 5000

User = get_user_model()

# ---------------------------------
# Find Model
# ---------------------------------
Model = None

for model in apps.get_models():

    if model._meta.db_table.lower() == TABLE_NAME.lower():
        Model = model
        break

if Model is None:
    raise Exception(f"{TABLE_NAME} model not found")

print("Using Model :", Model)

# ---------------------------------
# Cache Users
# ---------------------------------
user_cache = User.objects.in_bulk()

print(f"Cached {len(user_cache)} users.")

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

cursor.execute("""
SELECT *
FROM Tbl_ProductGroup
WHERE PG_PARENT_ID = 0
""")

columns = [
    column[0]
    for column in cursor.description
]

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

                row_data = dict(zip(columns, row))

                obj = Model(

                    id=int(row_data["PG_ID"]),

                    pg_code=row_data["PG_CODE"],
                    pg_name=row_data["PG_NAME"],
                    pg_type=row_data["PG_TYPE"],
                    pg_initial=row_data["PG_Initial"],

                    cat_code=row_data["PG_ID"],
                    cat_name=row_data["PG_NAME"],

                    created_date=make_aware(
                        row_data["CREATED_DATE"]
                    ),

                    last_updated_date=make_aware(
                        row_data["LAST_UPDATED_DATE"]
                    ),

                    deleted_date=make_aware(
                        row_data["DELETED_DATE"]
                    ),

                    deleted=row_data["DELETED"],
                    com_key=row_data["COM_KEY"],

                    created_by=user_cache.get(
                        row_data["CREATED_BY"]
                    ),

                    last_updated_by=user_cache.get(
                        row_data["LAST_UPDATED_BY"]
                    ),

                    deleted_by=user_cache.get(
                        row_data["DELETED_BY"]
                    )
                )

                objects.append(obj)

            except Exception as e:

                skipped += 1

                print(f"Row Error : {e}")

        if objects:

            try:

                Model.objects.bulk_create(
                    objects,
                    batch_size=BATCH_SIZE,
                    ignore_conflicts=True
                )

                inserted += len(objects)

                print(
                    f"Inserted : {inserted}"
                )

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
print("Current Count :", Model.objects.count())
print("======================")