from django.conf import settings
from django.db import models

class SafeArrayField(models.JSONField):
    """
    A field that behaves as an ArrayField on PostgreSQL and as a JSONField on other backends (like SQLite for tests).
    """
    def __init__(self, base_field, **kwargs):
        self.base_field = base_field
        super().__init__(**kwargs)

    def deconstruct(self):
        name, path, args, kwargs = super().deconstruct()
        kwargs['base_field'] = self.base_field
        return name, path, args, kwargs

    def db_type(self, connection):
        if connection.vendor == 'postgresql':
            return f"{self.base_field.db_type(connection)}[]"
        return super().db_type(connection)

    def from_db_value(self, value, expression, connection):
        if value is None:
            return value
        if isinstance(value, (list, tuple)):
            return list(value)
        if isinstance(value, str):
            import json
            try:
                parsed = json.loads(value)
                if isinstance(parsed, list):
                    return parsed
                return [parsed]
            except Exception:
                return [s.strip() for s in value.split(',') if s.strip()]
        return value

    def get_db_prep_value(self, value, connection, prepared=False):
        if connection.vendor == 'postgresql':
            if value is None:
                return value
            if isinstance(value, str):
                import json
                try:
                    value = json.loads(value)
                except Exception:
                    value = [s.strip() for s in value.split(',') if s.strip()]
            if not isinstance(value, (list, tuple)):
                value = [value]
            return list(value)
        return super().get_db_prep_value(value, connection, prepared=prepared)

    def get_placeholder(self, value, compiler, connection):
        if connection.vendor == 'postgresql':
            return '%s'
        if hasattr(super(), 'get_placeholder'):
            return super().get_placeholder(value, compiler, connection)
        return '%s'



#============================================================
class TblMasterUom(models.Model):
    # uom_id = models.BigIntegerField(db_column='UOM_ID',primary_key=True)
    uom_name = models.CharField(db_column='UOM_NAME', max_length=100, null=True, blank=True)
    machine_name = models.CharField(db_column='MACHINE_NAME', max_length=300, null=True, blank=True)
    ipaddress = models.CharField(db_column='IPADDRESS', max_length=50, null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='CREATED_BY', null=True, blank=True, related_name='+')
    created_date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
    last_updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='LAST_UPDATED_BY', null=True, blank=True, related_name='+')
    last_updated_date = models.DateTimeField(db_column='LAST_UPDATED_DATE', null=True, blank=True)
    deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='DELETED_BY', null=True, blank=True, related_name='+')
    deleted_date = models.DateTimeField(db_column='DELETED_DATE', null=True, blank=True)
    deleted = models.BooleanField(default=False, db_column='DELETED', null=True, blank=True)
    class Meta:
        db_table = 'Tbl_Master_UOM'
        verbose_name = 'TblMasterUom'
        verbose_name_plural = 'TblMasterUoms'

    def __str__(self):
        return str(self.uom_name)

class TblCurrencyMaster(models.Model):
    # currency_id = models.DecimalField(db_column='CURRENCY_ID', max_digits=18, decimal_places=0)
    currency_code = models.CharField(db_column='CURRENCY_CODE', max_length=50, null=True, blank=True)
    currency_name = models.CharField(db_column='CURRENCY_NAME', max_length=100, null=True, blank=True)
    conversion_factor = models.DecimalField(db_column='CONVERSION_FACTOR', max_digits=18, decimal_places=3, null=True, blank=True)
    currency_value = models.BooleanField(db_column='CURRENCY_VALUE', null=True, blank=True)
    machine_name = models.CharField(db_column='MACHINE_NAME', max_length=300, null=True, blank=True)
    ipaddress = models.CharField(db_column='IPADDRESS', max_length=50, null=True, blank=True)
    # created_by = models.DecimalField(db_column='CREATED_BY', max_digits=18, decimal_places=0, null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='CREATED_BY', null=True, blank=True, related_name='+')  #modified decimal into FK
    created_date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
    last_updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='LAST_UPDATED_BY', null=True, blank=True, related_name='+')  #modified decimal into FK
    # last_updated_by = models.DecimalField(db_column='LAST_UPDATED_BY', max_digits=18, decimal_places=0, null=True, blank=True)
    last_updated_date = models.DateTimeField(db_column='LAST_UPDATED_DATE', null=True, blank=True)
    deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='DELETED_BY', null=True, blank=True, related_name='+') #modified decimal into FK
    # deleted_by = models.DecimalField(db_column='DELETED_BY', max_digits=18, decimal_places=0, null=True, blank=True)
    deleted_date = models.DateTimeField(db_column='DELETED_DATE', null=True, blank=True)
    deleted = models.BooleanField(default=False, db_column='DELETED', null=True, blank=True)
    c_id = models.CharField(db_column='C_ID', max_length=10, null=True, blank=True)
    class Meta:
        db_table = 'Tbl_Currency_Master'
        verbose_name = 'TblCurrencyMaster'
        verbose_name_plural = 'TblCurrencyMasters'

    def __str__(self):
        return str(self.currency_code)


#=======================================Sales Organization==========================================#

# Create your models here.
class TblSalesOrganization(models.Model):
    # org_id = models.DecimalField(db_column='ORG_ID', max_digits=18, decimal_places=0)
    org_code = models.CharField(db_column='ORG_CODE', max_length=50, null=True, blank=True)
    org_name = models.CharField(db_column='ORG_NAME', max_length=50)
    org_head_id = models.DecimalField(db_column='ORG_HEAD_ID', max_digits=18, decimal_places=0)
    org_type = models.DecimalField(db_column='ORG_TYPE', max_digits=18, decimal_places=0)
    org_parent_id = models.DecimalField(db_column='ORG_PARENT_ID', max_digits=18, decimal_places=0, null=True, blank=True)
    org_employee_ids = models.TextField(db_column='ORG_EMPLOYEE_IDS')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='CREATED_BY', null=True, blank=True, related_name='+')
    created_date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
    last_updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='LAST_UPDATED_BY', null=True, blank=True, related_name='+')
    last_updated_date = models.DateTimeField(db_column='LAST_UPDATED_DATE', null=True, blank=True)
    deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='DELETED_BY', null=True, blank=True, related_name='+')
    deleted_date = models.DateTimeField(db_column='DELETED_DATE', null=True, blank=True)
    deleted = models.BooleanField(default=False, db_column='DELETED', null=True, blank=True)
    com_key = models.DecimalField(db_column='COM_KEY', max_digits=18, decimal_places=0, null=True, blank=True)
    sales_organization = models.DecimalField(db_column='sales_Organization', max_digits=18, decimal_places=0, null=True, blank=True)
    class Meta:
        db_table = 'Tbl_Sales_Organization'
        verbose_name = 'TblSalesOrganization'
        verbose_name_plural = 'TblSalesOrganizations'

    def __str__(self):
        return str(self.org_code)

    def save(self, *args, **kwargs):
        if not self.pk and not self.org_code:
            from adminapp.services import DocumentNumberService
            DocumentNumberService.assign_document_number(self, field_name="org_code")
        super().save(*args, **kwargs)

