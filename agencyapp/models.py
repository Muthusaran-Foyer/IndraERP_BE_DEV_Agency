from django.conf import settings
from django.db import models

# Create your models here.

#============================Enquiry===============================================#
class TblEnquirydetails(models.Model):
    # ed_id = models.DecimalField(db_column='ED_ID', max_digits=18, decimal_places=0)
    ed_pid = models.ForeignKey('TblEnquiryheader', on_delete=models.CASCADE, db_column='ED_PID', related_name='TblEnquiryheaderindetails')
    ed_product_id = models.ForeignKey('configapp.TblProductMaster', on_delete=models.CASCADE, db_column='ED_ProductID', related_name='TblProductMasterindetails', null=True, blank=True)
    ed_product_type = models.CharField(db_column='ED_ProductType', max_length=30, default='regular', null=True, blank=True)
    ed_product_name = models.CharField(db_column='ED_ProductName', max_length=255, null=True, blank=True)
    ed_uom = models.CharField(db_column='ED_UOM', max_length=50, null=True, blank=True)
    ed_package = models.CharField(db_column='ED_Package', max_length=100, null=True, blank=True)
    ed_quantity = models.DecimalField(db_column='ED_Quantity', max_digits=18, decimal_places=3)
    ed_description = models.TextField(db_column='ED_Description', null=True, blank=True)
    class Meta:
        db_table = 'tbl_EnquiryDetails'
        verbose_name = 'TblEnquirydetails'
        verbose_name_plural = 'TblEnquirydetailss'

    def __str__(self):
        return str(self.id)

class TblEnquiryheader(models.Model):
    # e_id = models.DecimalField(db_column='E_ID', max_digits=18, decimal_places=0)
    e_code = models.CharField(db_column='E_Code', max_length=15, null=True, blank=True)
    e_date = models.DateTimeField(db_column='E_Date')
    e_type = models.IntegerField(db_column='E_Type')
    e_customer_id = models.ForeignKey('configapp.TblMasterCompanydetails', on_delete=models.CASCADE, db_column='E_CustomerID', related_name='TblMasterCompanydetailsinheader')
    e_contact_id = models.ForeignKey('configapp.TblMasterCompanycontacts', on_delete=models.CASCADE, db_column='E_ContactID', related_name='TblMasterCompanycontactsinheader', null=True, blank=True)
    e_sales_person = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, db_column='E_SalesPerson', related_name='TblMasterUserinheader')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='CREATED_BY', null=True, blank=True, related_name='+')
    created_date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
    last_updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='LAST_UPDATED_BY', null=True, blank=True, related_name='+')
    last_updated_date = models.DateTimeField(db_column='LAST_UPDATED_DATE', null=True, blank=True)
    deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='DELETED_BY', null=True, blank=True, related_name='+')
    deleted_date = models.DateTimeField(db_column='DELETED_DATE', null=True, blank=True)
    deleted = models.BooleanField(default=False, db_column='DELETED', null=True, blank=True)
    com_key = models.DecimalField(db_column='COM_KEY', max_digits=18, decimal_places=0)
    approvalflow = models.BooleanField(default=False, null=True, blank=True)
    approvalstatus = models.CharField(max_length=20, choices=[('PENDING', 'PENDING'), ('APPROVED', 'APPROVED'), ('REJECTED', 'REJECTED'), ('CANCELLED', 'CANCELLED')], null=True, blank=True, default=None)
    is_rfq_generated = models.BooleanField(db_column='IS_RFQ_GENERATED', default=False, null=True, blank=True)
    class Meta:
        db_table = 'tbl_EnquiryHeader'
        verbose_name = 'TblEnquiryheader'
        verbose_name_plural = 'TblEnquiryheaders'

    def save(self, *args, **kwargs):
        if not self.e_code:
            from adminapp.services import DocumentNumberService
            DocumentNumberService.assign_document_number(self, field_name="e_code")
        super().save(*args, **kwargs)

    def __str__(self):
        return str(self.e_code)

#===========================Customer Offer==========================================#
class TblQuotationdetails(models.Model):
    # qd_id = models.DecimalField(db_column='QD_ID', max_digits=18, decimal_places=0)
    qd_pid = models.ForeignKey('TblQuotationheader', on_delete=models.CASCADE, db_column='QD_PID', related_name='TblQuotationheaderinQuotationdetails', null=True, blank=True)  #added null
    qd_product_id = models.ForeignKey('configapp.TblProductMaster', on_delete=models.CASCADE, db_column='QD_ProductID', related_name='TblProductMasterinQuotationdetails')
    qd_uom = models.CharField(db_column='QD_UOM', max_length=50)
    qd_unit_price = models.DecimalField(db_column='QD_Unit_Price', max_digits=18, decimal_places=3, null=True, blank=True)
    qd_quantity = models.DecimalField(db_column='QD_Quantity', max_digits=18, decimal_places=3, null=True, blank=True)
    qd_amount = models.DecimalField(db_column='QD_Amount', max_digits=18, decimal_places=3, null=True, blank=True)
    qd_description = models.TextField(db_column='QD_Description', null=True, blank=True)
    qd_catalog_price_type = models.IntegerField(db_column='QD_CatalogPriceType')
    class Meta:
        db_table = 'tbl_QuotationDetails'
        verbose_name = 'TblQuotationdetails'
        verbose_name_plural = 'TblQuotationdetailss'

    def __str__(self):
        return str(self.qd_uom)

