

import os
import datetime
import sys
import django
from django.utils import timezone
from django.db import transaction
import pyodbc

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "core.settings")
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


from agencyapp.models import (
    TblQuotationheader,
    TblQuotationdetails
)

from configapp.models import TblProductMaster


# ---------------------------------
# Cache Foreign Keys
# ---------------------------------
tblproductmaster_cache = TblProductMaster.objects.in_bulk()
tblquotationheader_cache = TblQuotationheader.objects.in_bulk()
existing_ids = set(TblQuotationdetails.objects.values_list('id', flat=True))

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
count_cursor.execute("""SELECT COUNT(*) FROM tbl_QuotationDetails
""")
total_records = count_cursor.fetchone()[0]
count_cursor.close()

cursor.execute("""
SELECT *
FROM tbl_QuotationDetails
ORDER BY QD_ID
""")

columns = [column[0] for column in cursor.description]

rows = []

print(f"\nTotal MSSQL Records : {total_records}")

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

            try:

                qd_id = int(row_data["QD_ID"])

                if qd_id in existing_ids:
                    print(f"Already Exists : {qd_id}")
                    skipped += 1
                    continue

                # ======================================
                # Quotation Header
                # ======================================

                try:

                    quotation = tblquotationheader_cache.get(int(row_data["QD_PID"]))

                except (AttributeError, KeyError):

                    print(
                        f"Quotation Header Not Found : "
                        f"{row_data['QD_PID']}"
                    )

                    skipped += 1
                    continue

                except TblQuotationheader.MultipleObjectsReturned:

                    print(
                        f"Multiple Quotation Headers Found : "
                        f"{row_data['QD_PID']}"
                    )

                    skipped += 1
                    continue


                # ======================================
                # Product
                # ======================================

                try:

                    product = tblproductmaster_cache.get(int(row_data["QD_ProductID"]))

                except (AttributeError, KeyError):

                    print(
                        f"Product Not Found : "
                        f"{row_data['QD_ProductID']}"
                    )

                    skipped += 1
                    continue

                except TblProductMaster.MultipleObjectsReturned:

                    print(
                        f"Multiple Products Found : "
                        f"{row_data['QD_ProductID']}"
                    )

                    skipped += 1
                    continue

                obj = TblQuotationdetails(
                    id=qd_id,
                    qd_pid=quotation,
                    qd_product_id=product,
                    qd_uom=row_data.get("QD_UOM"),
                    qd_unit_price=row_data.get("QD_Unit_Price"),
                    qd_quantity=row_data.get("QD_Quantity"),
                    qd_amount=row_data.get("QD_Amount"),
                    qd_description=row_data.get("QD_Description"),
                    qd_catalog_price_type=row_data.get("QD_CatalogPriceType")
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
                    f"Inserted QD_ID : {qd_id}"
                )

            except Exception as e:

                skipped += 1

                print(
                    f"\nERROR : {e}"
                )

                print(
                    f"QD_ID : {row_data.get('QD_ID')}"
                )

        if objects:
            try:
                TblQuotationdetails.objects.bulk_create(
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
print(f"Current Count : {TblQuotationdetails.objects.count()}")
print("==========================")