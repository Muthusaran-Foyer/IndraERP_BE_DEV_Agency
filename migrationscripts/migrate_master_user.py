

import os
import sys
import django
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

from django.contrib.auth import get_user_model

User = get_user_model()

# ============================================
# MSSQL CONNECTION
# ============================================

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

cursor.execute("""
SELECT *
FROM Tbl_Master_User
ORDER BY USER_ID
""")

columns = [col[0] for col in cursor.description]

rows = cursor.fetchall()

print(f"\nTotal MSSQL Records : {len(rows)}")

inserted = 0
skipped = 0
objects = []

# ============================================
# MSSQL COLUMN -> DJANGO FIELD
# ============================================

field_mapping = {

    "USER_CODE": "user_code",
    "DISPLAY_NAME": "display_name",

    "USER_STREET": "user_street",
    "USER_CITY": "user_city",
    "USER_STATE": "user_state",
    "USER_ZIP": "user_zip",
    "USER_COUNTRY": "user_country",

    "USER_PHONE": "user_phone",
    "USER_MOBILE": "user_mobile",
    "USER_FAX": "user_fax",

    "USER_REMARKS": "user_remarks",

    "MAC_ADDRESS": "mac_address",
    "MAC_AUTHENTICATION": "mac_authentication",
    "MACHINE_NAME": "machine_name",
    "IPADDRESS": "ipaddress",

    "SALESPERSON": "salesperson",

    "COM_KEY": "com_key",

    "User_Module": "user_module",

    "CREATED_BY": "created_by",
    "CREATED_DATE": "created_date",

    "LAST_UPDATED_BY": "last_updated_by",
    "LAST_UPDATED_DATE": "last_updated_date",

    "DELETED_BY": "deleted_by",
    "DELETED_DATE": "deleted_date",

    "DELETED": "deleted",
}

for row in rows:

    row_data = dict(zip(columns, row))

    try:

        user_id = int(row_data["USER_ID"])

        if User.objects.filter(id=user_id).exists():

            print(f"Already Exists : {user_id}")

            skipped += 1
            continue

        user = User()

        # =====================================
        # PRIMARY KEY
        # =====================================

        user.id = user_id

        # =====================================
        # DJANGO AUTH FIELDS
        # =====================================

        username = str(
            row_data.get("USER_NAME") or ""
        ).strip()

        if not username:

            username = f"user_{user_id}"

        user.username = username[:150]

        display_name = str(
            row_data.get("DISPLAY_NAME") or ""
        ).strip()

        user.first_name = display_name[:150]

        if hasattr(user, "email"):

            user.email = (
                row_data.get("USER_EMAIL") or ""
            )

        password = row_data.get("USER_PASSWORD")

        if password:

            user.password = str(password)

        else:

            user.set_unusable_password()

        user.is_active = True
        user.is_staff = True
        user.is_superuser = False

        # =====================================
        # DYNAMIC FIELD MAPPING
        # =====================================

        for mssql_column, django_field in field_mapping.items():

            if hasattr(user, django_field):

                value = row_data.get(mssql_column)

                if value is not None:

                    setattr(
                        user,
                        django_field,
                        value
                    )

        # =====================================
        # OPTIONAL ROLE MAPPING
        # =====================================

        if hasattr(user, "organization_id"):

            user.organization_id = 1

        # =====================================
        # BULK OBJECT LIST
        # =====================================

        objects.append(user)

    except Exception as e:
        skipped += 1
        print(f"\nERROR : {e}, USER_ID : {row_data.get('USER_ID')}")

inserted = 0
if objects:
    try:
        User.objects.bulk_create(objects, batch_size=1000, ignore_conflicts=True)
        inserted = len(objects)
    except Exception as e:
        print("\nBulk Create ERROR:", e)

print("\n==============================")
print(f"Inserted : {inserted}")
print(f"Skipped  : {skipped}")
print(f"Current Count : {User.objects.count()}")
print("==============================")