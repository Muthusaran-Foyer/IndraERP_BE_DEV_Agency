import os
import sys
import subprocess
import json

MIGRATION_DIR = os.path.dirname(os.path.abspath(__file__))

ORDERED_SCRIPTS = [
    # Stage 1: User
    "migrate_master_user.py",

    # Stage 2: Core Admin & Config Base
    "admin.masterrole.py",
    "admin.documentmaster.py",
    "admin.formmaster.py",
    "admin.systemsetup.py",
    "config.currencymaster.py",
    "config.masteruom.py",
    "config.paymentterms.py",
    "config.productcategory.py",
    "config.storemaster.py",
    "config.salesorganization.py",
    "config.salestarget.py",
    "config.mastercompanydetails.py",

    # Stage 3: Group & Relations
    "config.productgroup.py",
    "config.mastercompanycontacts.py",
    "config.mastercompanybank.py",
    "config.mastercomm.py",

    # Stage 4: Product Master & Catalog
    "config.productmaster.py",
    "config.productcatalogmaster.py",
    "config.productcatalog.py",
    "config.storedetails.py",

    # Stage 5: Enquiry Header & Details
    "agency.enquiryheader.py",
    "agency.enquirydetails.py",

    # Stage 6: Quotation Header & Details
    "agency.quotationheader.py",
    "agency.quotationdetails.py",

    # Stage 7: Offers Header & Details
    "agency.offersmaster.py",
    "agency.offerdetails.py",

    # Stage 8: Orders Header & Details
    "agency.masterorder.py",
    "agency.orderdetails.py",

    # Stage 9: Schedules
    "agency.schedule.py",

    # Stage 10: Shipments, Commission & Debit Notes
    "agency.shipmentheader.py",
    "agency.shipmentdetails.py",
    "agency.commissionreceive.py",
    "agency.generatedebitnote.py",
]

def discover_remaining_scripts():
    all_files = os.listdir(MIGRATION_DIR)
    py_files = [f for f in all_files if f.endswith(".py") and f not in [
        "run_migrations.py", 
        "db_optimizer.py", 
        "restore_and_sync_db.py", 
        "test_connection.py", 
        "patch_connection.py"
    ]]
    ordered_set = set(ORDERED_SCRIPTS)
    remaining = [f for f in py_files if f not in ordered_set]
    return remaining

def run_script(script_name):
    script_path = os.path.join(MIGRATION_DIR, script_name)
    script_path_fixed = script_path.replace('\\', '/')
    print(f"Running: {script_name} ...", end="", flush=True)
    try:
        # Run script with db_optimizer imported beforehand
        result = subprocess.run(
            [
                sys.executable, 
                "-c", 
                f"import migrationscripts.db_optimizer; import runpy; runpy.run_path('{script_path_fixed}')"
            ],
            capture_output=True,
            text=True,
            timeout=300
        )
        success = (result.returncode == 0)
        status = "SUCCESS" if success else "FAILED"
        print(f" {status}")
        return {
            "name": script_name,
            "success": success,
            "returncode": result.returncode,
            "stdout": result.stdout,
            "stderr": result.stderr
        }
    except subprocess.TimeoutExpired:
        print(" TIMEOUT")
        return {
            "name": script_name,
            "success": False,
            "returncode": -1,
            "stdout": "",
            "stderr": "Execution timed out after 5 minutes."
        }
    except Exception as e:
        print(" ERROR")
        return {
            "name": script_name,
            "success": False,
            "returncode": -2,
            "stdout": "",
            "stderr": str(e)
        }

def main():
    remaining = discover_remaining_scripts()
    all_scripts = ORDERED_SCRIPTS + remaining
    
    print(f"Discovered total {len(all_scripts)} scripts ({len(ORDERED_SCRIPTS)} ordered, {len(remaining)} unordered).\n")
    
    results = []
    success_count = 0
    failure_count = 0
    
    for script in all_scripts:
        res = run_script(script)
        results.append(res)
        if res["success"]:
            success_count += 1
        else:
            failure_count += 1
            
    # Print Summary
    print("\n" + "="*40)
    print("MIGRATION SUMMARY")
    print(f"Total Run : {len(all_scripts)}")
    print(f"Success   : {success_count}")
    print(f"Failure   : {failure_count}")
    print("="*40)
    
    # Save detailed results
    output_file = os.path.join(MIGRATION_DIR, "migration_results.json")
    with open(output_file, "w") as f:
        json.dump(results, f, indent=4)
    print(f"\nDetailed logs written to: {output_file}")
    
    # Print failures if any
    if failure_count > 0:
        print("\nFailed Scripts:")
        for r in results:
            if not r["success"]:
                print(f"- {r['name']} (Exit Code: {r['returncode']})")
                print(f"  Error: {r['stderr'].strip()[:200]}")

if __name__ == "__main__":
    main()