class TblQuotationheader(models.Model):
    # q_id = models.DecimalField(db_column='Q_ID', max_digits=18, decimal_places=0)
    q_code = models.CharField(db_column='Q_Code', max_length=10, null=True, blank=True)
    q_type = models.IntegerField(db_column='Q_Type')
    q_date = models.DateField(db_column='Q_Date')
    q_customer_id = models.ForeignKey('configapp.TblMasterCompanydetails', on_delete=models.CASCADE, db_column='Q_CustomerID', related_name='TblMasterCompanydetailsinQuotationheader')
    q_enquiry_id = models.ForeignKey('TblEnquiryheader', on_delete=models.CASCADE, db_column='Q_EnquiryID', related_name='TblEnquiryheaderinQuotationheader', null=True, blank=True)
    q_currency_code = models.CharField(db_column='Q_CurrencyCode', max_length=50)
    q_payment_terms = models.ForeignKey('configapp.TblPaymentTerms', on_delete=models.CASCADE, db_column='Q_PaymentTerms', related_name='TblPaymentTermsinQuotationheader')
    q_delivery_terms = models.TextField(db_column='Q_DeliveryTerms')
    q_validity_days = models.IntegerField(db_column='Q_ValidityDays')
    q_freight_cost = models.DecimalField(db_column='Q_Freight_Cost', max_digits=18, decimal_places=0)
    q_enclosures = models.TextField(db_column='Q_Enclosures', null=True, blank=True)
    q_total_value = models.DecimalField(db_column='Q_TotalValue', max_digits=18, decimal_places=3, null=True, blank=True)
    q_sales_person = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, db_column='Q_Sales_Person', related_name='TblMasterUserinQuotationheader')
    q_quotedescription = models.CharField(db_column='Q_Quotedescription', max_length=255, null=True, blank=True)
    q_specialdescription = models.CharField(db_column='Q_specialdescription', max_length=255, null=True, blank=True)
    q_lead_time = models.CharField(db_column='Q_LeadTime', max_length=255, null=True, blank=True)
    q_approved_status = models.IntegerField(db_column='Q_ApprovedStatus')
    q_approver = models.DecimalField(db_column='Q_Approver', max_digits=18, decimal_places=0)
    q_price_type = models.IntegerField(db_column='Q_PriceType')
    q_status = models.BooleanField(db_column='Q_Status', null=True, blank=True)
    q_catalog_id = models.ForeignKey('configapp.TblProductcatalogMaster', on_delete=models.CASCADE, db_column='Q_CatalogId', related_name='TblProductcatalogMasterinQuotationheader', null=True, blank=True)
    
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='CREATED_BY', null=True, blank=True, related_name='+')
    created_date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
    last_updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='LAST_UPDATED_BY', null=True, blank=True, related_name='+')
    last_updated_date = models.DateTimeField(db_column='LAST_UPDATED_DATE', null=True, blank=True)
    deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='DELETED_BY', null=True, blank=True, related_name='+')
    deleted_date = models.DateTimeField(db_column='DELETED_DATE', null=True, blank=True)
    deleted = models.BooleanField(default=False, db_column='DELETED', null=True, blank=True)
    com_key = models.DecimalField(db_column='COM_KEY', max_digits=18, decimal_places=0, null=True, blank=True)
    approvalflow = models.BooleanField(default=False, null=True, blank=True)
    approvalstatus = models.CharField(max_length=20, choices=[('PENDING', 'PENDING'), ('APPROVED', 'APPROVED'), ('REJECTED', 'REJECTED'), ('CANCELLED', 'CANCELLED')], null=True, blank=True, default=None)
    is_rfq_generated = models.BooleanField(db_column='IS_RFQ_GENERATED', default=False, null=True, blank=True)
     

    class Meta:
        db_table = 'tbl_QuotationHeader'
        verbose_name = 'TblQuotationheader'
        verbose_name_plural = 'TblQuotationheaders'

    def save(self, *args, **kwargs):
        if not self.q_code:
            from adminapp.services import DocumentNumberService
            DocumentNumberService.assign_document_number(self, field_name="q_code")
        super().save(*args, **kwargs)

    def __str__(self):
        return str(self.q_code)

#===========================Customer order==========================================#
class TblMasterOrder(models.Model):
    # so_id = models.DecimalField(db_column='SO_ID', max_digits=18, decimal_places=0)
    so_code = models.CharField(db_column='SO_Code', max_length=50, null=True, blank=True)
    so_order_date = models.DateField(db_column='SO_OrderDate')
    #FK
    so_sales_person_id = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, db_column='SO_SalesPersonID', related_name='TblMasterUserinTblMasterOrder', null=True, blank=True)  #added null
    #======================Pending============================#
    so_orgid = models.DecimalField(db_column='SO_ORGID', max_digits=18, decimal_places=0, null=True, blank=True)
    #======================Pending============================#
    so_order_type = models.IntegerField(db_column='SO_OrderType')
    #====FK
    so_cutomer_id = models.ForeignKey('configapp.TblMasterCompanydetails', on_delete=models.CASCADE, db_column='SO_CutomerID', related_name='so_cutomer_idinTblMasterCompanydetails',null=True, blank=True) 
    so_supplier_id = models.ForeignKey('configapp.TblMasterCompanydetails', on_delete=models.CASCADE, db_column='SO_SupplierID', related_name='so_supplier_idinTblMasterCompanydetails',null=True, blank=True) 
    #=====
    so_cus_pono = models.CharField(db_column='SO_CusPONO', max_length=50, null=True, blank=True)
    so_cus_po_date = models.DateTimeField(db_column='SO_CusPODate', null=True, blank=True)
    so_sup_scno = models.CharField(db_column='SO_SupSCNO', max_length=50, null=True, blank=True)
    so_sup_sc_date = models.DateTimeField(db_column='SO_SupSCDate', null=True, blank=True)
    
    # so_cus_currency = models.ForeignKey('erp_core.TblCurrencyMaster', on_delete=models.CASCADE, db_column='SO_CusCurrency', related_name='so_cus_currencyFROMTblCurrencyMaster',null=True, blank=True)
    so_cus_currency = models.DecimalField(db_column='SO_CusCurrency', max_digits=18, decimal_places=0, null=True, blank=True)
    
    so_cus_payment_term_id = models.ForeignKey('configapp.TblPaymentTerms', on_delete=models.CASCADE, db_column='SO_CusPaymentTermID', related_name='so_cus_payment_term_idFROMTblPaymentTerms',null=True, blank=True)
    # models.DecimalField(db_column='SO_CusPaymentTermID', max_digits=18, decimal_places=0, null=True, blank=True)
    so_cus_delivery_terms = models.TextField(db_column='SO_CusDeliveryTerms', null=True, blank=True)
    so_commision = models.DecimalField(db_column='SO_Commision', max_digits=18, decimal_places=2, null=True, blank=True)
    so_approval = models.IntegerField(db_column='SO_Approval')
    so_approver = models.DecimalField(db_column='SO_Approver', max_digits=18, decimal_places=0, null=True, blank=True)
    
    so_quotation_id = models.ForeignKey('TblQuotationheader', on_delete=models.CASCADE, db_column='SO_QuotationID', related_name='so_quotation_idFROMTblQuotationheader',null=True, blank=True)
    # models.DecimalField(db_column='SO_QuotationID', max_digits=18, decimal_places=0, null=True, blank=True)
    so_discount = models.DecimalField(db_column='SO_Discount', max_digits=18, decimal_places=3)
    so_remarks = models.TextField(db_column='SO_Remarks', null=True, blank=True)
    so_price_type = models.IntegerField(db_column='SO_PriceType')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='CREATED_BY', null=True, blank=True, related_name='+')
    created_date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
    last_updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='LAST_UPDATED_BY', null=True, blank=True, related_name='+')
    last_updated_date = models.DateTimeField(db_column='LAST_UPDATED_DATE', null=True, blank=True)
    deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='DELETED_BY', null=True, blank=True, related_name='+')
    deleted_date = models.DateTimeField(db_column='DELETED_DATE', null=True, blank=True)
    deleted = models.BooleanField(default=False, db_column='DELETED', null=True, blank=True)
    com_key = models.DecimalField(db_column='COM_KEY', max_digits=18, decimal_places=0)
    so_tax_applicable = models.BooleanField(db_column='SO_TaxApplicable', null=True, blank=True)
    so_tax_remarks = models.TextField(db_column='SO_TaxRemarks', null=True, blank=True)
    so_product_type = models.IntegerField(db_column='SO_ProductType')
    q_catalog_id = models.ForeignKey('configapp.TblProductcatalogMaster', on_delete=models.CASCADE, db_column='Q_CatalogId', related_name='q_catalog_idFROMTblProductcatalogMaster',null=True, blank=True)
    # models.CharField(db_column='Q_CatalogId', max_length=50, null=True, blank=True)
    approvalflow = models.BooleanField(default=False, null=True, blank=True)
    approvalstatus = models.CharField(max_length=20, choices=[('PENDING', 'PENDING'), ('APPROVED', 'APPROVED'), ('REJECTED', 'REJECTED'), ('CANCELLED', 'CANCELLED')], null=True, blank=True, default=None)
    po_document = models.ManyToManyField('mediaapp.MediaAsset', blank=True, related_name='agency_order_po_documents')
    amendment_no = models.IntegerField(db_column='AmendmentNo', default=0)
    is_amended = models.BooleanField(db_column='IsAmended', default=False)
    amendment_reason = models.TextField(db_column='AmendmentReason', null=True, blank=True)
    class Meta:
        db_table = 'Tbl_Master_Order'
        verbose_name = 'TblMasterOrder'
        verbose_name_plural = 'TblMasterOrders'

    def save(self, *args, **kwargs):
        from adminapp.services import DocumentNumberService
        DocumentNumberService.assign_document_number(self, field_name="so_code")
        super().save(*args, **kwargs)

    def __str__(self):
        return str(self.so_code)

    def create_history_snapshot(self, reason=None, user=None):
        # 1. Save Header Snapshot
        history_header = TblMasterOrderHistory.objects.create(
            order=self,
            so_code=self.so_code,
            so_order_date=self.so_order_date,
            so_sales_person_id=self.so_sales_person_id,
            so_cutomer_id=self.so_cutomer_id,
            so_supplier_id=self.so_supplier_id,
            so_cus_pono=self.so_cus_pono,
            so_cus_po_date=self.so_cus_po_date,
            so_cus_currency=self.so_cus_currency,
            so_cus_payment_term_id=self.so_cus_payment_term_id,
            so_cus_delivery_terms=self.so_cus_delivery_terms,
            so_commision=self.so_commision,
            so_discount=self.so_discount if self.so_discount is not None else 0,
            so_remarks=self.so_remarks,
            amendment_no=self.amendment_no if self.amendment_no is not None else 0,
            amendment_reason=reason,
            archived_by=user,
            com_key=self.com_key if self.com_key is not None else 1
        )
        
        # 2. Save Lines Snapshot
        for line in self.agen_trad_po_idFROMTblMasterOrder.all():
            TblOrderDetailsHistory.objects.create(
                history_header=history_header,
                agen_trad_po=line.agen_trad_po or "",
                category_id=line.category_id,
                product_id=line.product_id,
                uom=line.uom,
                quantity=line.quantity if line.quantity is not None else 0,
                price=line.price if line.price is not None else 0,
                selling_price=line.selling_price
            )
            
        return history_header


