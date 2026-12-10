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
    TblSchedule,
    TblMasterOrder,
    TblOrderDetails
)

from configapp.models import (
    TblProductMaster,
    TblStoremaster
)

User = get_user_model()


# ---------------------------------
# Cache Foreign Keys
# ---------------------------------
user_cache = User.objects.in_bulk()
tblmasterorder_cache = TblMasterOrder.objects.in_bulk()
tblorderdetails_cache = TblOrderDetails.objects.in_bulk()
tblproductmaster_cache = TblProductMaster.objects.in_bulk()
tblstoremaster_cache = TblStoremaster.objects.in_bulk()
existing_ids = set(TblSchedule.objects.values_list('id', flat=True))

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
count_cursor.execute("""SELECT COUNT(*) FROM Tbl_Schedule
WHERE SH_Type = 1
""")
total_records = count_cursor.fetchone()[0]
count_cursor.close()

cursor.execute("""
SELECT *
FROM Tbl_Schedule
WHERE SH_Type = 1
ORDER BY SH_ID
""")

columns = [col[0] for col in cursor.description]

rows = []

print(
    f"\nTotal MSSQL Records : {total_records}"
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

                sh_id = int(
                    row_data["SH_ID"]
                )

                if sh_id in existing_ids:

                    print(
                        f"Already Exists : {sh_id}"
                    )

                    skipped += 1
                    continue

                data = {
                    "id": sh_id
                }

                skip_fields = [
                    "id",
                    "sh_order_id",
                    "sh_order_detail_id",
                    "sh_product_id",
                    "sh_sales_person",
                    "sh_store_code",
                    "created_by",
                    "last_updated_by",
                    "deleted_by"
                ]

                for field in TblSchedule._meta.fields:

                    if field.name in skip_fields:
                        continue

                    if field.column in row_data:

                        data[field.name] = (
                            row_data[field.column]
                        )

                # =====================================
                # ORDER (Mandatory)
                # =====================================

                order_obj = None

                if row_data.get("SH_OrderID"):

                    try:

                        order_obj = (
                            tblmasterorder_cache.get(int(
                                    row_data["SH_OrderID"]))
                            )

                    except (AttributeError, KeyError):

                        print(
                            f"Order Not Found : "
                            f"{row_data['SH_OrderID']} "
                            f"(SH_ID={sh_id})"
                        )

                if not order_obj:

                    skipped += 1
                    continue

                data["sh_order_id"] = order_obj

                # =====================================
                # ORDER DETAIL
                # =====================================

                order_detail_obj = None

                if row_data.get(
                    "SH_OrderDetailID"
                ):

                    try:

                        order_detail_obj = (
                            tblorderdetails_cache.get(int(
                                    row_data[
                                        "SH_OrderDetailID"
                                    ]))
                            )

                    except (AttributeError, KeyError):

                        print(
                            f"Order Detail Not Found : "
                            f"{row_data['SH_OrderDetailID']} "
                            f"(SH_ID={sh_id})"
                        )

                data[
                    "sh_order_detail_id"
                ] = order_detail_obj

                # =====================================
                # PRODUCT
                # =====================================

                product_obj = None

                if row_data.get("SH_ProductID"):

                    try:

                        product_obj = (
                            tblproductmaster_cache.get(int(
                                    row_data[
                                        "SH_ProductID"
                                    ]))
                            )

                    except (AttributeError, KeyError):

                        print(
                            f"Product Not Found : "
                            f"{row_data['SH_ProductID']} "
                            f"(SH_ID={sh_id})"
                        )

                data["sh_product_id"] = product_obj

                # =====================================
                # SALES PERSON
                # =====================================

                sales_person_obj = None

                if row_data.get(
                    "SH_SalesPerson"
                ):

                    try:

                        sales_person_obj = (
                            user_cache.get(int(
                                    row_data[
                                        "SH_SalesPerson"
                                    ]))
                            )

                    except (AttributeError, KeyError):

                        print(
                            f"Sales Person Not Found : "
                            f"{row_data['SH_SalesPerson']} "
                            f"(SH_ID={sh_id})"
                        )

                data[
                    "sh_sales_person"
                ] = sales_person_obj

                # =====================================
                # STORE
                # =====================================

                store_obj = None

                if row_data.get("SH_StoreCode"):

                    try:

                        store_obj = (
                            tblstoremaster_cache.get(int(
                                    row_data[
                                        "SH_StoreCode"
                                    ]))
                            )

                    except (AttributeError, KeyError):

                        print(
                            f"Store Not Found : "
                            f"{row_data['SH_StoreCode']} "
                            f"(SH_ID={sh_id})"
                        )

                data["sh_store_code"] = store_obj

                # =====================================
                # CREATED BY
                # =====================================

                if row_data.get("CREATED_BY"):

                    try:

                        data["created_by"] = (
                            user_cache.get(int(
                                    row_data[
                                        "CREATED_BY"
                                    ]))
                            )

                    except (AttributeError, KeyError):

                        pass

                # =====================================
                # UPDATED BY
                # =====================================

                if row_data.get(
                    "LAST_UPDATED_BY"
                ):

                    try:

                        data[
                            "last_updated_by"
                        ] = user_cache.get(int(
                                row_data[
                                    "LAST_UPDATED_BY"
                                ]))

                    except (AttributeError, KeyError):

                        pass

                # =====================================
                # DELETED BY
                # =====================================

                if row_data.get("DELETED_BY"):

                    try:

                        data["deleted_by"] = (
                            user_cache.get(int(
                                    row_data[
                                        "DELETED_BY"
                                    ]))
                            )

                    except (AttributeError, KeyError):

                        pass

                obj = TblSchedule(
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
                    f"Inserted SH_ID : {sh_id}"
                )

            except Exception as e:

                skipped += 1

                print(
                    f"\nERROR : {e}"
                )

                print(
                    f"SH_ID : "
                    f"{row_data.get('SH_ID')}"
                )

        if objects:
            try:
                TblSchedule.objects.bulk_create(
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
print(
    f"Inserted : {inserted}"
)
print(
    f"Skipped : {skipped}"
)
print(
    f"Current Count : "
    f"{TblSchedule.objects.count()}"
)
print("==========================")

###Remarks: Filtering the records based on SH_Type=1 in the table. 