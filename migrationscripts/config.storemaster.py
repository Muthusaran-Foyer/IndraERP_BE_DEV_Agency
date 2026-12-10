import os
import sys
import datetime
import django
import pyodbc
from django.utils import timezone
from django.db import transaction

# Configure DJANGO_SETTINGS_MODULE
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "core.settings")

django.setup()

# Import Django models
from django.apps import apps
from django.contrib.auth import get_user_model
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

# User model & cache
User = get_user_model()
user_cache = User.objects.in_bulk()

def make_aware(dt):
    if dt is None:
        return None
    if isinstance(dt, datetime.datetime):
        if timezone.is_naive(dt):
            return timezone.make_aware(dt, timezone.get_current_timezone())
    return dt

Model = None
for model in apps.get_models():
    if model._meta.db_table == "tbl_StoreMaster":
        Model = model
        break

if not Model:
    raise Exception("tbl_StoreMaster model not found")

print("Using model:", Model)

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
cursor.execute("""SELECT * FROM tbl_StoreMaster ORDER BY SM_Id""")
columns = [column[0] for column in cursor.description]

count_cursor = conn.cursor()
count_cursor.execute("SELECT COUNT(*) FROM tbl_StoreMaster")
total_records = count_cursor.fetchone()[0]
count_cursor.close()

print("\nTotal MSSQL Rows :", total_records)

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

                if row_data.get("SM_Id") is not None:
                    data["id"] = int(row_data["SM_Id"])

                data["sm_code"] = row_data.get("SM_Code")
                data["sm_name"] = row_data.get("SM_Name")
                data["sm_addressline1"] = row_data.get("SM_Addressline1")
                data["sm_addressline2"] = row_data.get("SM_Addressline2")
                data["sm_country"] = get_country_name(row_data.get("SM_Country"))
                data["sm_state"] = row_data.get("SM_State")
                data["sm_city"] = row_data.get("SM_City")
                data["sm_zipcode"] = row_data.get("SM_Zipcode")
                data["sm_activeflag"] = row_data.get("SM_Activeflag")
                data["sm_delete_status"] = row_data.get("SM_DeleteStatus")

                data["sm_entered_date"] = make_aware(row_data.get("SM_EnteredDate"))
                data["sm_updated_date"] = make_aware(row_data.get("SM_UpdatedDate"))
                data["sm_company_key"] = row_data.get("SM_CompanyKey")

                data["sm_store_user"] = user_cache.get(int(row_data["SM_Store_User"])) if row_data.get("SM_Store_User") else None
                data["sm_entered_by"] = user_cache.get(int(row_data["SM_EnteredBy"])) if row_data.get("SM_EnteredBy") else None
                data["sm_updated_by"] = user_cache.get(int(row_data["SM_UpdatedBy"])) if row_data.get("SM_UpdatedBy") else None

                objects.append(Model(**data))

            except Exception as e:
                skipped += 1
                print(f"\nERROR : {e}")
                print(f"SM_Id : {row_data.get('SM_Id')}")

        if objects:
            try:
                Model.objects.bulk_create(
                    objects,
                    batch_size=BATCH_SIZE,
                    ignore_conflicts=True
                )
                inserted += len(objects)
                print(f"Batch Inserted : {len(objects)} | Total : {inserted}")
                objects.clear()
            except Exception as e:
                skipped += len(objects)
                print("Bulk Insert Error :", e)

cursor.close()
conn.close()

print("\n==========================")
print("Migration Completed")
print("==========================")
print("Inserted :", inserted)
print("Skipped :", skipped)
print("Current Count :", Model.objects.count())
print("==========================")