class TblOrderDetails(models.Model):
    # order_id = models.DecimalField(db_column='ORDER_ID', max_digits=18, decimal_places=0)
    agen_trad_po = models.CharField(db_column='AGEN_TRAD_PO', max_length=50)
    #===FK
    agen_trad_po_id = models.ForeignKey('TblMasterOrder', on_delete=models.CASCADE, db_column='AGEN_TRAD_PO_ID', related_name='agen_trad_po_idFROMTblMasterOrder',null=True, blank=True)
    # models.DecimalField(db_column='AGEN_TRAD_PO_ID', max_digits=18, decimal_places=0)
    # category_id = models.ForeignKey('configapp.TblProductgroup', on_delete=models.CASCADE, db_column='CATEGORY_ID', related_name='CATEGORY_IDFROMTblProductgroup',null=True, blank=True)
    category_id = models.ForeignKey('configapp.TblProductCategory', on_delete=models.CASCADE, db_column='CATEGORY_ID', related_name='CATEGORY_IDFROMTblProductCategoryAgency',null=True, blank=True)
    #models.DecimalField(db_column='CATEGORY_ID', max_digits=18, decimal_places=0)
    product_id = models.ForeignKey('configapp.TblProductMaster', on_delete=models.CASCADE, db_column='PRODUCT_ID', related_name='PRODUCT_IDFROMTblProductMaster',null=True, blank=True)
    # models.DecimalField(db_column='PRODUCT_ID', max_digits=18, decimal_places=0)
    uom = models.TextField(db_column='UOM', null=True, blank=True)
    # models.ForeignKey(TblMasterOrder, on_delete=models.CASCADE, db_column='AGEN_TRAD_PO_ID', related_name='agen_trad_po_idFROMTblMasterOrder',null=True, blank=True)
    # models.TextField(db_column='UOM', null=True, blank=True)
    #===================================
    quantity = models.DecimalField(db_column='QUANTITY', max_digits=18, decimal_places=2, null=True, blank=True)
    pending_quantity = models.DecimalField(db_column='PENDING_QUANTITY', max_digits=18, decimal_places=2, null=True, blank=True)
    ship_issued_quantity = models.DecimalField(db_column='SHIP_ISSUED_QUANTITY', max_digits=18, decimal_places=2, null=True, blank=True)
    return_quantity = models.DecimalField(db_column='RETURN_QUANTITY', max_digits=18, decimal_places=2, null=True, blank=True)
    close_quantity = models.DecimalField(db_column='Close_Quantity', max_digits=18, decimal_places=2, null=True, blank=True)
    currency_id = models.DecimalField(db_column='CURRENCY_ID', max_digits=18, decimal_places=0, null=True, blank=True)
    price = models.DecimalField(db_column='PRICE', max_digits=18, decimal_places=4, null=True, blank=True)
    selling_price = models.DecimalField(db_column='Selling_Price', max_digits=18, decimal_places=2, null=True, blank=True)
    packing = models.CharField(db_column='PACKING', max_length=50, null=True, blank=True)
    supplieroffer_id = models.DecimalField(db_column='SUPPLIEROFFER_ID', max_digits=18, decimal_places=0, null=True, blank=True)
    is_supplieroffer = models.BooleanField(db_column='IS_SUPPLIEROFFER', null=True, blank=True)
    customeroffer_id = models.DecimalField(db_column='CUSTOMEROFFER_ID', max_digits=18, decimal_places=0, null=True, blank=True)
    is_customeroffer = models.BooleanField(db_column='IS_CUSTOMEROFFER', null=True, blank=True)
    order_description = models.TextField(db_column='OrderDescription', null=True, blank=True)
    customer_des = models.TextField(db_column='CustomerDes', null=True, blank=True)
    design_detail = models.TextField(db_column='DesignDetail', null=True, blank=True)
    discount_per = models.DecimalField(db_column='DiscountPer', max_digits=18, decimal_places=2, null=True, blank=True)
    pc_catalogue_code = models.CharField(db_column='PC_CatalogueCode', max_length=50, null=True, blank=True)
    qs_standard = models.ForeignKey('QualitySpecification', on_delete=models.CASCADE, db_column='qs_standard', related_name='order_details_quality_spec', null=True, blank=True)
    class Meta:
        db_table = 'Tbl_Order_Details'
        verbose_name = 'TblOrderDetails'
        verbose_name_plural = 'TblOrderDetailss'

    def __str__(self):
        return str(self.agen_trad_po)

