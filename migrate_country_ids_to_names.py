import os
import sys
import argparse
import logging
from datetime import datetime
import django

# Set up Django environment
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "core.settings")
django.setup()

from django.db import connection, transaction
from configapp.models import TblMasterCompanydetails, TblStoremaster
from adminapp.models import TblSystemsetup
from work_managementapp.models import LookupValue

# Set up logging for audit trail
LOG_FILE = os.path.join(BASE_DIR, "migration_country_ids.log")
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding='utf-8'),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

# Comprehensive fallback mapping from legacy MSSQL Location table IDs to standard Country names
FALLBACK_COUNTRY_MAP = {
    "1": "Afghanistan", "2": "Albania", "3": "Algeria", "4": "American Samoa", "5": "Andorra",
    "6": "Angola", "7": "Anguilla", "8": "Antarctica", "9": "Antigua And Barbuda", "10": "Argentina",
    "11": "Armenia", "12": "Aruba", "13": "Australia", "14": "Austria", "15": "Azerbaijan",
    "21": "Austria", "44": "China", "54": "Switzerland", "57": "China", "64": "Denmark", "73": "France",
    "75": "Gabon", "82": "Germany", "85": "Spain", "101": "India", "102": "Indonesia",
    "107": "Italy", "126": "Luxembourg", "154": "Netherlands", "155": "New Zealand",
    "157": "Norway", "166": "Pakistan", "175": "Poland", "176": "Portugal", "180": "Romania",
    "196": "Singapore", "197": "Sint Maarten", "198": "Slovakia", "202": "Slovakia", "205": "Sweden",
    "211": "Thailand", "212": "Togo", "214": "Turkey", "217": "Taiwan", "223": "United Arab Emirates",
    "228": "United Kingdom", "229": "United Kingdom", "230": "United States"
}

def ensure_db_column_types(dry_run=False):
    """Ensure database column types are VARCHAR(150) to support string country names."""
    logger.info("Verifying database schema column types...")
    if dry_run:
        logger.info("[DRY-RUN] Would execute ALTER TABLE to change column types to VARCHAR(150).")
        return
    
    with connection.cursor() as cursor:
        cursor.execute("""
            ALTER TABLE "Tbl_Master_CompanyDetails" 
            ALTER COLUMN "COM_COUNTRY" TYPE varchar(150) USING "COM_COUNTRY"::varchar;
        """)
        cursor.execute("""
            ALTER TABLE "Tbl_SystemSetUp" 
            ALTER COLUMN "COMPANY_COUNTRY" TYPE varchar(150) USING "COMPANY_COUNTRY"::varchar;
        """)
    logger.info("Database schema column types verified (VARCHAR 150).")

def build_country_map():
    """Build a comprehensive mapping dictionary from Location ID (str) -> Country Name (str)."""
    country_map = dict(FALLBACK_COUNTRY_MAP)
    
    # Enrich with LookupValue DB entries under group 'COUNTRY'
    lookup_entries = LookupValue.objects.filter(group__code='COUNTRY')
    for lv in lookup_entries:
        code_str = str(lv.code).strip()
        if code_str.endswith('.0'):
            code_str = code_str[:-2]
        if lv.value_display and lv.value_display.strip():
            country_map[code_str] = lv.value_display.strip()
        
    return country_map

def clean_id(val):
    """Returns cleaned integer string ID if value is a numeric string (e.g. '101', '101.0', 101), else None."""
    if val is None:
        return None
    val_str = str(val).strip()
    if val_str.endswith('.0'):
        val_str = val_str[:-2]
    if val_str.isdigit():
        return val_str
    return None

def migrate_company_details(country_map, dry_run=False, batch_size=500):
    """Migrate TblMasterCompanydetails com_country field from numeric ID to Country Name string in batches."""
    companies = list(TblMasterCompanydetails.objects.all())
    total_records = len(companies)
    logger.info(f"--- Migrating TblMasterCompanydetails ({total_records} records, batch_size={batch_size}) ---")

    to_update = []
    skipped_count = 0
    unmapped_count = 0

    for comp in companies:
        old_val = comp.com_country
        cid = clean_id(old_val)

        if cid:
            if cid in country_map:
                new_country = country_map[cid]
                comp.com_country = new_country
                to_update.append(comp)
            else:
                logger.warning(f"  Unmapped Country ID '{old_val}' for Company ID {comp.id} ('{comp.com_name}')")
                unmapped_count += 1
        else:
            skipped_count += 1

    updated_count = len(to_update)

    if not dry_run and to_update:
        # Perform bulk updates in batches for peak performance
        for i in range(0, updated_count, batch_size):
            batch = to_update[i:i + batch_size]
            with transaction.atomic():
                TblMasterCompanydetails.objects.bulk_update(batch, fields=['com_country'], batch_size=batch_size)
            logger.info(f"  Processed batch {i // batch_size + 1}/{(updated_count - 1) // batch_size + 1} ({len(batch)} records)")
    elif dry_run:
        logger.info(f"  [DRY-RUN] Simulated update of {updated_count} TblMasterCompanydetails records.")

    logger.info(f"Summary for TblMasterCompanydetails:")
    logger.info(f"  - Successfully transformed: {updated_count}")
    logger.info(f"  - Already string / skipped: {skipped_count}")
    logger.info(f"  - Unmapped IDs: {unmapped_count}")

