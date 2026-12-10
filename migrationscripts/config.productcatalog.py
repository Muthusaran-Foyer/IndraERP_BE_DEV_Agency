import os
import sys
import django
import pyodbc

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

from configapp.models import (
    TblProductcatalogMaster,
    TblProductMaster,
    TblMasterUom,
    TblProductCategory,
    TblProductgroup
)

User = get_user_model()

Model = None

for model in apps.get_models():

    if model._meta.db_table == "Tbl_ProductCatalog":
        Model = model
        break

if not Model:
    raise Exception(
        "Tbl_ProductCatalog model not found"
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

cursor.execute("""
SELECT *
FROM Tbl_ProductCatalog
ORDER BY PC_ID
""")

columns = [col[0] for col in cursor.description]

rows = cursor.fetchall()

print(
    "\nTotal MSSQL Rows :",
    len(rows)
)

# Build lookup maps for performance
catalog_master_map = {c.pc_catalogue_code: c for c in TblProductcatalogMaster.objects.all() if c.pc_catalogue_code}
product_map = {p.id: p for p in TblProductMaster.objects.all()}
uom_map = {u.id: u for u in TblMasterUom.objects.all()}
category_map = {c.id: c for c in TblProductCategory.objects.all()}
group_map = {g.id: g for g in TblProductgroup.objects.all()}
user_map = {u.id: u for u in User.objects.all()}
existing_ids = set(Model.objects.values_list('id', flat=True))

objects = []
skipped = 0

for row in rows:
    row_data = dict(zip(columns, row))

    try:
        pc_id = int(row_data["PC_ID"])

        if pc_id in existing_ids:
            skipped += 1
            continue

        data = {}
        data["id"] = pc_id

        pc_code = str(row_data.get("PC_CODE") or "").strip()
        data["ProductCatalog_Master_id"] = catalog_master_map.get(pc_code)
        data["pc_code"] = pc_code

        product_id = row_data.get("PRODUCT_ID")
        data["product_id"] = product_map.get(int(product_id)) if product_id not in [None, ""] else None

        uom_id = row_data.get("PRODUCT_UOM")
        data["product_uom"] = uom_map.get(int(uom_id)) if uom_id not in [None, ""] else None

        category_id = row_data.get("PRODUCT_CATEGORY_CODE")
        data["product_category_code"] = category_map.get(int(category_id)) if category_id not in [None, ""] else None

        subcategory_id = row_data.get("PRODUCT_SUBCATEGORY_CODE")
        data["product_subcategory_code"] = group_map.get(int(subcategory_id)) if subcategory_id not in [None, ""] else None

        created_by = row_data.get("CREATED_BY")
        if created_by not in [None, ""]:
            data["created_by"] = user_map.get(int(created_by))

        last_updated_by = row_data.get("LAST_UPDATED_BY")
        if last_updated_by not in [None, ""]:
            data["last_updated_by"] = user_map.get(int(last_updated_by))

        deleted_by = row_data.get("DELETED_BY")
        if deleted_by not in [None, ""]:
            data["deleted_by"] = user_map.get(int(deleted_by))

        data["product_code"] = row_data.get("PRODUCT_CODE")
        data["product_specification"] = row_data.get("PRODUCT_SPECIFICATION")
        data["unit_price1"] = row_data.get("UNIT_PRICE1")
        data["unit_price2"] = row_data.get("UNIT_PRICE2")
        data["unit_price3"] = row_data.get("UNIT_PRICE3")
        data["unit_price4"] = row_data.get("UNIT_PRICE4")
        data["last_price_rewise_date"] = row_data.get("LAST_PRICE_REWISE_DATE")
        data["active_status"] = row_data.get("ACTIVE_STATUS")
        data["created_date"] = row_data.get("CREATED_DATE")
        data["last_updated_date"] = row_data.get("LAST_UPDATED_DATE")
        data["deleted_date"] = row_data.get("DELETED_DATE")
        data["deleted"] = row_data.get("DELETED")
        data["com_key"] = row_data.get("COM_KEY")
        data["summer_price"] = row_data.get("Summer_Price")
        data["winter_price"] = row_data.get("Winter_Price")

        obj = Model(**data)
        objects.append(obj)

    except Exception as e:
        skipped += 1
        print(f"\nERROR : {e}, PC_ID : {row_data.get('PC_ID')}")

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