#=======================================Sales Target==============================================#

class TblSalesTarget(models.Model):
    # st_id = models.DecimalField(db_column='ST_ID', max_digits=18, decimal_places=0)
    group_target_id = models.DecimalField(db_column='GroupTarget_ID', max_digits=18, decimal_places=0, null=True, blank=True)
    financial_year = models.CharField(db_column='ST_FINANCIAL_YEAR', max_length=20, null=True, blank=True)
    org_id = models.DecimalField(db_column='ORG_ID', max_digits=18, decimal_places=0, null=True, blank=True)
    st_emp_id = models.DecimalField(db_column='ST_EMP_ID', max_digits=18, decimal_places=0, null=True, blank=True)
    st_product_group_id = models.DecimalField(db_column='ST_ProductGroupID', max_digits=18, decimal_places=0, null=True, blank=True)
    st_product_group_name = models.CharField(db_column='ST_ProductGroupName', max_length=255, null=True, blank=True)
    st_m1 = models.DecimalField(db_column='ST_M1', max_digits=18, decimal_places=2, null=True, blank=True)
    st_m2 = models.DecimalField(db_column='ST_M2', max_digits=18, decimal_places=2, null=True, blank=True)
    st_m3 = models.DecimalField(db_column='ST_M3', max_digits=18, decimal_places=2, null=True, blank=True)
    st_m4 = models.DecimalField(db_column='ST_M4', max_digits=18, decimal_places=2, null=True, blank=True)
    st_m5 = models.DecimalField(db_column='ST_M5', max_digits=18, decimal_places=2, null=True, blank=True)
    st_m6 = models.DecimalField(db_column='ST_M6', max_digits=18, decimal_places=2, null=True, blank=True)
    st_m7 = models.DecimalField(db_column='ST_M7', max_digits=18, decimal_places=2, null=True, blank=True)
    st_m8 = models.DecimalField(db_column='ST_M8', max_digits=18, decimal_places=2, null=True, blank=True)
    st_m9 = models.DecimalField(db_column='ST_M9', max_digits=18, decimal_places=2, null=True, blank=True)
    st_m10 = models.DecimalField(db_column='ST_M10', max_digits=18, decimal_places=2, null=True, blank=True)
    st_m11 = models.DecimalField(db_column='ST_M11', max_digits=18, decimal_places=2, null=True, blank=True)
    st_m12 = models.DecimalField(db_column='ST_M12', max_digits=18, decimal_places=2, null=True, blank=True)
    sales_target = models.DecimalField(db_column='ST_TARGET', max_digits=18, decimal_places=2, null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='CREATED_BY', null=True, blank=True, related_name='+')
    created_date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
    last_updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='LAST_UPDATED_BY', null=True, blank=True, related_name='+')
    last_updated_date = models.DateTimeField(db_column='LAST_UPDATED_DATE', null=True, blank=True)
    deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='DELETED_BY', null=True, blank=True, related_name='+')
    deleted_date = models.DateTimeField(db_column='DELETED_DATE', null=True, blank=True)
    deleted = models.BooleanField(default=False, db_column='DELETED', null=True, blank=True)
    com_key = models.DecimalField(db_column='COM_KEY', max_digits=18, decimal_places=0, null=True, blank=True)

    class Meta:
        db_table = 'Tbl_Sales_Target'
        verbose_name = 'TblSalesTarget'
        verbose_name_plural = 'TblSalesTargets'

    def __str__(self):
        return str(self.id)  

# class TblSalesTarget(models.Model):
#     # sales_target_id = models.DecimalField(db_column='SALES_TARGET_ID', max_digits=18, decimal_places=0)
#     financial_year = models.CharField(db_column='FINANCIAL_YEAR', max_length=10, null=True, blank=True)
#     sales_target = models.DecimalField(db_column='SALES_TARGET', max_digits=18, decimal_places=2)
#     target_for_employee = models.DecimalField(db_column='TARGET_FOR_EMPLOYEE', max_digits=18, decimal_places=2)
#     target_for_division = models.DecimalField(db_column='TARGET_FOR_DIVISION', max_digits=18, decimal_places=2)
#     created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='CREATED_BY', null=True, blank=True, related_name='+')
#     created_date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
#     last_updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='LAST_UPDATED_BY', null=True, blank=True, related_name='+')
#     last_updated_date = models.DateTimeField(db_column='LAST_UPDATED_DATE', null=True, blank=True)
#     deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='DELETED_BY', null=True, blank=True, related_name='+')
#     deleted_date = models.DateTimeField(db_column='DELETED_DATE', null=True, blank=True)
#     deleted = models.BooleanField(default=False, db_column='DELETED', null=True, blank=True)
#     com_key = models.DecimalField(db_column='COM_KEY', max_digits=18, decimal_places=0, null=True, blank=True)
#     class Meta:
#         db_table = 'Tbl_Sales_Target'
#         verbose_name = 'TblSalesTarget'
#         verbose_name_plural = 'TblSalesTargets'

  
#======================================Company Master==============================================#
class TblMasterCompanydetails(models.Model):
    # com_id = models.DecimalField(db_column='COM_ID', max_digits=18, decimal_places=0)
    com_name = models.CharField(db_column='COM_NAME', max_length=150)
    com_displayname = models.CharField(db_column='COM_DISPLAYNAME', max_length=100, null=True, blank=True)
    com_street = models.TextField(db_column='COM_STREET', null=True, blank=True)
    com_city = models.TextField(db_column='COM_CITY', null=True, blank=True)
    com_zip = models.CharField(db_column='COM_ZIP', max_length=20, null=True, blank=True)
    com_country = models.CharField(db_column='COM_COUNTRY', max_length=150, null=True, blank=True)
    com_email = models.CharField(db_column='COM_EMAIL', max_length=50, null=True, blank=True)
    com_fax = models.CharField(db_column='COM_FAX', max_length=20, null=True, blank=True)
    com_phone = models.CharField(db_column='COM_PHONE', max_length=20, null=True, blank=True)
    com_mobile = models.CharField(db_column='COM_MOBILE', max_length=20, null=True, blank=True)
    com_web = models.CharField(db_column='COM_WEB', max_length=100, null=True, blank=True)
    com_remarks = models.CharField(db_column='COM_REMARKS', max_length=500, null=True, blank=True)
    cust_supp = models.IntegerField(db_column='Cust_Supp', null=True, blank=True)
    company_id = models.CharField(db_column='Company_ID', max_length=50, null=True, blank=True)
    tax_no = models.CharField(db_column='Tax_No', max_length=50, null=True, blank=True)
    machine_name = models.CharField(db_column='MACHINE_NAME', max_length=300, null=True, blank=True)
    ipaddress = models.CharField(db_column='IPADDRESS', max_length=50, null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='CREATED_BY', null=True, blank=True, related_name='+')
    created_date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
    last_updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='LAST_UPDATED_BY', null=True, blank=True, related_name='+')
    last_updated_date = models.DateTimeField(db_column='LAST_UPDATED_DATE', null=True, blank=True)
    deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='DELETED_BY', null=True, blank=True, related_name='+')
    deleted_date = models.DateTimeField(db_column='DELETED_DATE', null=True, blank=True)
    deleted = models.BooleanField(default=False, db_column='DELETED', null=True, blank=True)
    com_state = models.TextField(db_column='COM_STATE', null=True, blank=True)
    com_code = models.CharField(db_column='COM_CODE', max_length=50, null=True, blank=True)
    com_ustid = models.CharField(db_column='COM_USTID', max_length=50, null=True, blank=True)
    com_key = models.DecimalField(db_column='COM_KEY', max_digits=18, decimal_places=0, null=True, blank=True)
    com_credit_days = models.IntegerField(db_column='COM_CreditDays', null=True, blank=True)
    com_sales_person = models.DecimalField(db_column='COM_Sales_Person', max_digits=18, decimal_places=0, null=True, blank=True)
    com_no_tax = models.CharField(db_column='COM_NO_TAX', max_length=500, null=True, blank=True)  #added 23/06/2026
    decision_market = models.BooleanField(db_column='Decision_Market', default=False)
    company_document = models.ManyToManyField('mediaapp.MediaAsset', blank=True, related_name='company_documents')
    class Meta:
        db_table = 'Tbl_Master_CompanyDetails'
        verbose_name = 'TblMasterCompanydetails'
        verbose_name_plural = 'TblMasterCompanydetailss'

    def __str__(self):
        return str(self.com_name)

    def save(self, *args, **kwargs):
        if not self.pk and not self.com_code:
            from adminapp.services import DocumentNumberService
            DocumentNumberService.assign_document_number(self, field_name="com_code")
        super().save(*args, **kwargs)

