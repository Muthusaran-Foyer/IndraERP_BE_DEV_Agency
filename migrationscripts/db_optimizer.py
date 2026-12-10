import django
from django.db.models.query import QuerySet
import logging
import atexit

# Disable verbose logging to speed up output handling
logging.getLogger('django.db.backends').setLevel(logging.WARNING)

original_get = QuerySet.get
original_exists = QuerySet.exists
original_create = QuerySet.create
original_update_or_create = QuerySet.update_or_create

# Global caches
get_cache = {}
exists_cache = {}
create_buffers = {}
BUFFER_LIMIT = 500

def flush_buffer(model):
    buffer = create_buffers.get(model, [])
    if not buffer:
        return
    create_buffers[model] = []  # Clear first to prevent recursion
    
    # Pre-cache set of existing IDs if not done
    if model not in exists_cache:
        try:
            exists_cache[model] = set(model.objects.values_list('id', flat=True))
        except Exception:
            exists_cache[model] = set()
            
    # Filter buffer to only include rows that don't exist in Postgres
    ids_set = exists_cache[model]
    unique_buffer = []
    seen_ids = set()
    for data in buffer:
        val = data.get('id') or data.get('pk')
        if val is not None:
            try:
                val = int(val)
            except (ValueError, TypeError):
                val = None
        if val is not None:
            if (ids_set is not None and val in ids_set) or val in seen_ids:
                continue
            seen_ids.add(val)
        unique_buffer.append(data)
        
    if not unique_buffer:
        return
        
    print(f"\n[Optimizer] Flushing buffer for {model.__name__}: bulk creating {len(unique_buffer)} records...", end="", flush=True)
    objs = [model(**data) for data in unique_buffer]
    try:
        model.objects.bulk_create(objs, ignore_conflicts=True)
        print(" SUCCESS", flush=True)
        # Add newly inserted IDs to exists_cache
        if ids_set is not None:
            for val in seen_ids:
                ids_set.add(val)
    except Exception as e:
        print(f" FAILED: {e}. Falling back to individual creates...", flush=True)
        for data in unique_buffer:
            try:
                original_create(model.objects, **data)
                val = data.get('id') or data.get('pk')
                if val is not None and ids_set is not None:
                    ids_set.add(int(val))
            except Exception:
                pass

def flush_all_buffers():
    for model in list(create_buffers.keys()):
        flush_buffer(model)

# Register atexit flush
atexit.register(flush_all_buffers)

def optimized_get(self, *args, **kwargs):
    model = self.model
    # We only cache simple lookups by id or pk
    if len(kwargs) == 1 and ('id' in kwargs or 'pk' in kwargs):
        val = list(kwargs.values())[0]
        if val in [None, "", 0, "0"]:
            raise model.DoesNotExist(f"{model.__name__} matching query does not exist.")
            
        try:
            val = int(val)
        except (ValueError, TypeError):
            return original_get(self, *args, **kwargs)
            
        key = (model, val)
        if key in get_cache:
            res = get_cache[key]
            if res is None:
                raise model.DoesNotExist(f"{model.__name__} matching query does not exist.")
            return res
            
        try:
            res = original_get(self, *args, **kwargs)
            get_cache[key] = res
            return res
        except model.DoesNotExist:
            get_cache[key] = None
            raise
    else:
        return original_get(self, *args, **kwargs)

def optimized_exists(self):
    model = self.model
    
    # Pre-populate set of existing IDs for this model if not cached
    if model not in exists_cache:
        try:
            exists_cache[model] = set(model.objects.values_list('id', flat=True))
            print(f"[Optimizer] Pre-cached {len(exists_cache[model])} existing IDs for model {model.__name__}")
        except Exception:
            exists_cache[model] = set()
            
    ids_set = exists_cache[model]
    if ids_set is not None:
        # Inspect where children to find id/pk lookup
        for child in self.query.where.children:
            if hasattr(child, 'lookup_name') and child.lookup_name == 'exact':
                if hasattr(child.lhs, 'target') and child.lhs.target.name in ['id', 'pk']:
                    try:
                        val = int(child.rhs)
                        return val in ids_set
                    except (ValueError, TypeError):
                        pass
                        
    return original_exists(self)

def optimized_create(self, *args, **kwargs):
    model = self.model
    val = kwargs.get('id') or kwargs.get('pk')
    if val is not None:
        try:
            val = int(val)
        except (ValueError, TypeError):
            val = None
            
        if val is not None:
            if model not in exists_cache:
                try:
                    exists_cache[model] = set(model.objects.values_list('id', flat=True))
                    print(f"[Optimizer] Pre-cached {len(exists_cache[model])} existing IDs for model {model.__name__}")
                except Exception:
                    exists_cache[model] = set()
                    
            ids_set = exists_cache[model]
            if ids_set is not None and val in ids_set:
                return model(**kwargs)
                
            # Buffer the creation!
            if model not in create_buffers:
                create_buffers[model] = []
            create_buffers[model].append(kwargs)
            if ids_set is not None:
                ids_set.add(val)
                
            if len(create_buffers[model]) >= BUFFER_LIMIT:
                flush_buffer(model)
                
            return model(**kwargs)
            
    return original_create(self, *args, **kwargs)

def optimized_update_or_create(self, defaults=None, **kwargs):
    model = self.model
    # We combine defaults and kwargs to form the full record data
    full_data = {}
    if defaults:
        full_data.update(defaults)
    full_data.update(kwargs)
    
    val = kwargs.get('id') or kwargs.get('pk')
    if val is not None:
        try:
            val = int(val)
        except (ValueError, TypeError):
            val = None
            
        if val is not None:
            if model not in exists_cache:
                try:
                    exists_cache[model] = set(model.objects.values_list('id', flat=True))
                    print(f"[Optimizer] Pre-cached {len(exists_cache[model])} existing IDs for model {model.__name__}")
                except Exception:
                    exists_cache[model] = set()
                    
            ids_set = exists_cache[model]
            if ids_set is not None and val in ids_set:
                return model(id=val), False
                
            # Buffer the creation!
            if model not in create_buffers:
                create_buffers[model] = []
            create_buffers[model].append(full_data)
            if ids_set is not None:
                ids_set.add(val)
                
            if len(create_buffers[model]) >= BUFFER_LIMIT:
                flush_buffer(model)
                
            return model(**full_data), True
            
    return original_update_or_create(self, defaults=defaults, **kwargs)

# Apply monkeypatches
QuerySet.get = optimized_get
QuerySet.exists = optimized_exists
QuerySet.create = optimized_create
QuerySet.update_or_create = optimized_update_or_create
print("[Optimizer] QuerySet monkeypatches with bulk inserts buffering applied successfully.")
