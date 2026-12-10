"""
run_all.py — Migration runner.

1. Edit the SCRIPTS list below to set the order you want.
2. Run from any directory:
      python migrationscripts/run_all.py
   OR from inside migrationscripts/:
      python run_all.py
"""

import os
import sys
import time
import traceback
import runpy

# ── Ensure project root is on sys.path so 'core' module is found ──────────────
THIS_DIR    = os.path.dirname(os.path.abspath(__file__))   # .../migrationscripts
PROJECT_ROOT = os.path.dirname(THIS_DIR)                   # .../indra_erp_be
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

# ── Django setup ──────────────────────────────────────────────────────────────
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "core.settings")
import django
django.setup()

# Patch django.setup to a no-op so scripts calling it again don't reset the DB connection
django.setup = lambda **kw: None

import migrationscripts.db_optimizer  # shared cache across all scripts


# =============================================================================
#  SET YOUR SCRIPT ORDER HERE
#  Just add / remove / reorder filenames as you need.
# =============================================================================
SCRIPTS = [
    # =========================
    # Admin
    # =========================
    # "migrate_master_user.py",
    # "admin.masterrole.py",
    "admin.documentmaster.py",
    "admin.formmaster.py",
    "admin.systemsetup.py",

    # =========================
    # Config
    # =========================
    "config.currencymaster.py",
    "config.masteruom.py",
    "config.paymentterms.py",
    "config.storemaster.py",
    "config.salesorganization.py",
    "config.salestarget.py",
    "config.mastercompanydetails.py",
    "config.mastercompanycontacts.py",
    "config.mastercompanybank.py",
    "config.mastercomm.py",
    "config.productcategory.py",
    "config.productgroup.py",
    "config.productmaster.py",
    "config.productcatalogmaster.py",
    "config.productcatalog.py",
    "config.storedetails.py",

    # =========================
    # Agency
    # =========================
    "agency.enquiryheader.py",
    "agency.enquirydetails.py",
    "agency.quotationheader.py",
    "agency.quotationdetails.py",
    "agency.offersmaster.py",
    "agency.offerdetails.py",
    "agency.masterorder.py",
    "agency.orderdetails.py",
    "agency.schedule.py",
    "agency.shipmentheader.py",
    "agency.shipmentdetails.py",
    "agency.commissionreceive.py",
    "agency.generatedebitnote.py",
]

# SCRIPTS = [
#        # =========================
#     # Agency
#     # =========================
#     # "agency.enquiryheader.py",
#     # "agency.enquirydetails.py",
#     "agency.quotationheader.py",
#     "agency.quotationdetails.py",
#     # "agency.offersmaster.py",
#     # "agency.offerdetails.py",
#     "agency.masterorder.py",
#     "agency.orderdetails.py",
#     "agency.schedule.py",
#     "agency.shipmentheader.py",
#     "agency.shipmentdetails.py",
#     "agency.commissionreceive.py",
#     "agency.generatedebitnote.py",
# ]

# SCRIPTS = [
#     # Agency — failed due to connection reset
#     "agency.shipmentdetails.py",
#     "agency.commissionreceive.py",
#     "agency.generatedebitnote.py",
# ]
# =============================================================================

MIGRATION_DIR = os.path.dirname(os.path.abspath(__file__))


def ensure_db_connection():
    """Close and reopen Django's DB connection to recover from dropped connections."""
    from django.db import connections
    for conn in connections.all():
        try:
            conn.ensure_connection()
            # Test with a simple query
            conn.cursor().execute("SELECT 1")
        except Exception:
            # Connection is dead — close it so Django will reconnect on next query
            try:
                conn.close()
            except Exception:
                pass


def run_one(script_name):
    path = os.path.join(MIGRATION_DIR, script_name)
    if not os.path.exists(path):
        return "NOT FOUND"
    # Ensure fresh DB connection before each script
    ensure_db_connection()
    try:
        runpy.run_path(path, run_name="__main__")
        return "SUCCESS"
    except SystemExit as e:
        return "SUCCESS" if (e.code == 0 or e.code is None) else f"FAILED (exit {e.code})"
    except Exception:
        traceback.print_exc()
        return "FAILED"


def main():
    total   = len(SCRIPTS)
    success = 0
    failed  = 0
    results = []

    print(f"\n{'='*55}")
    print(f"  Running {total} scripts")
    print(f"{'='*55}\n")

    start_all = time.time()

    for i, script in enumerate(SCRIPTS, 1):
        print(f"[{i:02}/{total}] {script} ... ", end="", flush=True)
        t0     = time.time()
        status = run_one(script)
        elapsed = time.time() - t0
        print(f"{status}  ({elapsed:.1f}s)")
        results.append((script, status))
        if "SUCCESS" in status:
            success += 1
        else:
            failed += 1

    # flush any remaining buffered inserts
    from migrationscripts.db_optimizer import flush_all_buffers
    flush_all_buffers()

    elapsed_all = time.time() - start_all

    print(f"\n{'='*55}")
    print(f"  DONE")
    print(f"  Total   : {total}")
    print(f"  Success : {success}")
    print(f"  Failed  : {failed}")
    print(f"  Time    : {elapsed_all:.1f}s")
    print(f"{'='*55}")

    if failed:
        print("\nFailed scripts:")
        for name, st in results:
            if "SUCCESS" not in st:
                print(f"  - {name}  [{st}]")


if __name__ == "__main__":
    main()