class TblMasterCompanycontacts(models.Model):
    # contact_id = models.DecimalField(db_column='CONTACT_ID', max_digits=18, decimal_places=0)
    com = models.ForeignKey('TblMasterCompanydetails', on_delete=models.CASCADE, db_column='COM_ID', related_name='tbl_master_companycontacts_com_id_set')
    title = models.CharField(db_column='TITLE', max_length=50, null=True, blank=True)
    first_name = models.CharField(db_column='FIRST_NAME', max_length=50, null=True, blank=True)
    last_name = models.CharField(db_column='LAST_NAME', max_length=50, null=True, blank=True)
    job_title = models.CharField(db_column='JOB_TITLE', max_length=50, null=True, blank=True)
    phone = models.CharField(db_column='PHONE', max_length=20, null=True, blank=True)
    fax = models.CharField(db_column='FAX', max_length=20, null=True, blank=True)
    mobile = models.CharField(db_column='MOBILE', max_length=20, null=True, blank=True)
    email = models.CharField(db_column='EMAIL', max_length=50, null=True, blank=True)
    remarks = models.CharField(db_column='REMARKS', max_length=500, null=True, blank=True)
    machine_name = models.CharField(db_column='MACHINE_NAME', max_length=300, null=True, blank=True)
    ipaddress = models.CharField(db_column='IPADDRESS', max_length=50, null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='CREATED_BY', null=True, blank=True, related_name='+')
    created_date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
    last_updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='LAST_UPDATED_BY', null=True, blank=True, related_name='+')
    last_updated_date = models.DateTimeField(db_column='LAST_UPDATED_DATE', null=True, blank=True)
    deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='DELETED_BY', null=True, blank=True, related_name='+')
    deleted_date = models.DateTimeField(db_column='DELETED_DATE', null=True, blank=True)
    deleted = models.BooleanField(default=False, db_column='DELETED', null=True, blank=True)
    com_key = models.DecimalField(db_column='COM_KEY', max_digits=18, decimal_places=0, null=True, blank=True)
    class Meta:
        db_table = 'Tbl_Master_CompanyContacts'
        verbose_name = 'TblMasterCompanycontacts'
        verbose_name_plural = 'TblMasterCompanycontactss'

    def __str__(self):
        return str(self.title)

class TblMasterCompanybank(models.Model):
    # b_id = models.DecimalField(db_column='B_ID', max_digits=18, decimal_places=0)
    # b_pid = models.DecimalField(db_column='B_PID', max_digits=18, decimal_places=0)  #FK (Tbl_Master_CompanyDetails)
    b_pid = models.ForeignKey('TblMasterCompanydetails',on_delete=models.SET_NULL,db_column='B_PID', null=True, blank=True, related_name='company_banks')   #modified this field into FK
    b_name = models.TextField(db_column='B_NAME')
    address = models.TextField(db_column='Address')
    b_account_no = models.TextField(db_column='B_AccountNo')
    swift = models.CharField(db_column='SWIFT', max_length=50, null=True, blank=True)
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
    com_key = models.DecimalField(db_column='COM_KEY', max_digits=18, decimal_places=0, null=True, blank=True)
    class Meta:
        db_table = 'Tbl__Master_CompanyBank'
        verbose_name = 'TblMasterCompanybank'
        verbose_name_plural = 'TblMasterCompanybanks'

    def __str__(self):
        return str(self.swift)

class TblMasterComm(models.Model):
    # comm_id = models.DecimalField(db_column='COMM_ID', max_digits=18, decimal_places=0)
    com = models.ForeignKey('TblMasterCompanydetails', on_delete=models.CASCADE, db_column='COM_ID', related_name='tbl_master_comm_com_id_set')
    communication = models.CharField(db_column='COMMUNICATION', max_length=1000, null=True, blank=True)
    made_by = models.DecimalField(db_column='MADE_BY', max_digits=18, decimal_places=0, null=True, blank=True)
    comm_date = models.DateTimeField(db_column='COMM_DATE', null=True, blank=True)
    whom_by = models.DecimalField(db_column='Whom_by', max_digits=18, decimal_places=0, null=True, blank=True)
    machine_name = models.CharField(db_column='MACHINE_NAME', max_length=300, null=True, blank=True)
    ipaddress = models.CharField(db_column='IPADDRESS', max_length=50, null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='CREATED_BY', null=True, blank=True, related_name='+')
    created_date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
    last_updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='LAST_UPDATED_BY', null=True, blank=True, related_name='+')
    last_updated_date = models.DateTimeField(db_column='LAST_UPDATED_DATE', null=True, blank=True)
    deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='DELETED_BY', null=True, blank=True, related_name='+')
    deleted_date = models.DateTimeField(db_column='DELETED_DATE', null=True, blank=True)
    deleted = models.BooleanField(default=False, db_column='DELETED', null=True, blank=True)
    class Meta:
        db_table = 'Tbl_Master_Comm'
        verbose_name = 'TblMasterComm'
        verbose_name_plural = 'TblMasterComms'

    def __str__(self):
        return str(self.communication)


