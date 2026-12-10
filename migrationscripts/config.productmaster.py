import os
import sys
import datetime
import django
import pyodbc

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

from django.apps import apps
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from configapp.models import (
    TblProductCategory,
    TblProductgroup,
    TblMasterUom
)

User = get_user_model()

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
# Cache Users & Foreign Keys
# ---------------------------------
user_cache = User.objects.in_bulk()
category_cache = TblProductCategory.objects.in_bulk()
group_cache = TblProductgroup.objects.in_bulk()
uom_cache = TblMasterUom.objects.in_bulk()

Model = None

for model in apps.get_models():

    if model._meta.db_table == "Tbl_Product_Master":
        Model = model
        break

if not Model:
    raise Exception(
        "Tbl_Product_Master model not found"
    )

print("Using Model :", Model)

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
    "SELECT * FROM Tbl_Product_Master"
)

columns = [
    column[0]
    for column in cursor.description
]

BATCH_SIZE = 5000

inserted = 0
updated = 0
skipped = 0

print("\nStarting Migration...\n")

while True:

    rows = cursor.fetchmany(BATCH_SIZE)

    if not rows:
        break

    objects = []

    for row in rows:
        try:
            row_data = dict(zip(columns, row))
            data = {}

            # P_ID
            if row_data.get("P_ID") is not None:
                data["id"] = int(row_data["P_ID"])

            # Category FK
            category_id = row_data.get("P_CategoryID")
            if category_id:
                try:
                    data["p_category_id"] = category_cache[int(category_id)]
                except (KeyError, ValueError, TypeError):
                    data["p_category_id"] = None
            else:
                data["p_category_id"] = None

            # SubCategory FK
            subcategory_id = row_data.get("P_SubcategoryID")
            if subcategory_id:
                try:
                    data["p_subcategory_id"] = group_cache[int(subcategory_id)]
                except (KeyError, ValueError, TypeError):
                    data["p_subcategory_id"] = None
            else:
                data["p_subcategory_id"] = None

            # UOM FK
            uom_value = row_data.get("P_UOM")
            if uom_value in [None, 0, "0"]:
                data["p_uom"] = None
            else:
                try:
                    data["p_uom"] = uom_cache[int(uom_value)]
                except (KeyError, ValueError, TypeError):
                    data["p_uom"] = None

            data["p_code"] = row_data.get("P_Code")
            data["p_article_no"] = row_data.get("P_ArticleNo")
            data["p_name"] = row_data.get("P_Name")
            data["p_short_name"] = row_data.get("P_ShortName")
            data["p_description"] = row_data.get("P_Description")
            data["p_packing_quantity"] = row_data.get("P_PackingQuantity")
            data["p_remark1"] = row_data.get("P_Remark1")
            data["p_remark2"] = row_data.get("P_Remark2")
            data["p_remark3"] = row_data.get("P_Remark3")
            data["p_packing_quantity_uom"] = row_data.get("P_PackingQuantityUOM")
            data["p_is_stock"] = row_data.get("P_IsStock")
            data["p_rol"] = row_data.get("P_ROL")
            data["p_msl"] = row_data.get("P_MSL")
            data["created_date"] = make_aware(row_data.get("CREATED_DATE"))
            data["last_updated_date"] = make_aware(row_data.get("LAST_UPDATED_DATE"))
            data["deleted_date"] = make_aware(row_data.get("DELETED_DATE"))
            data["deleted"] = row_data.get("DELETED")
            data["com_key"] = row_data.get("COM_KEY")

            if row_data.get("CREATED_BY"):
                try:
                    data["created_by"] = user_cache[int(row_data["CREATED_BY"])]
                except (KeyError, ValueError, TypeError):
                    data["created_by"] = None
            else:
                data["created_by"] = None

            if row_data.get("LAST_UPDATED_BY"):
                try:
                    data["last_updated_by"] = user_cache[int(row_data["LAST_UPDATED_BY"])]
                except (KeyError, ValueError, TypeError):
                    data["last_updated_by"] = None
            else:
                data["last_updated_by"] = None

            if row_data.get("DELETED_BY"):
                try:
                    data["deleted_by"] = user_cache[int(row_data["DELETED_BY"])]
                except (KeyError, ValueError, TypeError):
                    data["deleted_by"] = None
            else:
                data["deleted_by"] = None

            # P_QualityStandard
            qs_val = row_data.get("P_QualityStandard") or row_data.get("P_Quality_Standard")
            if qs_val:
                if isinstance(qs_val, str):
                    data["p_quality_standard"] = [s.strip() for s in qs_val.split(",") if s.strip()]
                elif isinstance(qs_val, list):
                    data["p_quality_standard"] = qs_val
                else:
                    data["p_quality_standard"] = [str(qs_val)]
            else:
                data["p_quality_standard"] = []

            obj = Model(**data)
            objects.append(obj)

        except Exception as e:
            skipped += 1
            print(f"Error building product object: {e}")

    if objects:
        try:
            with transaction.atomic():
                Model.objects.bulk_create(
                    objects,
                    batch_size=BATCH_SIZE,
                    ignore_conflicts=True
                )
            inserted += len(objects)
            print(f"Batch progress: Inserted {inserted} rows so far...")
        except Exception as e:
            print(f"Bulk Insert Error ({e}), falling back to row-by-row save...")
            for obj in objects:
                try:
                    with transaction.atomic():
                        obj.save()
                except Exception as inner_e:
                    skipped += 1
                    print(f"Error saving product {obj.id}: {inner_e}")



cursor.close()
conn.close()

print("\n======================")
print("Inserted :", inserted)
print("Updated  :", updated)
print("Skipped  :", skipped)
print(
    "Current Count :",
    Model.objects.count()
)
print("======================")