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
#     if model._meta.db_table == "Tbl_Form_Master":
#         Model = model
#         break

# if not Model:
#     raise Exception("Tbl_Form_Master model not found")

# print("Using model:", Model)

# # MSSQL Connection
# # conn = pyodbc.connect(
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

# cursor.execute("""
#     SELECT
#         FORM_KEY,
#         LTRIM(RTRIM(Form_Name)) AS Form_Name,
#         LTRIM(RTRIM(Form_Group)) AS Form_Group,
#         Deleted
#     FROM Tbl_Form_Master
# """)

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

#         # Preserve MSSQL FORM_KEY as PostgreSQL id
#         if col == "FORM_KEY":

#             if value is not None:
#                 data["id"] = int(value)

#             continue

#         elif col in django_fields:

#             # Remove leading/trailing spaces from strings
#             if isinstance(value, str):
#                 value = value.strip()

#             data[django_fields[col]] = value

#     try:

#         Model.objects.create(**data)

#         inserted += 1

#         print(
#             f"Inserted : {data.get('id')} - {data.get('form_name')}"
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
TABLE_NAME = "Tbl_Form_Master"
PRIMARY_KEY = "FORM_KEY"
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
    raise Exception(f"{TABLE_NAME} model not found")

print("Using model:", Model)

# -----------------------------
# MSSQL Connection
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

cursor.execute("""
    SELECT
        FORM_KEY,
        LTRIM(RTRIM(Form_Name)) AS Form_Name,
        LTRIM(RTRIM(Form_Group)) AS Form_Group,
        Deleted
    FROM Tbl_Form_Master
""")

columns = [column[0] for column in cursor.description]

print("\nColumns Found:")
print(columns)

django_fields = {
    field.column.upper(): field.name
    for field in Model._meta.fields
    if field.column
}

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

            data = {}

            for col, value in zip(columns, row):

                col = col.upper()

                # Preserve MSSQL PK
                if col == PRIMARY_KEY:

                    if value is not None:
                        data["id"] = int(value)

                    continue

                if col in django_fields:

                    if isinstance(value, str):
                        value = value.strip()

                    data[django_fields[col]] = value

            try:
                objects.append(Model(**data))

            except Exception as e:

                skipped += 1
                print(f"Row skipped: {e}")
                print(data)

        try:

            Model.objects.bulk_create(
                objects,
                batch_size=BATCH_SIZE,
                ignore_conflicts=True
            )

            inserted += len(objects)

            print(
                f"Inserted {inserted} rows..."
            )

        except Exception as e:

            skipped += len(objects)

            print("Bulk Insert Error:", e)

cursor.close()
conn.close()

print("\n======================")
print("Migration Completed")
print("======================")
print("Inserted :", inserted)
print("Skipped  :", skipped)
print("Current Count :", Model.objects.count())
print("======================")