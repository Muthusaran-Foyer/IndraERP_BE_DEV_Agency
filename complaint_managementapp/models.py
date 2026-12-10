from django.db import models
from django.conf import settings
from django.core.validators import FileExtensionValidator

class ActiveComplaintManager(models.Manager):
    def get_queryset(self):
        return super().get_queryset().filter(is_active=True)

def get_lookup_choices(group_code):
    try:
        from work_managementapp.models import LookupValue
        qs = LookupValue.objects.filter(group__code=group_code, is_active=True).order_by('sort_order', 'value_display')
        choices = [(val.code, val.value_display) for val in qs]
        if choices:
            return choices
    except Exception:
        pass
    
    if group_code == 'COMPLAINT_CATEGORY':
        return Complaint.CATEGORY_CHOICES
    elif group_code == 'COMPLAINT_STATUS':
        return Complaint.STATUS_CHOICES
    return []

def get_complaint_category_choices():
    return get_lookup_choices('COMPLAINT_CATEGORY')

def get_complaint_status_choices():
    return get_lookup_choices('COMPLAINT_STATUS')

class Complaint(models.Model):
    CATEGORY_CHOICES = [
        ('Quality', 'Quality'),
        ('Packing', 'Packing'),
        ('Logistics', 'Logistics'),
        ('Documentation', 'Documentation'),
        ('Shortage', 'Shortage'),
        ('Others', 'Others'),
    ]

    PRIORITY_CHOICES = [
        ('Low', 'Low'),
        ('Medium', 'Medium'),
        ('High', 'High'),
        ('Critical', 'Critical'),
    ]

    STATUS_CHOICES = [
        ('Open', 'Open'),
        ('Under Investigation', 'Under Investigation'),
        ('Supplier Responded', 'Supplier Responded'),
        ('Settled', 'Settled'),
        ('Closed', 'Closed'),
        ('Rejected', 'Rejected'),
    ]

    COMPLAINT_TYPE_CHOICES = [
        ('Agency', 'Agency'),
    ]

    complaint_no = models.CharField(max_length=50, unique=True, editable=False)

    # Relationships
    customer = models.ForeignKey('configapp.TblMasterCompanydetails',on_delete=models.PROTECT,related_name='customer_complaints')
    supplier = models.ForeignKey('configapp.TblMasterCompanydetails',on_delete=models.PROTECT,related_name='supplier_complaints')
    
    complaint_type = models.CharField(max_length=50, choices=COMPLAINT_TYPE_CHOICES, default='Agency')
    
    complaintattachment = models.ManyToManyField('mediaapp.MediaAsset', blank=True, related_name='complaint_attachments')
    
    # Agency Relationships
    agency_order = models.ForeignKey('agencyapp.TblMasterOrder',on_delete=models.PROTECT,related_name='agency_complaints', null=True, blank=True)
    agency_shipment = models.ForeignKey('agencyapp.TblShipmentHeader',on_delete=models.PROTECT,related_name='agency_complaints', null=True, blank=True)
    agency_schedule = models.ForeignKey('agencyapp.TblSchedule',on_delete=models.PROTECT,related_name='agency_complaints', null=True, blank=True)
    
    complaint_date = models.DateField(auto_now_add=True)
    category = models.CharField(max_length=50, choices=get_complaint_category_choices)
    priority = models.CharField(max_length=20, choices=PRIORITY_CHOICES)
    status = models.CharField(max_length=50, choices=get_complaint_status_choices, default='Open')
    subject = models.CharField(max_length=255)
    description = models.TextField()
    supplier_reply = models.TextField(null=True, blank=True)
    root_cause = models.TextField(null=True, blank=True)
    corrective_action = models.TextField(null=True, blank=True)
    closed_date = models.DateField(null=True, blank=True)
    remarks = models.TextField(null=True, blank=True)
    reporting_manager = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='reporting_manager_complaints')
    ticket_responsible_person = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='responsible_complaints')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.SET_NULL,null=True,blank=True,related_name='created_complaints')
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.SET_NULL,null=True,blank=True,related_name='updated_complaints')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_active = models.BooleanField(default=True)

    # Managers
    objects = ActiveComplaintManager()
    all_objects = models.Manager()

    class Meta:
        db_table = 'tbl_complaints'
        verbose_name = 'Complaint'
        verbose_name_plural = 'Complaints'
        ordering = ['-created_at']

    def __str__(self):
        return self.complaint_no

    def save(self, *args, **kwargs):
        if not self.complaint_no:
            from adminapp.services import DocumentNumberService
            DocumentNumberService.assign_document_number(self, field_name="complaint_no")
            if not self.complaint_no:
                from .services import generate_complaint_no
                self.complaint_no = generate_complaint_no()
        super().save(*args, **kwargs)

    



class ComplaintHistory(models.Model):
    complaint = models.ForeignKey(Complaint,on_delete=models.CASCADE,related_name='history')
    old_status = models.CharField(max_length=50, null=True, blank=True)
    new_status = models.CharField(max_length=50)
    comments = models.TextField(null=True, blank=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.SET_NULL,null=True,blank=True,related_name='complaint_history_logs')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'tbl_complaint_history'
        verbose_name = 'Complaint History'
        verbose_name_plural = 'Complaint Histories'
        ordering = ['created_at']

    def __str__(self):
        return f"{self.complaint.complaint_no}: {self.old_status} -> {self.new_status}"
