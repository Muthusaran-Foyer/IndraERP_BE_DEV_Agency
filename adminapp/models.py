from django.db import models
from django.conf import settings

#============================System setup===============================================#
class TblSystemsetup(models.Model):
    # company_id = models.DecimalField(db_column='COMPANY_ID', max_digits=18, decimal_places=0)
    company_name = models.TextField(db_column='COMPANY_NAME', null=True, blank=True)
    company_address_line_1 = models.TextField(db_column='COMPANY_ADDRESS_LINE_1', null=True, blank=True)
    company_address_line_2 = models.TextField(db_column='COMPANY_ADDRESS_LINE_2', null=True, blank=True)
    company_country = models.CharField(db_column='COMPANY_COUNTRY', max_length=15, null=True, blank=True)
    company_state = models.TextField(db_column='COMPANY_STATE', null=True, blank=True)
    compant_city = models.TextField(db_column='COMPANT_CITY', null=True, blank=True)
    company_zip_code = models.CharField(db_column='COMPANY_ZIP_CODE', max_length=10, null=True, blank=True)
    company_vat_no = models.CharField(db_column='COMPANY_VAT_NO', max_length=15, null=True, blank=True)
    company_tax_no = models.CharField(db_column='COMPANY_TAX_NO', max_length=50, null=True, blank=True)
    company_phone = models.CharField(db_column='COMPANY_PHONE', max_length=50, null=True, blank=True)
    company_web = models.CharField(db_column='COMPANY_WEB', max_length=150, null=True, blank=True)
    company_logo = models.CharField(db_column='COMPANY_LOGO', max_length=50, null=True, blank=True)
    dateformat = models.CharField(db_column='DATEFORMAT', max_length=15, null=True, blank=True)
    passwordexpirydays = models.IntegerField(db_column='PASSWORDEXPIRYDAYS', null=True, blank=True)
    administratorpassword = models.CharField(db_column='ADMINISTRATORPASSWORD', max_length=20, null=True, blank=True)
    smtphostname = models.CharField(db_column='SMTPHOSTNAME', max_length=150, null=True, blank=True)
    smtpport = models.IntegerField(db_column='SMTPPORT', default=465, null=True, blank=True)
    emailid = models.CharField(db_column='EMAILID', max_length=150, null=True, blank=True)
    sender_name = models.CharField(db_column='SENDER_NAME', max_length=150, null=True, blank=True)
    emailpassword = models.CharField(db_column='EMAILPASSWORD', max_length=150, null=True, blank=True)
    use_ssl = models.BooleanField(db_column='USE_SSL', default=True, null=True, blank=True)
    use_tls = models.BooleanField(db_column='USE_TLS', default=True, null=True, blank=True)
    incoming_server = models.CharField(db_column='INCOMING_SERVER', max_length=150, null=True, blank=True)
    incoming_port = models.IntegerField(db_column='INCOMING_PORT', default=993, null=True, blank=True)
    system_base_url = models.CharField(db_column='SYSTEM_BASE_URL', max_length=255, default='http://localhost:8000', null=True, blank=True)
    email_notification_enabled = models.BooleanField(db_column='EMAIL_NOTIFICATION_ENABLED', default=True, null=True, blank=True)
    email_approval_enabled = models.BooleanField(db_column='EMAIL_APPROVAL_ENABLED', default=True, null=True, blank=True)
    notification_prefix = models.CharField(db_column='NOTIFICATION_PREFIX', max_length=50, default='[Indra ERP]', null=True, blank=True)
    approval_token_expiry_days = models.IntegerField(db_column='APPROVAL_TOKEN_EXPIRY_DAYS', default=7, null=True, blank=True)
    tax = models.DecimalField(db_column='TAX', max_digits=18, decimal_places=3, null=True, blank=True)
    documentdays = models.IntegerField(db_column='DOCUMENTDAYS', null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='CREATED_BY', null=True, blank=True, related_name='+')
    created_date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
    last_updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='LAST_UPDATED_BY', null=True, blank=True, related_name='+')
    last_updated_date = models.DateTimeField(db_column='LAST_UPDATED_DATE', null=True, blank=True)
    deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='DELETED_BY', null=True, blank=True, related_name='+')
    deleted_date = models.DateTimeField(db_column='DELETED_DATE', null=True, blank=True)
    deleted = models.BooleanField(default=False, db_column='DELETED', null=True, blank=True)
    com_key = models.DecimalField(db_column='COM_KEY', max_digits=18, decimal_places=0, null=True, blank=True)
    
    bankdetails = models.ForeignKey('TblSystemsetupBankdetails', on_delete=models.SET_NULL, db_column='BANKDETAILS_ID', null=True, blank=True, related_name='systemsetup_set')
    
    class Meta:
        db_table = 'Tbl_SystemSetUp'
        verbose_name = 'TblSystemsetup'
        verbose_name_plural = 'TblSystemsetups'

    def __str__(self):
        return str(self.company_country)
        
