

# import os
# import django
# import pyodbc
# import sys

# BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
# sys.path.insert(0, BASE_DIR)

# os.environ.setdefault("DJANGO_SETTINGS_MODULE", "core.settings")
# django.setup()

# from django.apps import apps

# # Find Django Model
# Model = None

# for model in apps.get_models():
#     if model._meta.db_table == "Tbl_Document_Master":
#         Model = model
#         break

# if not Model:
#     raise Exception("Tbl_Document_Master model not found")

# print("Using model:", Model)

# # MSSQL Connection
# conn = pyodbc.connect(
#     "DRIVER={ODBC Driver 18 for SQL Server};"
#     "SERVER=38.242.253.231;"
#     "DATABASE=EutoTextileLive;"
#     "UID=sa;"
#     "PWD=Foyer$2022;"
#     "TrustServerCertificate=yes;"
#     "Encrypt=no;"
#     "MARS_Connection=Yes;"
# )

# cursor = conn.cursor()

# cursor.execute("SELECT * FROM Tbl_Document_Master")

# columns = [column[0] for column in cursor.description]

# print("\nColumns Found:")
# print(columns)

# rows = cursor.fetchall()

# print("\nTotal MSSQL Rows:", len(rows))

# django_fields = {
#     field.column.upper(): field.name
#     for field in Model._meta.fields
#     if field.column
# }

# inserted = 0
# skipped = 0

# for row in rows:

#     data = {}

#     for col, value in zip(columns, row):

#         col = col.upper()

#         # Preserve MSSQL PK as PostgreSQL PK
#         if col == "AUTO_KEY":

#             if value is not None:
#                 data["id"] = int(value)

#             continue

#         elif col == "WORKFLOW_STATUS":

#             if value is None:
#                 value = 0

#             data["workflow_status"] = value

#         elif col in django_fields:

#             field_name = django_fields[col]

#             data[field_name] = value

#     try:

#         Model.objects.create(**data)

#         inserted += 1

#         print(
#             f"Inserted : {data.get('id')} - {data.get('autogen_formname')}"
#         )

#     except Exception as e:

#         skipped += 1

#         print("\nERROR :", e)
#         print("DATA  :", data)

# print("\n======================")
# print("Inserted :", inserted)
# print("Skipped  :", skipped)
# print("Current Count :", Model.objects.count())
# print("======================")
import os
import sys
import django
import pyodbc

from django.apps import apps
from django.db import transaction

# -----------------------------
# Django Setup
# -----------------------------
BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, BASE_DIR)

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "core.settings")
django.setup()

# -----------------------------
# Configuration
# -----------------------------
TABLE_NAME = "Tbl_Document_Master"
PRIMARY_KEY = "AUTO_KEY"
BATCH_SIZE = 5000

# -----------------------------
# Find Django Model
# -----------------------------
Model = None

for model in apps.get_models():
    if model._meta.db_table.lower() == TABLE_NAME.lower():
        Model = model
        break

if Model is None:
    raise Exception(f"Model for {TABLE_NAME} not found.")

print(f"Using Model : {Model.__name__}")

# -----------------------------
# SQL Server Connection
# -----------------------------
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
cursor.execute(f"SELECT * FROM {TABLE_NAME}")

columns = [col[0] for col in cursor.description]

print("Columns :", len(columns))

# -----------------------------
# Django Column Mapping
# -----------------------------
django_fields = {
    field.column.upper(): field.name
    for field in Model._meta.fields
    if field.column
}

inserted = 0
skipped = 0

# -----------------------------
# Batch Migration
# -----------------------------
with transaction.atomic():

    while True:

        rows = cursor.fetchmany(BATCH_SIZE)

        if not rows:
            break

        objects = []

        for row in rows:

            data = {}

            for col, value in zip(columns, row):

                col = col.upper()

                # Preserve primary key
                if col == PRIMARY_KEY:

                    if value is not None:
                        data["id"] = int(value)

                    continue

                # Custom mapping
                elif col == "WORKFLOW_STATUS":

                    data["workflow_status"] = (
                        0 if value is None else value
                    )

                    continue

                # Normal fields
                if col in django_fields:

                    data[django_fields[col]] = value

            try:
                objects.append(Model(**data))
            except Exception as e:
                skipped += 1
                print(f"Skipping Row : {e}")

        try:

            Model.objects.bulk_create(
                objects,
                batch_size=BATCH_SIZE,
                ignore_conflicts=True
            )

            inserted += len(objects)

            print(
                f"Inserted : {inserted} rows"
            )

        except Exception as e:

            skipped += len(objects)

            print("Bulk Insert Error :", e)

# -----------------------------
# Summary
# -----------------------------
print("\n==========================")
print("Migration Completed")
print("==========================")
print("Inserted :", inserted)
print("Skipped  :", skipped)
print("Total    :", Model.objects.count())
print("==========================")