#=======================================Product Master===============================================#
class TblProductCategory(models.Model):
    # pg_id = models.DecimalField(db_column='PG_ID', max_digits=18, decimal_places=0)
    pg_code = models.CharField(db_column='PG_CODE', max_length=50, null=True, blank=True)
    pg_name = models.CharField(db_column='PG_NAME', max_length=50)
    pg_type = models.DecimalField(db_column='PG_TYPE', max_digits=18, decimal_places=0)
    pg_initial = models.CharField(db_column='PG_Initial', max_length=2, null=True, blank=True)
    cat_code = models.DecimalField(db_column='CAT_CODE', max_digits=18, decimal_places=0)
    cat_name = models.CharField(db_column='CAT_NAME', max_length=50)
    cat_description = models.CharField(db_column='CAT_DESCRIPTION', max_length=100, null=True, blank=True)
    machine_name = models.CharField(db_column='MACHINE_NAME', max_length=300, null=True, blank=True)
    ipaddress = models.CharField(db_column='IPADDRESS', max_length=50, null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='CREATED_BY', null=True, blank=True, related_name='+')
    created_date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
    last_updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='LAST_UPDATED_BY', null=True, blank=True, related_name='+')
    last_updated_date = models.DateTimeField(db_column='LAST_UPDATED_DATE', null=True, blank=True)
    deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='DELETED_BY', null=True, blank=True, related_name='+')
    deleted_date = models.DateTimeField(db_column='DELETED_DATE', null=True, blank=True)
    deleted = models.BooleanField(default=False, db_column='DELETED', null=True, blank=True)
    com_key = models.DecimalField(db_column='COM_KEY', max_digits=18, decimal_places=0, null=True, blank=True)

    class Meta:
        db_table = 'TblProductCategory'
        verbose_name = 'TblProductCategory'
        verbose_name_plural = 'TblProductCategory'

    def __str__(self):
        return str(self.cat_name)

    def save(self, *args, **kwargs):
        if not self.pk and not self.pg_code:
            from adminapp.services import DocumentNumberService
            DocumentNumberService.assign_document_number(self, field_name="pg_code")
        super().save(*args, **kwargs)

class TblProductgroup(models.Model):
    # pg_id = models.DecimalField(db_column='PG_ID', max_digits=18, decimal_places=0)
    pg_code = models.CharField(db_column='PG_CODE', max_length=50, null=True, blank=True)
    pg_name = models.CharField(db_column='PG_NAME', max_length=50)
    pg_type = models.DecimalField(db_column='PG_TYPE', max_digits=18, decimal_places=0)
    pg_parent_id = models.ForeignKey(TblProductCategory, on_delete=models.CASCADE, db_column='PG_PARENT_ID', related_name='PG_PARENT_ID_inTblProductCategory')
    # models.DecimalField(db_column='PG_PARENT_ID', max_digits=18, decimal_places=0, null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='CREATED_BY', null=True, blank=True, related_name='+')
    created_date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
    last_updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='LAST_UPDATED_BY', null=True, blank=True, related_name='+')
    last_updated_date = models.DateTimeField(db_column='LAST_UPDATED_DATE', null=True, blank=True)
    deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='DELETED_BY', null=True, blank=True, related_name='+')
    deleted_date = models.DateTimeField(db_column='DELETED_DATE', null=True, blank=True)
    deleted = models.BooleanField(default=False, db_column='DELETED', null=True, blank=True)
    com_key = models.DecimalField(db_column='COM_KEY', max_digits=18, decimal_places=0, null=True, blank=True)
    pg_initial = models.CharField(db_column='PG_Initial', max_length=2, null=True, blank=True)
    class Meta:
        db_table = 'Tbl_ProductGroup'
        verbose_name = 'TblProductgroup'
        verbose_name_plural = 'TblProductgroups'

    def __str__(self):
        return str(self.pg_code)

    def save(self, *args, **kwargs):
        if not self.pk and not self.pg_code:
            from adminapp.services import DocumentNumberService
            DocumentNumberService.assign_document_number(self, field_name="pg_code")
        super().save(*args, **kwargs)

class TblProductMaster(models.Model):
    # p_id = models.DecimalField(db_column='P_ID', max_digits=18, decimal_places=0)
    p_code = models.CharField(db_column='P_Code', max_length=150, null=True, blank=True)
    p_article_no = models.CharField(db_column='P_ArticleNo', max_length=50, null=True, blank=True)
    p_category_id = models.ForeignKey(TblProductCategory, on_delete=models.CASCADE, db_column='P_CategoryID', related_name='P_CategoryID_inTblProductCategory', null=True, blank=True)  #added null
    # models.DecimalField(db_column='P_CategoryID', max_digits=18, decimal_places=0)
    p_subcategory_id = models.ForeignKey(TblProductgroup, on_delete=models.CASCADE, db_column='P_SubcategoryID', related_name='P_SubcategoryID_inTblProductgroup', null=True, blank=True)  #added null
    # models.DecimalField(db_column='P_SubcategoryID', max_digits=18, decimal_places=0)
    p_name = models.CharField(db_column='P_Name', max_length=500)
    p_short_name = models.CharField(db_column='P_ShortName', max_length=50)
    p_description = models.TextField(db_column='P_Description')
    p_uom = models.ForeignKey(TblMasterUom, on_delete=models.CASCADE, db_column='P_UOM', related_name='P_UOM_inTblMasterUom', null=True, blank=True)  #added null
    # models.CharField(db_column='P_UOM', max_length=10) TblMasterUom
    p_packing_quantity = models.DecimalField(db_column='P_PackingQuantity', max_digits=18, decimal_places=0)
    p_remark1 = models.TextField(db_column='P_Remark1', null=True, blank=True)
    p_remark2 = models.TextField(db_column='P_Remark2', null=True, blank=True)
    p_remark3 = models.TextField(db_column='P_Remark3', null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='CREATED_BY', null=True, blank=True, related_name='+')
    created_date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
    last_updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='LAST_UPDATED_BY', null=True, blank=True, related_name='+')
    last_updated_date = models.DateTimeField(db_column='LAST_UPDATED_DATE', null=True, blank=True)
    deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='DELETED_BY', null=True, blank=True, related_name='+')
    deleted_date = models.DateTimeField(db_column='DELETED_DATE', null=True, blank=True)
    deleted = models.BooleanField(default=False, db_column='DELETED', null=True, blank=True)
    com_key = models.DecimalField(db_column='COM_KEY', max_digits=18, decimal_places=0, null=True, blank=True)
    p_packing_quantity_uom = models.TextField(db_column='P_PackingQuantityUOM', null=True, blank=True)
    p_is_stock = models.BooleanField(db_column='P_IsStock', null=True, blank=True)
    p_rol = models.DecimalField(db_column='P_ROL', max_digits=18, decimal_places=3)
    p_msl = models.DecimalField(db_column='P_MSL', max_digits=18, decimal_places=3)
    p_quality_standard = SafeArrayField(models.CharField(max_length=150), db_column='P_QualityStandard', blank=True, null=True)
    
    class Meta:
        db_table = 'Tbl_Product_Master'
        verbose_name = 'TblProductMaster'
        verbose_name_plural = 'TblProductMasters'

    def __str__(self):
        return str(self.p_code)

    def save(self, *args, **kwargs):
        if not self.pk and not self.p_code:
            from adminapp.services import DocumentNumberService
            DocumentNumberService.assign_document_number(self, field_name="p_code")
        super().save(*args, **kwargs)


