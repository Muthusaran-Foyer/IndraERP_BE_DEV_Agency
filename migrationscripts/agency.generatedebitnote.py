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
    TblGeneratedebitnote,
    TblShipmentHeader
)
from configapp.models import TblCurrencyMaster

User = get_user_model()


# ---------------------------------
# Cache Foreign Keys
# ---------------------------------
user_cache = User.objects.in_bulk()
tblshipmentheader_cache = TblShipmentHeader.objects.in_bulk()
tblcurrencymaster_cache = TblCurrencyMaster.objects.in_bulk()
euro_currency = TblCurrencyMaster.objects.filter(currency_code='EURO').first() or tblcurrencymaster_cache.get(3)
existing_ids = set(TblGeneratedebitnote.objects.values_list('id', flat=True))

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
count_cursor.execute("""SELECT COUNT(*) FROM Tbl_GenerateDebitNote
""")
total_records = count_cursor.fetchone()[0]
count_cursor.close()

cursor.execute("""
SELECT *
FROM Tbl_GenerateDebitNote
ORDER BY DN_ID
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

                dn_id = int(row_data["DN_ID"])

                if dn_id in existing_ids:

                    print(f"Already Exists : {dn_id}")

                    skipped += 1
                    continue

                data = {
                    "id": dn_id
                }

                # =====================================
                # Dynamic Fields
                # =====================================

                skip_fields = [
                    "id",
                    "dn_shipment_id",
                    "dn_currency",
                    "created_by",
                    "last_updated_by",
                    "deleted_by",
                ]

                for field in TblGeneratedebitnote._meta.fields:

                    if field.name in skip_fields:
                        continue

                    if field.column in row_data:
                        data[field.name] = row_data[field.column]

                # =====================================
                # Shipment FK
                # =====================================

                shipment = None

                if row_data.get("DN_ShipmentID"):

                    try:

                        shipment = tblshipmentheader_cache.get(int(row_data["DN_ShipmentID"]))

                    except (AttributeError, KeyError):

                        print(
                            f"Shipment Not Found : "
                            f"{row_data['DN_ShipmentID']}"
                        )

                    except TblShipmentHeader.MultipleObjectsReturned:

                        print(
                            f"Multiple Shipments Found : "
                            f"{row_data['DN_ShipmentID']}"
                        )

                data["dn_shipment_id"] = shipment

                # =====================================
                # Created By
                # =====================================

                if row_data.get("CREATED_BY"):

                    try:

                        data["created_by"] = user_cache.get(int(row_data["CREATED_BY"]))

                    except (
                        User.DoesNotExist,
                        User.MultipleObjectsReturned
                    ):

                        data["created_by"] = None

                # =====================================
                # Updated By
                # =====================================

                if row_data.get("LAST_UPDATED_BY"):

                    try:

                        data["last_updated_by"] = user_cache.get(int(row_data["LAST_UPDATED_BY"]))

                    except (
                        User.DoesNotExist,
                        User.MultipleObjectsReturned
                    ):

                        data["last_updated_by"] = None

                # =====================================
                # Deleted By
                # =====================================

                if row_data.get("DELETED_BY"):

                    try:

                        data["deleted_by"] = user_cache.get(int(row_data["DELETED_BY"]))

                    except (
                        User.DoesNotExist,
                        User.MultipleObjectsReturned
                    ):

                        data["deleted_by"] = None

                # =====================================
                # Currency
                # =====================================
                currency = None
                currency_val = row_data.get("DN_Currency") or row_data.get("dn_currency")
                if currency_val not in [None, "", 0, "0"]:
                    try:
                        currency = tblcurrencymaster_cache.get(int(currency_val))
                    except (ValueError, TypeError):
                        pass

                if currency is None:
                    currency = euro_currency

                data["dn_currency"] = currency.id if hasattr(currency, "id") else currency

                # =====================================
                # Insert
                # =====================================

                obj = TblGeneratedebitnote(**data)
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
                    f"Inserted DN_ID : {dn_id}"
                )

            except Exception as e:

                skipped += 1

                print(f"\nERROR : {e}")
                print(f"DN_ID : {row_data.get('DN_ID')}")

        if objects:
            try:
                TblGeneratedebitnote.objects.bulk_create(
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
    f"{TblGeneratedebitnote.objects.count()}"
)
print("==========================")