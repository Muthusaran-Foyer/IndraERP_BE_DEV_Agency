import os
import sys
import django

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'core.settings')
django.setup()

from django.db import connection
from configapp.models import TblMasterCompanydetails

models_to_check = [TblMasterCompanydetails]

with connection.cursor() as cursor:
    for model in models_to_check:
        table_name = model._meta.db_table
        # Get existing columns in Postgres
        cursor.execute("""
            SELECT column_name 
            FROM information_schema.columns 
            WHERE table_name = %s
        """, [table_name])
        existing_cols = {row[0].lower() for row in cursor.fetchall()}

        for field in model._meta.fields:
            col_name = field.column
            if col_name.lower() not in existing_cols:
                # Add column dynamically
                db_type = field.db_type(connection)
                if db_type:
                    sql = f'ALTER TABLE "{table_name}" ADD COLUMN IF NOT EXISTS "{col_name}" {db_type} NULL;'
                    print(f"Adding missing column: {table_name}.{col_name} ({db_type})")
                    cursor.execute(sql)

print("Column sync completed!")
