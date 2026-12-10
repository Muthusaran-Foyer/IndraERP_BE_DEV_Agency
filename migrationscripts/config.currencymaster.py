import os
import sys
import datetime
import django
import pyodbc

# Configure DJANGO_SETTINGS_MODULE
BASE_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..")
)
sys.path.insert(0, BASE_DIR)

os.environ.setdefault(
    "DJANGO_SETTINGS_MODULE",
    "core.settings"
)

# django.setup()
django.setup()

# Import Django models
from django.apps import apps
from django.db import models
from django.db import transaction
from django.utils import timezone

# Find Django model
Model = None

for model in apps.get_models():

    if model._meta.db_table == "Tbl_Currency_Master":

        Model = model
        break

if Model is None:

    raise Exception(
        "Tbl_Currency_Master model not found"
    )

print(f"Using Model : {Model.__name__}")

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
# Cache Foreign Keys
# ---------------------------------
fk_cache = {}

for field in Model._meta.fields:

    if isinstance(field, models.ForeignKey):

        fk_cache[field.name] = (
            field.related_model.objects.in_bulk()
        )

# ---------------------------------
# Cache Existing IDs
# ---------------------------------
existing_ids = set(
    Model.objects.values_list(
        "id",
        flat=True
    )
)

# ==========================================
# MSSQL Connection
# ==========================================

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
FROM Tbl_Currency_Master
ORDER BY CURRENCY_ID
""")

columns = [
    column[0]
    for column in cursor.description
]

# Count query to preserve print statement
count_cursor = conn.cursor()
count_cursor.execute("SELECT COUNT(*) FROM Tbl_Currency_Master")
total_records = count_cursor.fetchone()[0]
count_cursor.close()

print(f"\nTotal MSSQL Rows : {total_records}")

# ==========================================
# Django Field Mapping
# ==========================================

django_fields = {}

for field in Model._meta.fields:

    if field.column:

        django_fields[
            field.column.upper()
        ] = field

inserted = 0
skipped = 0
BATCH_SIZE = 5000

# ==========================================
# Migration
# ==========================================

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

            data = {}

            try:

                for column, value in row_data.items():

                    column = column.upper()

                    # Preserve MSSQL PK
                    if column == "CURRENCY_ID":

                        if value is not None:

                            data["id"] = int(value)

                        continue

                    if column not in django_fields:

                        continue

                    field = django_fields[column]

                    # ==================================
                    # ForeignKey Fields
                    # ==================================

                    if isinstance(
                        field,
                        models.ForeignKey
                    ):

                        if value in [
                            None,
                            "",
                            0,
                            "0"
                        ]:

                            data[field.name] = None

                        else:

                            try:
                                related_obj = fk_cache[field.name].get(int(value))
                                if related_obj is None:
                                    print(
                                        f"{field.name} "
                                        f"({value}) "
                                        f"Not Found"
                                    )
                                data[field.name] = related_obj
                            except (ValueError, TypeError):
                                print(
                                    f"{field.name} "
                                    f"({value}) "
                                    f"Not Found"
                                )
                                data[field.name] = None

                    # ==================================
                    # Normal Fields
                    # ==================================

                    else:

                        if isinstance(field, models.DateTimeField):

                            data[field.name] = make_aware(value)

                        else:

                            data[field.name] = value

                # ==================================
                # Duplicate Check
                # ==================================

                if data["id"] in existing_ids:

                    print(
                        f"Already Exists : "
                        f"{data['id']}"
                    )

                    skipped += 1

                    continue

                obj = Model(**data)
                objects.append(obj)

            except Exception as e:

                skipped += 1

                print("\nERROR :", e)
                print("DATA :", data)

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

                print("Bulk Insert Error :", e)

cursor.close()
conn.close()

# ==========================================
# Summary
# ==========================================

print("\n==========================")
print("Migration Completed")
print("==========================")
print(f"Inserted : {inserted}")
print(f"Skipped : {skipped}")
print(
    f"Current Count : "
    f"{Model.objects.count()}"
)
print("==========================")