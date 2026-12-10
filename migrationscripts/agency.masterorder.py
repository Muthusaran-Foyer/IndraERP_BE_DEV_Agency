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

from agencyapp.models import (
    TblMasterOrder,
    TblQuotationheader
)

from configapp.models import (
    TblMasterCompanydetails,
    TblPaymentTerms,
    TblProductcatalogMaster
)

User = get_user_model()


# ---------------------------------
# Cache Foreign Keys
# ---------------------------------
user_cache = User.objects.in_bulk()
tblmastercompanydetails_cache = TblMasterCompanydetails.objects.in_bulk()
tblpaymentterms_cache = TblPaymentTerms.objects.in_bulk()
tblproductcatalogmaster_cache = {
    c.pc_catalogue_code.strip(): c
    for c in TblProductcatalogMaster.objects.all()
    if c.pc_catalogue_code
}
tblquotationheader_cache = TblQuotationheader.objects.in_bulk()
existing_ids = set(TblMasterOrder.objects.values_list('id', flat=True))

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
count_cursor.execute("""SELECT COUNT(*) FROM Tbl_Master_Order
WHERE SO_OrderType = 1
""")
total_records = count_cursor.fetchone()[0]
count_cursor.close()

cursor.execute("""
SELECT *
FROM Tbl_Master_Order
WHERE SO_OrderType = 1
ORDER BY SO_ID
""")

columns = [col[0] for col in cursor.description]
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

                so_id = int(row_data["SO_ID"])

                if so_id in existing_ids:

                    print(f"Already Exists : {so_id}")

                    skipped += 1
                    continue

                data = {
                    "id": so_id
                }

                # ==================================
                # NORMAL FIELDS
                # ==================================

                skip_fields = [
                    "id",
                    "so_sales_person_id",
                    "so_cutomer_id",
                    "so_supplier_id",
                    "so_cus_payment_term_id",
                    "so_quotation_id",
                    "q_catalog_id",
                    "created_by",
                    "last_updated_by",
                    "deleted_by",
                ]

                for field in TblMasterOrder._meta.fields:

                    if field.name in skip_fields:
                        continue

                    db_column = field.column

                    if db_column in row_data:

                        data[field.name] = row_data[db_column]

                    else:

                        if field.name == "amendment_no":
                            data["amendment_no"] = 0
                        elif field.name == "is_amended":
                            data["is_amended"] = False
                        elif field.name == "amendment_reason":
                            data["amendment_reason"] = None
                        elif field.name == "deleted":
                            data["deleted"] = False
                        elif field.name == "approvalflow":
                            data["approvalflow"] = False
                        elif field.name == "approvalstatus":
                            data["approvalstatus"] = None

                # ==================================
                # SALES PERSON
                # ==================================

                sales_person = None

                sales_person_id = row_data.get(
                    "SO_SalesPersonID"
                )

                if sales_person_id not in [None, ""]:

                    try:

                        sales_person = user_cache.get(int(sales_person_id))

                    except (AttributeError, KeyError):

                        print(
                            f"Sales Person Not Found : "
                            f"{sales_person_id}"
                        )

                data["so_sales_person_id"] = sales_person

                # ==================================
                # CUSTOMER
                # ==================================

                customer = None

                customer_id = row_data.get(
                    "SO_CutomerID"
                )

                if customer_id not in [None, ""]:

                    try:

                        customer = (
                            tblmastercompanydetails_cache.get(int(customer_id))
                        )

                    except (AttributeError, KeyError):

                        print(
                            f"Customer Not Found : "
                            f"{customer_id}"
                        )

                data["so_cutomer_id"] = customer

                # ==================================
                # SUPPLIER
                # ==================================

                supplier = None

                supplier_id = row_data.get(
                    "SO_SupplierID"
                )

                if supplier_id not in [None, ""]:

                    try:

                        supplier = (
                            tblmastercompanydetails_cache.get(int(supplier_id))
                        )

                    except (AttributeError, KeyError):

                        print(
                            f"Supplier Not Found : "
                            f"{supplier_id}"
                        )

                data["so_supplier_id"] = supplier

                # ==================================
                # PAYMENT TERM
                # ==================================

                payment_term = None

                payment_term_id = row_data.get(
                    "SO_CusPaymentTermID"
                )

                if payment_term_id not in [None, ""]:

                    try:

                        payment_term = (
                            tblpaymentterms_cache.get(int(payment_term_id))
                        )

                    except (AttributeError, KeyError):

                        print(
                            f"Payment Term Not Found : "
                            f"{payment_term_id}"
                        )

                data["so_cus_payment_term_id"] = payment_term

                # ==================================
                # QUOTATION
                # ==================================

                quotation = None

                quotation_id = row_data.get(
                    "SO_QuotationID"
                )

                if quotation_id not in [None, ""]:

                    try:

                        quotation = (
                            tblquotationheader_cache.get(int(quotation_id))
                        )

                    except (AttributeError, KeyError):

                        print(
                            f"Quotation Not Found : "
                            f"{quotation_id}"
                        )

                data["so_quotation_id"] = quotation

                # ==================================
                # CATALOG
                # MSSQL stores values like:
                # PCL0010007
                # PCL0020018
                # ==================================

                catalog = None

                catalog_value = row_data.get(
                    "Q_CatalogId"
                )

                if catalog_value not in [None, ""]:

                    try:

                        catalog = tblproductcatalogmaster_cache.get(
                            str(catalog_value).strip()
                        )

                    except (AttributeError, KeyError):

                        print(
                            f"Catalog Not Found : "
                            f"{catalog_value}"
                        )

                data["q_catalog_id"] = catalog

                # ==================================
                # CREATED BY
                # ==================================

                created_by = row_data.get(
                    "CREATED_BY"
                )

                if created_by not in [None, ""]:

                    try:

                        data["created_by"] = (
                            user_cache.get(int(created_by))
                        )

                    except (AttributeError, KeyError):

                        data["created_by"] = None

                # ==================================
                # UPDATED BY
                # ==================================

                updated_by = row_data.get(
                    "LAST_UPDATED_BY"
                )

                if updated_by not in [None, ""]:

                    try:

                        data["last_updated_by"] = (
                            user_cache.get(int(updated_by))
                        )

                    except (AttributeError, KeyError):

                        data["last_updated_by"] = None

                # ==================================
                # DELETED BY
                # ==================================

                deleted_by = row_data.get(
                    "DELETED_BY"
                )

                if deleted_by not in [None, ""]:

                    try:

                        data["deleted_by"] = (
                            user_cache.get(int(deleted_by))
                        )

                    except (AttributeError, KeyError):

                        data["deleted_by"] = None

                # ==================================
                # INSERT
                # ==================================

                obj = TblMasterOrder(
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
                    f"Inserted SO_ID : "
                    f"{so_id}"
                )

            except Exception as e:

                skipped += 1

                print("\n===================================")
                print(f"ERROR : {e}")
                print(f"SO_ID : {row_data.get('SO_ID')}")
                print(f"SO_Code : {row_data.get('SO_Code')}")
                print(
                    f"SO_QuotationID : "
                    f"{row_data.get('SO_QuotationID')}"
                )
                print(
                    f"Q_CatalogId : "
                    f"{row_data.get('Q_CatalogId')}"
                )
                print("===================================\n")

        if objects:
            try:
                TblMasterOrder.objects.bulk_create(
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
    f"{TblMasterOrder.objects.count()}"
)
print("==========================")


#Remarks: Filtering the SO_OrderType=1 records. 