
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
    TblOrderDetails,
    TblMasterOrder
)

from configapp.models import (
    TblProductCategory,
    TblProductMaster
)


# ---------------------------------
# Cache Foreign Keys
# ---------------------------------
tblmasterorder_cache = TblMasterOrder.objects.in_bulk()
tblproductmaster_cache = TblProductMaster.objects.in_bulk()
tblproductcategory_cache = TblProductCategory.objects.in_bulk()
existing_ids = set(TblOrderDetails.objects.values_list('id', flat=True))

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

# ==========================================
# AGENCY RECORDS ONLY
# ==========================================


count_cursor = conn.cursor()
count_cursor.execute("""SELECT COUNT(*) FROM Tbl_Order_Details
WHERE AGEN_TRAD_PO = '1'
""")
total_records = count_cursor.fetchone()[0]
count_cursor.close()

cursor.execute("""
SELECT *
FROM Tbl_Order_Details
WHERE AGEN_TRAD_PO = '1'
ORDER BY ORDER_ID
""")

columns = [column[0] for column in cursor.description]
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

                # ==========================================
                # SAFETY CHECK
                # ==========================================

                agen_trad_po = str(
                    row_data.get("AGEN_TRAD_PO", "")
                ).strip()

                if agen_trad_po != "1":

                    skipped += 1
                    continue

                order_id = int(row_data["ORDER_ID"])

                if order_id in existing_ids:

                    print(
                        f"Already Exists : {order_id}"
                    )

                    skipped += 1
                    continue

                # ==========================================
                # ORDER HEADER
                # ==========================================

                order_obj = None

                order_ref = row_data.get(
                    "AGEN_TRAD_PO_ID"
                )

                if order_ref not in [None, ""]:

                    order_obj = tblmasterorder_cache.get(int(order_ref))


                    if order_obj is None:
                        print(
                            f"Order Not Found : {order_ref}"
                        )

                # ==========================================
                # PRODUCT GROUP
                # ==========================================

                category_obj = None

                category_id = row_data.get(
                    "CATEGORY_ID"
                )

                if category_id not in [None, ""]:

                    category_obj = tblproductcategory_cache.get(int(category_id))


                    if category_obj is None:
                        print(
                            f"Category Not Found : {category_id}"
                        )

                # ==========================================
                # PRODUCT
                # ==========================================

                product_obj = None

                product_id = row_data.get(
                    "PRODUCT_ID"
                )

                if product_id not in [None, ""]:

                    product_obj = tblproductmaster_cache.get(int(product_id))


                    if product_obj is None:
                        print(
                            f"Product Not Found : {product_id}"
                        )

                # ==========================================
                # INSERT
                # ==========================================

                obj = TblOrderDetails(

                    id=order_id,

                    agen_trad_po=agen_trad_po,

                    agen_trad_po_id=order_obj,

                    category_id=category_obj,

                    product_id=product_obj,

                    uom=row_data.get(
                        "UOM"
                    ),

                    quantity=row_data.get(
                        "QUANTITY"
                    ),

                    pending_quantity=row_data.get(
                        "PENDING_QUANTITY"
                    ),

                    ship_issued_quantity=row_data.get(
                        "SHIP_ISSUED_QUANTITY"
                    ),

                    return_quantity=row_data.get(
                        "RETURN_QUANTITY"
                    ),

                    close_quantity=row_data.get(
                        "Close_Quantity"
                    ),

                    currency_id=row_data.get(
                        "CURRENCY_ID"
                    ),

                    price=row_data.get(
                        "PRICE"
                    ),

                    selling_price=row_data.get(
                        "Selling_Price"
                    ),

                    packing=row_data.get(
                        "PACKING"
                    ),

                    supplieroffer_id=row_data.get(
                        "SUPPLIEROFFER_ID"
                    ),

                    is_supplieroffer=row_data.get(
                        "IS_SUPPLIEROFFER"
                    ),

                    customeroffer_id=row_data.get(
                        "CUSTOMEROFFER_ID"
                    ),

                    is_customeroffer=row_data.get(
                        "IS_CUSTOMEROFFER"
                    ),

                    order_description=row_data.get(
                        "OrderDescription"
                    ),

                    customer_des=row_data.get(
                        "CustomerDes"
                    ),

                    design_detail=row_data.get(
                        "DesignDetail"
                    ),

                    discount_per=row_data.get(
                        "DiscountPer"
                    ),

                    pc_catalogue_code=row_data.get(
                        "PC_CatalogueCode"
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
                    f"Inserted ORDER_ID : {order_id}"
                )

            except Exception as e:

                skipped += 1

                print(
                    f"\nERROR : {e}"
                )

                print(
                    f"ORDER_ID : "
                    f"{row_data.get('ORDER_ID')}"
                )

        if objects:
            try:
                TblOrderDetails.objects.bulk_create(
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
    f"{TblOrderDetails.objects.count()}"
)

print("==========================")


##Remarks: Filtering the records based on AGEN_TRAD_PO=1 in the table. 