#New Table created for Category, previously Productgroup used for storing Category & Group

#==============================Payment Term==============================#

class TblPaymentTerms(models.Model):
    # pt_id = models.DecimalField(db_column='PT_ID', max_digits=18, decimal_places=0)
    pt_code = models.CharField(db_column='PT_Code', max_length=50, null=True, blank=True)
    pt_name = models.CharField(db_column='PT_Name', max_length=50)
    pt_credit_days = models.IntegerField(db_column='PT_CreditDays', null=True, blank=True)
    pt_discount_type = models.CharField(db_column='PT_DiscountType', max_length=15, null=True, blank=True)
    pt_discount_per = models.DecimalField(db_column='PT_DiscountPer', max_digits=18, decimal_places=0, null=True, blank=True)
    pt_discount_amount = models.DecimalField(db_column='PT_DiscountAmount', max_digits=18, decimal_places=0, null=True, blank=True)
    pt_discount_days = models.IntegerField(db_column='PT_DiscountDays', null=True, blank=True)
    pt_is_advance = models.BooleanField(db_column='PT_IsAdvance', null=True, blank=True)
    pt_advance_type = models.CharField(db_column='PT_AdvanceType', max_length=15, null=True, blank=True)
    pt_advance_per = models.DecimalField(db_column='PT_AdvancePer', max_digits=18, decimal_places=0, null=True, blank=True)
    pt_advance_amount = models.DecimalField(db_column='PT_AdvanceAmount', max_digits=18, decimal_places=3, null=True, blank=True)
    pt_details = models.TextField(db_column='PT_Details', null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='CREATED_BY', null=True, blank=True, related_name='+')
    created_date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
    last_updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='LAST_UPDATED_BY', null=True, blank=True, related_name='+')
    last_updated_date = models.DateTimeField(db_column='LAST_UPDATED_DATE', null=True, blank=True)
    deleted = models.BooleanField(default=False, db_column='DELETED', null=True, blank=True)
    com_key = models.DecimalField(db_column='COM_KEY', max_digits=18, decimal_places=0, null=True, blank=True)
    class Meta:
        db_table = 'Tbl_Payment_Terms'
        verbose_name = 'TblPaymentTerms'
        verbose_name_plural = 'TblPaymentTermss'

    def __str__(self):
        return str(self.pt_code)

    def save(self, *args, **kwargs):
        if not self.pk and not self.pt_code:
            from adminapp.services import DocumentNumberService
            DocumentNumberService.assign_document_number(self, field_name="pt_code")
        super().save(*args, **kwargs)

#==============================Store Master================================#
class TblStoremaster(models.Model):
    # sm_id = models.DecimalField(db_column='SM_Id', max_digits=18, decimal_places=0)
    sm_code = models.CharField(db_column='SM_Code', max_length=50, null=True, blank=True)
    sm_name = models.TextField(db_column='SM_Name')
    sm_store_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, db_column='SM_Store_User', related_name='SM_Store_UserinTblStoremaster')   
    # models.DecimalField(db_column='SM_Store_User', max_digits=18, decimal_places=0, null=True, blank=True)
    sm_addressline1 = models.TextField(db_column='SM_Addressline1', null=True, blank=True)
    sm_addressline2 = models.TextField(db_column='SM_Addressline2', null=True, blank=True)
    sm_country = models.CharField(db_column='SM_Country', max_length=50, null=True, blank=True)
    sm_state = models.TextField(db_column='SM_State', null=True, blank=True)
    sm_city = models.TextField(db_column='SM_City', null=True, blank=True)
    sm_zipcode = models.CharField(db_column='SM_Zipcode', max_length=50, null=True, blank=True)
    sm_activeflag = models.BooleanField(db_column='SM_Activeflag', null=True, blank=True)
    sm_delete_status = models.BooleanField(db_column='SM_DeleteStatus', null=True, blank=True)
    sm_entered_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='SM_EnteredBy', null=True, blank=True, related_name='+')
    # models.CharField(db_column='SM_EnteredBy', max_length=50, null=True, blank=True)
    sm_entered_date = models.DateTimeField(db_column='SM_EnteredDate', null=True, blank=True)
    sm_updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='SM_UpdatedBy', null=True, blank=True, related_name='+')
    # models.CharField(db_column='SM_UpdatedBy', max_length=50, null=True, blank=True)
    sm_updated_date = models.DateTimeField(db_column='SM_UpdatedDate', null=True, blank=True)
    sm_company_key = models.IntegerField(db_column='SM_CompanyKey', null=True, blank=True)
    class Meta:
        db_table = 'tbl_StoreMaster'
        verbose_name = 'TblStoremaster'
        verbose_name_plural = 'TblStoremasters'

    def __str__(self):
        return str(self.sm_code)

    def save(self, *args, **kwargs):
        if not self.pk and not self.sm_code:
            from adminapp.services import DocumentNumberService
            DocumentNumberService.assign_document_number(self, field_name="sm_code")
        super().save(*args, **kwargs)

class TblStoredetails(models.Model):
    # sd_id = models.IntegerField(db_column='SD_Id')
    sd_sm_id = models.ForeignKey(TblStoremaster, on_delete=models.CASCADE, db_column='SD_SM_ID', related_name='SD_SM_IDinTblStoredetails', null=True, blank=True)  #added null
    # models.DecimalField(db_column='SD_SM_ID', max_digits=18, decimal_places=0, null=True, blank=True)
    sd_itemcode = models.ForeignKey(TblProductMaster, on_delete=models.CASCADE, db_column='SD_Itemcode', related_name='SD_ItemcodeinTblStoredetails', null=True, blank=True)  #added null
    #  models.DecimalField(db_column='SD_Itemcode', max_digits=18, decimal_places=0, null=True, blank=True)
    sd_item_description = models.CharField(db_column='SD_ItemDescription', max_length=500, null=True, blank=True)
    sd_uom = models.CharField(db_column='SD_UOM', max_length=50, null=True, blank=True)  #FK(MasterUOM)
    sd_opening_stock = models.DecimalField(db_column='SD_OpeningStock', max_digits=12, decimal_places=3)
    sd_opening_rate = models.DecimalField(db_column='SD_OpeningRate', max_digits=12, decimal_places=3)
    sd_current_stock = models.DecimalField(db_column='SD_CurrentStock', max_digits=12, decimal_places=3, null=True, blank=True)
    sd_closing_stock = models.DecimalField(db_column='SD_ClosingStock', max_digits=12, decimal_places=3, null=True, blank=True)
    class Meta:
        db_table = 'tbl_StoreDetails'
        verbose_name = 'TblStoredetails'
        verbose_name_plural = 'TblStoredetailss'

    def save(self, *args, **kwargs):
        from decimal import Decimal
        if self.sd_current_stock is None:
            self.sd_current_stock = self.sd_opening_stock if self.sd_opening_stock is not None else Decimal('0.000')
        if self.sd_closing_stock is None:
            self.sd_closing_stock = self.sd_current_stock if self.sd_current_stock is not None else Decimal('0.000')
        super().save(*args, **kwargs)

    def __str__(self):
        return str(self.sd_item_description)