class TblMasterOrderHistory(models.Model):
    order = models.ForeignKey('TblMasterOrder', on_delete=models.CASCADE, related_name='order_history', db_column='Order_ID')
    so_code = models.CharField(db_column='SO_Code', max_length=50, null=True, blank=True)
    so_order_date = models.DateField(db_column='SO_OrderDate', null=True, blank=True)
    so_sales_person_id = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, db_column='SO_SalesPersonID', related_name='+')
    so_cutomer_id = models.ForeignKey('configapp.TblMasterCompanydetails', on_delete=models.SET_NULL, null=True, db_column='SO_CutomerID', related_name='+')
    so_supplier_id = models.ForeignKey('configapp.TblMasterCompanydetails', on_delete=models.SET_NULL, null=True, db_column='SO_SupplierID', related_name='+')
    so_cus_pono = models.CharField(db_column='SO_CusPONO', max_length=50, null=True, blank=True)
    so_cus_po_date = models.DateTimeField(db_column='SO_CusPODate', null=True, blank=True)
    so_cus_currency = models.DecimalField(db_column='SO_CusCurrency', max_digits=18, decimal_places=0, null=True, blank=True)
    so_cus_payment_term_id = models.ForeignKey('configapp.TblPaymentTerms', on_delete=models.SET_NULL, null=True, db_column='SO_CusPaymentTermID', related_name='+')
    so_cus_delivery_terms = models.TextField(db_column='SO_CusDeliveryTerms', null=True, blank=True)
    so_commision = models.DecimalField(db_column='SO_Commision', max_digits=18, decimal_places=2, null=True, blank=True)
    so_discount = models.DecimalField(db_column='SO_Discount', max_digits=18, decimal_places=3, null=True, blank=True)
    so_remarks = models.TextField(db_column='SO_Remarks', null=True, blank=True)
    amendment_no = models.IntegerField(db_column='AmendmentNo', default=0)
    amendment_reason = models.TextField(db_column='AmendmentReason', null=True, blank=True)
    archived_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, db_column='ArchivedBy', related_name='+')
    archived_date = models.DateTimeField(db_column='ArchivedDate', auto_now_add=True)
    com_key = models.DecimalField(db_column='COM_KEY', max_digits=18, decimal_places=0, null=True, blank=True)

    class Meta:
        db_table = 'Tbl_Master_Order_History'
        verbose_name = 'TblMasterOrderHistory'
        verbose_name_plural = 'TblMasterOrderHistories'
        ordering = ['-amendment_no']

class TblOrderDetailsHistory(models.Model):
    history_header = models.ForeignKey(TblMasterOrderHistory, on_delete=models.CASCADE, related_name='lines', db_column='HistoryHeader_ID')
    agen_trad_po = models.CharField(db_column='AGEN_TRAD_PO', max_length=50, null=True, blank=True)
    category_id = models.ForeignKey('configapp.TblProductCategory', on_delete=models.SET_NULL, null=True, db_column='CATEGORY_ID', related_name='+')
    product_id = models.ForeignKey('configapp.TblProductMaster', on_delete=models.SET_NULL, null=True, db_column='PRODUCT_ID', related_name='+')
    uom = models.TextField(db_column='UOM', null=True, blank=True)
    quantity = models.DecimalField(db_column='QUANTITY', max_digits=18, decimal_places=2, null=True, blank=True)
    price = models.DecimalField(db_column='PRICE', max_digits=18, decimal_places=4, null=True, blank=True)
    selling_price = models.DecimalField(db_column='Selling_Price', max_digits=18, decimal_places=2, null=True, blank=True)

    class Meta:
        db_table = 'Tbl_Order_Details_History'
        verbose_name = 'TblOrderDetailsHistory'
        verbose_name_plural = 'TblOrderDetailsHistories'

#=============================Supplier offer=========================================#
class TblOffersMaster(models.Model):
    # offer_id = models.DecimalField(db_column='OFFER_ID', max_digits=18, decimal_places=0)
    enquiry = models.ForeignKey(
        'TblEnquiryheader', 
        on_delete=models.SET_NULL, 
        db_column='Enquiry_ID', 
        null=True, 
        blank=True, 
        related_name='supplier_offers'
    )
    #Display suppliername
    #Fk
    com_id = models.ForeignKey('configapp.TblMasterCompanydetails', on_delete=models.CASCADE, db_column='COM_ID', related_name='COM_IDinTblMasterCompanydetails', null=True, blank=True)
    # models.DecimalField(db_column='COM_ID', max_digits=18, decimal_places=0)
    is_specific = models.BooleanField(db_column='IS_SPECIFIC', null=True, blank=True)
    #Fk
    cust_id = models.ForeignKey('configapp.TblMasterCompanydetails', on_delete=models.CASCADE, db_column='CUST_ID', related_name='CUST_IDinTblMasterCompanydetails', null=True, blank=True)
    # models.DecimalField(db_column='CUST_ID', max_digits=18, decimal_places=0, null=True, blank=True)
    offer_no = models.CharField(db_column='OFFER_NO', max_length=50, null=True, blank=True)
    offer_date = models.DateTimeField(db_column='OFFER_DATE')
    description = models.CharField(db_column='DESCRIPTION', max_length=500, null=True, blank=True)
    place_dest = models.CharField(db_column='PLACE_DEST', max_length=100, null=True, blank=True)
    destination = models.CharField(db_column='DESTINATION', max_length=100, null=True, blank=True)
    #Fk
    payment_terms = models.ForeignKey('configapp.TblPaymentTerms', on_delete=models.CASCADE, db_column='PaymentTerms', related_name='PaymentTerms_inTblPaymentTerms')
    # models.DecimalField(db_column='PaymentTerms', max_digits=18, decimal_places=0, null=True, blank=True)
    #Fk
    contact_person = models.ForeignKey('configapp.TblMasterCompanycontacts', on_delete=models.CASCADE, db_column='CONTACT_PERSON', related_name='CONTACT_PERSON_inTblMasterCompanycontacts', null=True, blank=True)   #added null
    # models.DecimalField(db_column='CONTACT_PERSON', max_digits=18, decimal_places=0)
    
    payment = models.CharField(db_column='PAYMENT', max_length=500, null=True, blank=True)
    shipment = models.CharField(db_column='SHIPMENT', max_length=500, null=True, blank=True)
    validity_days = models.DecimalField(db_column='VALIDITY_DAYS', max_digits=18, decimal_places=0)
    validity_date = models.DateTimeField(db_column='VALIDITY_DATE')
    cust_supp = models.CharField(db_column='CUST_SUPP', max_length=50, null=True, blank=True)
    is_order = models.BooleanField(db_column='IS_ORDER', null=True, blank=True)
    agency_trading = models.IntegerField(db_column='AGENCY_TRADING', null=True, blank=True)
    machine_name = models.CharField(db_column='MACHINE_NAME', max_length=50, null=True, blank=True)
    ipaddress = models.CharField(db_column='IPADDRESS', max_length=50, null=True, blank=True)
    offer_code = models.CharField(db_column='OFFER_CODE', max_length=50, null=True, blank=True)
    
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='CREATED_BY', null=True, blank=True, related_name='+')
    created_date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
    last_updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='LAST_UPDATED_BY', null=True, blank=True, related_name='+')
    last_updated_date = models.DateTimeField(db_column='LAST_UPDATED_DATE', null=True, blank=True)
    deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='DELETED_BY', null=True, blank=True, related_name='+')
    deleted_date = models.DateTimeField(db_column='DELETED_DATE', null=True, blank=True)
    deleted = models.BooleanField(default=False, db_column='DELETED', null=True, blank=True)
    com_key = models.DecimalField(db_column='COM_KEY', max_digits=18, decimal_places=0, null=True, blank=True)
    approvalflow = models.BooleanField(default=False, null=True, blank=True)
    approvalstatus = models.CharField(max_length=20, choices=[('PENDING', 'PENDING'), ('APPROVED', 'APPROVED'), ('REJECTED', 'REJECTED'), ('CANCELLED', 'CANCELLED')], null=True, blank=True, default=None)
    class Meta:
        db_table = 'Tbl_Offers_Master'
        verbose_name = 'TblOffersMaster'
        verbose_name_plural = 'TblOffersMasters'

    def save(self, *args, **kwargs):
        if not self.offer_code:
            from adminapp.services import DocumentNumberService
            DocumentNumberService.assign_document_number(self, field_name="offer_code")
        else:
            from adminapp.services import DocumentNumberService
            DocumentNumberService.sync_document_number(self, self.offer_code)
        super().save(*args, **kwargs)

    def __str__(self):
        return str(self.offer_code or self.offer_no or self.id)

