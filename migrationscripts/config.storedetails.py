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
from django.db import transaction

from configapp.models import (
    TblStoremaster,
    TblProductMaster
)

# ---------------------------------
# Find Model
# ---------------------------------
Model = None

for model in apps.get_models():

    if model._meta.db_table == "tbl_StoreDetails":
        Model = model
        break

if not Model:
    raise Exception(
        "tbl_StoreDetails model not found"
    )

print("Using Model :", Model)

# ---------------------------------
# Cache Foreign Keys
# ---------------------------------
store_cache = TblStoremaster.objects.in_bulk()

product_cache = TblProductMaster.objects.in_bulk()

print(
    f"Cached Stores   : {len(store_cache)}"
)

print(
    f"Cached Products : {len(product_cache)}"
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
FROM tbl_StoreDetails
ORDER BY SD_Id
""")

columns = [
    column[0]
    for column in cursor.description
]

print("\nColumns Found:")
print(columns)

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

                # Primary Key
                if row_data.get("SD_Id") is not None:

                    data["id"] = int(
                        row_data["SD_Id"]
                    )

                # Store FK
                store = store_cache.get(
                    row_data.get("SD_SM_ID")
                )

                if store is None:

                    print(
                        f"Store Not Found : "
                        f"{row_data.get('SD_SM_ID')}"
                    )

                    skipped += 1
                    continue

                data["sd_sm_id"] = store

                # Product FK
                product = product_cache.get(
                    row_data.get("SD_Itemcode")
                )

                if product is None:

                    print(
                        f"Product Not Found : "
                        f"{row_data.get('SD_Itemcode')}"
                    )

                    skipped += 1
                    continue

                data["sd_itemcode"] = product

                data["sd_item_description"] = row_data.get(
                    "SD_ItemDescription"
                )

                data["sd_uom"] = row_data.get(
                    "SD_UOM"
                )

                data["sd_opening_stock"] = row_data.get(
                    "SD_OpeningStock"
                )

                data["sd_opening_rate"] = row_data.get(
                    "SD_OpeningRate"
                )

                objects.append(
                    Model(**data)
                )

            except Exception as e:

                skipped += 1

                print(
                    f"\nRow Error (SD_Id={row_data.get('SD_Id')}) : {e}"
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

print("\n==========================")
print("Migration Completed")
print("==========================")
print("Inserted :", inserted)
print("Skipped :", skipped)
print(
    "Current Count :",
    Model.objects.count()
)
print("==========================")