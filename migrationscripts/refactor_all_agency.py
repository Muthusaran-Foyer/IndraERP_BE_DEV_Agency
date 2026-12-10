import os
import re
import sys
import py_compile

def find_matching_paren(text, start_index):
    count = 0
    for idx in range(start_index, len(text)):
        char = text[idx]
        if char == '(':
            count += 1
        elif char == ')':
            count -= 1
            if count == 0:
                return idx
    return -1

def optimize_loop_body(text, model_name):
    # 1. Remove the "with transaction.atomic():" statement if it wraps the create call
    pattern = r"(\s*)with transaction\.atomic\(\):\s*\n\s*(" + model_name + r"|Model)\.objects\.create\("
    text = re.sub(pattern, r"\1obj = \2(", text)
    
    # 2. If there was no "with transaction.atomic():" wrapper, just replace the create call
    pattern_direct = r"(\s*)(" + model_name + r"|Model)\.objects\.create\("
    text = re.sub(pattern_direct, r"\1obj = \2(", text)
    
    # 3. Append the object to objects list
    start_search = 0
    while True:
        pos = text.find("obj = " + model_name + "(", start_search)
        if pos == -1:
            pos = text.find("obj = Model(", start_search)
            if pos == -1:
                break
                
        open_paren_pos = text.find("(", pos)
        close_paren_pos = find_matching_paren(text, open_paren_pos)
        if close_paren_pos == -1:
            break
            
        # Get indentation of the "obj = " line
        line_start = text.rfind('\n', 0, pos) + 1
        indent_len = pos - line_start
        indent = " " * indent_len
        
        # Replace the closing parenthesis with the append statement
        text = text[:close_paren_pos] + f")\n{indent}objects.append(obj)" + text[close_paren_pos + 1:]
        start_search = close_paren_pos + len(f")\n{indent}objects.append(obj)")
        
    return text

