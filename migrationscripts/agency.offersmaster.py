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


from django.contrib.auth import get_user_model

from agencyapp.models import TblOffersMaster

from configapp.models import (
    TblMasterCompanydetails,
    TblMasterCompanycontacts,
    TblPaymentTerms
)

User = get_user_model()


# ---------------------------------
# Cache Foreign Keys
# ---------------------------------
user_cache = User.objects.in_bulk()
tblmastercompanycontacts_cache = TblMasterCompanycontacts.objects.in_bulk()
tblmastercompanydetails_cache = TblMasterCompanydetails.objects.in_bulk()
tblpaymentterms_cache = TblPaymentTerms.objects.in_bulk()
existing_ids = set(TblOffersMaster.objects.values_list('id', flat=True))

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
count_cursor.execute("""SELECT COUNT(*) FROM Tbl_Offers_Master
WHERE AGENCY_TRADING IN (0,1)
""")
total_records = count_cursor.fetchone()[0]
count_cursor.close()

cursor.execute("""
SELECT *
FROM Tbl_Offers_Master
WHERE AGENCY_TRADING IN (0,1)
ORDER BY OFFER_ID
""")

columns = [col[0] for col in cursor.description]

rows = []

print(f"\nTotal MSSQL Rows : {total_records}")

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

                offer_id = int(row_data["OFFER_ID"])

                if offer_id in existing_ids:

                    print(f"Already Exists : {offer_id}")

                    skipped += 1
                    continue

                data = {
                    "id": offer_id
                }

                # ====================================
                # Dynamic Fields
                # ====================================

                skip_fields = [
                    "id",
                    "com_id",
                    "cust_id",
                    "payment_terms",
                    "contact_person",
                    "created_by",
                    "last_updated_by",
                    "deleted_by",
                ]

                for field in TblOffersMaster._meta.fields:

                    if field.name in skip_fields:
                        continue

                    if field.column in row_data:
                        data[field.name] = row_data[field.column]
                    else:
                        if field.name == "payment":
                            data["payment"] = None
                        elif field.name == "deleted":
                            data["deleted"] = False

                # ====================================
                # Supplier Company
                # ====================================

                supplier = None

                if row_data.get("COM_ID"):

                    try:

                        supplier = tblmastercompanydetails_cache.get(int(row_data["COM_ID"]))

                    except (AttributeError, KeyError):

                        print(
                            f"Supplier Not Found : "
                            f"{row_data['COM_ID']}"
                        )

                    except TblMasterCompanydetails.MultipleObjectsReturned:

                        print(
                            f"Multiple Suppliers Found : "
                            f"{row_data['COM_ID']}"
                        )

                data["com_id"] = supplier

                # ====================================
                # Customer Company
                # ====================================

                customer = None

                if row_data.get("CUST_ID"):

                    try:

                        customer = tblmastercompanydetails_cache.get(int(row_data["CUST_ID"]))

                    except (AttributeError, KeyError):

                        print(
                            f"Customer Not Found : "
                            f"{row_data['CUST_ID']}"
                        )

                    except TblMasterCompanydetails.MultipleObjectsReturned:

                        print(
                            f"Multiple Customers Found : "
                            f"{row_data['CUST_ID']}"
                        )

                data["cust_id"] = customer

                # ====================================
                # Payment Terms
                # ====================================

                payment_term = None

                if row_data.get("PaymentTerms"):

                    try:

                        payment_term = tblpaymentterms_cache.get(int(row_data["PaymentTerms"]))

                    except (AttributeError, KeyError):

                        print(
                            f"Payment Term Not Found : "
                            f"{row_data['PaymentTerms']}"
                        )

                    except TblPaymentTerms.MultipleObjectsReturned:

                        print(
                            f"Multiple Payment Terms Found : "
                            f"{row_data['PaymentTerms']}"
                        )

                data["payment_terms"] = payment_term

                # ====================================
                # Contact Person
                # ====================================

                contact = None

                if row_data.get("CONTACT_PERSON"):

                    try:

                        contact = tblmastercompanycontacts_cache.get(int(row_data["CONTACT_PERSON"]))

                    except (AttributeError, KeyError):

                        print(
                            f"Contact Not Found : "
                            f"{row_data['CONTACT_PERSON']}"
                        )

                    except TblMasterCompanycontacts.MultipleObjectsReturned:

                        print(
                            f"Multiple Contacts Found : "
                            f"{row_data['CONTACT_PERSON']}"
                        )

                data["contact_person"] = contact

                # ====================================
                # Audit Users
                # ====================================

                if row_data.get("CREATED_BY"):

                    try:

                        data["created_by"] = user_cache.get(int(row_data["CREATED_BY"]))

                    except (
                        User.DoesNotExist,
                        User.MultipleObjectsReturned
                    ):

                        data["created_by"] = None

                if row_data.get("LAST_UPDATED_BY"):

                    try:

                        data["last_updated_by"] = user_cache.get(int(row_data["LAST_UPDATED_BY"]))

                    except (
                        User.DoesNotExist,
                        User.MultipleObjectsReturned
                    ):

                        data["last_updated_by"] = None

                if row_data.get("DELETED_BY"):

                    try:

                        data["deleted_by"] = user_cache.get(int(row_data["DELETED_BY"]))

                    except (
                        User.DoesNotExist,
                        User.MultipleObjectsReturned
                    ):

                        data["deleted_by"] = None

                # ====================================
                # Insert
                # ====================================

                obj = TblOffersMaster(**data)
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
                    f"Inserted OFFER_ID : {offer_id}"
                )

            except Exception as e:

                skipped += 1

                print(f"\nERROR : {e}")
                print(
                    f"OFFER_ID : "
                    f"{row_data.get('OFFER_ID')}"
                )

        if objects:
            try:
                TblOffersMaster.objects.bulk_create(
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
    f"{TblOffersMaster.objects.count()}"
)
print("==========================")

#####Remarks: Filtering the records based on AGENCY_TRADING IN (0,1) in the table. 