#=================================Product Catalogue===============================#
class TblProductcatalogMaster(models.Model):
    # pc_master_id = models.DecimalField(db_column='PC_MasterID', max_digits=18, decimal_places=0)
    pc_code = models.CharField(db_column='PC_CODE', max_length=50, null=True, blank=True)
    pc_name = models.CharField(db_column='PC_Name', max_length=100, null=True, blank=True)
    pc_description = models.TextField(db_column='PC_Description', null=True, blank=True)
    pc_catalogue_code = models.CharField(db_column='PC_CatalogueCode', max_length=50, null=True, blank=True)
    pc_product_category = models.IntegerField(db_column='PC_ProductCategory')
    pc_sub_product_category = models.IntegerField(db_column='PC_SubProductCategory', null=True, blank=True)
    
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='CREATED_BY', null=True, blank=True, related_name='+')
    created_date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
    last_updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='LAST_UPDATED_BY', null=True, blank=True, related_name='+')
    last_updated_date = models.DateTimeField(db_column='LAST_UPDATED_DATE', null=True, blank=True)
    deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='DELETED_BY', null=True, blank=True, related_name='+')
    deleted_date = models.DateTimeField(db_column='DELETED_DATE', null=True, blank=True)
    deleted = models.BooleanField(default=False, db_column='DELETED', null=True, blank=True)
    com_key = models.DecimalField(db_column='COM_KEY', max_digits=18, decimal_places=0, null=True, blank=True)
    active_status = models.BooleanField(db_column='ACTIVE_STATUS', null=True, blank=True)
    validity_date = models.DateTimeField(db_column='VALIDITY_DATE', null=True, blank=True)
    pc_catalog_type = models.IntegerField(db_column='PC_CatalogType', null=True, blank=True)
    class Meta:
        db_table = 'Tbl_ProductCatalog_Master'
        verbose_name = 'TblProductcatalogMaster'
        verbose_name_plural = 'TblProductcatalogMasters'

    def __str__(self):
        return str(self.pc_name)

    def save(self, *args, **kwargs):
        if not self.pk and not self.pc_code:
            from adminapp.services import DocumentNumberService
            DocumentNumberService.assign_document_number(self, field_name="pc_code")
        super().save(*args, **kwargs)

class TblProductcatalog(models.Model):
    # pc_id = models.DecimalField(db_column='PC_ID', max_digits=18, decimal_places=0)
    # pc_code = models.ForeignKey(TblProductcatalogMaster, to_field='pc_code',on_delete=models.CASCADE, db_column='PC_CODE', related_name='PC_CODEinTblProductcatalog')
    ProductCatalog_Master_id = models.ForeignKey(TblProductcatalogMaster,on_delete=models.CASCADE, db_column='ProductCatalog_Master_id', related_name='PC_CODEinTblProductcatalog', null=True, blank=True)  
    pc_code =models.CharField(db_column='PC_CODE', max_length=50, null=True, blank=True)
    #FK
    product_id = models.ForeignKey(TblProductMaster, on_delete=models.CASCADE, db_column='PRODUCT_ID', related_name='TblProductMasterinTblProductcatalog', null=True, blank=True)  #added null
    # models.DecimalField(db_column='PRODUCT_ID', max_digits=18, decimal_places=0, null=True, blank=True)
    product_code = models.CharField(db_column='PRODUCT_CODE', max_length=50, null=True, blank=True)
    product_specification = models.TextField(db_column='PRODUCT_SPECIFICATION', null=True, blank=True)
    #FK
    product_uom = models.ForeignKey(TblMasterUom, on_delete=models.CASCADE, db_column='PRODUCT_UOM', related_name='TblMasterUominTblProductcatalog', null=True, blank=True)  #added null
    # models.CharField(db_column='PRODUCT_UOM', max_length=15, null=True, blank=True)
    product_category_code = models.ForeignKey(TblProductCategory, on_delete=models.CASCADE, db_column='PRODUCT_CATEGORY_CODE', related_name='PRODUCT_CATEGORY_CODEinTblProductcatalog', null=True, blank=True)  #added null
    # models.DecimalField(db_column='PRODUCT_CATEGORY_CODE', max_digits=18, decimal_places=0)
    product_subcategory_code = models.ForeignKey(TblProductgroup, on_delete=models.CASCADE, db_column='PRODUCT_SUBCATEGORY_CODE', related_name='PRODUCT_SUBCATEGORY_CODEinTblProductgroup', null=True, blank=True)  #added null
    # models.DecimalField(db_column='PRODUCT_SUBCATEGORY_CODE', max_digits=18, decimal_places=0)
    unit_price1 = models.DecimalField(db_column='UNIT_PRICE1', max_digits=18, decimal_places=3)
    unit_price2 = models.DecimalField(db_column='UNIT_PRICE2', max_digits=18, decimal_places=3)
    unit_price3 = models.DecimalField(db_column='UNIT_PRICE3', max_digits=18, decimal_places=3)
    unit_price4 = models.DecimalField(db_column='UNIT_PRICE4', max_digits=18, decimal_places=3)
    last_price_rewise_date = models.DateTimeField(db_column='LAST_PRICE_REWISE_DATE')
    active_status = models.BooleanField(db_column='ACTIVE_STATUS', null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='CREATED_BY', null=True, blank=True, related_name='+')
    created_date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
    last_updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='LAST_UPDATED_BY', null=True, blank=True, related_name='+')
    last_updated_date = models.DateTimeField(db_column='LAST_UPDATED_DATE', null=True, blank=True)
    deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='DELETED_BY', null=True, blank=True, related_name='+')
    deleted_date = models.DateTimeField(db_column='DELETED_DATE', null=True, blank=True)
    deleted = models.BooleanField(default=False, db_column='DELETED', null=True, blank=True)
    com_key = models.DecimalField(db_column='COM_KEY', max_digits=18, decimal_places=0, null=True, blank=True)
    summer_price = models.DecimalField(db_column='Summer_Price', max_digits=18, decimal_places=3, null=True, blank=True)
    winter_price = models.DecimalField(db_column='Winter_Price', max_digits=18, decimal_places=3, null=True, blank=True)
    
    class Meta:
        db_table = 'Tbl_ProductCatalog'
        verbose_name = 'TblProductcatalog'
        verbose_name_plural = 'TblProductcatalogs'

    def __str__(self):
        return str(self.pc_code)

