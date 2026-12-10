from django.db import transaction
from django.utils import timezone
from collections import Counter

def generate_complaint_no():
    """
    Generates a unique complaint number using the format CMP-{current_year}-{sequential_number}.
    e.g., CMP-2026-000001
    """
    current_year = timezone.now().year
    prefix = f"CMP-{current_year}-"
    
    from .models import Complaint
    # We query all_objects to check soft-deleted records as well to prevent reuse of numbers
    last_complaint = Complaint.all_objects.filter(
        complaint_no__startswith=prefix
    ).order_by('-complaint_no').first()
    
    if last_complaint:
        try:
            parts = last_complaint.complaint_no.split('-')
            last_seq = int(parts[-1])
            next_seq = last_seq + 1
        except (ValueError, IndexError):
            next_seq = 1
    else:
        next_seq = 1
        
    return f"{prefix}{next_seq:06d}"


def get_complaint_statistics():
    """
    Returns general statistics for complaints, including total count, counts by status,
    month and year counts, and average resolution time in days.
    """
    from .models import Complaint
    
    now = timezone.now()
    current_year = now.year
    current_month = now.month
    
    qs = Complaint.objects.all()
    
    total = qs.count()
    open_count = qs.filter(status='Open').count()
    ui_count = qs.filter(status='Under Investigation').count()
    sr_count = qs.filter(status='Supplier Responded').count()
    settled_count = qs.filter(status='Settled').count()
    closed_count = qs.filter(status='Closed').count()
    rejected_count = qs.filter(status='Rejected').count()
    
    month_count = qs.filter(complaint_date__year=current_year, complaint_date__month=current_month).count()
    year_count = qs.filter(complaint_date__year=current_year).count()
    
    # Calculate average resolution time in Python for database compatibility (SQLite & PostgreSQL)
    resolved_qs = qs.filter(closed_date__isnull=False)
    durations = []
    for comp in resolved_qs:
        if comp.complaint_date and comp.closed_date:
            delta = comp.closed_date - comp.complaint_date
            durations.append(delta.days)
            
    avg_resolution_time = sum(durations) / len(durations) if durations else 0.0
    
    return {
        "total_complaints": total,
        "open": open_count,
        "under_investigation": ui_count,
        "supplier_responded": sr_count,
        "settled": settled_count,
        "closed": closed_count,
        "rejected": rejected_count,
        "current_month": month_count,
        "current_year": year_count,
        "average_resolution_time": avg_resolution_time
    }


def get_supplier_scorecard():
    """
    Returns performance scorecard metrics grouped by supplier.
    """
    from .models import Complaint
    from configapp.models import TblMasterCompanydetails
    
    # Identify all suppliers who have complaints
    supplier_ids = Complaint.objects.values_list('supplier_id', flat=True).distinct()
    
    scorecard = []
    for s_id in supplier_ids:
        try:
            supplier = TblMasterCompanydetails.objects.get(id=s_id)
            supplier_name = supplier.com_name or supplier.com_displayname or f"Supplier #{s_id}"
        except TblMasterCompanydetails.DoesNotExist:
            supplier_name = f"Supplier #{s_id}"
            
        supplier_complaints = Complaint.objects.filter(supplier_id=s_id)
        total = supplier_complaints.count()
        if total == 0:
            continue
            
        quality = supplier_complaints.filter(category='Quality').count()
        packing = supplier_complaints.filter(category='Packing').count()
        logistics = supplier_complaints.filter(category='Logistics').count()
        
        # Closed Percentage
        closed_count = supplier_complaints.filter(status='Closed').count()
        closed_percent = (closed_count / total * 100) if total > 0 else 0.0
        
        # Average Resolution Days
        resolved_complaints = supplier_complaints.filter(closed_date__isnull=False)
        durations = []
        for comp in resolved_complaints:
            if comp.complaint_date and comp.closed_date:
                delta = comp.closed_date - comp.complaint_date
                durations.append(delta.days)
        avg_resolution_days = sum(durations) / len(durations) if durations else 0.0
        
        # Repeat complaints calculation (complaints of same category after the first)
        categories = supplier_complaints.values_list('category', flat=True)
        cat_counts = Counter(categories)
        repeat_count = sum(max(0, count - 1) for count in cat_counts.values())
        
        scorecard.append({
            "supplier_name": supplier_name,
            "total_complaints": total,
            "quality_complaints": quality,
            "packing_complaints": packing,
            "logistics_complaints": logistics,
            "closed_percent": closed_percent,
            "average_resolution_days": avg_resolution_days,
            "repeat_complaints": repeat_count
        })
        
    return scorecard