#============================Document===============================================#
class TblDocumentMaster(models.Model):
    # auto_key = models.IntegerField(db_column='auto_key')
    autogen_formname = models.CharField(db_column='autogen_formname', max_length=100, null=True, blank=True)
    autogen_type = models.CharField(db_column='autogen_type', max_length=20, null=True, blank=True)
    autogen_prefix = models.CharField(db_column='autogen_prefix', max_length=50, null=True, blank=True)
    autogen_suffix = models.CharField(db_column='autogen_suffix', max_length=50, null=True, blank=True)
    autogen_startno = models.CharField(db_column='autogen_startno', max_length=10, null=True, blank=True)
    autogen_endno = models.CharField(db_column='autogen_endno', max_length=10, null=True, blank=True)
    doc_length = models.IntegerField(db_column='doc_length', default=9, null=True, blank=True)
    last_generated_no = models.CharField(db_column='last_generated_no', max_length=50, null=True, blank=True)
    autogen_formgroup = models.CharField(db_column='autogen_formgroup', max_length=100, null=True, blank=True)
    workflow_status = models.IntegerField(db_column='workflow_status')
    workflowapprover = models.DecimalField(db_column='workflowapprover', max_digits=18, decimal_places=0, null=True, blank=True)
    com_key = models.DecimalField(db_column='COM_KEY', max_digits=18, decimal_places=0, null=True, blank=True)
    class Meta:
        db_table = 'Tbl_Document_Master'
        verbose_name = 'TblDocumentMaster'
        verbose_name_plural = 'TblDocumentMasters'

    def __str__(self):
        return str(self.autogen_formname)
#============================Role===============================================#
class TblMasterRole(models.Model):
    # role_id = models.DecimalField(db_column='ROLE_ID', max_digits=18, decimal_places=0)
    role_name = models.CharField(db_column='ROLE_NAME', max_length=150)
    role_description = models.CharField(db_column='ROLE_DESCRIPTION', max_length=500, null=True, blank=True)
    role_access = models.IntegerField(db_column='ROLE_ACCESS', null=True, blank=True)
    machine_name = models.CharField(db_column='MACHINE_NAME', max_length=300, null=True, blank=True)
    ipaddress = models.CharField(db_column='IPADDRESS', max_length=50, null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='CREATED_BY', null=True, blank=True, related_name='+')
    created_date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
    last_updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='LAST_UPDATED_BY', null=True, blank=True, related_name='+')
    last_updated_date = models.DateTimeField(db_column='LAST_UPDATED_DATE', null=True, blank=True)
    deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='DELETED_BY', null=True, blank=True, related_name='+')
    deleted_date = models.DateTimeField(db_column='DELETED_DATE', null=True, blank=True)
    deleted = models.BooleanField(default=False, db_column='DELETED', null=True, blank=True)
    role_code = models.CharField(db_column='ROLE_CODE', max_length=10, null=True, blank=True)
    com_key = models.DecimalField(db_column='COM_KEY', max_digits=18, decimal_places=0, null=True, blank=True)
    class Meta:
        db_table = 'Tbl_Master_Role'
        verbose_name = 'TblMasterRole'
        verbose_name_plural = 'TblMasterRoles'

    def __str__(self):
        return str(self.role_name)

    def save(self, *args, **kwargs):
        if not self.pk and not self.role_code:
            from adminapp.services import DocumentNumberService
            DocumentNumberService.assign_document_number(self, field_name="role_code")
        super().save(*args, **kwargs)

class TblFormMaster(models.Model):
    # form_key = models.IntegerField(db_column='Form_Key')
    form_name = models.CharField(db_column='Form_Name', max_length=50)
    form_group = models.CharField(db_column='Form_Group', max_length=50)
    deleted = models.SmallIntegerField(db_column='Deleted')
    class Meta:
        db_table = 'Tbl_Form_Master'
        verbose_name = 'TblFormMaster'
        verbose_name_plural = 'TblFormMasters'

    def __str__(self):
        return str(self.form_name)

class TblSystemsetupBankdetails(models.Model):
    b_name = models.TextField(db_column='B_NAME')
    b_address = models.TextField(db_column='B_Address')
    b_account_no = models.TextField(db_column='B_AccountNo')
    blz = models.CharField(db_column='BLZ', max_length=50, null=True, blank=True)
    bic = models.CharField(db_column='BIC', max_length=50, null=True, blank=True)
    iban = models.CharField(db_column='IBAN', max_length=50, null=True, blank=True)
    
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='CREATED_BY', null=True, blank=True, related_name='+')
    created_date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
    last_updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='LAST_UPDATED_BY', null=True, blank=True, related_name='+')
    last_updated_date = models.DateTimeField(db_column='LAST_UPDATED_DATE', null=True, blank=True)
    deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='DELETED_BY', null=True, blank=True, related_name='+')
    deleted_date = models.DateTimeField(db_column='DELETED_DATE', null=True, blank=True)
    deleted = models.BooleanField(default=False, db_column='DELETED', null=True, blank=True)
    company_key = models.IntegerField(db_column='COMPANY_KEY', null=True, blank=True)

    class Meta:
        db_table = 'Tbl_Systemsetup_Bankdetails'
        verbose_name = 'TblSystemsetupBankdetails'
        verbose_name_plural = 'TblSystemsetupBankdetails'

    def __str__(self):
        return str(self.b_name)


#==============================User Master==============================================#

