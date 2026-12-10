import os
import sys
import datetime
import django
import pyodbc

# ---------------------------------
# Django Setup
# ---------------------------------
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

from django.apps import apps
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

User = get_user_model()

# Find Model
Model = None

for model in apps.get_models():

    if model._meta.db_table == "Tbl_ProductCatalog_Master":
        Model = model
        break

if not Model:
    raise Exception(
        "Tbl_ProductCatalog_Master model not found"
    )

print("Using Model :", Model)

# ---------------------------------
# Helper
# ---------------------------------
def make_aware(dt):
    if dt and isinstance(dt, datetime.datetime):
        if timezone.is_naive(dt):
            return timezone.make_aware(
                dt,
                timezone.get_current_timezone()
            )
    return dt

# ---------------------------------
# Cache Foreign Keys
# ---------------------------------
user_cache = User.objects.in_bulk()

print("Cached Users :", len(user_cache))

# MSSQL Connection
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
FROM Tbl_ProductCatalog_Master
ORDER BY PC_MasterID
""")

columns = [
    column[0]
    for column in cursor.description
]

# Django field mapping
django_fields = {
    field.column.upper(): field.name
    for field in Model._meta.fields
    if field.column
}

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

                for col, value in row_data.items():

                    col_upper = col.upper()

                    # MSSQL PK -> PostgreSQL id
                    if col_upper == "PC_MASTERID":

                        if value is not None:
                            data["id"] = int(value)

                    # CREATED_BY FK
                    elif col_upper == "CREATED_BY":

                        if value:
                            try:
                                data["created_by"] = user_cache[int(value)]
                            except (KeyError, ValueError, TypeError):
                                data["created_by"] = None
                        else:
                            data["created_by"] = None

                    # LAST_UPDATED_BY FK
                    elif col_upper == "LAST_UPDATED_BY":

                        if value:
                            try:
                                data["last_updated_by"] = user_cache[int(value)]
                            except (KeyError, ValueError, TypeError):
                                data["last_updated_by"] = None
                        else:
                            data["last_updated_by"] = None

                    # DELETED_BY FK
                    elif col_upper == "DELETED_BY":

                        if value:
                            try:
                                data["deleted_by"] = user_cache[int(value)]
                            except (KeyError, ValueError, TypeError):
                                data["deleted_by"] = None
                        else:
                            data["deleted_by"] = None

                    # All other fields automatically
                    elif col_upper in django_fields:

                        if isinstance(value, datetime.datetime):
                            value = make_aware(value)

                        data[django_fields[col_upper]] = value

                obj = Model(**data)
                objects.append(obj)

                inserted += 1

                print(
                    f"Inserted Catalog : "
                    f"{obj.id}"
                )

            except Exception as e:

                skipped += 1

                print(
                    "\nERROR :",
                    e
                )

                print(
                    "DATA :",
                    row_data
                )

        if objects:

            try:

                Model.objects.bulk_create(
                    objects,
                    batch_size=BATCH_SIZE,
                    ignore_conflicts=True
                )

                objects.clear()

                print(f"Batch progress: Inserted {inserted} rows so far...")

            except Exception as e:

                skipped += len(objects)
                inserted -= len(objects)

                print("Bulk Insert Error :", e)

cursor.close()
conn.close()

print("\n==========================")
print(
    "Inserted :",
    inserted
)
print(
    "Skipped :",
    skipped
)
print(
    "Current Count :",
    Model.objects.count()
)
print("==========================")