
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

os.environ.setdefault("DJANGO_SETTINGS_MODULE","core.settings")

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
    TblEnquirydetails,
    TblEnquiryheader
)

from configapp.models import (
    TblProductMaster
)


# ---------------------------------
# Cache Foreign Keys
# ---------------------------------
tblenquiryheader_cache = TblEnquiryheader.objects.in_bulk()
tblproductmaster_cache = TblProductMaster.objects.in_bulk()
existing_ids = set(TblEnquirydetails.objects.values_list('id', flat=True))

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
count_cursor.execute("""SELECT COUNT(*) FROM tbl_EnquiryDetails
""")
total_records = count_cursor.fetchone()[0]
count_cursor.close()

cursor.execute("""SELECT *FROM tbl_EnquiryDetails ORDER BY ED_ID""")

columns = [col[0] for col in cursor.description]

rows = []

print(
    "\nTotal MSSQL Rows :",
    total_records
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

                data = {}

                # ----------------------------------
                # Preserve MSSQL ED_ID
                # ----------------------------------

                data["id"] = int(
                    row_data["ED_ID"]
                )

                # ----------------------------------
                # Enquiry Header FK
                # ----------------------------------

                try:

                    enquiry = tblenquiryheader_cache.get(
                        int(row_data["ED_PID"])
                    )

                    if not enquiry:
                        print(
                            f"Enquiry Header Not Found : "
                            f"{row_data['ED_PID']}"
                        )
                        skipped += 1
                        continue

                    data["ed_pid"] = enquiry

                except (AttributeError, KeyError, TypeError, ValueError):

                    print(
                        f"Enquiry Header Not Found / Invalid : "
                        f"{row_data.get('ED_PID')}"
                    )

                    skipped += 1
                    continue

                # ----------------------------------
                # Product FK
                # ----------------------------------

                try:

                    product = tblproductmaster_cache.get(
                        int(row_data["ED_ProductID"])
                    )

                    if not product:
                        print(
                            f"Product Not Found : "
                            f"{row_data['ED_ProductID']}"
                        )
                        skipped += 1
                        continue

                    data["ed_product_id"] = product

                except (AttributeError, KeyError, TypeError, ValueError):

                    print(
                        f"Product Not Found / Invalid : "
                        f"{row_data.get('ED_ProductID')}"
                    )

                    skipped += 1
                    continue

                # ----------------------------------
                # Normal Fields
                # ----------------------------------

                data["ed_quantity"] = (
                    row_data["ED_Quantity"]
                )

                data["ed_description"] = (
                    row_data["ED_Description"]
                )

                obj = TblEnquirydetails(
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
                    f"Inserted ED_ID : "
                    f"{row_data['ED_ID']}"
                )

            except Exception as e:

                skipped += 1

                print(
                    "\nERROR :",
                    e
                )

                print(
                    "ROW :",
                    row_data
                )

        if objects:
            try:
                TblEnquirydetails.objects.bulk_create(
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
    "Inserted :",
    inserted
)
print(
    "Skipped :",
    skipped
)
print(
    "Current Count :",
    TblEnquirydetails.objects.count()
)
print("==========================")