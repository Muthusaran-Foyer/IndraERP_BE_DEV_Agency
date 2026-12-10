import os
import re

MIGRATION_DIR = os.path.dirname(os.path.abspath(__file__))

all_files = os.listdir(MIGRATION_DIR)
py_files = [f for f in all_files if f.endswith(".py") and f not in ["run_migrations.py", "db_optimizer.py", "restore_and_sync_db.py"]]

TARGET_CONN = '''conn = pyodbc.connect(
    "DRIVER={ODBC Driver 18 for SQL Server};"
    "SERVER=38.242.253.231;"
    "DATABASE=EutoTextileLive;"
    "UID=sa;"
    "PWD=Foyer$2022;"
    "TrustServerCertificate=yes;"
    "Encrypt=no;"
    "MARS_Connection=Yes;"
)'''

modified_count = 0

for file in py_files:
    file_path = os.path.join(MIGRATION_DIR, file)
    with open(file_path, "r", encoding="utf-8") as f:
        content = f.read()
        
    original = content
    
    # Replace any pyodbc.connect call
    content = re.sub(
        r"conn\s*=\s*pyodbc\.connect\s*\([\s\S]*?\)",
        TARGET_CONN,
        content
    )
    
    if content != original:
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(content)
        modified_count += 1

print(f"Patched connection details in {modified_count} migration scripts.")