class TblOfferDetails(models.Model):
    # id_field = models.IntegerField(db_column='ID')
    #============================================================================================================#
    offer_id = models.ForeignKey('TblOffersMaster', on_delete=models.CASCADE, db_column='OFFER_ID', related_name='OFFER_ID_inTblOffersMaster')
    # models.DecimalField(db_column='OFFER_ID', max_digits=18, decimal_places=0)
    category_id = models.ForeignKey('configapp.TblProductCategory', on_delete=models.CASCADE, db_column='CATEGORY_ID', related_name='CATEGORY_ID_inTblProductCategory',null=True, blank=True)
    # models.DecimalField(db_column='CATEGORY_ID', max_digits=18, decimal_places=0, null=True, blank=True)
    category_name = models.CharField(db_column='CATEGORY_NAME', max_length=200, null=True, blank=True)
    product_id = models.ForeignKey('configapp.TblProductMaster', on_delete=models.CASCADE, db_column='PRODUCT_ID', related_name='PRODUCT_ID_inTblProductMaster', null=True, blank=True)
    # models.DecimalField(db_column='PRODUCT_ID', max_digits=18, decimal_places=0)
    # currency_id = models.ForeignKey('erp_core.TblCurrencyMaster', on_delete=models.CASCADE, db_column='CURRENCY_ID', related_name='CURRENCY_ID_inTblCurrencyMaster')
    currency_id = models.DecimalField(db_column='CURRENCY_ID', max_digits=18, decimal_places=0, null=True, blank=True)
    #============================================================================================================#
    quantity = models.DecimalField(db_column='QUANTITY', max_digits=18, decimal_places=3, null=True, blank=True)
    price = models.DecimalField(db_column='PRICE', max_digits=18, decimal_places=3, null=True, blank=True)
    machine_name = models.CharField(db_column='MACHINE_NAME', max_length=50, null=True, blank=True)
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
        db_table = 'Tbl_Offer_Details'
        verbose_name = 'TblOfferDetails'
        verbose_name_plural = 'TblOfferDetailss'

    def __str__(self):
        return str(self.category_name)

#================================Schedule==============================================#
class TblSchedule(models.Model):
    # sh_id = models.DecimalField(db_column='SH_ID', max_digits=18, decimal_places=0)
    sh_code = models.CharField(db_column='SH_Code', max_length=50, null=True, blank=True)
    sh_type = models.IntegerField(db_column='SH_Type')
    #================================================FK=================================================#
    sh_order_id = models.ForeignKey('TblMasterOrder', on_delete=models.CASCADE, db_column='SH_OrderID', related_name='SH_OrderID_inTblMasterOrder', null=True, blank=True)
    # models.DecimalField(db_column='SH_OrderID', max_digits=18, decimal_places=0)
    sh_order_detail_id = models.ForeignKey('TblOrderDetails', on_delete=models.CASCADE, db_column='SH_OrderDetailID', related_name='SH_OrderDetailID_inTblOrderDetails', null=True, blank=True)
    # models.DecimalField(db_column='SH_OrderDetailID', max_digits=18, decimal_places=0)
    sh_product_id = models.ForeignKey('configapp.TblProductMaster', on_delete=models.CASCADE, db_column='SH_ProductID', related_name='SH_ProductID_inTblProductMaster', null=True, blank=True)
    # models.DecimalField(db_column='SH_ProductID', max_digits=18, decimal_places=0)
    sh_sales_person = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, db_column='SH_SalesPerson', related_name='SH_SalesPerson_inTblMasterUser', null=True, blank=True)
    # models.DecimalField(db_column='SH_SalesPerson', max_digits=18, decimal_places=0)
    sh_store_code = models.ForeignKey('configapp.TblStoremaster', on_delete=models.CASCADE, db_column='SH_StoreCode', related_name='SH_StoreCode_inTblStoremaster', null=True, blank=True)
    # models.IntegerField(db_column='SH_StoreCode', null=True, blank=True)
    sh_supplier_id = models.ForeignKey('configapp.TblMasterCompanydetails', on_delete=models.CASCADE, db_column='SH_SupplierID', related_name='SH_SupplierID_inTblSchedule', null=True, blank=True)
    sh_supplier_po_no = models.CharField(db_column='SH_SupplierPONO', max_length=100, null=True, blank=True)
    #===================================================================================================#
    sh_order_quantity = models.DecimalField(db_column='SH_OrderQuantity', max_digits=18, decimal_places=3, null=True, blank=True)
    sh_sheduled_quantity = models.DecimalField(db_column='SH_SheduledQuantity', max_digits=18, decimal_places=3, null=True, blank=True)
    
    sh_date = models.DateTimeField(db_column='SH_DATE')
    sh_status = models.BooleanField(db_column='SH_Status', null=True, blank=True)
    sh_remarks = models.TextField(db_column='SH_Remarks', null=True, blank=True)
    
    sup_sh_date = models.DateTimeField(db_column='SUP_SH_DATE')
    com_key = models.IntegerField(db_column='COM_KEY', null=True, blank=True)
    
    
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='CREATED_BY', null=True, blank=True, related_name='+')
    created_date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
    last_updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='LAST_UPDATED_BY', null=True, blank=True, related_name='+')
    last_updated_date = models.DateTimeField(db_column='LAST_UPDATED_DATE', null=True, blank=True)
    deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='DELETED_BY', null=True, blank=True, related_name='+')
    deleted_date = models.DateTimeField(db_column='DELETED_DATE', null=True, blank=True)
    deleted = models.BooleanField(default=False, db_column='DELETED', null=True, blank=True)
    approvalflow = models.BooleanField(default=False, null=True, blank=True)
    approvalstatus = models.CharField(max_length=20, choices=[('PENDING', 'PENDING'), ('APPROVED', 'APPROVED'), ('REJECTED', 'REJECTED'), ('CANCELLED', 'CANCELLED')], null=True, blank=True, default=None)
    class Meta:
        db_table = 'Tbl_Schedule'
        verbose_name = 'TblSchedule'
        verbose_name_plural = 'TblSchedules'

    def save(self, *args, **kwargs):
        if not self.sh_code:
            from adminapp.services import DocumentNumberService
            DocumentNumberService.assign_document_number(self, field_name="sh_code")
        if not self.sh_supplier_id and self.sh_order_id and getattr(self.sh_order_id, 'so_supplier_id', None):
            self.sh_supplier_id = self.sh_order_id.so_supplier_id
        if not self.sh_order_detail_id and self.sh_order_id and self.sh_product_id:
            detail = TblOrderDetails.objects.filter(
                agen_trad_po_id=self.sh_order_id,
                product_id=self.sh_product_id
            ).first()
            if detail:
                self.sh_order_detail_id = detail
        super().save(*args, **kwargs)


