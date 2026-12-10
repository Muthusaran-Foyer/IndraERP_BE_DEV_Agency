import os
import re
import datetime
import django
import pyodbc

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

def replace_create_calls(text, model_name):
    patterns = [
        f"{model_name}.objects.create(",
        f"{model_name}.objects.update_or_create(",
        "Model.objects.create(",
        "Model.objects.update_or_create("
    ]
    for pattern in patterns:
        while True:
            start_pos = text.find(pattern)
            if start_pos == -1:
                break
            
            # Find the open parenthesis
            open_paren_pos = start_pos + len(pattern) - 1
            close_paren_pos = find_matching_paren(text, open_paren_pos)
            if close_paren_pos == -1:
                break
                
            # Extract arguments
            args = text[open_paren_pos + 1 : close_paren_pos]
            
            # Find indentation of the line containing the pattern
            # Look backwards to find the start of the line
            line_start = text.rfind('\n', 0, start_pos) + 1
            line_indent_len = start_pos - line_start
            line_indent = " " * line_indent_len
            print(f"pattern={pattern} start_pos={start_pos} line_start={line_start} line_indent_len={line_indent_len}")
            print("CONTEXT PRE-REPLACE:", repr(text[max(0, start_pos - 40) : start_pos + 40]))
            
            # Decide if it is update_or_create
            is_uoc = "update_or_create" in pattern
            
            # Replacement block
            if is_uoc:
                replacement = f"obj = {model_name}({args})\n{line_indent}objects.append(obj)\n{line_indent}created = True"
            else:
                replacement = f"obj = {model_name}({args})\n{line_indent}objects.append(obj)"
                
            text = text[:start_pos] + replacement + text[close_paren_pos + 1:]
    return text

# We will write a function to refactor a single migration script statically.
def refactor_script(filepath):
    content = open(filepath, "r", encoding="utf-8").read()

    # 1. Detect target model and imported models
    # We find models imported from app.models
    models_imported = set()
    for match in re.finditer(r"from [\w.]+app\.models import \((.*?)\)", content, re.DOTALL):
        for model in re.split(r",|\s+", match.group(1)):
            m = model.strip()
            if re.match(r"^[a-zA-Z_]\w*$", m):
                models_imported.add(m)
    for match in re.finditer(r"from [\w.]+app\.models import ([^\n]+)", content):
        for model in re.split(r",|\s+", match.group(1)):
            m = model.strip()
            if re.match(r"^[a-zA-Z_]\w*$", m):
                models_imported.add(m)

    has_user = "get_user_model" in content or "User" in content
    
    # Detect target model name (usually Model or the created model)
    target_model = None
    target_models = re.findall(r"(\w+)\.objects\.(create|update_or_create)\(", content)
    if target_models:
        target_model = target_models[0][0]
    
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
    if dt and isinstance(dt, datetime.datetime):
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
        if m != target_model and m != "Model":
            caches_code += f"{m.lower()}_cache = {m}.objects.in_bulk()\n"
    
    # Place caches code before conn = pyodbc.connect
    content = content.replace("conn = pyodbc.connect", caches_code + "\nconn = pyodbc.connect")

    # 5. Replace objects.get with cache lookups
    for m in models_imported:
        if m != target_model:
            content = re.sub(
                r"\b" + m + r"\.objects\.get\(\s*id=int\((.*?)\)\s*\)",
                f"{m.lower()}_cache[int(\\1)]",
                content
            )
            content = re.sub(
                r"except\s+" + m + r"\.DoesNotExist:",
                f"except ({m}.DoesNotExist, KeyError):",
                content
            )
    if has_user:
        content = re.sub(
            r"\bUser\.objects\.get\(\s*id=int\((.*?)\)\s*\)",
            r"user_cache[int(\1)]",
            content
        )
        content = re.sub(
            r"except\s+User\.DoesNotExist:",
            r"except (User.DoesNotExist, KeyError):",
            content
        )

    # 6. Stripping/Replacing fetchall count to keep print statements working
    # Case-sensitive FROM match so we don't match python 'from' imports
    table_match = re.search(r"FROM\s+(\w+)", content)
    if table_match:
        table_name = table_match.group(1)
        count_block = f"""
count_cursor = conn.cursor()
count_cursor.execute("SELECT COUNT(*) FROM {table_name}")
total_records = count_cursor.fetchone()[0]
count_cursor.close()
"""
        content = re.sub(r"rows = cursor\.fetchall\(\)", count_block + "\nrows = []", content)
        content = re.sub(r"len\(rows\)", "total_records", content)

    # 7. Line-by-line parser for loop indentation and bulk_create insertion
    lines = content.splitlines()
    new_lines = []
    
    in_loop = False
    loop_indent = 0
    loop_lines = []
    loop_end_index = -1
    
    # We scan to find the loop start
    for i, line in enumerate(lines):
        if not in_loop and re.match(r"^\s*for row in rows\s*:", line):
            in_loop = True
            loop_indent = len(line) - len(line.lstrip())
            # Find loop end index by looking ahead for first line at or less than loop_indent (ignoring blank lines or comments)
            for j in range(i + 1, len(lines)):
                l = lines[j]
                if l.strip():
                    l_indent = len(l) - len(l.lstrip())
                    # If it is less than or equal to loop_indent, that is the end of the loop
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
                # Process the loop block
                # Indent all lines inside the loop by 8 spaces
                indented_loop_lines = []
                for ll in loop_lines:
                    if ll.strip():
                        indented_loop_lines.append("        " + ll)
                    else:
                        indented_loop_lines.append(ll)
                
                loop_block_str = "\n".join(indented_loop_lines)
                model_name = target_model or "Model"
                
                loop_block_str = replace_create_calls(loop_block_str, model_name)
                for line in loop_block_str.splitlines():
                    if "obj =" in line:
                        print("LINE IN LOOP_BLOCK_STR:", repr(line))
                
                # Also, we need to remove the inner `with transaction.atomic():` if it exists
                loop_block_str = re.sub(r"with transaction\.atomic\(\):\s*\n", "", loop_block_str)

                # Now construct the final while loop structure
                indent_str = " " * loop_indent
                while_loop_block = f"""{indent_str}BATCH_SIZE = 5000
{indent_str}with transaction.atomic():
{indent_str}    while True:
{indent_str}        rows = cursor.fetchmany(BATCH_SIZE)
{indent_str}        if not rows:
{indent_str}            break
{indent_str}        objects = []
{indent_str}        for row in rows:
{loop_block_str}
{indent_str}        if objects:
{indent_str}            try:
{indent_str}                {model_name}.objects.bulk_create(
{indent_str}                    objects,
{indent_str}                    batch_size=BATCH_SIZE,
{indent_str}                    ignore_conflicts=True
{indent_str}                )
{indent_str}                objects.clear()
{indent_str}                print(f"Batch completed. Total inserted: {{inserted}}")
{indent_str}            except Exception as e:
{indent_str}                skipped += len(objects)
{indent_str}                inserted -= len(objects)
{indent_str}                print("Bulk Insert Error :", e)"""
                
                new_lines.append(while_loop_block)
                # Append the current line (which is loop_end_index)
                new_lines.append(line)
                loop_lines = []
        
        if not in_loop:
            new_lines.append(line)
            
    return "\n".join(new_lines)

# Test it on agency.enquirydetails.py
filepath = "agency.enquirydetails.py"
refactored_code = refactor_script(filepath)

# Write to a temp file and run python on it to test
open("temp_test.py", "w", encoding="utf-8").write(refactored_code)
print("Written temp_test.py. Let's see if it compiles.")
