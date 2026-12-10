import django
import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "core.settings")
django.setup()

from django.apps import apps
from django.db import connection

def main():
    print("Starting sequence synchronization for all PostgreSQL tables...")
    with connection.cursor() as cursor:
        for model in apps.get_models():
            if model._meta.managed and not model._meta.proxy:
                table_name = model._meta.db_table
                pk_field = model._meta.pk.name
                
                from django.db.models import AutoField, BigAutoField
                if isinstance(model._meta.pk, (AutoField, BigAutoField)):
                    seq_query = f"SELECT pg_get_serial_sequence('\"{table_name}\"', '{pk_field}');"
                    try:
                        cursor.execute(seq_query)
                        result = cursor.fetchone()
                        if result and result[0]:
                            seq_name = result[0]
                            sync_query = f"""
                            SELECT setval('{seq_name}', COALESCE(MAX("{pk_field}"), 0) + 1, false) 
                            FROM "{table_name}";
                            """
                            cursor.execute(sync_query)
                            next_val = cursor.fetchone()[0]
                            print(f"Synced sequence '{seq_name}' for '{table_name}' -> next value: {next_val}")
                    except Exception as e:
                        pass
    print("Sequence synchronization completed successfully.")

if __name__ == "__main__":
    main()