#=============================Shipment Details==========================================#
class TblShipmentHeader(models.Model):
    # s_id = models.DecimalField(db_column='S_ID', max_digits=18, decimal_places=0)
    s_code = models.CharField(db_column='S_Code', max_length=50, null=True, blank=True)
    s_type = models.IntegerField(db_column='S_Type')
    #==========================================================================#
    s_cust_sup = models.ForeignKey('configapp.TblMasterCompanydetails', on_delete=models.CASCADE, db_column='S_CustSup', related_name='S_CustSup_inTblMasterCompanydetails', null=True, blank=True)
    # models.DecimalField(db_column='S_CustSup', max_digits=18, decimal_places=0)
    s_supplier_id = models.ForeignKey('configapp.TblMasterCompanydetails', on_delete=models.CASCADE, db_column='S_SupplierID', related_name='S_SupplierID_inTblMasterCompanydetails', null=True, blank=True)
    # models.DecimalField(db_column='S_SupplierID', max_digits=18, decimal_places=0)
    s_sales_person = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, db_column='S_SalesPerson', related_name='S_SalesPerson_inTblMasterUser', null=True, blank=True)
    # models.DecimalField(db_column='S_SalesPerson', max_digits=18, decimal_places=0)
    s_schedule_id = models.TextField(db_column='S_ScheduleID')
    s_schedules = models.ManyToManyField(
        'TblSchedule', 
        blank=True, 
        related_name='shipments'
    )
    s_etd = models.DateTimeField(db_column='S_ETD', null=True, blank=True)
    s_eta = models.DateTimeField(db_column='S_ETA', null=True, blank=True)

    s_departure_port = models.TextField(db_column='S_DeparturePort', null=True, blank=True)
    s_arrival_port = models.TextField(db_column='S_ArrivalPort', null=True, blank=True)

    s_bl_no = models.CharField(db_column='S_BL_NO', max_length=50, null=True, blank=True)
    s_bl_date = models.DateTimeField(db_column='S_BL_DATE', null=True, blank=True)
    s_inv_no = models.CharField(db_column='S_INV_NO', max_length=50, null=True, blank=True)
    s_inv_date = models.DateTimeField(db_column='S_INV_DATE', null=True, blank=True)
    
    s_inv_amt = models.DecimalField(db_column='S_INV_AMT', max_digits=18, decimal_places=2, null=True, blank=True)
    s_bal_amt = models.DecimalField(db_column='S_BAL_AMT', max_digits=18, decimal_places=2, null=True, blank=True)
    s_gross_weight = models.DecimalField(db_column='S_GrossWeight', max_digits=18, decimal_places=2, null=True, blank=True)
    s_container_no = models.CharField(db_column='S_ContainerNo', max_length=20, null=True, blank=True)
    
    s_mother_vessel = models.CharField(db_column='S_MotherVessel', max_length=50, null=True, blank=True)
    
    s_fleeder_vessel = models.CharField(db_column='S_FleederVessel', max_length=50, null=True, blank=True)
    s_status = models.IntegerField(db_column='S_STATUS')
    s_approver = models.DecimalField(db_column='S_Approver', max_digits=18, decimal_places=0, null=True, blank=True)
    s_debit_note_status = models.BooleanField(db_column='S_DebitNoteStatus', null=True, blank=True)
    s_commission_recieved_status = models.BooleanField(db_column='S_CommissionRecievedStatus', null=True, blank=True)
    
    s_debit_note_approval_status = models.IntegerField(db_column='S_DebitNoteApprovalStatus', null=True, blank=True)
    doc_status = models.BooleanField(db_column='Doc_Status', null=True, blank=True)
    s_order_code = models.CharField(db_column='S_OrderCode', max_length=50, null=True, blank=True)
    s_order_tax_applicable = models.BooleanField(db_column='S_Order_TaxApplicable', null=True, blank=True)
    s_order_tax_remarks = models.TextField(db_column='S_Order_TaxRemarks', null=True, blank=True)
    c_inv_amt = models.DecimalField(db_column='C_INV_AMT', max_digits=18, decimal_places=2, null=True, blank=True)
    is_sent_customer = models.BooleanField(db_column='IsSentCustomer')


    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='CREATED_BY', null=True, blank=True, related_name='+')
    created_date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
    last_updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='LAST_UPDATED_BY', null=True, blank=True, related_name='+')
    last_updated_date = models.DateTimeField(db_column='LAST_UPDATED_DATE', null=True, blank=True)
    deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='DELETED_BY', null=True, blank=True, related_name='+')
    deleted_date = models.DateTimeField(db_column='DELETED_DATE', null=True, blank=True)
    deleted = models.BooleanField(default=False, db_column='DELETED', null=True, blank=True)
    com_key = models.IntegerField(db_column='COM_KEY')
    
    approvalflow = models.BooleanField(default=False, null=True, blank=True)
    approvalstatus = models.CharField(max_length=20, choices=[('PENDING', 'PENDING'), ('APPROVED', 'APPROVED'), ('REJECTED', 'REJECTED'), ('CANCELLED', 'CANCELLED')], null=True, blank=True, default=None)
    testreport = models.ManyToManyField('mediaapp.MediaAsset', blank=True, related_name='shipment_test_reports')
    shipment_document = models.ManyToManyField('mediaapp.MediaAsset', blank=True, related_name='shipment_documents')

    forwarder = models.ForeignKey(
        'configapp.TblForwarderTrackContainer',
        on_delete=models.SET_NULL,
        db_column='S_Forwarder',
        related_name='agency_shipments',
        null=True,
        blank=True
    )
    forwarder_url = models.TextField(db_column='S_ForwarderURL', null=True, blank=True)
    s_mother_vessel_id = models.ForeignKey(
        'configapp.TblForwarderTrackContainer',
        on_delete=models.SET_NULL,
        db_column='S_MotherVesselID',
        related_name='agency_shipments_mother_vessel',
        null=True,
        blank=True
    )

    class Meta:
        db_table = 'Tbl_Shipment_Header'
        verbose_name = 'TblShipmentHeader'
        verbose_name_plural = 'TblShipmentHeaders'

    def save(self, *args, **kwargs):
        if not self.s_code:
            from adminapp.services import DocumentNumberService
            DocumentNumberService.assign_document_number(self, field_name="s_code")
        super().save(*args, **kwargs)

    def __str__(self):
        return str(self.s_code)