def refactor_file(filepath):
    print(f"\nProcessing {filepath}...")
    content = open(filepath, "r", encoding="utf-8").read()
    
    # 1. Extract imported models
    models_imported = set()
    # Matches from configapp.models or agencyapp.models
    for match in re.finditer(r"from (?:configapp|agencyapp)\.models import \((.*?)\)", content, re.DOTALL):
        for model in re.split(r",|\s+", match.group(1)):
            m = model.strip()
            if re.match(r"^[a-zA-Z_]\w*$", m):
                models_imported.add(m)
    for match in re.finditer(r"from (?:configapp|agencyapp)\.models import ([^\n]+)", content):
        for model in re.split(r",|\s+", match.group(1)):
            m = model.strip()
            if re.match(r"^[a-zA-Z_]\w*$", m):
                models_imported.add(m)
                
    has_user = "get_user_model" in content
    
    # Target model is the one created in the file
    target_model = None
    target_models = re.findall(r"(\w+)\.objects\.create\(", content)
    if target_models:
        target_model = target_models[0]
    else:
        # Fallback to Model
        if "Model.objects.create(" in content:
            target_model = "Model"
            
    if not target_model:
        print(f"Skipping {filepath}: target model not found.")
        return False
        
    print(f"Target model: {target_model}")
    print(f"Imported models: {models_imported}")
    
    # 2. Add datetime, transaction, timezone imports if missing
    if "import datetime" not in content:
        content = re.sub(r"(import os)", r"import os\nimport datetime", content)
    if "from django.db import" in content:
        if "transaction" not in content:
            content = re.sub(r"from django.db import (.*)", r"from django.db import transaction, \1", content)
    else:
        content = re.sub(r"(import django)", r"import django\nfrom django.db import transaction", content)
        
    if "from django.utils import" not in content:
        content = re.sub(r"(import django)", r"import django\nfrom django.utils import timezone", content)

    # 3. Add helper make_aware helper function after django.setup()
    make_aware_func = """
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
"""
    if "def make_aware" not in content:
        content = content.replace("django.setup()", "django.setup()\n" + make_aware_func)

    # 4. FK Caches block
    caches_code = "\n# ---------------------------------\n# Cache Foreign Keys\n# ---------------------------------\n"
    if has_user:
        caches_code += "user_cache = User.objects.in_bulk()\n"
    for m in sorted(models_imported):
        if m != target_model:
            caches_code += f"{m.lower()}_cache = {m}.objects.in_bulk()\n"
            
    # Cache existing target model IDs/keys for duplicate checks
    caches_code += f"existing_ids = set({target_model}.objects.values_list('id', flat=True))\n"
    
    # Place caches code before conn = pyodbc.connect
    content = content.replace("conn = pyodbc.connect", caches_code + "\nconn = pyodbc.connect")

    # 4.5 Translate filter/exists queries to standard objects.get queries so they can be cached
    # Pattern 1: if not queryset.exists(): skip block
    pattern_not_exists = r"(\s*)(\w+)\s*=\s*\(?\s*(\w+)\.objects\.filter\(\s*id\s*=\s*int\(\s*([^)]*?)\s*\)\s*\)\s*\)?\s*\n\s*if\s+not\s+\2\.exists\(\):\s*\n(.*?)\n\s*(\w+)\s*=\s*\2\[0\]"
    content = re.sub(pattern_not_exists, r"\1\6 = \3.objects.get(id=int(\4))\n\1if \6 is None:\n\5", content, flags=re.DOTALL)

    # Pattern 2A: if queryset.exists(): assign else: print block
    pattern_exists_else = r"(\s*)(\w+)\s*=\s*\(?\s*(\w+)\.objects\.filter\(\s*id\s*=\s*int\(\s*([^)]*?)\s*\)\s*\)\s*\)?\s*\n\s*if\s+\2\.exists\(\):\s*\n\s*(\w+)\s*=\s*\2\[0\]\s*\n\s*else:\s*\n(\s*print\(.*?\))"
    content = re.sub(pattern_exists_else, r"\1\5 = \3.objects.get(id=int(\4))\n\1if \5 is None:\n\6", content, flags=re.DOTALL)

    # Pattern 2B: if queryset.exists(): assign (no else block)
    pattern_exists_only = r"(\s*)(\w+)\s*=\s*\(?\s*(\w+)\.objects\.filter\(\s*id\s*=\s*int\(\s*([^)]*?)\s*\)\s*\)\s*\)?\s*\n\s*if\s+\2\.exists\(\):\s*\n\s*(\w+)\s*=\s*\2\[0\]"
    content = re.sub(pattern_exists_only, r"\1\5 = \3.objects.get(id=int(\4))", content, flags=re.DOTALL)

    # 5. Replace objects.get and filter queries with cache lookups
    # Handle direct query replacement inside the file
    for m in models_imported:
        if m != target_model:
            # Replace filter exists pattern
            content = re.sub(
                m + r"\.objects\.filter\(\s*id=int\((.*?)\)\s*\)",
                f"[{m.lower()}_cache[int(\\1)]] if int(\\1) in {m.lower()}_cache else []",
                content
            )
            # Replace objects.get(id=int(...))
            content = re.sub(
                r"\b" + m + r"\.objects\.get\(\s*id=int\((.*?)\)\s*\)",
                f"{m.lower()}_cache.get(int(\\1))",
                content
            )
            # Replace exceptions
            content = re.sub(
                r"except\s+" + m + r"\.DoesNotExist:",
                r"except (AttributeError, KeyError):",
                content
            )
            
    if has_user:
        # Replace User queryset/get patterns
        content = re.sub(
            r"User\.objects\.filter\(\s*id=int\((.*?)\)\s*\)",
            r"[user_cache[int(\1)]] if int(\1) in user_cache else []",
            content
        )
        content = re.sub(
            r"\bUser\.objects\.get\(\s*id=int\((.*?)\)\s*\)",
            r"user_cache.get(int(\1))",
            content
        )
        content = re.sub(
            r"except\s+User\.DoesNotExist:",
            r"except (AttributeError, KeyError):",
            content
        )

    # 6. Replace fetchall count to keep print statements working
    table_match = re.search(r"FROM\s+(\w+)", content)
    if table_match:
        table_name = table_match.group(1)
        # Extract query between execute(""" and """)
        query_match = re.search(r"cursor\.execute\(\"\"\"(.*?)\"\"\"\)", content, re.DOTALL)
        if query_match:
            query_str = query_match.group(1).strip()
            # Construct count query
            count_query = re.sub(r"SELECT\s+.*?\s+FROM", "SELECT COUNT(*) FROM", query_str, flags=re.IGNORECASE | re.DOTALL)
            count_query = re.sub(r"ORDER\s+BY.*", "", count_query, flags=re.IGNORECASE | re.DOTALL)
            count_block = f"""
count_cursor = conn.cursor()
count_cursor.execute(\"\"\"{count_query}\"\"\")
total_records = count_cursor.fetchone()[0]
count_cursor.close()
"""
            # Insert count block before cursor.execute
            start_pos = query_match.start()
            content = content[:start_pos] + count_block + "\n" + content[start_pos:]
            
            # Now replace the fetchall line
            content = re.sub(r"rows = cursor\.fetchall\(\)", "rows = []", content)
            content = re.sub(r"len\(rows\)", "total_records", content)

    # 7. Replace duplicate exists check with memory lookup
    # e.g., if TblEnquiryheader.objects.filter(id=e_id).exists():
    content = re.sub(
        r"if\s+" + target_model + r"\.objects\.filter\(\s*id\s*=\s*(\w+)\s*\)\.exists\(\):",
        r"if \1 in existing_ids:",
        content
    )
    # Multiline filter case
    content = re.sub(
        r"if\s+" + target_model + r"\.objects\.filter\(\s*\n\s*id\s*=\s*(\w+)\s*\n\s*\)\.exists\(\):",
        r"if \1 in existing_ids:",
        content
    )
    # Assigned queryset filter exists case
    content = re.sub(
        r"(\s*)(\w+)\s*=\s*\(?\s*" + target_model + r"\.objects\.filter\(\s*id\s*=\s*([^)]*?)\s*\)\s*\)?\s*\n\s*if\s+\2\.exists\(\):",
        r"\1if \3 in existing_ids:",
        content,
        flags=re.DOTALL
    )

    # 8. Loop refactoring
    lines = content.splitlines()
    new_lines = []
    in_loop = False
    loop_indent = 0
    loop_lines = []
    loop_end_index = -1
    
    for i, line in enumerate(lines):
        if not in_loop and re.match(r"^\s*for row in rows\s*:", line):
            in_loop = True
            loop_indent = len(line) - len(line.lstrip())
            # Find the end of the loop body
            for j in range(i + 1, len(lines)):
                l = lines[j]
                if l.strip():
                    l_indent = len(l) - len(l.lstrip())
                    if l_indent <= loop_indent:
                        loop_end_index = j
                        break
            if loop_end_index == -1:
                loop_end_index = len(lines)
            continue
            
        if in_loop:
            if i < loop_end_index:
                loop_lines.append(line)
            else:
                in_loop = False
                # We have the entire loop body in loop_lines.
                # Shift all lines inside the loop by 8 spaces
                indented_loop_lines = []
                for ll in loop_lines:
                    if ll.strip():
                        indented_loop_lines.append("        " + ll)
                    else:
                        indented_loop_lines.append(ll)
                        
                loop_block_str = "\n".join(indented_loop_lines)
                
                # Optimize loop body (create/update_or_create buffering)
                loop_block_str = optimize_loop_body(loop_block_str, target_model)
                
                # Find the line containing objects.append(obj) to format timezone mapping correctly
                pos = loop_block_str.find("objects.append(obj)")
                if pos != -1:
                    line_start = loop_block_str.rfind('\n', 0, pos) + 1
                    indent_len = pos - line_start
                    indent = " " * indent_len
                    
                    timezone_mapping = (
                        f"for field in obj._meta.fields:\n"
                        f"{indent}    try:\n"
                        f"{indent}        if field.get_internal_type() == 'DateTimeField':\n"
                        f"{indent}            val = getattr(obj, field.name)\n"
                        f"{indent}            if val is not None:\n"
                        f"{indent}                setattr(obj, field.name, make_aware(val))\n"
                        f"{indent}    except Exception:\n"
                        f"{indent}        pass"
                    )
                    loop_block_str = loop_block_str.replace("objects.append(obj)", timezone_mapping + f"\n{indent}objects.append(obj)")
                
                # Construct while loop structure
                indent_str = " " * loop_indent
                while_loop_block = f"""{indent_str}BATCH_SIZE = 5000
{indent_str}with transaction.atomic():
{indent_str}    while True:
{indent_str}        rows = cursor.fetchmany(BATCH_SIZE)
{indent_str}        if not rows:
{indent_str}            break
{indent_str}        objects = []
{indent_str}        for row in rows:\n""" + loop_block_str + f"""\n{indent_str}        if objects:
{indent_str}            try:
{indent_str}                {target_model}.objects.bulk_create(
{indent_str}                    objects,
{indent_str}                    batch_size=BATCH_SIZE,
{indent_str}                    ignore_conflicts=True
{indent_str}                )
{indent_str}                inserted += len(objects)
{indent_str}                print(f"Batch Inserted : {{len(objects)}} | Total : {{inserted}}")
{indent_str}                objects.clear()
{indent_str}            except Exception as e:
{indent_str}                skipped += len(objects)
{indent_str}                print("Bulk Insert Error :", e)"""
                
                new_lines.append(while_loop_block)
                loop_lines = []
                
        if not in_loop:
            new_lines.append(line)
            
    refactored_code = "\n".join(new_lines)
    
    # 9. Verification
    temp_filepath = filepath + ".tmp"
    with open(temp_filepath, "w", encoding="utf-8") as f:
        f.write(refactored_code)
        
    try:
        py_compile.compile(temp_filepath, doraise=True)
        print(f"Compilation SUCCESS for {filepath}!")
        # Overwrite original file
        os.replace(temp_filepath, filepath)
        return True
    except Exception as e:
        print(f"Compilation FAILED for {filepath}: {e}")
        print(f"Loop boundaries: loop_indent={loop_indent}, loop_end_index={loop_end_index}")
        # Keep temp file for inspection
        return False

# List and process all files starting with "agency."
files = [f for f in os.listdir(".") if f.startswith("agency.") and f.endswith(".py")]
success_count = 0
failed_files = []

for f in files:
    if refactor_file(f):
        success_count += 1
    else:
        failed_files.append(f)

print(f"\n==========================")
print(f"Refactor Completed")
print(f"==========================")
print(f"Success: {success_count}/{len(files)}")
if failed_files:
    print(f"Failed: {failed_files}")
print(f"==========================")