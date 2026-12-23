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
    TblShipmentHeader
)

from configapp.models import (
    TblMasterCompanydetails,
    TblForwarderTrackContainer,
)

User = get_user_model()


# ---------------------------------
# Cache Foreign Keys
# ---------------------------------
user_cache = User.objects.in_bulk()
tblmastercompanydetails_cache = TblMasterCompanydetails.objects.in_bulk()
existing_shipments_map = TblShipmentHeader.objects.in_bulk()
existing_ids = set(existing_shipments_map.keys())

forwarders_all = list(TblForwarderTrackContainer.objects.filter(Q_del := True) if False else TblForwarderTrackContainer.objects.all())
forwarder_by_id = {f.id: f for f in forwarders_all}
forwarder_by_code = {
    (f.forwarder_code or "").strip().lower(): f
    for f in forwarders_all if (f.forwarder_code or "").strip()
}
forwarder_by_name_sorted = sorted(
    [
        ((f.forwarder_name or "").strip().lower(), f)
        for f in forwarders_all if (f.forwarder_name or "").strip()
    ],
    key=lambda x: len(x[0]),
    reverse=True,
)


def resolve_forwarder(*raw_candidates):
    """
    Resolve a TblForwarderTrackContainer instance from ID, forwarder_code,
    or substring match against forwarder_name (longest-first, e.g. 'MSC ROSA' -> MSC).
    """
    for raw in raw_candidates:
        if raw in (None, "", 0, "0"):
            continue
        s = str(raw).strip()
        if not s:
            continue
        # 1. Exact ID
        if s.isdigit():
            f = forwarder_by_id.get(int(s))
            if f:
                return f
        s_low = s.lower()
        # 2. Exact code
        if s_low in forwarder_by_code:
            return forwarder_by_code[s_low]
        # 3. Exact or longest-first substring match on name/code
        for name_low, f in forwarder_by_name_sorted:
            if name_low == s_low or name_low in s_low or s_low in name_low:
                return f
        for code_low, f in forwarder_by_code.items():
            if code_low and code_low in s_low:
                return f
    return None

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
count_cursor.execute("""SELECT COUNT(*) FROM Tbl_Shipment_Header
WHERE S_Type = 1
""")
total_records = count_cursor.fetchone()[0]
count_cursor.close()

cursor.execute("""
SELECT *
FROM Tbl_Shipment_Header
WHERE S_Type = 1
ORDER BY S_ID
""")

columns = [column[0] for column in cursor.description]

rows = []

print(f"\nTotal MSSQL Rows : {total_records}")

inserted = 0
skipped = 0