class TblShipmentDetails(models.Model):
    # sd_id = models.DecimalField(db_column='SD_ID', max_digits=18, decimal_places=0)
    sd_pid = models.DecimalField(db_column='SD_PID', max_digits=18, decimal_places=0, null=True, blank=True)
    sd_type = models.IntegerField(db_column='SD_Type')
    #=========================================================================================================#
    sd_schedule_id = models.ForeignKey('TblSchedule', on_delete=models.CASCADE, db_column='SD_ScheduleID', related_name='SD_ScheduleID_inTblSchedule', null=True, blank=True)
    # models.DecimalField(db_column='SD_ScheduleID', max_digits=18, decimal_places=2)
    sd_order_detail_id = models.ForeignKey('TblOrderDetails', on_delete=models.CASCADE, db_column='SD_OrderDetailID', related_name='SD_OrderDetailID_inTblOrderDetails', null=True, blank=True)
    # models.DecimalField(db_column='SD_OrderDetailID', max_digits=18, decimal_places=2)
    sd_product_id = models.ForeignKey('configapp.TblProductMaster', on_delete=models.CASCADE, db_column='SD_ProductID', related_name='SD_ProductID_inTblProductMaster', null=True, blank=True)
    qs_standard = models.ForeignKey('QualitySpecification', on_delete=models.CASCADE, db_column='qs_standard', related_name='shipment_details_quality_spec', null=True, blank=True)
    # models.DecimalField(db_column='SD_ProductID', max_digits=18, decimal_places=2)
    #=========================================================================================================#
    sd_scheduled_quantity = models.DecimalField(db_column='SD_ScheduledQuantity', max_digits=18, decimal_places=3, null=True, blank=True)
    sd_quantity = models.DecimalField(db_column='SD_Quantity', max_digits=18, decimal_places=3, null=True, blank=True)
    class Meta:
        db_table = 'Tbl_Shipment_Details'
        verbose_name = 'TblShipmentDetails'
        verbose_name_plural = 'TblShipmentDetailss'

    def __str__(self):
        return str(self.id)

class QualitySpecification(models.Model):
    qs_standard = models.JSONField(db_column='QS_Standard', null=True, blank=True)
    standard_type = models.CharField(db_column='Standard_Type', max_length=20, choices=[('Customer', 'Customer'), ('Supplier', 'Supplier')], null=True, blank=True)
    customer_id = models.ForeignKey('configapp.TblMasterCompanydetails', on_delete=models.CASCADE, db_column='Customer_ID', null=True, blank=True, related_name='quality_specifications')
    order_id = models.ForeignKey('TblMasterOrder', on_delete=models.CASCADE, db_column='Order_ID', null=True, blank=True, related_name='quality_specifications')
    shipment_id = models.ForeignKey('TblShipmentHeader', on_delete=models.CASCADE, db_column='Shipment_ID', null=True, blank=True, related_name='quality_specifications')


#====================================Commission Received===============================#
class TblCommissionrecieve(models.Model):
    # cr_id = models.DecimalField(db_column='CR_ID', max_digits=18, decimal_places=0)
    cr_code = models.CharField(db_column='CR_Code', max_length=50, null=True, blank=True)
    # cr_shipment_id = models.DecimalField(db_column='CR_ShipmentID', max_digits=18, decimal_places=0)
    cr_shipment_id = models.ForeignKey(TblShipmentHeader, on_delete=models.SET_NULL, db_column='CR_ShipmentID', null=True, blank=True, related_name='CR_ShipmentIDinTblShipmentHeader')
    cr_shipment_amount = models.DecimalField(db_column='CR_ShipmentAmount', max_digits=18, decimal_places=3)
    cr_fab_amount = models.DecimalField(db_column='CR_FABAmount', max_digits=18, decimal_places=3)
    cr_commission_amount = models.DecimalField(db_column='CR_CommissionAmount', max_digits=18, decimal_places=3)
    cr_commission_recieved = models.DecimalField(db_column='CR_CommissionRecieved', max_digits=18, decimal_places=3)
    
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='CREATED_BY', null=True, blank=True, related_name='+')
    created_date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
    last_updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='LAST_UPDATED_BY', null=True, blank=True, related_name='+')
    last_updated_date = models.DateTimeField(db_column='LAST_UPDATED_DATE', null=True, blank=True)
    deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='DELETED_BY', null=True, blank=True, related_name='+')
    deleted_date = models.DateTimeField(db_column='DELETED_DATE', null=True, blank=True)
    
    deleted = models.BooleanField(default=False, db_column='DELETED', null=True, blank=True)
    com_key = models.IntegerField(db_column='COM_KEY')
    cr_date = models.DateTimeField(db_column='CR_Date')
    class Meta:
        db_table = 'Tbl_CommissionRecieve'
        verbose_name = 'TblCommissionrecieve'
        verbose_name_plural = 'TblCommissionrecieves'

    def save(self, *args, **kwargs):
        if not self.cr_code:
            try:
                from adminapp.services import DocumentNumberService
                DocumentNumberService.assign_document_number(self, field_name="cr_code")
            except Exception:
                pass
        super().save(*args, **kwargs)
        if not self.cr_code and self.id:
            self.cr_code = f"CMM{self.id:07d}"
            super().save(update_fields=['cr_code'])

    def __str__(self):
        return str(self.cr_code)

#===================================Debit Note===========================================#
class TblGeneratedebitnote(models.Model):
    # dn_id = models.DecimalField(db_column='DN_ID', max_digits=18, decimal_places=0)
    dn_code = models.CharField(db_column='DN_Code', max_length=50, null=True, blank=True)
    #===============================================================================================
    dn_shipment_id = models.ForeignKey('TblShipmentHeader', on_delete=models.CASCADE, db_column='DN_ShipmentID', related_name='DN_ShipmentID_inTblShipmentHeader', null=True, blank=True)
    # models.DecimalField(db_column='DN_ShipmentID', max_digits=18, decimal_places=0)
    #=========================================================================================================#
    # dn_currency = models.ForeignKey('configapp.TblCurrencyMaster', on_delete=models.CASCADE, db_column='DN_Currency', related_name='DN_Currency_inTblCurrencyMasterAgency', default=3, null=True, blank=True)
    dn_currency = models.DecimalField(db_column='DN_Currency', max_digits=18, decimal_places=0, default=3, null=True, blank=True)
    
    dn_status = models.IntegerField(db_column='DN_Status')
    dn_shipment_amount = models.DecimalField(db_column='DN_ShipmentAmount', max_digits=18, decimal_places=3)
    dn_fob_status = models.IntegerField(db_column='DN__FOBStatus')
    dn_fob_amount = models.TextField(db_column='DN_FOBAmount', null=True, blank=True)
    dn_order_codes = models.TextField(db_column='DN_OrderCodes', null=True, blank=True)
    
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='CREATED_BY', null=True, blank=True, related_name='+')
    created_date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
    last_updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='LAST_UPDATED_BY', null=True, blank=True, related_name='+')
    last_updated_date = models.DateTimeField(db_column='LAST_UPDATED_DATE', null=True, blank=True)
    deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='DELETED_BY', null=True, blank=True, related_name='+')
    deleted_date = models.DateTimeField(db_column='DELETED_DATE', null=True, blank=True)
    deleted = models.BooleanField(default=False, db_column='DELETED', null=True, blank=True)
    com_key = models.IntegerField(db_column='COM_KEY')
    
    approvalflow = models.BooleanField(default=False, null=True, blank=True)
    approvalstatus = models.CharField(max_length=20, choices=[('PENDING', 'PENDING'), ('APPROVED', 'APPROVED'), ('REJECTED', 'REJECTED'), ('CANCELLED', 'CANCELLED')], null=True, blank=True, default=None)
    class Meta:
        db_table = 'Tbl_GenerateDebitNote'
        verbose_name = 'TblGeneratedebitnote'
        verbose_name_plural = 'TblGeneratedebitnotes'

    def save(self, *args, **kwargs):
        if not self.dn_code:
            try:
                from adminapp.services import DocumentNumberService
                DocumentNumberService.assign_document_number(self, field_name="dn_code")
            except Exception:
                pass
        super().save(*args, **kwargs)
        if not self.dn_code and self.id:
            self.dn_code = f"DBT{self.id:07d}"
            super().save(update_fields=['dn_code'])

    def __str__(self):
        return str(self.dn_code)

