"""
Standalone Data Migration Script
Migrates selected table data from source database (IndraERP) to target database (IndraERP_INT3).

Tables included:
1. auth_user
2. roles (role)
3. menus (menu)
4. role_permissions (rolepermission)
5. notifications (Notification)
6. notification_workflows (NotificationWorkflow)
7. notification_conditions (NotificationCondition)
8. notification_recipients (NotificationRecipient)
9. notification_templates (NotificationTemplate)
10. notification_logs (NotificationLog)
11. workflow_fields (WorkflowField)
12. reminders (Reminder)
13. reminder_audit_logs (ReminderAuditLog)
14. email_configurations (EmailConfiguration)
"""

import sys
import psycopg2
from psycopg2 import sql
from psycopg2.extras import execute_values, Json

# Source Database Configuration
SOURCE_DB = {
    'dbname': 'IndraERP',
    'user': 'postgres',
    'password': 'Foyer2022',
    'host': '69.30.247.77',
    'port': '5432'
}

# Target Database Configuration
TARGET_DB = {
    'dbname': 'IndraERP_INT4',
    'user': 'postgres',
    'password': 'Foyer2022',
    'host': '69.30.247.77',
    'port': '5432'
}

# Order of tables to migrate (respecting FK dependencies where possible)
TABLES_TO_MIGRATE = [
    'roles',
    'menus',
    'auth_user',
    'role_permissions',
    'notificationapp_notificationevent',
    'notificationapp_workflowfield',
    'notificationapp_notificationworkflow',
    'notificationapp_notificationcondition',
    'notificationapp_notificationrecipient',
    'notificationapp_notificationtemplate',
    'notifications',
    'notificationapp_notificationlog',
    'reminders',
    'reminder_audit_logs',
    'email_configurations'
]

def migrate_data():
    print("==================================================")
    print("Starting Selective Data Migration")
    print(f"Source DB : {SOURCE_DB['dbname']} ({SOURCE_DB['host']})")
    print(f"Target DB : {TARGET_DB['dbname']} ({TARGET_DB['host']})")
    print("==================================================")

    try:
        source_conn = psycopg2.connect(**SOURCE_DB)
        target_conn = psycopg2.connect(**TARGET_DB)

        source_conn.autocommit = False
        target_conn.autocommit = False

        source_cur = source_conn.cursor()
        target_cur = target_conn.cursor()

        # Disable foreign key constraint checks on target session
        target_cur.execute("SET session_replication_role = 'replica';")

        total_rows_migrated = 0

        for table in TABLES_TO_MIGRATE:
            print(f"\n[Processing Table: {table}]")

            # Check if source table exists
            source_cur.execute("""
                SELECT EXISTS (
                    SELECT FROM information_schema.tables 
                    WHERE table_schema = 'public' 
                    AND table_name = %s
                );
            """, (table,))
            if not source_cur.fetchone()[0]:
                print(f"  WARNING: Source table '{table}' does not exist. Skipping.")
                continue

            # Check if target table exists
            target_cur.execute("""
                SELECT EXISTS (
                    SELECT FROM information_schema.tables 
                    WHERE table_schema = 'public' 
                    AND table_name = %s
                );
            """, (table,))
            if not target_cur.fetchone()[0]:
                print(f"  WARNING: Target table '{table}' does not exist. Skipping.")
                continue

            # Fetch columns from source table
            source_cur.execute(sql.SQL("""
                SELECT column_name 
                FROM information_schema.columns 
                WHERE table_name = %s 
                ORDER BY ordinal_position;
            """), (table,))
            source_cols = [r[0] for r in source_cur.fetchall()]

            # Fetch columns from target table
            target_cur.execute(sql.SQL("""
                SELECT column_name 
                FROM information_schema.columns 
                WHERE table_name = %s 
                ORDER BY ordinal_position;
            """), (table,))
            target_cols = [r[0] for r in target_cur.fetchall()]

            # Common columns between source and target
            common_cols = [col for col in source_cols if col in target_cols]
            if not common_cols:
                print(f"  WARNING: No common columns found for table '{table}'. Skipping.")
                continue

            # Truncate target table data
            target_cur.execute(sql.SQL("TRUNCATE TABLE {} CASCADE;").format(sql.Identifier(table)))

            # Fetch data from source
            cols_sql = sql.SQL(", ").join(map(sql.Identifier, common_cols))
            select_query = sql.SQL("SELECT {} FROM {};").format(cols_sql, sql.Identifier(table))
            source_cur.execute(select_query)
            rows = source_cur.fetchall()

            if not rows:
                print(f"  Source table '{table}' has 0 rows.")
                continue

            # Transform row values: convert list/dict objects into Json adapters so PostgreSQL handles json/jsonb columns correctly
            transformed_rows = [
                tuple(Json(val) if isinstance(val, (dict, list)) else val for val in row)
                for row in rows
            ]

            # Insert into target table
            insert_query = sql.SQL("INSERT INTO {} ({}) VALUES %s;").format(
                sql.Identifier(table),
                cols_sql
            )
            execute_values(target_cur, insert_query, transformed_rows, page_size=1000)

            count = len(rows)
            total_rows_migrated += count
            print(f"  SUCCESS: Migrated {count} rows into '{table}'.")

            # Update serial/auto-increment sequences if applicable
            try:
                # Find auto-increment columns (serial / identity)
                target_cur.execute("""
                    SELECT a.attname
                    FROM pg_class c
                    JOIN pg_attribute a ON a.attrelid = c.oid
                    JOIN pg_depend d ON d.refobjid = c.oid AND d.refobjsubid = a.attnum
                    JOIN pg_class s ON s.oid = d.objid
                    WHERE c.relname = %s AND s.relkind = 'S';
                """, (table,))
                seq_cols = [r[0] for r in target_cur.fetchall()]

                # Fallback to 'id' column check if standard sequence lookup returns empty
                if not seq_cols and 'id' in common_cols:
                    seq_cols = ['id']

                for seq_col in seq_cols:
                    seq_query = sql.SQL("""
                        SELECT setval(pg_get_serial_sequence(%s, %s), COALESCE((SELECT MAX({}) FROM {}), 1));
                    """).format(sql.Identifier(seq_col), sql.Identifier(table))
                    target_cur.execute(seq_query, (table, seq_col))
            except Exception as seq_err:
                print(f"  Note: Sequence sync for '{table}' skipped/handled: {seq_err}")

        # Restore foreign key constraint checks
        target_cur.execute("SET session_replication_role = 'origin';")

        target_conn.commit()
        print("\n==================================================")
        print(f"Selective Data Migration Completed Successfully!")
        print(f"Total rows migrated: {total_rows_migrated}")
        print("==================================================")

    except Exception as e:
        if 'target_conn' in locals() and target_conn:
            target_conn.rollback()
        print(f"\nERROR during migration: {e}")
        sys.exit(1)
    finally:
        if 'source_conn' in locals() and source_conn:
            source_conn.close()
        if 'target_conn' in locals() and target_conn:
            target_conn.close()

if __name__ == "__main__":
    migrate_data()
