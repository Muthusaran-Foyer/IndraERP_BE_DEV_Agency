

import os
import django
import pyodbc
import sys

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
from configapp.models import TblMasterCompanydetails

User = get_user_model()

# Find Django Model
Model = None

for model in apps.get_models():

    if model._meta.db_table == "Tbl_Master_Comm":
        Model = model
        break

if not Model:
    raise Exception(
        "Tbl_Master_Comm model not found"
    )

print("Using model:", Model)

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
    "SELECT * FROM Tbl_Master_Comm"
)

columns = [
    column[0]
    for column in cursor.description
]

rows = cursor.fetchall()

print(
    "\nTotal MSSQL Rows:",
    len(rows)
)

django_fields = {
    field.column.upper(): field.name
    for field in Model._meta.fields
    if field.column
}

# Build memory lookup maps for foreign keys
company_map = {c.id: c for c in TblMasterCompanydetails.objects.all()}
user_map = {u.id: u for u in User.objects.all()}

objects = []
skipped = 0

for row in rows:
    data = {}
    skip_record = False

    for col, value in zip(columns, row):
        col = col.upper()

        # COMM_ID -> PostgreSQL id
        if col == "COMM_ID":
            if value is not None:
                data["id"] = int(value)
            continue

        # COM_ID FK
        elif col == "COM_ID":
            company = company_map.get(int(value)) if value is not None else None
            if not company:
                print(f"Company Not Found : {value}")
                skip_record = True
                break
            data["com"] = company

        # CREATED_BY FK
        elif col == "CREATED_BY":
            data["created_by"] = user_map.get(int(value)) if value else None

        # LAST_UPDATED_BY FK
        elif col == "LAST_UPDATED_BY":
            data["last_updated_by"] = user_map.get(int(value)) if value else None

        # DELETED_BY FK
        elif col == "DELETED_BY":
            data["deleted_by"] = user_map.get(int(value)) if value else None

        elif col in django_fields:
            data[django_fields[col]] = value

    if skip_record:
        skipped += 1
        continue

    try:
        obj = Model(**data)
        objects.append(obj)
    except Exception as e:
        skipped += 1
        print("\nERROR building object:", e)

inserted = 0
if objects:
    try:
        Model.objects.bulk_create(objects, batch_size=1000, ignore_conflicts=True)
        inserted = len(objects)
    except Exception as e:
        print("\nBulk Create ERROR:", e)

print("\n======================")
print("Inserted :", inserted)
print("Skipped :", skipped)
print("Current Count :", Model.objects.count())
print("======================")