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

from agencyapp.models import TblEnquiryheader

from configapp.models import (
    TblMasterCompanydetails,
    TblMasterCompanycontacts
)

User = get_user_model()


# ---------------------------------
# Cache Foreign Keys
# ---------------------------------
user_cache = User.objects.in_bulk()
tblmastercompanycontacts_cache = TblMasterCompanycontacts.objects.in_bulk()
tblmastercompanydetails_cache = TblMasterCompanydetails.objects.in_bulk()
existing_ids = set(TblEnquiryheader.objects.values_list('id', flat=True))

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
count_cursor.execute("""SELECT COUNT(*) FROM tbl_EnquiryHeader
WHERE E_Type = 1
""")
total_records = count_cursor.fetchone()[0]
count_cursor.close()

cursor.execute("""
SELECT *
FROM tbl_EnquiryHeader
WHERE E_Type = 1
ORDER BY E_ID
""")

columns = [column[0] for column in cursor.description]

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

                e_id = int(
                    row_data["E_ID"]
                )

                if e_id in existing_ids:

                    print(
                        f"Already Exists : {e_id}"
                    )

                    skipped += 1
                    continue

                # ==========================
                # Customer
                # ==========================

                customer = tblmastercompanydetails_cache.get(int(row_data["E_CustomerID"]))


                if customer is None:
                    print(
                        f"Customer Not Found : "
                        f"{row_data['E_CustomerID']} "
                        f"(E_ID={e_id})"
                    )

                    skipped += 1
                    continue

                # ==========================
                # Contact (Optional)
                # ==========================

                contact = None

                contact_id = row_data.get(
                    "E_ContactID"
                )

                if contact_id not in [
                    None,
                    "",
                    0,
                    "0"
                ]:

                    contact = tblmastercompanycontacts_cache.get(int(contact_id))


                    if contact is None:
                        print(
                            f"Contact Not Found : "
                            f"{contact_id} "
                            f"(E_ID={e_id})"
                        )

                # ==========================
                # Sales Person
                # ==========================

                sales_person = user_cache.get(int(row_data["E_SalesPerson"]))


                if sales_person is None:
                    print(
                        f"Sales Person Not Found : "
                        f"{row_data['E_SalesPerson']} "
                        f"(E_ID={e_id})"
                    )

                    skipped += 1
                    continue

                # ==========================
                # CREATED BY
                # ==========================

                created_by = None

                created_by_id = row_data.get(
                    "CREATED_BY"
                )

                if created_by_id not in [
                    None,
                    ""
                ]:

                    created_by = user_cache.get(int(created_by_id))

                # ==========================
                # UPDATED BY
                # ==========================

                updated_by = None

                updated_by_id = row_data.get(
                    "LAST_UPDATED_BY"
                )

                if updated_by_id not in [
                    None,
                    ""
                ]:

                    updated_by = user_cache.get(int(updated_by_id))

                # ==========================
                # DELETED BY
                # ==========================

                deleted_by = None

                deleted_by_id = row_data.get(
                    "DELETED_BY"
                )

                if deleted_by_id not in [
                    None,
                    ""
                ]:

                    deleted_by = user_cache.get(int(deleted_by_id))

                # ==========================
                # INSERT
                # ==========================

                obj = TblEnquiryheader(

                    id=e_id,

                    e_code=row_data.get(
                        "E_Code"
                    ),

                    e_date=row_data.get(
                        "E_Date"
                    ),

                    e_type=row_data.get(
                        "E_Type"
                    ),

                    e_customer_id=customer,

                    e_contact_id=contact,

                    e_sales_person=sales_person,

                    created_by=created_by,

                    created_date=row_data.get(
                        "CREATED_DATE"
                    ),

                    last_updated_by=updated_by,

                    last_updated_date=row_data.get(
                        "LAST_UPDATED_DATE"
                    ),

                    deleted_by=deleted_by,

                    deleted_date=row_data.get(
                        "DELETED_DATE"
                    ),

                    deleted=row_data.get(
                        "DELETED"
                    ),

                    com_key=row_data.get(
                        "COM_KEY"
                    ),
                    # Newly added fields
                    approvalflow=False,
                    approvalstatus=None,
                    is_rfq_generated=row_data.get("IS_RFQ_GENERATED", False),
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
                    f"Inserted E_ID : {e_id}"
                )

            except Exception as e:

                skipped += 1

                print(
                    f"\nERROR : {e}"
                )

                print(
                    f"E_ID : "
                    f"{row_data.get('E_ID')}"
                )

        if objects:
            try:
                TblEnquiryheader.objects.bulk_create(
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
    f"{TblEnquiryheader.objects.count()}"
)
print("==========================")


#Remarks = Filtering the E_Type=1 records alone. 