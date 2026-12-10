import os
import sys
import datetime
import django
import pyodbc
from django.db import transaction
from django.utils import timezone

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

User = get_user_model()

# ---------------------------------
# Find Models
# ---------------------------------
CompanyBankModel = None
CompanyDetailsModel = None

for model in apps.get_models():

    if model._meta.db_table == "Tbl__Master_CompanyBank":
        CompanyBankModel = model

    elif model._meta.db_table == "Tbl_Master_CompanyDetails":
        CompanyDetailsModel = model

if not CompanyBankModel:
    raise Exception(
        "Tbl__Master_CompanyBank model not found"
    )

if not CompanyDetailsModel:
    raise Exception(
        "Tbl_Master_CompanyDetails model not found"
    )

print("Using model:", CompanyBankModel)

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
# Cache Users & Companies
# ---------------------------------
user_cache = User.objects.in_bulk()
company_cache = CompanyDetailsModel.objects.in_bulk()

print("Cached Users :", len(user_cache))
print("Cached Companies :", len(company_cache))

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

cursor.execute(
    "SELECT * FROM Tbl__Master_CompanyBank ORDER BY B_ID"
)

columns = [
    column[0]
    for column in cursor.description
]

print("\nColumns Found:")
print(columns)

# Count query to preserve print statement
count_cursor = conn.cursor()
count_cursor.execute("SELECT COUNT(*) FROM Tbl__Master_CompanyBank")
total_records = count_cursor.fetchone()[0]
count_cursor.close()

print("\nTotal MSSQL Rows:", total_records)

django_fields = {
    field.column.upper(): field.name
    for field in CompanyBankModel._meta.fields
    if field.column
}

print("\nChecking Unmapped Columns:")

for col in columns:

    if (
        col.upper() not in django_fields
        and col.upper() != "B_ID"
    ):
        print("NOT MAPPED :", col)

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

            row_data = dict(zip(columns, row))

            try:

                data = {}

                for col, value in zip(columns, row):

                    col = col.upper()

                    # MSSQL B_ID -> PostgreSQL id
                    if col == "B_ID":

                        if value is not None:
                            data["id"] = int(value)

                        continue

                    # B_PID FK -> Tbl_Master_CompanyDetails
                    elif col == "B_PID":

                        if value:
                            data["b_pid"] = company_cache.get(int(value))
                        else:
                            data["b_pid"] = None

                        continue

                    # CREATED_BY FK
                    elif col == "CREATED_BY":

                        if "CREATED_BY" in django_fields:
                            data[django_fields["CREATED_BY"]] = (
                                user_cache.get(int(value))
                                if value
                                else None
                            )

                        continue

                    # LAST_UPDATED_BY FK
                    elif col == "LAST_UPDATED_BY":

                        if "LAST_UPDATED_BY" in django_fields:
                            data[django_fields["LAST_UPDATED_BY"]] = (
                                user_cache.get(int(value))
                                if value
                                else None
                            )

                        continue

                    # DELETED_BY FK
                    elif col == "DELETED_BY":

                        if "DELETED_BY" in django_fields:
                            data[django_fields["DELETED_BY"]] = (
                                user_cache.get(int(value))
                                if value
                                else None
                            )

                        continue

                    # Datetime Fields
                    elif col in (
                        "CREATED_DATE",
                        "LAST_UPDATED_DATE",
                        "DELETED_DATE"
                    ):

                        if col in django_fields:
                            data[django_fields[col]] = make_aware(value)

                        continue

                    # Normal Fields
                    elif col in django_fields:

                        data[django_fields[col]] = value

                objects.append(
                    CompanyBankModel(**data)
                )

            except Exception as e:

                skipped += 1

                print(
                    f"Row Error (B_ID={row_data.get('B_ID')}) : {e}"
                )

        if objects:

            try:

                CompanyBankModel.objects.bulk_create(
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

print("\n======================")
print("Migration Completed")
print("======================")
print("Inserted :", inserted)
print("Skipped :", skipped)
print(
    "Current Count :",
    CompanyBankModel.objects.count()
)
print("======================")