updated_existing = 0
to_update_existing = []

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

                shipment_id = int(
                    row_data["S_ID"]
                )

                mv_fk = resolve_forwarder(
                    row_data.get("S_MotherVesselID"),
                    row_data.get("S_MotherVessel"),
                    row_data.get("S_FleederVessel"),
                )
                fwd_fk = resolve_forwarder(
                    row_data.get("S_Forwarder"),
                    row_data.get("S_MotherVessel"),
                ) or mv_fk
                auto_url = (
                    (fwd_fk.tracking_url if fwd_fk and fwd_fk.tracking_url else None)
                    or (mv_fk.tracking_url if mv_fk and mv_fk.tracking_url else None)
                )

                if shipment_id in existing_ids:
                    existing_obj = existing_shipments_map.get(shipment_id)
                    if existing_obj:
                        changed = False
                        if not existing_obj.s_mother_vessel_id_id and mv_fk:
                            existing_obj.s_mother_vessel_id = mv_fk
                            changed = True
                        if not existing_obj.forwarder_id and fwd_fk:
                            existing_obj.forwarder = fwd_fk
                            changed = True
                        if not (existing_obj.forwarder_url or "").strip() and auto_url:
                            existing_obj.forwarder_url = auto_url
                            changed = True
                        if changed:
                            to_update_existing.append(existing_obj)
                    skipped += 1
                    continue

                data = {
                    "id": shipment_id
                }

                # =====================================
                # Dynamic Fields
                # =====================================

                skip_fields = [
                    "id",
                    "s_cust_sup",
                    "s_supplier_id",
                    "s_sales_person",
                    "created_by",
                    "last_updated_by",
                    "deleted_by",
                    "forwarder",
                    "s_mother_vessel_id",
                ]

                for field in TblShipmentHeader._meta.fields:

                    if field.name in skip_fields:
                        continue

                    if field.column in row_data:
                        data[field.name] = row_data[field.column]
                    else:
                        if field.name == "deleted":
                            data["deleted"] = False

                data["s_mother_vessel_id"] = mv_fk
                data["forwarder"] = fwd_fk
                if not (data.get("forwarder_url") or "").strip() and auto_url:
                    data["forwarder_url"] = auto_url

                # =====================================
                # Customer
                # =====================================

                customer = None

                if row_data.get("S_CustSup") not in [
                    None, "", 0, "0"
                ]:

                    try:

                        customer = (
                            tblmastercompanydetails_cache.get(int(
                                    row_data["S_CustSup"]))
                            )

                    except (AttributeError, KeyError):

                        print(
                            f"Customer Not Found : "
                            f"{row_data['S_CustSup']}"
                        )

                data["s_cust_sup"] = customer

                # =====================================
                # Supplier
                # =====================================

                supplier = None

                if row_data.get("S_SupplierID") not in [
                    None, "", 0, "0"
                ]:

                    try:

                        supplier = (
                            tblmastercompanydetails_cache.get(int(
                                    row_data["S_SupplierID"]))
                            )

                    except (AttributeError, KeyError):

                        print(
                            f"Supplier Not Found : "
                            f"{row_data['S_SupplierID']}"
                        )

                data["s_supplier_id"] = supplier

                # =====================================
                # Sales Person
                # =====================================

                sales_person = None

                if row_data.get("S_SalesPerson") not in [
                    None, "", 0, "0"
                ]:

                    try:

                        sales_person = (
                            user_cache.get(int(
                                    row_data["S_SalesPerson"]))
                            )

                    except (AttributeError, KeyError):

                        print(
                            f"Sales Person Not Found : "
                            f"{row_data['S_SalesPerson']}"
                        )

                data["s_sales_person"] = sales_person

                # =====================================
                # Created By
                # =====================================

                created_by = None

                if row_data.get("CREATED_BY") not in [
                    None, "", 0, "0"
                ]:

                    try:

                        created_by = (
                            user_cache.get(int(
                                    row_data["CREATED_BY"]))
                            )

                    except (AttributeError, KeyError):

                        pass

                data["created_by"] = created_by

                # =====================================
                # Updated By
                # =====================================

                updated_by = None

                if row_data.get("LAST_UPDATED_BY") not in [
                    None, "", 0, "0"
                ]:

                    try:

                        updated_by = (
                            user_cache.get(int(
                                    row_data["LAST_UPDATED_BY"]))
                            )

                    except (AttributeError, KeyError):

                        pass

                data["last_updated_by"] = updated_by

                # =====================================
                # Deleted By
                # =====================================

                deleted_by = None

                if row_data.get("DELETED_BY") not in [
                    None, "", 0, "0"
                ]:

                    try:

                        deleted_by = (
                            user_cache.get(int(
                                    row_data["DELETED_BY"]))
                            )

                    except (AttributeError, KeyError):

                        pass

                data["deleted_by"] = deleted_by

                # =====================================
                # Insert
                # =====================================

                obj = TblShipmentHeader(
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
                    f"Inserted S_ID : "
                    f"{shipment_id}"
                )

            except Exception as e:

                skipped += 1

                print(
                    f"\nERROR : {e}"
                )

                print(
                    f"S_ID : "
                    f"{row_data.get('S_ID')}"
                )

        if objects:
            try:
                TblShipmentHeader.objects.bulk_create(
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

    if to_update_existing:
        TblShipmentHeader.objects.bulk_update(
            to_update_existing,
            ["s_mother_vessel_id", "forwarder", "forwarder_url"],
            batch_size=BATCH_SIZE,
        )
        updated_existing = len(to_update_existing)
print("\n==========================")
print(f"Inserted : {inserted}")
print(f"Backfilled Existing : {updated_existing}")
print(f"Skipped : {skipped}")
print(
    f"Current Count : "
    f"{TblShipmentHeader.objects.count()}"
)
print("==========================")

####Remarks: Filtering the records based on S_Type=1 in the table. 