#====================================UnScreen Tables===================================#

#====================================Print Template====================================#
class TblPrintTemplate(models.Model):
    template_code = models.CharField(db_column='TEMPLATE_CODE', max_length=100, null=True, blank=True)
    template_name = models.CharField(db_column='TEMPLATE_NAME', max_length=200, null=True, blank=True)
    menu_type = models.CharField(db_column='MENU_TYPE', max_length=100, null=True, blank=True)
    language = models.CharField(db_column='LANGUAGE', max_length=50, null=True, blank=True)
    description = models.TextField(db_column='DESCRIPTION', null=True, blank=True)
    header_template = models.TextField(db_column='HEADER_TEMPLATE', null=True, blank=True)  # Contains HTML data
    footer_template = models.TextField(db_column='FOOTER_TEMPLATE', null=True, blank=True)  # Contains HTML data
    machine_name = models.CharField(db_column='MACHINE_NAME', max_length=300, null=True, blank=True)
    ipaddress = models.CharField(db_column='IPADDRESS', max_length=50, null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='CREATED_BY', null=True, blank=True, related_name='+')
    created_date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
    last_updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='LAST_UPDATED_BY', null=True, blank=True, related_name='+')
    last_updated_date = models.DateTimeField(db_column='LAST_UPDATED_DATE', null=True, blank=True)
    deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='DELETED_BY', null=True, blank=True, related_name='+')
    deleted_date = models.DateTimeField(db_column='DELETED_DATE', null=True, blank=True)
    deleted = models.BooleanField(default=False, db_column='DELETED', null=True, blank=True)
    com_key = models.DecimalField(db_column='COM_KEY', max_digits=18, decimal_places=0, null=True, blank=True)

    class Meta:
        db_table = 'Tbl_Print_Template'
        verbose_name = 'TblPrintTemplate'
        verbose_name_plural = 'TblPrintTemplates'

    def __str__(self):
        return str(self.template_name)

    def save(self, *args, **kwargs):
        if not self.pk and not self.template_code:
            from adminapp.services import DocumentNumberService
            DocumentNumberService.assign_document_number(self, field_name="template_code")
        super().save(*args, **kwargs)


#====================================Forwarder Track Container====================================#
class TblForwarderTrackContainer(models.Model):
    forwarder_code = models.CharField(db_column='FORWARDER_CODE', max_length=50, null=True, blank=True)
    forwarder_name = models.CharField(db_column='FORWARDER_NAME', max_length=200)
    tracking_url = models.TextField(db_column='TRACKING_URL', null=True, blank=True)
    description = models.TextField(db_column='DESCRIPTION', null=True, blank=True)
    status = models.BooleanField(db_column='STATUS', default=True)

    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='CREATED_BY', null=True, blank=True, related_name='+')
    created_date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True, auto_now_add=True)
    last_updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='LAST_UPDATED_BY', null=True, blank=True, related_name='+')
    last_updated_date = models.DateTimeField(db_column='LAST_UPDATED_DATE', null=True, blank=True, auto_now=True)
    deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='DELETED_BY', null=True, blank=True, related_name='+')
    deleted_date = models.DateTimeField(db_column='DELETED_DATE', null=True, blank=True)
    deleted = models.BooleanField(default=False, db_column='DELETED', null=True, blank=True)
    com_key = models.DecimalField(db_column='COM_KEY', max_digits=18, decimal_places=0, null=True, blank=True)

    class Meta:
        db_table = 'Tbl_Forwarder_Track_Container'
        verbose_name = 'TblForwarderTrackContainer'
        verbose_name_plural = 'TblForwarderTrackContainers'

    def save(self, *args, **kwargs):
        if not self.forwarder_code or str(self.forwarder_code).strip() in ("", "None", "Auto-generated", "Auto generated"):
            from adminapp.services import DocumentNumberService
            DocumentNumberService.assign_document_number(self, field_name="forwarder_code")
        super().save(*args, **kwargs)

    def __str__(self):
        return str(self.forwarder_name)


#====================================Company CRM Related Models====================================#
class TblCompanyNotes(models.Model):
    NOTE_TYPE_CHOICES = (
        ('General', 'General'),
        ('Meeting Note', 'Meeting Note'),
        ('Phone Call', 'Phone Call'),
        ('Important', 'Important'),
        ('Internal', 'Internal'),
    )

    com = models.ForeignKey(
        'TblMasterCompanydetails',
        on_delete=models.CASCADE,
        db_column='COM_ID',
        related_name='company_notes'
    )
    contact = models.ForeignKey(
        'TblMasterCompanycontacts',
        on_delete=models.SET_NULL,
        db_column='CONTACT_ID',
        null=True,
        blank=True,
        related_name='company_notes'
    )
    subject = models.CharField(db_column='SUBJECT', max_length=250, null=True, blank=True)
    note_text = models.TextField(db_column='NOTE_TEXT')
    note_type = models.CharField(db_column='NOTE_TYPE', max_length=50, choices=NOTE_TYPE_CHOICES, default='General')
    is_pinned = models.BooleanField(db_column='IS_PINNED', default=False)
    attachment = models.FileField(upload_to='company_notes_attachments/', db_column='ATTACHMENT', null=True, blank=True)
    
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='CREATED_BY', null=True, blank=True, related_name='+')
    created_date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True, auto_now_add=True)
    last_updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='LAST_UPDATED_BY', null=True, blank=True, related_name='+')
    last_updated_date = models.DateTimeField(db_column='LAST_UPDATED_DATE', null=True, blank=True, auto_now=True)
    deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='DELETED_BY', null=True, blank=True, related_name='+')
    deleted_date = models.DateTimeField(db_column='DELETED_DATE', null=True, blank=True)
    deleted = models.BooleanField(db_column='DELETED', default=False, null=True, blank=True)

    class Meta:
        db_table = 'Tbl_Company_Notes'
        verbose_name = 'TblCompanyNote'
        verbose_name_plural = 'TblCompanyNotes'
        ordering = ['-is_pinned', '-created_date']

    def __str__(self):
        return f"Note #{self.pk} - {self.subject or 'Untitled'}"


