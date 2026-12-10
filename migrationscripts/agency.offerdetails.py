import os
import datetime
import sys
import django
from django.utils import timezone
from django.db import transaction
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


from django.contrib.auth import get_user_model

from agencyapp.models import (
    TblOfferDetails,
    TblOffersMaster
)

from configapp.models import (
    TblProductCategory,
    TblProductMaster
)

User = get_user_model()


# ---------------------------------
# Cache Foreign Keys
# ---------------------------------
user_cache = User.objects.in_bulk()
tbloffersmaster_cache = TblOffersMaster.objects.in_bulk()
tblproductcategory_cache = TblProductCategory.objects.in_bulk()
tblproductmaster_cache = TblProductMaster.objects.in_bulk()
existing_ids = set(TblOfferDetails.objects.values_list('id', flat=True))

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


count_cursor = conn.cursor()
count_cursor.execute("""SELECT COUNT(*) FROM Tbl_Offer_Details
""")
total_records = count_cursor.fetchone()[0]
count_cursor.close()

cursor.execute("""
SELECT *
FROM Tbl_Offer_Details
ORDER BY ID
""")

columns = [col[0] for col in cursor.description]

rows = []

print(
    f"\nTotal MSSQL Rows : {total_records}"
)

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

            row_data = dict(
                zip(columns, row)
            )

            try:

                record_id = int(
                    row_data["ID"]
                )

                if record_id in existing_ids:

                    print(
                        f"Already Exists : {record_id}"
                    )

                    skipped += 1
                    continue

                data = {
                    "id": record_id
                }

                # ====================================
                # Dynamic Fields
                # ====================================

                skip_fields = [
                    "id",
                    "offer_id",
                    "category_id",
                    "product_id",
                    "created_by",
                    "last_updated_by",
                    "deleted_by",
                ]

                for field in TblOfferDetails._meta.fields:

                    if field.name in skip_fields:
                        continue

                    if field.column in row_data:

                        data[field.name] = (
                            row_data[field.column]
                        )

                # ====================================
                # Offer FK (Mandatory)
                # ====================================

                offer = None

                if row_data.get("OFFER_ID"):

                    try:

                        offer = (
                            tbloffersmaster_cache.get(int(
                                    row_data["OFFER_ID"]))
                            )

                    except (AttributeError, KeyError):

                        print(
                            f"Offer Not Found : "
                            f"{row_data['OFFER_ID']}"
                        )

                if not offer:

                    skipped += 1
                    continue

                data["offer_id"] = offer

                # ====================================
                # Category FK
                # ====================================

                category = None

                if row_data.get("CATEGORY_ID"):

                    try:

                        category = (
                            tblproductcategory_cache.get(int(
                                    row_data["CATEGORY_ID"]))
                            )

                    except (AttributeError, KeyError):

                        print(
                            f"Category Not Found : "
                            f"{row_data['CATEGORY_ID']}"
                        )

                data["category_id"] = category

                # ====================================
                # Product FK
                # ====================================

                product = None

                if row_data.get("PRODUCT_ID"):

                    try:

                        product = (
                            tblproductmaster_cache.get(int(
                                    row_data["PRODUCT_ID"]))
                            )

                    except (AttributeError, KeyError):

                        print(
                            f"Product Not Found : "
                            f"{row_data['PRODUCT_ID']}"
                        )

                data["product_id"] = product

                # ====================================
                # CREATED BY
                # ====================================

                if row_data.get("CREATED_BY"):

                    try:

                        data["created_by"] = (
                            user_cache.get(int(
                                    row_data["CREATED_BY"]))
                            )

                    except (AttributeError, KeyError):

                        pass

                # ====================================
                # LAST UPDATED BY
                # ====================================

                if row_data.get("LAST_UPDATED_BY"):

                    try:

                        data["last_updated_by"] = (
                            user_cache.get(int(
                                    row_data["LAST_UPDATED_BY"]))
                            )

                    except (AttributeError, KeyError):

                        pass

                # ====================================
                # DELETED BY
                # ====================================

                if row_data.get("DELETED_BY"):

                    try:

                        data["deleted_by"] = (
                            user_cache.get(int(
                                    row_data["DELETED_BY"]))
                            )

                    except (AttributeError, KeyError):

                        pass

                # ====================================
                # INSERT
                # ====================================

                obj = TblOfferDetails(
                    **data
                )
                for field in obj._meta.fields:
                    try:
                        if field.get_internal_type() == 'DateTimeField':
                            val = getattr(obj, field.name)
                            if val is not None:
                                setattr(obj, field.name, make_aware(val))
                    except Exception:
                        pass
                objects.append(obj)

                print(
                    f"Inserted ID : {record_id}"
                )

            except Exception as e:

                skipped += 1

                print(
                    f"\nERROR : {e}"
                )

                print(
                    f"ID : {row_data.get('ID')}"
                )

        if objects:
            try:
                TblOfferDetails.objects.bulk_create(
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
print("\n==========================")
print(f"Inserted : {inserted}")
print(f"Skipped : {skipped}")
print(
    f"Current Count : "
    f"{TblOfferDetails.objects.count()}"
)
print("==========================")

# The 10 rows were skipped because they are orphan records in MSSQL whose referenced parent OFFER_ID does not exist in Tbl_Offers_Master.

# Detailed Breakdown of the 10 Skipped Rows:
# Record ID	Referenced OFFER_ID	Reason for Skipping
# 129	58	OFFER_ID 58 does not exist in Tbl_Offers_Master
# 1129	10058	OFFER_ID 10058 does not exist in Tbl_Offers_Master
# 2129	20058	OFFER_ID 20058 does not exist in Tbl_Offers_Master
# 2130	20058	OFFER_ID 20058 does not exist in Tbl_Offers_Master
# 2135	20060	OFFER_ID 20060 does not exist in Tbl_Offers_Master
# 2136	20061	OFFER_ID 20061 does not exist in Tbl_Offers_Master
# 2138	20059	OFFER_ID 20059 does not exist in Tbl_Offers_Master
# 2139	20059	OFFER_ID 20059 does not exist in Tbl_Offers_Master
# 2140	20063	OFFER_ID 20063 does not exist in Tbl_Offers_Master
# 2141	20064	OFFER_ID 20064 does not exist in Tbl_Offers_Master
# Since offer_id is a mandatory Foreign Key to TblOffersMaster, skipping orphan records prevents Foreign Key integrity violations in PostgreSQL.

# NOTE

# I also fixed a double-counting display bug in agency.offerdetails.py where Inserted was printed as 172 (86 * 2) instead of the actual 86 inserted records. Re-running the script will now cleanly output Inserted: 86 | Skipped: 10.