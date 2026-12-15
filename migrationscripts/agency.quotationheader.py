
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
    TblQuotationheader,
    TblEnquiryheader
)

from configapp.models import (
    TblCurrencyMaster,
    TblMasterCompanydetails,
    TblPaymentTerms,
    TblProductcatalogMaster
)

User = get_user_model()


# ---------------------------------
# Cache Foreign Keys
# ---------------------------------
user_cache = User.objects.in_bulk()
tblenquiryheader_cache = TblEnquiryheader.objects.in_bulk()
tblmastercompanydetails_cache = TblMasterCompanydetails.objects.in_bulk()
tblpaymentterms_cache = TblPaymentTerms.objects.in_bulk()
tblproductcatalogmaster_cache = {
    c.pc_catalogue_code.strip(): c
    for c in TblProductcatalogMaster.objects.all()
    if c.pc_catalogue_code
}
currency_code_by_id = {
    c.id: c.currency_code
    for c in TblCurrencyMaster.objects.all()
    if c.currency_code
}


def resolve_currency_code(val):
    if val is None:
        return val
    raw = str(val).strip()
    if raw.isdigit():
        return currency_code_by_id.get(int(raw), raw)
    return raw
existing_ids = set(TblQuotationheader.objects.values_list('id', flat=True))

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
count_cursor.execute("""SELECT COUNT(*) FROM tbl_QuotationHeader
WHERE Q_Type = 1
""")
total_records = count_cursor.fetchone()[0]
count_cursor.close()

cursor.execute("""
SELECT *
FROM tbl_QuotationHeader
WHERE Q_Type = 1
ORDER BY Q_ID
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

                q_id = int(
                    row_data["Q_ID"]
                )

                if q_id in existing_ids:

                    print(
                        f"Already Exists : {q_id}"
                    )

                    skipped += 1
                    continue

                # ==================================
                # CUSTOMER
                # ==================================

                customer = None

                customer_id = row_data.get(
                    "Q_CustomerID"
                )

                if customer_id not in [None, ""]:

                    customer = tblmastercompanydetails_cache.get(int(customer_id))


                    if customer is None:
                        print(
                            f"Customer Not Found : "
                            f"{customer_id} "
                            f"(Q_ID={q_id})"
                        )

                        skipped += 1
                        continue

                # ==================================
                # PAYMENT TERMS
                # ==================================

                payment_term = None

                payment_id = row_data.get(
                    "Q_PaymentTerms"
                )

                if payment_id not in [None, ""]:

                    payment_term = tblpaymentterms_cache.get(int(payment_id))


                    if payment_term is None:
                        print(
                            f"Payment Term Not Found : "
                            f"{payment_id} "
                            f"(Q_ID={q_id})"
                        )

                        skipped += 1
                        continue

                # ==================================
                # SALES PERSON
                # ==================================

                sales_person = None

                sales_person_id = row_data.get(
                    "Q_Sales_Person"
                )

                if sales_person_id not in [None, ""]:

                    sales_person = user_cache.get(int(sales_person_id))


                    if sales_person is None:
                        print(
                            f"Sales Person Not Found : "
                            f"{sales_person_id} "
                            f"(Q_ID={q_id})"
                        )

                        skipped += 1
                        continue

                # ==================================
                # ENQUIRY
                # ==================================

                enquiry = None

                enquiry_id = row_data.get(
                    "Q_EnquiryID"
                )

                if enquiry_id not in [
                    None,
                    "",
                    0,
                    "0"
                ]:

                    enquiry = tblenquiryheader_cache.get(int(enquiry_id))


                    if enquiry is None:
                        print(
                            f"Enquiry Not Found : "
                            f"{enquiry_id} "
                            f"(Q_ID={q_id})"
                        )

                # ==================================
                # CATALOG
                # MSSQL Q_CatalogId =
                # Tbl_ProductCatalog_Master.PC_CatalogueCode
                # ==================================

                catalog = None

                catalog_value = row_data.get(
                    "Q_CatalogId"
                )

                if catalog_value not in [
                    None,
                    ""
                ]:

                    catalog_code = str(
                        catalog_value
                    ).strip()

                    catalog_queryset = (
                        TblProductcatalogMaster.objects.filter(
                            pc_catalogue_code=catalog_code
                        )
                    )

                    if catalog_queryset.exists():

                        catalog = catalog_queryset[0]

                    else:

                        print(
                            f"Catalog Not Found : "
                            f"{catalog_code} "
                            f"(Q_ID={q_id})"
                        )

                # ==================================
                # CREATED BY
                # ==================================

                created_by = None

                created_by_id = row_data.get(
                    "CREATED_BY"
                )

                if created_by_id not in [
                    None,
                    ""
                ]:

                    created_by = user_cache.get(int(created_by_id))

                # ==================================
                # UPDATED BY
                # ==================================

                updated_by = None

                updated_by_id = row_data.get(
                    "LAST_UPDATED_BY"
                )

                if updated_by_id not in [
                    None,
                    ""
                ]:

                    updated_by = user_cache.get(int(updated_by_id))

                # ==================================
                # DELETED BY
                # ==================================

                deleted_by = None

                deleted_by_id = row_data.get(
                    "DELETED_BY"
                )

                if deleted_by_id not in [
                    None,
                    ""
                ]:

                    deleted_by = user_cache.get(int(deleted_by_id))

                # ==================================
                # INSERT
                # ==================================

                obj = TblQuotationheader(

                    id=q_id,

                    q_code=row_data.get(
                        "Q_Code"
                    ),

                    q_type=row_data.get(
                        "Q_Type"
                    ),

                    q_date=row_data.get(
                        "Q_Date"
                    ),

                    q_customer_id=customer,

                    q_enquiry_id=enquiry,

                    q_currency_code=resolve_currency_code(
                        row_data.get("Q_CurrencyCode")
                    ),

                    q_payment_terms=payment_term,

                    q_delivery_terms=row_data.get(
                        "Q_DeliveryTerms"
                    ),

                    q_validity_days=row_data.get(
                        "Q_ValidityDays"
                    ),

                    q_freight_cost=row_data.get(
                        "Q_Freight_Cost"
                    ),

                    q_enclosures=row_data.get(
                        "Q_Enclosures"
                    ),

                    q_total_value=row_data.get(
                        "Q_TotalValue"
                    ),

                    q_sales_person=sales_person,

                    q_quotedescription=row_data.get(
                        "Q_Quotedescription"
                    ),

                    q_specialdescription=row_data.get(
                        "Q_specialdescription"
                    ),

                    q_lead_time=row_data.get(
                        "Q_LeadTime"
                    ),

                    q_approved_status=row_data.get(
                        "Q_ApprovedStatus"
                    ),

                    q_approver=row_data.get(
                        "Q_Approver"
                    ),

                    q_price_type=row_data.get(
                        "Q_PriceType"
                    ),

                    q_status=row_data.get(
                        "Q_Status"
                    ),

                    q_catalog_id=catalog,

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
                    )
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
                    f"Inserted Q_ID : {q_id}"
                )

            except Exception as e:

                skipped += 1

                print(
                    f"\nERROR : {e}"
                )

                print(
                    f"Q_ID : "
                    f"{row_data.get('Q_ID')}"
                )

        if objects:
            try:
                TblQuotationheader.objects.bulk_create(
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
    f"{TblQuotationheader.objects.count()}"
)
print("==========================")

#Remarks: [Q_CatalogId]- Replaced the foreignkey into primary key (Ex: PCL0020018- 20018)
##Filtering the Q_Type=1 records. MSSQL Q_CatalogId = Tbl_ProductCatalog_Master.PC_CatalogueCode