class TblCompanyActivities(models.Model):
    ACTIVITY_TYPE_CHOICES = (
        ('Call', 'Call'),
        ('Meeting', 'Meeting'),
        ('Email', 'Email'),
        ('Task', 'Task'),
        ('Followup', 'Followup'),
        ('Site Visit', 'Site Visit'),
    )

    STATUS_CHOICES = (
        ('Pending', 'Pending'),
        ('In Progress', 'In Progress'),
        ('Completed', 'Completed'),
        ('Cancelled', 'Cancelled'),
        ('Overdue', 'Overdue'),
    )

    PRIORITY_CHOICES = (
        ('Low', 'Low'),
        ('Medium', 'Medium'),
        ('High', 'High'),
        ('Urgent', 'Urgent'),
    )

    com = models.ForeignKey(
        'TblMasterCompanydetails',
        on_delete=models.CASCADE,
        db_column='COM_ID',
        related_name='company_activities'
    )
    contact = models.ForeignKey(
        'TblMasterCompanycontacts',
        on_delete=models.SET_NULL,
        db_column='CONTACT_ID',
        null=True,
        blank=True,
        related_name='company_activities'
    )
    title = models.CharField(db_column='TITLE', max_length=250)
    description = models.TextField(db_column='DESCRIPTION', null=True, blank=True)
    activity_type = models.CharField(db_column='ACTIVITY_TYPE', max_length=50, choices=ACTIVITY_TYPE_CHOICES, default='Task')
    status = models.CharField(db_column='STATUS', max_length=30, choices=STATUS_CHOICES, default='Pending')
    priority = models.CharField(db_column='PRIORITY', max_length=20, choices=PRIORITY_CHOICES, default='Medium')
    
    due_date = models.DateField(db_column='DUE_DATE', null=True, blank=True)
    due_time = models.TimeField(db_column='DUE_TIME', null=True, blank=True)
    completed_date = models.DateTimeField(db_column='COMPLETED_DATE', null=True, blank=True)
    
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='ASSIGNED_TO', null=True, blank=True, related_name='assigned_company_activities')
    reminder_datetime = models.DateTimeField(db_column='REMINDER_DATETIME', null=True, blank=True)

    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='CREATED_BY', null=True, blank=True, related_name='+')
    created_date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True, auto_now_add=True)
    last_updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='LAST_UPDATED_BY', null=True, blank=True, related_name='+')
    last_updated_date = models.DateTimeField(db_column='LAST_UPDATED_DATE', null=True, blank=True, auto_now=True)
    deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='DELETED_BY', null=True, blank=True, related_name='+')
    deleted_date = models.DateTimeField(db_column='DELETED_DATE', null=True, blank=True)
    deleted = models.BooleanField(db_column='DELETED', default=False, null=True, blank=True)

    class Meta:
        db_table = 'Tbl_Company_Activities'
        verbose_name = 'TblCompanyActivity'
        verbose_name_plural = 'TblCompanyActivities'
        ordering = ['due_date', 'due_time']

    def __str__(self):
        return f"Activity #{self.pk} - {self.title}"


class TblCompanyHistory(models.Model):
    EVENT_TYPE_CHOICES = (
        ('Company Created', 'Company Created'),
        ('Company Updated', 'Company Updated'),
        ('Contact Added', 'Contact Added'),
        ('Note Created', 'Note Created'),
        ('Note Updated', 'Note Updated'),
        ('Activity Scheduled', 'Activity Scheduled'),
        ('Activity Completed', 'Activity Completed'),
        ('Activity Updated', 'Activity Updated'),
        ('Mail Sent', 'Mail Sent'),
        ('Mail Received', 'Mail Received'),
        ('Order Created', 'Order Created'),
        ('Shipment Created', 'Shipment Created'),
        ('Invoice Generated', 'Invoice Generated'),
        ('Payment Received', 'Payment Received'),
    )

    com = models.ForeignKey(
        'TblMasterCompanydetails',
        on_delete=models.CASCADE,
        db_column='COM_ID',
        related_name='company_history'
    )
    event_type = models.CharField(db_column='EVENT_TYPE', max_length=50, choices=EVENT_TYPE_CHOICES)
    event_summary = models.CharField(db_column='EVENT_SUMMARY', max_length=500)
    event_details = models.JSONField(db_column='EVENT_DETAILS', null=True, blank=True)
    
    related_model_name = models.CharField(db_column='RELATED_MODEL_NAME', max_length=100, null=True, blank=True)
    related_object_id = models.CharField(db_column='RELATED_OBJECT_ID', max_length=100, null=True, blank=True)
    
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='CREATED_BY', null=True, blank=True)
    created_date = models.DateTimeField(db_column='CREATED_DATE', auto_now_add=True)

    class Meta:
        db_table = 'Tbl_Company_History'
        verbose_name = 'TblCompanyHistory'
        verbose_name_plural = 'TblCompanyHistories'
        ordering = ['-created_date']

    def __str__(self):
        return f"History #{self.pk} - {self.event_type}: {self.event_summary}"


class TblCompanyMail(models.Model):
    DIRECTION_CHOICES = (
        ('Outbound', 'Outbound'),
        ('Inbound', 'Inbound'),
    )

    STATUS_CHOICES = (
        ('Draft', 'Draft'),
        ('Sent', 'Sent'),
        ('Delivered', 'Delivered'),
        ('Failed', 'Failed'),
        ('Opened', 'Opened'),
    )

    com = models.ForeignKey(
        'TblMasterCompanydetails',
        on_delete=models.CASCADE,
        db_column='COM_ID',
        related_name='company_mails'
    )
    contact = models.ForeignKey(
        'TblMasterCompanycontacts',
        on_delete=models.SET_NULL,
        db_column='CONTACT_ID',
        null=True,
        blank=True,
        related_name='company_mails'
    )
    sender_email = models.CharField(db_column='SENDER_EMAIL', max_length=255)
    recipient_email = models.CharField(db_column='RECIPIENT_EMAIL', max_length=255)
    cc_email = models.CharField(db_column='CC_EMAIL', max_length=500, null=True, blank=True)
    bcc_email = models.CharField(db_column='BCC_EMAIL', max_length=500, null=True, blank=True)
    subject = models.CharField(db_column='SUBJECT', max_length=500)
    body_html = models.TextField(db_column='BODY_HTML')
    body_text = models.TextField(db_column='BODY_TEXT', null=True, blank=True)
    
    direction = models.CharField(db_column='DIRECTION', max_length=20, choices=DIRECTION_CHOICES, default='Outbound')
    status = models.CharField(db_column='STATUS', max_length=20, choices=STATUS_CHOICES, default='Sent')
    sent_date = models.DateTimeField(db_column='SENT_DATE', null=True, blank=True)
    attachments = models.JSONField(db_column='ATTACHMENTS', default=list, null=True, blank=True)
    message_id = models.CharField(db_column='MESSAGE_ID', max_length=250, null=True, blank=True)

    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='CREATED_BY', null=True, blank=True, related_name='+')
    created_date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True, auto_now_add=True)
    last_updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='LAST_UPDATED_BY', null=True, blank=True, related_name='+')
    last_updated_date = models.DateTimeField(db_column='LAST_UPDATED_DATE', null=True, blank=True, auto_now=True)
    deleted = models.BooleanField(db_column='DELETED', default=False, null=True, blank=True)

    class Meta:
        db_table = 'Tbl_Company_Mail'
        verbose_name = 'TblCompanyMail'
        verbose_name_plural = 'TblCompanyMails'
        ordering = ['-created_date']

    def __str__(self):
        return f"Mail #{self.pk} - {self.subject}"