def migrate_store_master(country_map, dry_run=False, batch_size=500):
    """Migrate TblStoremaster sm_country field from numeric ID to Country Name string in batches."""
    stores = list(TblStoremaster.objects.all())
    total_records = len(stores)
    logger.info(f"--- Migrating TblStoremaster ({total_records} records) ---")

    to_update = []
    skipped_count = 0

    for store in stores:
        old_val = store.sm_country
        cid = clean_id(old_val)

        if cid and cid in country_map:
            store.sm_country = country_map[cid]
            to_update.append(store)
        else:
            skipped_count += 1

    updated_count = len(to_update)

    if not dry_run and to_update:
        for i in range(0, updated_count, batch_size):
            batch = to_update[i:i + batch_size]
            with transaction.atomic():
                TblStoremaster.objects.bulk_update(batch, fields=['sm_country'], batch_size=batch_size)
    elif dry_run:
        logger.info(f"  [DRY-RUN] Simulated update of {updated_count} TblStoremaster records.")

    logger.info(f"Summary for TblStoremaster:")
    logger.info(f"  - Successfully transformed: {updated_count}")
    logger.info(f"  - Already string / skipped: {skipped_count}")

def migrate_system_setup(country_map, dry_run=False, batch_size=500):
    """Migrate TblSystemsetup company_country field from numeric ID to Country Name string."""
    setups = list(TblSystemsetup.objects.all())
    total_records = len(setups)
    logger.info(f"--- Migrating TblSystemsetup ({total_records} records) ---")

    to_update = []
    skipped_count = 0

    for setup in setups:
        old_val = setup.company_country
        cid = clean_id(old_val)

        if cid and cid in country_map:
            setup.company_country = country_map[cid]
            to_update.append(setup)
        else:
            skipped_count += 1

    updated_count = len(to_update)

    if not dry_run and to_update:
        for i in range(0, updated_count, batch_size):
            batch = to_update[i:i + batch_size]
            with transaction.atomic():
                TblSystemsetup.objects.bulk_update(batch, fields=['company_country'], batch_size=batch_size)
    elif dry_run:
        logger.info(f"  [DRY-RUN] Simulated update of {updated_count} TblSystemsetup records.")

    logger.info(f"Summary for TblSystemsetup:")
    logger.info(f"  - Successfully transformed: {updated_count}")
    logger.info(f"  - Already string / skipped: {skipped_count}")

def main():
    parser = argparse.ArgumentParser(description="Enhanced Migration Script: Legacy Location IDs -> Country Name Strings")
    parser.add_argument("--dry-run", action="store_true", help="Simulate migration without modifying database")
    parser.add_argument("--batch-size", type=int, default=500, help="Batch size for bulk updates (default: 500)")
    args = parser.parse_args()

    logger.info("========================================================================")
    logger.info(f"  ENHANCED MIGRATION SCRIPT: LEGACY LOCATION IDs TO COUNTRY NAME STRINGS")
    logger.info(f"  Mode: {'DRY-RUN (Simulation)' if args.dry_run else 'LIVE MIGRATION'}")
    logger.info("========================================================================")

    ensure_db_column_types(dry_run=args.dry_run)

    country_map = build_country_map()
    logger.info(f"Built country lookup dictionary with {len(country_map)} mapped country entries.")

    migrate_company_details(country_map, dry_run=args.dry_run, batch_size=args.batch_size)
    migrate_store_master(country_map, dry_run=args.dry_run, batch_size=args.batch_size)
    migrate_system_setup(country_map, dry_run=args.dry_run, batch_size=args.batch_size)

    logger.info("========================================================================")
    logger.info("                     MIGRATION PROCESS COMPLETED                        ")
    logger.info("========================================================================")

if __name__ == "__main__":
    main()
