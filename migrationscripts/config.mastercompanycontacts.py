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

from configapp.models import (
    TblMasterCompanydetails
)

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

    if model._meta.db_table == "Tbl_Master_CompanyContacts":

        Model = model
        break

if not Model:

    raise Exception(
        "Tbl_Master_CompanyContacts model not found"
    )

print("Using Model :", Model)

# ---------------------------------
# Cache Foreign Keys
# ---------------------------------
user_cache = User.objects.in_bulk()

company_cache = TblMasterCompanydetails.objects.in_bulk()

print(
    "Cached Users :",
    len(user_cache)
)

print(
    "Cached Companies :",
    len(company_cache)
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

cursor.execute("""
SELECT *
FROM Tbl_Master_CompanyContacts
ORDER BY CONTACT_ID
""")

columns = [
    column[0]
    for column in cursor.description
]

print("\nColumns Found:")
print(columns)

django_fields = {
    field.column.upper(): field.name
    for field in Model._meta.fields
    if field.column
}

print("\nChecking Unmapped Columns:")

for col in columns:

    if (
        col.upper() not in django_fields
        and col.upper() != "CONTACT_ID"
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

            row_data = dict(
                zip(columns, row)
            )

            try:

                data = {}

                skip_record = False

                for col, value in zip(columns, row):

                    col = col.upper()

                    # CONTACT_ID
                    if col == "CONTACT_ID":

                        if value is not None:

                            data["id"] = int(value)

                        continue

                    # Company FK
                    elif col == "COM_ID":

                        company = company_cache.get(
                            value
                        )

                        if company is None:

                            print(
                                f"Company Not Found : {value}"
                            )

                            skipped += 1
                            skip_record = True
                            break

                        data["com"] = company

                        continue

                    # CREATED_BY
                    elif col == "CREATED_BY":

                        data["created_by"] = (
                            user_cache.get(
                                int(value)
                            )
                            if value
                            else None
                        )

                        continue

                    # LAST_UPDATED_BY
                    elif col == "LAST_UPDATED_BY":

                        data["last_updated_by"] = (
                            user_cache.get(
                                int(value)
                            )
                            if value
                            else None
                        )

                        continue

                    # DELETED_BY
                    elif col == "DELETED_BY":

                        if "DELETED_BY" in django_fields:

                            data[
                                django_fields[
                                    "DELETED_BY"
                                ]
                            ] = (
                                user_cache.get(
                                    int(value)
                                )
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

                            data[
                                django_fields[col]
                            ] = make_aware(
                                value
                            )

                        continue

                    # Normal Fields
                    elif col in django_fields:

                        data[
                            django_fields[col]
                        ] = value

                if skip_record:
                    continue

                objects.append(
                    Model(**data)
                )

            except Exception as e:

                skipped += 1

                print(
                    f"Row Error (CONTACT_ID={row_data.get('CONTACT_ID')}) : {e}"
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