#============================================== Request For Quotation (RFQ) ===============================================#
class TblRfqAgency(models.Model):
    rfq_code = models.CharField(db_column='RFQ_Code', max_length=50, null=True, blank=True)
    rfq_date = models.DateTimeField(db_column='RFQ_Date', null=True, blank=True)
    customer_id = models.ForeignKey('configapp.TblMasterCompanydetails', on_delete=models.CASCADE, db_column='Customer_ID', related_name='rfq_agency_customer', null=True, blank=True)
    supplier_id = models.ForeignKey('configapp.TblMasterCompanydetails', on_delete=models.CASCADE, db_column='Supplier_ID', related_name='rfq_agency_supplier', null=True, blank=True)
    enquiry_id = models.ForeignKey('TblEnquiryheader', on_delete=models.SET_NULL, db_column='Enquiry_ID', related_name='rfq_agency_enquiries', null=True, blank=True)
    customer_offer_id = models.ForeignKey('TblQuotationheader', on_delete=models.SET_NULL, db_column='CustomerOffer_ID', related_name='rfq_agency_offers', null=True, blank=True)
    products_data = models.JSONField(db_column='Products_Data', default=list, blank=True, null=True)

    is_mail_sent = models.BooleanField(db_column='IS_MAIL_SENT', default=False)
    is_rfq_generated = models.BooleanField(db_column='IS_RFQ_GENERATED', default=True)
    status = models.CharField(db_column='Status', max_length=50, default='Sent', null=True, blank=True)
    remarks = models.TextField(db_column='Remarks', null=True, blank=True)

    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='CREATED_BY', null=True, blank=True, related_name='+')
    created_date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
    last_updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='LAST_UPDATED_BY', null=True, blank=True, related_name='+')
    last_updated_date = models.DateTimeField(db_column='LAST_UPDATED_DATE', null=True, blank=True)
    deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, db_column='DELETED_BY', null=True, blank=True, related_name='+')
    deleted_date = models.DateTimeField(db_column='DELETED_DATE', null=True, blank=True)
    deleted = models.BooleanField(db_column='DELETED', default=False, null=True, blank=True)
    com_key = models.DecimalField(db_column='COM_KEY', max_digits=18, decimal_places=0, null=True, blank=True, default=1)

    class Meta:
        db_table = 'tbl_RfqAgency'
        verbose_name = 'TblRfqAgency'
        verbose_name_plural = 'TblRfqAgencys'

    def save(self, *args, **kwargs):
        if not self.rfq_code:
            from adminapp.services import DocumentNumberService
            DocumentNumberService.assign_document_number(self, field_name="rfq_code")
        super().save(*args, **kwargs)

    def __str__(self):
        return str(self.rfq_code or self.id)

TblRfq = TblRfqAgency

#=========================================================================================#

# TblMasterCompanydetails - Configapp

# TblMasterCompanycontacts - Configapp

# TblMasterUser - adminapp

# TblProductMaster - Configapp

# TblPaymentTerms - Configapp

# TblCurrencyMaster - erpcore

# TblProductgroup -configapp

# TblProductCategory - configapp

# TblStoremaster - configapp

# TblProductcatalogMaster - configapp --> Header Table



# Own platform
# TblEnquiryheader
# TblQuotationheader
# TblMasterOrder
# TblOrderDetails
# TblOffersMaster
# TblOfferDetails
# TblSchedule
# TblGeneratedebitnote
#===========================================================================#
'''
1. TblEnquirydetails
    ed_pid: Links to TblEnquiryheader

    ed_product_id: Links to TblProductMaster

2. TblEnquiryheader
    e_customer_id: Links to TblMasterCompanydetails

    e_contact_id: Links to TblMasterCompanycontacts

    e_sales_person: Links to TblMasterUser

3. TblQuotationdetails
    qd_pid: Links to TblQuotationheader

    qd_product_id: Links to TblProductMaster

4. TblQuotationheader
    q_customer_id: Links to TblMasterCompanydetails

    q_enquiry_id: Links to TblEnquiryheader

    q_payment_terms: Links to TblPaymentTerms

    q_sales_person: Links to TblMasterUser

    q_catalog_id: Links to TblProductcatalog

5. TblMasterOrder
    so_sales_person_id: Links to TblMasterUser

    so_cutomer_id: Links to TblMasterCompanydetails

    so_supplier_id: Links to TblMasterCompanydetails

    so_cus_currency: Links to TblCurrencyMaster

    so_cus_payment_term_id: Links to TblPaymentTerms

    so_quotation_id: Links to TblQuotationheader

    q_catalog_id: Links to TblProductcatalogMaster

6. TblOrderDetails
    agen_trad_po_id: Links to TblMasterOrder

    category_id: Links to TblProductgroup

    product_id: Links to TblProductMaster

7. TblOffersMaster
    com_id: Links to TblMasterCompanydetails

    cust_id: Links to TblMasterCompanydetails

    payment_terms: Links to TblPaymentTerms

    contact_person: Links to TblMasterCompanycontacts

8. TblOfferDetails
    offer_id: Links to TblOffersMaster

    category_id: Links to TblMasterCategory

    product_id: Links to TblProductMaster

    currency_id: Links to TblCurrencyMaster

9. TblSchedule
    sh_order_id: Links to TblMasterOrder

    sh_order_detail_id: Links to TblOrderDetails

    sh_product_id: Links to TblProductMaster

    sh_sales_person: Links to TblMasterUser

    sh_store_code: Links to TblStoremaster

10. TblShipmentHeader
    s_cust_sup: Links to TblMasterCompanydetails

    s_supplier_id: Links to TblMasterCompanydetails

    s_sales_person: Links to TblMasterUser

11. TblShipmentDetails
    sd_schedule_id: Links to TblSchedule

    sd_order_detail_id: Links to TblOrderDetails

    sd_product_id: Links to TblProductMaster

12. TblGeneratedebitnote
    dn_shipment_id: Links to TblShipmentHeader
'''
#=============================================================================================#
