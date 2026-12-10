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
from work_managementapp.models import LookupValue

# Fallback mapping from legacy MSSQL Location table IDs to standard Country names
FALLBACK_COUNTRY_MAP = {
    "1": "Afghanistan", "2": "Albania", "3": "Algeria", "4": "American Samoa", "5": "Andorra",
    "6": "Angola", "7": "Anguilla", "8": "Antarctica", "9": "Antigua And Barbuda", "10": "Argentina",
    "11": "Armenia", "12": "Aruba", "13": "Australia", "14": "Austria", "15": "Azerbaijan",
    "21": "Austria", "44": "China", "54": "Switzerland", "57": "China", "64": "Denmark", "73": "France",
    "75": "Gabon", "82": "Germany", "85": "Spain", "101": "India", "102": "Indonesia",
    "107": "Italy", "126": "Luxembourg", "154": "Netherlands", "155": "New Zealand",
    "157": "Norway", "166": "Pakistan", "175": "Poland", "176": "Portugal", "180": "Romania",
    "196": "Singapore", "197": "Sint Maarten", "198": "Slovakia", "202": "Slovakia", "205": "Sweden",
    "211": "Thailand", "212": "Togo", "214": "Turkey", "217": "Taiwan", "223": "United Arab Emirates",
    "228": "United Kingdom", "229": "United Kingdom", "230": "United States"
}

country_lookup_map = dict(FALLBACK_COUNTRY_MAP)
try:
    for lv in LookupValue.objects.filter(group__code='COUNTRY'):
        code_str = str(lv.code).strip()
        if code_str.endswith('.0'):
            code_str = code_str[:-2]
        if lv.value_display and lv.value_display.strip():
            country_lookup_map[code_str] = lv.value_display.strip()
except Exception as e:
    print(f"Warning: Could not build country lookup map from DB: {e}")

def get_country_name(val):
    if val in [None, ""]:
        return None
    val_str = str(val).strip()
    if val_str.endswith('.0'):
        val_str = val_str[:-2]
    return country_lookup_map.get(val_str, val_str)

# Find Django model
Model = None
for model in apps.get_models():
    if model._meta.db_table == "Tbl_SystemSetUp":
        Model = model
        break

if Model is None:
    raise Exception(
        "Tbl_SystemSetUp model not found."
    )

print(f"Using Model : {Model.__name__}")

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

fk_cache = {}
for field in Model._meta.fields:
    if isinstance(field, models.ForeignKey):
        fk_cache[field.name] = (
            field.related_model.objects.in_bulk()
        )

existing_company_names = set()
if hasattr(Model, "company_name"):
    existing_company_names = set(
        Model.objects.values_list(
            "company_name",
            flat=True
        )
    )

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
FROM Tbl_SystemSetUp
ORDER BY COMPANY_ID
""")

columns = [
    column[0]
    for column in cursor.description
]

count_cursor = conn.cursor()
count_cursor.execute("SELECT COUNT(*) FROM Tbl_SystemSetUp")
total_records = count_cursor.fetchone()[0]
count_cursor.close()

print(f"\nTotal MSSQL Rows : {total_records}")

django_fields = {}
for field in Model._meta.fields:
    if field.column:
        django_fields[field.column.upper()] = field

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
            data = {}

            try:
                for column, value in row_data.items():
                    column = column.upper()

                    if column == "COMPANY_ID":
                        continue

                    if column not in django_fields:
                        continue

                    field = django_fields[column]

                    if isinstance(field, models.ForeignKey):
                        if value in [None, "", 0, "0"]:
                            data[field.name] = None
                        else:
                            try:
                                related_obj = fk_cache[field.name].get(int(value))
                                if related_obj is None:
                                    print(
                                        f"{field.name} -> Related object {value} not found"
                                    )
                                data[field.name] = related_obj
                            except (ValueError, TypeError):
                                print(
                                    f"{field.name} -> Related object {value} not found"
                                )
                                data[field.name] = None

                    else:
                        if column == "COMPANY_COUNTRY" or field.name == "company_country":
                            data[field.name] = get_country_name(value)
                        elif isinstance(field, models.DateTimeField):
                            data[field.name] = make_aware(value)
                        else:
                            data[field.name] = value

                if hasattr(Model, "company_name"):
                    if data.get("company_name") in existing_company_names:
                        print(
                            f"Already Exists : {data.get('company_name')}"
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

print("\n==========================")
print("Migration Completed")
print("==========================")
print(f"Inserted : {inserted}")
print(f"Skipped : {skipped}")
print(
    f"Current Count : {Model.objects.count()}"
)
print("==========================")