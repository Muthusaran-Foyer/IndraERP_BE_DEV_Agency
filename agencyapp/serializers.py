from django.db import transaction
from django.db.models import Sum, Q
from rest_framework import serializers
from drf_spectacular.utils import extend_schema_field
from .models import *
from mediaapp.serializers import MediaListSerializer



def represent_user(user_instance):
    if user_instance:
        display_name = getattr(user_instance, 'display_name', None)
        if not display_name:
            full = f"{getattr(user_instance, 'first_name', '') or ''} {getattr(user_instance, 'last_name', '') or ''}".strip()
            display_name = full if full else getattr(user_instance, 'username', '')
        return {
            "id": user_instance.id,
            "display_name": display_name
        }
    return None

def represent_sales_person(user_instance):
    if user_instance:
        display_name = getattr(user_instance, 'display_name', None)
        if not display_name:
            full = f"{getattr(user_instance, 'first_name', '') or ''} {getattr(user_instance, 'last_name', '') or ''}".strip()
            display_name = full if full else getattr(user_instance, 'username', '')
        return {
            "id": user_instance.id,
            "display_name": display_name,
            "email": getattr(user_instance, 'email', None),
            "designation": getattr(user_instance, 'designation', None)
        }
    return None

def represent_company(company_instance):
    if company_instance:
        return {
            "id": company_instance.id,
            "com_name": getattr(company_instance, 'com_name', None),
            "com_code": getattr(company_instance, 'com_code', None),
            "com_displayname": getattr(company_instance, 'com_displayname', None),
            "com_street": getattr(company_instance, 'com_street', None),
            "com_city": getattr(company_instance, 'com_city', None),
            "com_state": getattr(company_instance, 'com_state', None),
            "com_zip": getattr(company_instance, 'com_zip', None),
            "com_country": getattr(company_instance, 'com_country', None),
            "com_ustid": getattr(company_instance, 'com_ustid', None),
            "com_email": getattr(company_instance, 'com_email', None),
            "com_mobile": getattr(company_instance, 'com_mobile', None),
            "com_phone": getattr(company_instance, 'com_phone', None)
        }
    return None

def represent_contact(contact_instance):
    if contact_instance:
        return {
            "id": contact_instance.id,
            "first_name": getattr(contact_instance, 'first_name', None),
            "last_name": getattr(contact_instance, 'last_name', None),
            "job_title": getattr(contact_instance, 'job_title', None),
            "mobile": getattr(contact_instance, 'mobile', None),
            "email": getattr(contact_instance, 'email', None)
        }
    return None

def represent_forwarder(forwarder_instance):
    if forwarder_instance:
        return {
            "id": forwarder_instance.id,
            "forwarder_code": getattr(forwarder_instance, 'forwarder_code', None),
            "forwarder_name": getattr(forwarder_instance, 'forwarder_name', None),
            "tracking_url": getattr(forwarder_instance, 'tracking_url', None),
            "description": getattr(forwarder_instance, 'description', None),
            "status": getattr(forwarder_instance, 'status', None)
        }
    return None

def represent_currency(curr_instance):
    if curr_instance is not None:
        try:
            if hasattr(curr_instance, 'currency_code'):
                return {
                    "id": curr_instance.id,
                    "currency_code": getattr(curr_instance, 'currency_code', None),
                    "currency_name": getattr(curr_instance, 'currency_name', None)
                }
            from configapp.models import TblCurrencyMaster
            c = TblCurrencyMaster.objects.filter(id=int(curr_instance)).first()
            if c:
                return {
                    "id": c.id,
                    "currency_code": getattr(c, 'currency_code', None),
                    "currency_name": getattr(c, 'currency_name', None)
                }
        except Exception:
            return None
    return None



def safe_get_fk(instance, field_name, model_class=None):
    if not instance:
        return None
    fk_id = getattr(instance, f"{field_name}_id", None)
    if fk_id is None:
        return None
    try:
        val = getattr(instance, field_name, None)
        if val is not None:
            return val
    except Exception:
        pass
    if model_class and fk_id is not None:
        try:
            return model_class.objects.filter(id=fk_id).first()
        except Exception:
            return None
    return None


def represent_master_order(order_instance):
    if not order_instance:
        return None
    try:
        from configapp.models import TblMasterCompanydetails, TblPaymentTerms
        from django.contrib.auth import get_user_model
        User = get_user_model()

        customer = safe_get_fk(order_instance, 'so_cutomer_id', TblMasterCompanydetails)
        supplier = safe_get_fk(order_instance, 'so_supplier_id', TblMasterCompanydetails)
        sales_person = safe_get_fk(order_instance, 'so_sales_person_id', User)
        payment_term = safe_get_fk(order_instance, 'so_cus_payment_term_id', TblPaymentTerms)
        quotation = safe_get_fk(order_instance, 'so_quotation_id')
        catalog = safe_get_fk(order_instance, 'q_catalog_id')

        quo_rep = None
        if quotation:
            quo_rep = {
                "id": quotation.id,
                "q_code": getattr(quotation, 'q_code', '')
            }
            
        cat_rep = None
        if catalog:
            cat_rep = {
                "id": catalog.id,
                "pc_code": getattr(catalog, 'pc_code', ''),
                "pc_name": getattr(catalog, 'pc_name', ''),
                "pc_catalogue_code": getattr(catalog, 'pc_catalogue_code', '')
            }

        return {
            "id": order_instance.id,
            "so_code": getattr(order_instance, 'so_code', ''),
            "so_order_date": order_instance.so_order_date.isoformat() if getattr(order_instance, 'so_order_date', None) else None,
            "so_order_type": getattr(order_instance, 'so_order_type', None),
            "so_cutomer_id": represent_company(customer),
            "so_supplier_id": represent_company(supplier),
            "so_sales_person_id": represent_sales_person(sales_person) or represent_user(sales_person),
            "so_cus_pono": getattr(order_instance, 'so_cus_pono', None),
            "so_cus_po_date": order_instance.so_cus_po_date.isoformat() if getattr(order_instance, 'so_cus_po_date', None) else None,
            "so_sup_scno": getattr(order_instance, 'so_sup_scno', None),
            "so_sup_sc_date": order_instance.so_sup_sc_date.isoformat() if getattr(order_instance, 'so_sup_sc_date', None) else None,
            "customer_po_no": getattr(order_instance, 'so_cus_pono', None),
            "customer_po_date": order_instance.so_cus_po_date.isoformat() if getattr(order_instance, 'so_cus_po_date', None) else None,
            "supplier_sc_no": getattr(order_instance, 'so_sup_scno', None),
            "supplier_sc_date": order_instance.so_sup_sc_date.isoformat() if getattr(order_instance, 'so_sup_sc_date', None) else None,
            "so_cus_currency": float(order_instance.so_cus_currency) if getattr(order_instance, 'so_cus_currency', None) is not None else None,
            "so_cus_payment_term_id": represent_payment_terms(payment_term),
            "so_cus_delivery_terms": getattr(order_instance, 'so_cus_delivery_terms', None),
            "so_commision": float(order_instance.so_commision) if getattr(order_instance, 'so_commision', None) is not None else None,
            "so_approval": getattr(order_instance, 'so_approval', None),
            "approvalstatus": getattr(order_instance, 'approvalstatus', None),
            "so_discount": float(order_instance.so_discount) if getattr(order_instance, 'so_discount', None) is not None else None,
            "so_remarks": getattr(order_instance, 'so_remarks', None),
            "so_price_type": getattr(order_instance, 'so_price_type', None),
            "so_product_type": getattr(order_instance, 'so_product_type', None),
            "so_quotation_id": quo_rep,
            "q_catalog_id": cat_rep,
            "amendment_no": getattr(order_instance, 'amendment_no', 0),
            "is_amended": getattr(order_instance, 'is_amended', False),
            "com_key": float(order_instance.com_key) if getattr(order_instance, 'com_key', None) is not None else None,
        }
    except Exception:
        return {
            "id": getattr(order_instance, 'id', None),
            "so_code": getattr(order_instance, 'so_code', '')
        }

def represent_detailed_schedule(schedule_instance):
    if not schedule_instance:
        return None
    order = getattr(schedule_instance, 'sh_order_id', None)
    supplier = getattr(schedule_instance, 'sh_supplier_id', None) or (getattr(order, 'so_supplier_id', None) if order else None)
    order_rep = represent_master_order(order)
    
    return {
        "id": schedule_instance.id,
        "sh_code": getattr(schedule_instance, 'sh_code', None),
        "sh_type": getattr(schedule_instance, 'sh_type', None),
        "sh_date": schedule_instance.sh_date.isoformat() if getattr(schedule_instance, 'sh_date', None) else None,
        "sup_sh_date": schedule_instance.sup_sh_date.isoformat() if getattr(schedule_instance, 'sup_sh_date', None) else None,
        "sh_order_quantity": float(schedule_instance.sh_order_quantity) if getattr(schedule_instance, 'sh_order_quantity', None) is not None else None,
        "sh_sheduled_quantity": float(schedule_instance.sh_sheduled_quantity) if getattr(schedule_instance, 'sh_sheduled_quantity', None) is not None else None,
        "sh_status": getattr(schedule_instance, 'sh_status', None),
        "approvalflow": bool(getattr(schedule_instance, 'approvalflow', False)),
        "approvalstatus": getattr(schedule_instance, 'approvalstatus', None),
        "sh_remarks": getattr(schedule_instance, 'sh_remarks', None),
        "supplier_po_no": getattr(schedule_instance, 'sh_supplier_po_no', None),
        "sh_supplier_po_no": getattr(schedule_instance, 'sh_supplier_po_no', None),
        "supplier_sc_no": getattr(order, 'so_sup_scno', None) if order else None,
        "customer_po_no": getattr(order, 'so_cus_pono', None) if order else None,
        "sh_product_id": represent_product(getattr(schedule_instance, 'sh_product_id', None)),
        "sh_sales_person": represent_sales_person(getattr(schedule_instance, 'sh_sales_person', None)),
        "sh_supplier_id": represent_company(supplier),
        "sh_order_id": order_rep,
    }

def represent_schedule(schedule_instance):
    if schedule_instance:
        return represent_detailed_schedule(schedule_instance)
    return None

def represent_shipment(shipment_instance):
    if shipment_instance:
        container_no = getattr(shipment_instance, 's_container_no', None) or getattr(shipment_instance, 'container_no', None) or ''
        return {
            "id": shipment_instance.id,
            "s_code": shipment_instance.s_code if hasattr(shipment_instance, 's_code') else '',
            "s_container_no": container_no,
            "container_no": container_no,
            "containerNo": container_no
        }
    return None

def represent_detailed_shipment(shipment_instance):
    if not shipment_instance:
        return None
    
    # 1. Schedules with Order Depth
    schedules_data = []
    if hasattr(shipment_instance, 's_schedules'):
        for sch in shipment_instance.s_schedules.select_related(
            'sh_order_id', 'sh_order_detail_id', 'sh_product_id', 'sh_sales_person',
            'sh_order_id__so_cutomer_id', 'sh_order_id__so_supplier_id', 'sh_order_id__so_cus_payment_term_id'
        ).all():
            order_rep = None
            if sch.sh_order_id:
                order = sch.sh_order_id
                order_rep = {
                    "id": order.id,
                    "so_code": getattr(order, 'so_code', None),
                    "so_type": getattr(order, 'so_type', None),
                    "so_date": order.so_date.isoformat() if getattr(order, 'so_date', None) else None,
                    "so_customer_po_no": getattr(order, 'so_customer_po_no', None),
                    "so_customer_po_date": order.so_customer_po_date.isoformat() if getattr(order, 'so_customer_po_date', None) else None,
                    "so_sup_scno": getattr(order, 'so_sup_scno', None),
                    "so_sup_sc_date": order.so_sup_sc_date.isoformat() if getattr(order, 'so_sup_sc_date', None) else None,
                    "so_cus_currency": float(order.so_cus_currency) if getattr(order, 'so_cus_currency', None) is not None else None,
                    "so_cus_payment_term_id": represent_payment_terms(getattr(order, 'so_cus_payment_term_id', None)),
                    "so_cus_delivery_terms": getattr(order, 'so_cus_delivery_terms', None),
                    "so_commision": float(order.so_commision) if getattr(order, 'so_commision', None) is not None else None,
                    "so_order_value": float(order.so_order_value) if getattr(order, 'so_order_value', None) is not None else None,
                    "approvalstatus": getattr(order, 'approvalstatus', None),
                    "so_cutomer_id": represent_company(getattr(order, 'so_cutomer_id', None)),
                    "so_supplier_id": represent_company(getattr(order, 'so_supplier_id', None)),
                    "so_sales_person_id": represent_sales_person(getattr(order, 'so_sales_person_id', None)),
                }
            
            schedules_data.append({
                "id": sch.id,
                "sh_code": getattr(sch, 'sh_code', None),
                "sh_type": getattr(sch, 'sh_type', None),
                "sh_date": sch.sh_date.isoformat() if getattr(sch, 'sh_date', None) else None,
                "sup_sh_date": sch.sup_sh_date.isoformat() if getattr(sch, 'sup_sh_date', None) else None,
                "sh_order_quantity": float(sch.sh_order_quantity) if getattr(sch, 'sh_order_quantity', None) is not None else None,
                "sh_sheduled_quantity": float(sch.sh_sheduled_quantity) if getattr(sch, 'sh_sheduled_quantity', None) is not None else None,
                "sh_status": getattr(sch, 'sh_status', None),
                "sh_remarks": getattr(sch, 'sh_remarks', None),
                "sh_product_id": represent_product(getattr(sch, 'sh_product_id', None)),
                "sh_sales_person": represent_sales_person(getattr(sch, 'sh_sales_person', None)),
                "sh_order_id": order_rep,
            })

    # 2. Shipment Details (TblShipmentDetails for sd_pid)
    shipment_details = []
    sd_qs = TblShipmentDetails.objects.filter(sd_pid=shipment_instance.id).select_related(
        'sd_schedule_id', 'sd_schedule_id__sh_order_id', 'sd_schedule_id__sh_order_id__so_cus_payment_term_id',
        'sd_order_detail_id', 'sd_product_id', 'qs_standard'
    )
    for sd in sd_qs:
        sd_sch_rep = None
        if sd.sd_schedule_id:
            sch = sd.sd_schedule_id
            order_rep = None
            if sch.sh_order_id:
                order = sch.sh_order_id
                order_rep = {
                    "id": order.id,
                    "so_code": getattr(order, 'so_code', None),
                    "so_sup_scno": getattr(order, 'so_sup_scno', None),
                    "so_sup_sc_date": order.so_sup_sc_date.isoformat() if getattr(order, 'so_sup_sc_date', None) else None,
                    "so_cus_currency": float(order.so_cus_currency) if getattr(order, 'so_cus_currency', None) is not None else None,
                    "so_cus_payment_term_id": represent_payment_terms(getattr(order, 'so_cus_payment_term_id', None)),
                    "so_cus_delivery_terms": getattr(order, 'so_cus_delivery_terms', None),
                    "so_commision": float(order.so_commision) if getattr(order, 'so_commision', None) is not None else None,
                    "so_cutomer_id": represent_company(getattr(order, 'so_cutomer_id', None)),
                    "so_supplier_id": represent_company(getattr(order, 'so_supplier_id', None)),
                }
            sd_sch_rep = {
                "id": sch.id,
                "sh_code": getattr(sch, 'sh_code', None),
                "sh_date": sch.sh_date.isoformat() if getattr(sch, 'sh_date', None) else None,
                "sh_order_id": order_rep,
            }
        
        qs_info = None
        if sd.qs_standard:
            qs = sd.qs_standard
            qs_info = {
                "id": qs.id,
                "qs_standard": qs.qs_standard,
                "standard_type": qs.standard_type,
            }

        shipment_details.append({
            "id": sd.id,
            "sd_type": sd.sd_type,
            "sd_scheduled_quantity": float(sd.sd_scheduled_quantity) if sd.sd_scheduled_quantity is not None else None,
            "sd_quantity": float(sd.sd_quantity) if sd.sd_quantity is not None else None,
            "sd_product_id": represent_product(sd.sd_product_id),
            "sd_schedule_id": sd_sch_rep,
            "qs_standard": qs_info,
        })

        # Dynamic synchronization of debit note and commission status
        s_dn_status = getattr(shipment_instance, 's_debit_note_status', None)
        if not s_dn_status:
            try:
                if hasattr(shipment_instance, 'DN_ShipmentID_inTblShipmentHeader') and shipment_instance.DN_ShipmentID_inTblShipmentHeader.filter(deleted=False).exists():
                    s_dn_status = True
                elif TblGeneratedebitnote.objects.filter(dn_shipment_id=shipment_instance, deleted=False).exists():
                    s_dn_status = True
            except Exception:
                pass

        s_comm_status = getattr(shipment_instance, 's_commission_recieved_status', None)
        if not s_comm_status:
            try:
                if hasattr(shipment_instance, 'CR_ShipmentIDinTblShipmentHeader') and shipment_instance.CR_ShipmentIDinTblShipmentHeader.filter(deleted=False).exists():
                    s_comm_status = True
                elif TblCommissionrecieve.objects.filter(cr_shipment_id=shipment_instance, deleted=False).exists():
                    s_comm_status = True
                elif s_dn_status and getattr(shipment_instance, 's_status', None) == 1:
                    s_comm_status = True
            except Exception:
                pass

        return {
            "id": shipment_instance.id,
            "s_code": getattr(shipment_instance, 's_code', None),
            "s_type": getattr(shipment_instance, 's_type', None),
            "s_order_code": getattr(shipment_instance, 's_order_code', None),
            "s_cust_sup": represent_company(getattr(shipment_instance, 's_cust_sup', None)),       # Customer details
            "s_supplier_id": represent_company(getattr(shipment_instance, 's_supplier_id', None)), # Supplier details
            "s_sales_person": represent_sales_person(getattr(shipment_instance, 's_sales_person', None)),
            "s_inv_no": getattr(shipment_instance, 's_inv_no', None),
            "s_inv_date": shipment_instance.s_inv_date.isoformat() if getattr(shipment_instance, 's_inv_date', None) else None,
            "s_inv_amt": float(shipment_instance.s_inv_amt) if getattr(shipment_instance, 's_inv_amt', None) is not None else None,
            "c_inv_amt": float(shipment_instance.c_inv_amt) if getattr(shipment_instance, 'c_inv_amt', None) is not None else None,
            "s_bal_amt": float(shipment_instance.s_bal_amt) if getattr(shipment_instance, 's_bal_amt', None) is not None else None,
            "s_etd": shipment_instance.s_etd.isoformat() if getattr(shipment_instance, 's_etd', None) else None,
            "s_eta": shipment_instance.s_eta.isoformat() if getattr(shipment_instance, 's_eta', None) else None,
            "s_departure_port": getattr(shipment_instance, 's_departure_port', None),
            "s_arrival_port": getattr(shipment_instance, 's_arrival_port', None),
            "s_bl_no": getattr(shipment_instance, 's_bl_no', None),
            "s_bl_date": shipment_instance.s_bl_date.isoformat() if getattr(shipment_instance, 's_bl_date', None) else None,
            "s_gross_weight": float(shipment_instance.s_gross_weight) if getattr(shipment_instance, 's_gross_weight', None) is not None else None,
            "s_container_no": getattr(shipment_instance, 's_container_no', None),
            "s_mother_vessel": getattr(shipment_instance, 's_mother_vessel', None),
            "s_fleeder_vessel": getattr(shipment_instance, 's_fleeder_vessel', None),
            "s_status": getattr(shipment_instance, 's_status', None),
            "s_debit_note_status": s_dn_status,
            "s_commission_recieved_status": s_comm_status,
            "s_debit_note_approval_status": getattr(shipment_instance, 's_debit_note_approval_status', None) or (1 if s_dn_status else None),
            "doc_status": getattr(shipment_instance, 'doc_status', None),
            "s_schedules": schedules_data,         # Schedule depth with Order depth
            "shipment_details": shipment_details,  # Shipment Details
        }

def represent_product(product_instance):
    if product_instance:
        cat = getattr(product_instance, 'p_category_id', None)
        subcat = getattr(product_instance, 'p_subcategory_id', None)
        uom = getattr(product_instance, 'p_uom', None)
        return {
            "id": product_instance.id,
            "p_code": getattr(product_instance, 'p_code', None),
            "p_name": getattr(product_instance, 'p_name', None),
            "p_article_no": getattr(product_instance, 'p_article_no', None),
            "p_short_name": getattr(product_instance, 'p_short_name', None),
            "category_id": getattr(cat, 'id', None) if cat else None,
            "category_name": getattr(cat, 'cat_name', None) if cat else None,
            "p_category_id": represent_category(cat),
            "p_subcategory_id": represent_product_group(subcat),
            "p_uom": getattr(uom, 'uom_name', None) if uom else None,
            "uom_id": getattr(uom, 'id', None) if uom else None,
            "uom_name": getattr(uom, 'uom_name', None) if uom else None
        }
    return None

def represent_category(cat_instance):
    if cat_instance:
        return {
            "id": cat_instance.id,
            "cat_code": getattr(cat_instance, 'cat_code', None),
            "cat_name": getattr(cat_instance, 'cat_name', None),
            "pg_code": getattr(cat_instance, 'pg_code', None)
        }
    return None

def represent_product_group(group_instance):
    if group_instance:
        return {
            "id": group_instance.id,
            "pg_code": getattr(group_instance, 'pg_code', None),
            "pg_name": getattr(group_instance, 'pg_name', None)
        }
    return None

def represent_payment_terms(pt_instance):
    if pt_instance:
        return {
            "id": pt_instance.id,
            "pt_code": getattr(pt_instance, 'pt_code', None),
            "pt_name": getattr(pt_instance, 'pt_name', None)
        }
    return None


#===============================Enquiry================================#
class TblEnquirydetailsSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblEnquirydetails
        fields = '__all__'

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        representation['ed_product_id'] = represent_product(instance.ed_product_id) if instance.ed_product_id else None
        return representation

class TblEnquirydetailsNestedSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblEnquirydetails
        fields = '__all__'
        extra_kwargs = {
            'ed_pid': {'required': False, 'allow_null': True}
        }

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        representation['ed_product_id'] = represent_product(instance.ed_product_id) if instance.ed_product_id else None
        return representation

class TblEnquiryheaderSerializer(serializers.ModelSerializer):
    TblEnquiryheaderindetails = TblEnquirydetailsNestedSerializer(many=True, required=False)

    class Meta:
        model = TblEnquiryheader
        fields = '__all__'

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        representation['e_customer_id'] = represent_company(instance.e_customer_id)
        representation['e_contact_id'] = represent_contact(instance.e_contact_id)
        representation['e_sales_person'] = represent_sales_person(instance.e_sales_person)
        representation['created_by'] = represent_user(instance.created_by)
        representation['last_updated_by'] = represent_user(instance.last_updated_by)
        representation['deleted_by'] = represent_user(instance.deleted_by)
        return representation

    def create(self, validated_data):
        details_data = validated_data.pop('TblEnquiryheaderindetails', [])
        enquiry_header = TblEnquiryheader.objects.create(**validated_data)
        for detail_data in details_data:
            detail_data.pop('ed_pid', None)
            TblEnquirydetails.objects.create(ed_pid=enquiry_header, **detail_data)
        return enquiry_header

    def update(self, instance, validated_data):
        details_data = validated_data.pop('TblEnquiryheaderindetails', None)

        # If previously CANCELLED and being edited (and no explicit approvalstatus in update), transition back to PENDING
        if getattr(instance, 'approvalstatus', None) == 'CANCELLED' and 'approvalstatus' not in validated_data:
            instance.approvalstatus = 'PENDING'
        elif getattr(instance, 'approvalstatus', None) == 'APPROVED' and 'approvalstatus' not in validated_data:
            if details_data is not None or any(k in validated_data for k in ['e_date', 'e_customer_id', 'e_type', 'e_contact_id']):
                raise serializers.ValidationError({"error": "Enquiry is approved. Editing is disabled."})
        
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        
        if details_data is not None:
            existing_details = {detail.id: detail for detail in instance.TblEnquiryheaderindetails.all()}
            keep_details = []
            
            for i, detail_data in enumerate(details_data):
                raw_details = self.initial_data.get('TblEnquiryheaderindetails', [])
                detail_id = None
                if i < len(raw_details):
                    detail_id = raw_details[i].get('id')
                    
                if detail_id and detail_id in existing_details:
                    detail_instance = existing_details[detail_id]
                    for attr, value in detail_data.items():
                        setattr(detail_instance, attr, value)
                    detail_instance.save()
                    keep_details.append(detail_instance.id)
                else:
                    detail_data.pop('ed_pid', None)
                    new_detail = TblEnquirydetails.objects.create(ed_pid=instance, **detail_data)
                    keep_details.append(new_detail.id)
                    
            for detail_id, detail_instance in existing_details.items():
                if detail_id not in keep_details:
                    detail_instance.delete()
                    
        return instance

class TblEnquirydetailsAdditionalSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblEnquirydetails
        fields = '__all__'
        depth = 1

class TblEnquiryheaderAdditionalSerializer(serializers.ModelSerializer):
    TblEnquiryheaderindetails = TblEnquirydetailsAdditionalSerializer(many=True, read_only=True)

    class Meta:
        model = TblEnquiryheader
        fields = '__all__'
        depth = 1

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        representation['e_customer_id'] = represent_company(instance.e_customer_id)
        representation['e_contact_id'] = represent_contact(instance.e_contact_id)
        representation['e_sales_person'] = represent_sales_person(instance.e_sales_person)
        representation['created_by'] = represent_user(instance.created_by)
        representation['last_updated_by'] = represent_user(instance.last_updated_by)
        representation['deleted_by'] = represent_user(instance.deleted_by)
        return representation

#==================================Customer Offer
class TblQuotationdetailsSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblQuotationdetails
        fields = '__all__'

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        representation['qd_product_id'] = represent_product(instance.qd_product_id)
        return representation

class TblQuotationdetailsNestedSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblQuotationdetails
        fields = '__all__'
        extra_kwargs = {
            'qd_pid': {'required': False, 'allow_null': True}
        }

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        representation['qd_product_id'] = represent_product(instance.qd_product_id)
        return representation

class TblQuotationheaderSerializer(serializers.ModelSerializer):
    TblQuotationheaderinQuotationdetails = TblQuotationdetailsNestedSerializer(many=True, required=False)

    class Meta:
        model = TblQuotationheader
        fields = '__all__'

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        representation['q_customer_id'] = represent_company(instance.q_customer_id)
        representation['q_sales_person'] = represent_sales_person(instance.q_sales_person)
        representation['q_payment_terms'] = represent_payment_terms(instance.q_payment_terms)
        if instance.q_enquiry_id:
            representation['q_enquiry_id'] = {
                'id': instance.q_enquiry_id.id,
                'e_code': instance.q_enquiry_id.e_code
            }
        else:
            representation['q_enquiry_id'] = None
        representation['created_by'] = represent_user(instance.created_by)
        representation['last_updated_by'] = represent_user(instance.last_updated_by)
        representation['deleted_by'] = represent_user(instance.deleted_by)
        return representation

    def create(self, validated_data):
        details_data = validated_data.pop('TblQuotationheaderinQuotationdetails', [])
        quotation_header = TblQuotationheader.objects.create(**validated_data)
        for detail_data in details_data:
            detail_data.pop('qd_pid', None)
            TblQuotationdetails.objects.create(qd_pid=quotation_header, **detail_data)
        return quotation_header

    def update(self, instance, validated_data):
        details_data = validated_data.pop('TblQuotationheaderinQuotationdetails', None)

        # If previously CANCELLED and being edited without explicit approvalstatus, transition back to PENDING
        if getattr(instance, 'approvalstatus', None) == 'CANCELLED' and 'approvalstatus' not in validated_data:
            instance.approvalstatus = 'PENDING'

        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        
        if details_data is not None:
            existing_details = {detail.id: detail for detail in instance.TblQuotationheaderinQuotationdetails.all()}
            keep_details = []
            
            for i, detail_data in enumerate(details_data):
                raw_details = self.initial_data.get('TblQuotationheaderinQuotationdetails', [])
                detail_id = None
                if i < len(raw_details):
                    detail_id = raw_details[i].get('id')
                    
                if detail_id and detail_id in existing_details:
                    detail_instance = existing_details[detail_id]
                    for attr, value in detail_data.items():
                        setattr(detail_instance, attr, value)
                    detail_instance.save()
                    keep_details.append(detail_instance.id)
                else:
                    detail_data.pop('qd_pid', None)
                    new_detail = TblQuotationdetails.objects.create(qd_pid=instance, **detail_data)
                    keep_details.append(new_detail.id)
                    
            for detail_id, detail_instance in existing_details.items():
                if detail_id not in keep_details:
                    detail_instance.delete()
                    
        return instance

class TblQuotationdetailsAdditionalSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblQuotationdetails
        fields = '__all__'
        depth = 1

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        representation['qd_product_id'] = represent_product(instance.qd_product_id)
        return representation

class TblQuotationheaderAdditionalSerializer(serializers.ModelSerializer):
    TblQuotationheaderinQuotationdetails = TblQuotationdetailsAdditionalSerializer(many=True, read_only=True)

    class Meta:
        model = TblQuotationheader
        fields = '__all__'
        depth = 1

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        representation['q_customer_id'] = represent_company(instance.q_customer_id)
        representation['q_sales_person'] = represent_sales_person(instance.q_sales_person)
        representation['q_payment_terms'] = represent_payment_terms(instance.q_payment_terms)
        if instance.q_enquiry_id:
            representation['q_enquiry_id'] = {
                'id': instance.q_enquiry_id.id,
                'e_code': instance.q_enquiry_id.e_code
            }
        else:
            representation['q_enquiry_id'] = None
        representation['created_by'] = represent_user(instance.created_by)
        representation['last_updated_by'] = represent_user(instance.last_updated_by)
        representation['deleted_by'] = represent_user(instance.deleted_by)
        return representation

#=================================================Customer order
class QualitySpecificationNestedWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = QualitySpecification
        fields = ['qs_standard', 'standard_type']

def compute_order_detail_quantities(instance, representation):
    order_qty = float(instance.quantity or 0.0)
    tot_scheduled = 0.0
    if hasattr(instance, '_prefetched_objects_cache') and 'SH_OrderDetailID_inTblOrderDetails' in instance._prefetched_objects_cache:
        tot_scheduled = sum(
            float(s.sh_sheduled_quantity or 0.0)
            for s in instance.SH_OrderDetailID_inTblOrderDetails.all()
            if not s.deleted
        )
    else:
        from agencyapp.models import TblSchedule
        sched_sum = instance.SH_OrderDetailID_inTblOrderDetails.filter(
            Q(deleted=False) | Q(deleted__isnull=True)
        ).aggregate(total=Sum('sh_sheduled_quantity'))['total']
        tot_scheduled = float(sched_sum or 0.0)

    # Fallback: If tot_scheduled is 0, check by order ID and product ID
    # (in case schedules were created without sh_order_detail_id populated)
    if tot_scheduled == 0.0 and instance.agen_trad_po_id_id and instance.product_id_id:
        from agencyapp.models import TblSchedule
        sched_sum = TblSchedule.objects.filter(
            sh_order_id_id=instance.agen_trad_po_id_id,
            sh_product_id_id=instance.product_id_id
        ).filter(
            Q(deleted=False) | Q(deleted__isnull=True)
        ).aggregate(total=Sum('sh_sheduled_quantity'))['total']
        tot_scheduled = float(sched_sum or 0.0)

    avail_sched = max(0.0, order_qty - tot_scheduled)
    representation['pending_quantity'] = round(avail_sched, 3)
    representation['available_quantity'] = round(avail_sched, 3)
    representation['available_schedule_quantity'] = round(avail_sched, 3)
    representation['total_scheduled_quantity'] = round(tot_scheduled, 3)
    return representation

class TblOrderDetailsSerializer(serializers.ModelSerializer):
    qs_standard = QualitySpecificationNestedWriteSerializer(required=False, allow_null=True)

    class Meta:
        model = TblOrderDetails
        fields = '__all__'

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        representation['product_id'] = represent_product(instance.product_id)
        representation['category_id'] = represent_product_group(instance.category_id)
        qs = instance.qs_standard
        if qs:
            representation['qs_standard'] = {
                'id': qs.id,
                'qs_standard': qs.qs_standard,
                'standard_type': qs.standard_type,
                'customer_id': qs.customer_id.id if qs.customer_id else None,
                'order_id': qs.order_id.id if qs.order_id else None,
                'shipment_id': qs.shipment_id.id if qs.shipment_id else None,
            }
        compute_order_detail_quantities(instance, representation)
        return representation

class TblOrderDetailsNestedSerializer(serializers.ModelSerializer):
    qs_standard = QualitySpecificationNestedWriteSerializer(required=False, allow_null=True)

    class Meta:
        model = TblOrderDetails
        fields = '__all__'
        extra_kwargs = {
            'agen_trad_po_id': {'required': False, 'allow_null': True}
        }

    def to_internal_value(self, data):
        if isinstance(data, dict):
            if hasattr(data, '_mutable') and not data._mutable:
                data = data.copy()
            elif not hasattr(data, '_mutable'):
                data = dict(data)
            raw_curr = data.get('currency_id')
            if raw_curr is not None and not isinstance(raw_curr, (int, float)):
                str_curr = str(raw_curr).strip()
                try:
                    float(str_curr)
                except ValueError:
                    from configapp.models import TblCurrencyMaster
                    curr_obj = (
                        TblCurrencyMaster.objects.filter(deleted=False, currency_code__iexact=str_curr).first() or
                        TblCurrencyMaster.objects.filter(deleted=False, currency_name__iexact=str_curr).first()
                    )
                    data['currency_id'] = curr_obj.id if curr_obj else 1
        return super().to_internal_value(data)

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        representation['product_id'] = represent_product(instance.product_id)
        representation['category_id'] = represent_product_group(instance.category_id)
        qs = instance.qs_standard
        if qs:
            representation['qs_standard'] = {
                'id': qs.id,
                'qs_standard': qs.qs_standard,
                'standard_type': qs.standard_type,
                'customer_id': qs.customer_id.id if qs.customer_id else None,
                'order_id': qs.order_id.id if qs.order_id else None,
                'shipment_id': qs.shipment_id.id if qs.shipment_id else None,
            }
        compute_order_detail_quantities(instance, representation)
        return representation

def sync_product_quality_standards(product_instance, qs_standard_data):
    """
    Syncs specification parameter names back to TblProductMaster.p_quality_standard.
    If the product has no specs, or if user added new parameters in the order,
    appends the new parameter names so future orders for this product can reuse them.
    """
    if not product_instance or not qs_standard_data:
        return
    try:
        import json
        specs = qs_standard_data
        if isinstance(specs, str):
            try:
                specs = json.loads(specs)
            except Exception:
                specs = []
        if not isinstance(specs, list):
            return

        spec_names = []
        for s in specs:
            if isinstance(s, dict):
                name = str(s.get('name') or s.get('parameter') or s.get('parameter_name') or s.get('title') or '').strip()
                if name and name not in spec_names:
                    spec_names.append(name)
            elif isinstance(s, str):
                name = s.strip()
                if name and name not in spec_names:
                    spec_names.append(name)

        if not spec_names:
            return

        existing_standards = list(product_instance.p_quality_standard or [])
        existing_lower = [str(x).strip().lower() for x in existing_standards]

        added = False
        for name in spec_names:
            if name.lower() not in existing_lower:
                existing_standards.append(name)
                existing_lower.append(name.lower())
                added = True

        if added:
            product_instance.p_quality_standard = existing_standards
            product_instance.save(update_fields=['p_quality_standard'])
            
            try:
                from django.core.cache import cache
                cache.delete("tblproductmaster_dropdown_all")
                if getattr(product_instance, 'p_subcategory_id_id', None):
                    cache.delete(f"tblproductmaster_dropdown_{product_instance.p_subcategory_id_id}")
            except Exception:
                pass
    except Exception:
        pass

class TblMasterOrderSerializer(serializers.ModelSerializer):
    agen_trad_po_idFROMTblMasterOrder = TblOrderDetailsNestedSerializer(many=True, required=False)

    class Meta:
        model = TblMasterOrder
        fields = '__all__'

    def to_internal_value(self, data):
        if isinstance(data, dict):
            if hasattr(data, '_mutable') and not data._mutable:
                data = data.copy()
            elif not hasattr(data, '_mutable'):
                data = dict(data)
            raw_curr = data.get('so_cus_currency')
            if raw_curr is not None and not isinstance(raw_curr, (int, float)):
                str_curr = str(raw_curr).strip()
                try:
                    float(str_curr)
                except ValueError:
                    from configapp.models import TblCurrencyMaster
                    curr_obj = (
                        TblCurrencyMaster.objects.filter(deleted=False, currency_code__iexact=str_curr).first() or
                        TblCurrencyMaster.objects.filter(deleted=False, currency_name__iexact=str_curr).first()
                    )
                    data['so_cus_currency'] = curr_obj.id if curr_obj else 1
        return super().to_internal_value(data)

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        representation['so_cutomer_id'] = represent_company(instance.so_cutomer_id)
        representation['so_supplier_id'] = represent_company(instance.so_supplier_id)
        representation['so_sales_person_id'] = represent_sales_person(instance.so_sales_person_id)
        representation['so_cus_payment_term_id'] = represent_payment_terms(instance.so_cus_payment_term_id)
        if instance.so_quotation_id:
            representation['so_quotation_id'] = {
                'id': instance.so_quotation_id.id,
                'q_code': instance.so_quotation_id.q_code
            }
        else:
            representation['so_quotation_id'] = None
            
        if instance.q_catalog_id:
            representation['q_catalog_id'] = {
                'id': instance.q_catalog_id.id,
                'pc_code': instance.q_catalog_id.pc_code,
                'pc_name': instance.q_catalog_id.pc_name,
                'pc_catalogue_code': instance.q_catalog_id.pc_catalogue_code
            }
        else:
            representation['q_catalog_id'] = None
            
        representation['created_by'] = represent_user(instance.created_by)
        representation['last_updated_by'] = represent_user(instance.last_updated_by)
        representation['deleted_by'] = represent_user(instance.deleted_by)
        return representation

    def create(self, validated_data):
        details_data = validated_data.pop('agen_trad_po_idFROMTblMasterOrder', [])
        master_order = TblMasterOrder.objects.create(**validated_data)
        for detail_data in details_data:
            detail_data.pop('agen_trad_po_id', None)
            qs_data = detail_data.pop('qs_standard', None)
            qs_instance = None
            if qs_data:
                qs_instance = QualitySpecification.objects.create(
                    customer_id=master_order.so_cutomer_id,
                    order_id=master_order,
                    **qs_data
                )
            order_detail = TblOrderDetails.objects.create(agen_trad_po_id=master_order, qs_standard=qs_instance, **detail_data)
            if qs_data and order_detail.product_id:
                sync_product_quality_standards(order_detail.product_id, qs_data.get('qs_standard'))
        return master_order

    @transaction.atomic
    def update(self, instance, validated_data):
        details_data = validated_data.pop('agen_trad_po_idFROMTblMasterOrder', None)
        request = self.context.get('request')
        current_user = request.user if request and request.user and request.user.is_authenticated else None
        
        # Capture reason for amendment from request data or default
        amendment_reason = self.initial_data.get('amendment_reason', 'Order details amended by user.')

        # Explicit status-only update (e.g. cancellation) must not trigger amendment or reset approvalstatus
        incoming_status = str(validated_data.get('approvalstatus', '') or '').upper().strip()
        is_cancellation = incoming_status == 'CANCELLED'
        is_explicit_status_only = (
            'approvalstatus' in validated_data
            and details_data is None
            and not any(k in validated_data for k in ['so_cutomer_id', 'so_supplier_id', 'so_cus_pono', 'so_sup_scno'])
        )

        # Create history snapshot if order is APPROVED, if amendment fields are provided, or if order was amended
        is_approved = (
            (instance.approvalstatus and str(instance.approvalstatus).upper() == 'APPROVED') or 
            str(instance.approvalstatus) == '1' or 
            getattr(instance, 'so_approval', None) in [1, 2]
        )
        has_amendment_flag = (
            'amendment_reason' in self.initial_data or 
            self.initial_data.get('is_amend') or 
            self.initial_data.get('is_amended') or 
            (request and hasattr(request, 'data') and request.data.get('amendment_reason'))
        )

        if getattr(instance, 'approvalstatus', None) == 'CANCELLED' and 'approvalstatus' not in validated_data:
            instance.approvalstatus = 'PENDING'
        elif not is_cancellation and not is_explicit_status_only and (is_approved or has_amendment_flag or instance.is_amended):
            instance.create_history_snapshot(reason=amendment_reason, user=current_user)
            instance.amendment_no = (instance.amendment_no or 0) + 1
            instance.is_amended = True
            instance.amendment_reason = amendment_reason
            instance.approvalstatus = 'PENDING'
        
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        
        if details_data is not None:
            existing_details = {detail.id: detail for detail in instance.agen_trad_po_idFROMTblMasterOrder.all()}
            keep_details = []
            
            for i, detail_data in enumerate(details_data):
                raw_details = self.initial_data.get('agen_trad_po_idFROMTblMasterOrder', [])
                detail_id = None
                if i < len(raw_details):
                    detail_id = raw_details[i].get('id')
                    
                qs_data = detail_data.pop('qs_standard', None)
                qty = detail_data.get('quantity')

                if detail_id and detail_id in existing_details:
                    detail_instance = existing_details[detail_id]
                    shipped = detail_instance.ship_issued_quantity or 0
                    
                    if qty is not None:
                        # Validation: Can't reduce quantity below shipped quantity
                        if qty < shipped:
                            raise serializers.ValidationError(
                                f"Cannot reduce quantity of product {detail_instance.product_id.p_name} to {qty} "
                                f"because {shipped} items have already been shipped."
                            )
                        detail_data['pending_quantity'] = qty - shipped

                    if qs_data:
                        if detail_instance.qs_standard:
                            for attr, val in qs_data.items():
                                setattr(detail_instance.qs_standard, attr, val)
                            detail_instance.qs_standard.save()
                        else:
                            detail_instance.qs_standard = QualitySpecification.objects.create(
                                customer_id=instance.so_cutomer_id,
                                order_id=instance,
                                **qs_data
                            )
                        if detail_instance.product_id:
                            sync_product_quality_standards(detail_instance.product_id, qs_data.get('qs_standard'))
                    elif detail_instance.qs_standard:
                        detail_instance.qs_standard.delete()
                        detail_instance.qs_standard = None

                    for attr, value in detail_data.items():
                        setattr(detail_instance, attr, value)
                    detail_instance.save()
                    keep_details.append(detail_instance.id)
                else:
                    detail_data.pop('agen_trad_po_id', None)
                    if qty is not None:
                        detail_data['pending_quantity'] = qty
                    
                    qs_instance = None
                    if qs_data:
                        qs_instance = QualitySpecification.objects.create(
                            customer_id=instance.so_cutomer_id,
                            order_id=instance,
                            **qs_data
                        )
                    new_detail = TblOrderDetails.objects.create(agen_trad_po_id=instance, qs_standard=qs_instance, **detail_data)
                    keep_details.append(new_detail.id)
                    if qs_data and new_detail.product_id:
                        sync_product_quality_standards(new_detail.product_id, qs_data.get('qs_standard'))
                    
            for detail_id, detail_instance in existing_details.items():
                if detail_id not in keep_details:
                    shipped = detail_instance.ship_issued_quantity or 0
                    if shipped > 0:
                        raise serializers.ValidationError(
                            f"Cannot delete order detail for product {detail_instance.product_id.p_name} "
                            f"because {shipped} items have already been shipped."
                        )
                    if detail_instance.qs_standard:
                        detail_instance.qs_standard.delete()
                    detail_instance.delete()

                    
        return instance

class TblOrderDetailsAdditionalSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblOrderDetails
        fields = '__all__'
        depth = 1

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        representation['product_id'] = represent_product(instance.product_id)
        representation['category_id'] = represent_product_group(instance.category_id)
        return representation

class TblMasterOrderAdditionalSerializer(serializers.ModelSerializer):
    agen_trad_po_idFROMTblMasterOrder = TblOrderDetailsAdditionalSerializer(many=True, read_only=True)

    class Meta:
        model = TblMasterOrder
        fields = '__all__'
        depth = 1

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        representation['so_cutomer_id'] = represent_company(instance.so_cutomer_id)
        representation['so_supplier_id'] = represent_company(instance.so_supplier_id)
        representation['so_sales_person_id'] = represent_sales_person(instance.so_sales_person_id)
        representation['so_cus_payment_term_id'] = represent_payment_terms(instance.so_cus_payment_term_id)
        if instance.so_quotation_id:
            representation['so_quotation_id'] = {
                'id': instance.so_quotation_id.id,
                'q_code': instance.so_quotation_id.q_code
            }
        else:
            representation['so_quotation_id'] = None
        representation['created_by'] = represent_user(instance.created_by)
        representation['last_updated_by'] = represent_user(instance.last_updated_by)
        representation['deleted_by'] = represent_user(instance.deleted_by)
        return representation

#===================================================================Supplier offer
class TblOfferDetailsSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblOfferDetails
        fields = '__all__'

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        representation['product_id'] = represent_product(instance.product_id)
        representation['category_id'] = represent_category(instance.category_id)
        curr_rep = represent_currency(instance.currency_id)
        if curr_rep:
            representation['currency_id'] = curr_rep
            representation['currency'] = curr_rep.get('currency_code')
            representation['currency_code'] = curr_rep.get('currency_code')
            representation['currency_name'] = curr_rep.get('currency_name')
        else:
            representation['currency'] = None
            representation['currency_code'] = None
            representation['currency_name'] = None
        return representation

class TblOfferDetailsNestedSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblOfferDetails
        fields = '__all__'
        extra_kwargs = {
            'offer_id': {'required': False, 'allow_null': True}
        }

    def to_internal_value(self, data):
        if isinstance(data, dict) and 'currency_id' in data:
            c = data['currency_id']
            if isinstance(c, dict) and 'id' in c:
                data = data.copy()
                data['currency_id'] = c['id']
        return super().to_internal_value(data)

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        representation['product_id'] = represent_product(instance.product_id)
        representation['category_id'] = represent_category(instance.category_id)
        curr_rep = represent_currency(instance.currency_id)
        if curr_rep:
            representation['currency_id'] = curr_rep
            representation['currency'] = curr_rep.get('currency_code')
            representation['currency_code'] = curr_rep.get('currency_code')
            representation['currency_name'] = curr_rep.get('currency_name')
        else:
            representation['currency'] = None
            representation['currency_code'] = None
            representation['currency_name'] = None
        return representation

class TblOffersMasterSerializer(serializers.ModelSerializer):
    OFFER_ID_inTblOffersMaster = TblOfferDetailsNestedSerializer(many=True, required=False)

    class Meta:
        model = TblOffersMaster
        fields = '__all__'

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        representation['com_id'] = represent_company(instance.com_id)
        representation['cust_id'] = represent_company(instance.cust_id)
        representation['contact_person'] = represent_contact(instance.contact_person)
        representation['payment_terms'] = represent_payment_terms(instance.payment_terms)
        if instance.enquiry:
            representation['enquiry'] = {
                'id': instance.enquiry.id,
                'e_code': instance.enquiry.e_code
            }
        else:
            representation['enquiry'] = None
        representation['created_by'] = represent_user(instance.created_by)
        representation['last_updated_by'] = represent_user(instance.last_updated_by)
        representation['deleted_by'] = represent_user(instance.deleted_by)
        return representation

    def create(self, validated_data):
        details_data = validated_data.pop('OFFER_ID_inTblOffersMaster', [])
        offers_master = TblOffersMaster.objects.create(**validated_data)
        for detail_data in details_data:
            detail_data.pop('offer_id', None)
            TblOfferDetails.objects.create(offer_id=offers_master, **detail_data)
        return offers_master

    def update(self, instance, validated_data):
        details_data = validated_data.pop('OFFER_ID_inTblOffersMaster', None)

        # If previously CANCELLED and being edited without explicit approvalstatus, transition back to PENDING
        if getattr(instance, 'approvalstatus', None) == 'CANCELLED' and 'approvalstatus' not in validated_data:
            instance.approvalstatus = 'PENDING'

        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        
        if details_data is not None:
            existing_details = {detail.id: detail for detail in instance.OFFER_ID_inTblOffersMaster.all()}
            keep_details = []
            
            for i, detail_data in enumerate(details_data):
                raw_details = self.initial_data.get('OFFER_ID_inTblOffersMaster', [])
                detail_id = None
                if i < len(raw_details):
                    detail_id = raw_details[i].get('id')
                    
                if detail_id and detail_id in existing_details:
                    detail_instance = existing_details[detail_id]
                    for attr, value in detail_data.items():
                        setattr(detail_instance, attr, value)
                    detail_instance.save()
                    keep_details.append(detail_instance.id)
                else:
                    detail_data.pop('offer_id', None)
                    new_detail = TblOfferDetails.objects.create(offer_id=instance, **detail_data)
                    keep_details.append(new_detail.id)
                    
            for detail_id, detail_instance in existing_details.items():
                if detail_id not in keep_details:
                    detail_instance.delete()
                    
        return instance

class TblOfferDetailsAdditionalSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblOfferDetails
        fields = '__all__'
        depth = 1

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        representation['product_id'] = represent_product(instance.product_id)
        representation['category_id'] = represent_category(instance.category_id)
        curr_rep = represent_currency(instance.currency_id)
        if curr_rep:
            representation['currency_id'] = curr_rep
            representation['currency'] = curr_rep.get('currency_code')
            representation['currency_code'] = curr_rep.get('currency_code')
            representation['currency_name'] = curr_rep.get('currency_name')
        else:
            representation['currency'] = None
            representation['currency_code'] = None
            representation['currency_name'] = None
        return representation

class TblOffersMasterAdditionalSerializer(serializers.ModelSerializer):
    OFFER_ID_inTblOffersMaster = TblOfferDetailsAdditionalSerializer(many=True, read_only=True)

    class Meta:
        model = TblOffersMaster
        fields = '__all__'
        depth = 1

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        representation['com_id'] = represent_company(instance.com_id)
        representation['cust_id'] = represent_company(instance.cust_id)
        representation['contact_person'] = represent_contact(instance.contact_person)
        representation['payment_terms'] = represent_payment_terms(instance.payment_terms)
        if instance.enquiry:
            representation['enquiry'] = {
                'id': instance.enquiry.id,
                'e_code': instance.enquiry.e_code
            }
        else:
            representation['enquiry'] = None
        representation['created_by'] = represent_user(instance.created_by)
        representation['last_updated_by'] = represent_user(instance.last_updated_by)
        representation['deleted_by'] = represent_user(instance.deleted_by)
        return representation

#============================================================Schedule=================#
class TblScheduleSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblSchedule
        fields = '__all__'

    def update(self, instance, validated_data):
        if getattr(instance, 'approvalstatus', None) == 'CANCELLED' and 'approvalstatus' not in validated_data:
            instance.approvalstatus = 'PENDING'
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        return instance

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        order = instance.sh_order_id
        customer = getattr(order, 'so_cutomer_id', None) if order else None
        supplier = instance.sh_supplier_id or (getattr(order, 'so_supplier_id', None) if order else None)

        representation['sh_order_id'] = represent_master_order(order)
        representation['sh_sales_person'] = represent_sales_person(instance.sh_sales_person)
        representation['sh_product_id'] = represent_product(instance.sh_product_id)
        representation['sh_supplier_id'] = represent_company(supplier)

        # Extended fields for easy access on List API pages
        representation['customer_po_no'] = getattr(order, 'so_cus_pono', None) if order else None
        representation['customer_po_date'] = order.so_cus_po_date.isoformat() if order and getattr(order, 'so_cus_po_date', None) else None
        representation['customer_name'] = getattr(customer, 'com_name', None) if customer else None
        representation['customer_details'] = represent_company(customer)
        representation['supplier_sc_no'] = getattr(order, 'so_sup_scno', None) if order else None
        representation['supplier_sc_date'] = order.so_sup_sc_date.isoformat() if order and getattr(order, 'so_sup_sc_date', None) else None
        representation['supplier_po_no'] = getattr(instance, 'sh_supplier_po_no', None)
        representation['supplier_details'] = represent_company(supplier)
        representation['supplier_name'] = getattr(supplier, 'com_name', None) if supplier else None

        representation['created_by'] = represent_user(instance.created_by)
        representation['last_updated_by'] = represent_user(instance.last_updated_by)
        representation['deleted_by'] = represent_user(instance.deleted_by)
        representation['approvalflow'] = bool(getattr(instance, 'approvalflow', False))
        representation['approvalstatus'] = getattr(instance, 'approvalstatus', None)
        return representation

class TblScheduleAdditionalSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblSchedule
        fields = '__all__'
        depth = 1

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        order = instance.sh_order_id
        customer = getattr(order, 'so_cutomer_id', None) if order else None
        supplier = instance.sh_supplier_id or (getattr(order, 'so_supplier_id', None) if order else None)

        representation['sh_order_id'] = represent_master_order(order)
        representation['sh_sales_person'] = represent_sales_person(instance.sh_sales_person)
        representation['sh_product_id'] = represent_product(instance.sh_product_id)
        representation['sh_supplier_id'] = represent_company(supplier)

        # Extended fields for easy access on List API pages
        representation['customer_po_no'] = getattr(order, 'so_cus_pono', None) if order else None
        representation['customer_po_date'] = order.so_cus_po_date.isoformat() if order and getattr(order, 'so_cus_po_date', None) else None
        representation['customer_name'] = getattr(customer, 'com_name', None) if customer else None
        representation['customer_details'] = represent_company(customer)
        representation['supplier_sc_no'] = getattr(order, 'so_sup_scno', None) if order else None
        representation['supplier_sc_date'] = order.so_sup_sc_date.isoformat() if order and getattr(order, 'so_sup_sc_date', None) else None
        representation['supplier_po_no'] = getattr(instance, 'sh_supplier_po_no', None)
        representation['supplier_details'] = represent_company(supplier)
        representation['supplier_name'] = getattr(supplier, 'com_name', None) if supplier else None

        representation['created_by'] = represent_user(instance.created_by)
        representation['last_updated_by'] = represent_user(instance.last_updated_by)
        representation['deleted_by'] = represent_user(instance.deleted_by)
        representation['approvalflow'] = bool(getattr(instance, 'approvalflow', False))
        representation['approvalstatus'] = getattr(instance, 'approvalstatus', None)
        return representation

def get_shipment_schedules(instance):
    schedules = list(instance.s_schedules.select_related(
        'sh_order_id', 'sh_order_detail_id', 'sh_product_id', 'sh_sales_person', 'sh_supplier_id'
    ).all())
    if not schedules and getattr(instance, 's_schedule_id', None):
        try:
            sch_ids = [int(s.strip()) for s in str(instance.s_schedule_id).split(',') if s.strip().isdigit()]
            if sch_ids:
                schedules = list(TblSchedule.objects.filter(id__in=sch_ids).select_related(
                    'sh_order_id', 'sh_order_detail_id', 'sh_product_id', 'sh_sales_person', 'sh_supplier_id'
                ))
        except Exception:
            pass
    return schedules

#================================================================Shipment Details=============#
class TblShipmentDetailsSerializer(serializers.ModelSerializer):
    qs_standard = QualitySpecificationNestedWriteSerializer(required=False, allow_null=True)

    class Meta:
        model = TblShipmentDetails
        fields = '__all__'

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        representation['sd_product_id'] = represent_product(instance.sd_product_id)
        if instance.sd_schedule_id:
            representation['sd_schedule_id'] = represent_detailed_schedule(instance.sd_schedule_id)
            representation['supplier_po_no'] = getattr(instance.sd_schedule_id, 'sh_supplier_po_no', None)
            order = getattr(instance.sd_schedule_id, 'sh_order_id', None)
            if order:
                representation['supplier_sc_no'] = getattr(order, 'so_sup_scno', None)
                representation['customer_po_no'] = getattr(order, 'so_cus_pono', None)
                representation['order_id'] = represent_master_order(order)
                representation['order_no'] = getattr(order, 'so_code', None)
        qs = instance.qs_standard
        if qs:
            representation['qs_standard'] = {
                'id': qs.id,
                'qs_standard': qs.qs_standard,
                'standard_type': qs.standard_type,
                'customer_id': qs.customer_id.id if qs.customer_id else None,
                'order_id': qs.order_id.id if qs.order_id else None,
                'shipment_id': qs.shipment_id.id if qs.shipment_id else None,
            }
        return representation

def _sync_shipment_dn_comm_status(instance, representation):
    s_dn_status = bool(getattr(instance, 's_debit_note_status', False))
    if not s_dn_status:
        try:
            if hasattr(instance, 'DN_ShipmentID_inTblShipmentHeader') and instance.DN_ShipmentID_inTblShipmentHeader.filter(deleted=False).exists():
                s_dn_status = True
            elif TblGeneratedebitnote.objects.filter(dn_shipment_id=instance, deleted=False).exists():
                s_dn_status = True
        except Exception:
            pass

    s_comm_status = bool(getattr(instance, 's_commission_recieved_status', False))
    if not s_comm_status:
        try:
            if hasattr(instance, 'CR_ShipmentIDinTblShipmentHeader') and instance.CR_ShipmentIDinTblShipmentHeader.filter(deleted=False).exists():
                s_comm_status = True
            elif TblCommissionrecieve.objects.filter(cr_shipment_id=instance, deleted=False).exists():
                s_comm_status = True
            elif s_dn_status and getattr(instance, 's_status', None) == 1:
                s_comm_status = True
        except Exception:
            pass

    representation['s_debit_note_status'] = s_dn_status
    representation['s_commission_recieved_status'] = s_comm_status
    if s_dn_status and not representation.get('s_debit_note_approval_status'):
        representation['s_debit_note_approval_status'] = 1

def _populate_shipment_order_fields(instance, representation, schedules, details=None):
    order_objs = [sch.sh_order_id for sch in schedules if getattr(sch, 'sh_order_id', None)]

    if not order_objs and details:
        for d in details:
            if getattr(d, 'sd_schedule_id', None) and getattr(d.sd_schedule_id, 'sh_order_id', None):
                order_objs.append(d.sd_schedule_id.sh_order_id)
            elif getattr(d, 'sd_order_detail_id', None) and getattr(d.sd_order_detail_id, 'agen_trad_po_id', None):
                order_objs.append(d.sd_order_detail_id.agen_trad_po_id)

    if not order_objs and getattr(instance, 's_order_code', None):
        raw_codes = [c.strip() for c in str(instance.s_order_code).split(',') if c.strip()]
        if raw_codes:
            if len(raw_codes) == 1 and raw_codes[0].isdigit():
                ord_match = TblMasterOrder.objects.filter(Q(id=int(raw_codes[0])) | Q(so_code=raw_codes[0])).first()
                if ord_match:
                    order_objs = [ord_match]
            else:
                order_objs = list(TblMasterOrder.objects.filter(so_code__in=raw_codes))

    sup_po_nos = [str(sch.sh_supplier_po_no).strip() for sch in schedules if getattr(sch, 'sh_supplier_po_no', None)]
    if not sup_po_nos and order_objs:
        sup_po_nos = [
            str(v).strip()
            for v in TblSchedule.objects.filter(sh_order_id__in=order_objs)
            .exclude(sh_supplier_po_no__isnull=True)
            .exclude(sh_supplier_po_no='')
            .values_list('sh_supplier_po_no', flat=True)
            if v and str(v).strip()
        ]

    sup_sc_nos = [str(o.so_sup_scno).strip() for o in order_objs if getattr(o, 'so_sup_scno', None) and str(o.so_sup_scno).strip()]
    cus_po_nos = [str(o.so_cus_pono).strip() for o in order_objs if getattr(o, 'so_cus_pono', None) and str(o.so_cus_pono).strip()]

    representation['supplier_po_no'] = ", ".join(dict.fromkeys(sup_po_nos)) if sup_po_nos else None
    representation['supplier_sc_no'] = ", ".join(dict.fromkeys(sup_sc_nos)) if sup_sc_nos else None
    representation['customer_po_no'] = ", ".join(dict.fromkeys(cus_po_nos)) if cus_po_nos else None
    representation['order_id'] = represent_master_order(order_objs[0]) if order_objs else None
    representation['order_no'] = order_objs[0].so_code if order_objs else getattr(instance, 's_order_code', None)
    representation['so_commision'] = float(order_objs[0].so_commision) if order_objs and getattr(order_objs[0], 'so_commision', None) is not None else None
    representation['order_commission'] = representation['so_commision']


class TblShipmentHeaderSerializer(serializers.ModelSerializer):
    TblShipmentDetails = TblShipmentDetailsSerializer(many=True, required=False)

    class Meta:
        model = TblShipmentHeader
        fields = '__all__'

    def to_internal_value(self, data):
        if isinstance(data, dict):
            if hasattr(data, '_mutable') and not data._mutable:
                data = data.copy()
            elif not hasattr(data, '_mutable'):
                data = dict(data)
            mv = data.get('s_mother_vessel_id')
            if isinstance(mv, dict):
                data['s_mother_vessel_id'] = mv.get('id')
            fwd = data.get('forwarder')
            if isinstance(fwd, dict):
                data['forwarder'] = fwd.get('id')
        return super().to_internal_value(data)

    def create(self, validated_data):
        details_data = validated_data.pop('TblShipmentDetails', [])
        s_schedules = validated_data.pop('s_schedules', None)
        testreport_data = validated_data.pop('testreport', [])
        shipment_document_data = validated_data.pop('shipment_document', [])
        
        shipment_header = TblShipmentHeader.objects.create(**validated_data)
        
        if s_schedules is not None:
            shipment_header.s_schedules.set(s_schedules)
        if testreport_data:
            shipment_header.testreport.set(testreport_data)
        if shipment_document_data:
            shipment_header.shipment_document.set(shipment_document_data)
            
        for detail_data in details_data:
            detail_data.pop('sd_pid', None)
            qs_data = detail_data.pop('qs_standard', None)
            qs_instance = None
            if qs_data:
                qs_instance = QualitySpecification.objects.create(
                    customer_id=shipment_header.s_cust_sup,
                    shipment_id=shipment_header,
                    **qs_data
                )
            TblShipmentDetails.objects.create(sd_pid=shipment_header.id, qs_standard=qs_instance, **detail_data)
        return shipment_header

    def update(self, instance, validated_data):
        details_data = validated_data.pop('TblShipmentDetails', None)
        s_schedules = validated_data.pop('s_schedules', None)
        testreport_data = validated_data.pop('testreport', None)
        shipment_document_data = validated_data.pop('shipment_document', None)
        
        if s_schedules is not None:
            instance.s_schedules.set(s_schedules)
        if testreport_data is not None:
            instance.testreport.set(testreport_data)
        if shipment_document_data is not None:
            instance.shipment_document.set(shipment_document_data)

        if getattr(instance, 'approvalstatus', None) == 'CANCELLED' and 'approvalstatus' not in validated_data:
            instance.approvalstatus = 'PENDING'

        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        
        if details_data is not None:
            existing_details = {detail.id: detail for detail in TblShipmentDetails.objects.filter(sd_pid=instance.id)}
            keep_details = []
            
            for i, detail_data in enumerate(details_data):
                raw_details = self.initial_data.get('TblShipmentDetails', [])
                detail_id = None
                if i < len(raw_details):
                    detail_id = raw_details[i].get('id')
                    
                qs_data = detail_data.pop('qs_standard', None)

                if detail_id and detail_id in existing_details:
                    detail_instance = existing_details[detail_id]
                    if qs_data:
                        if detail_instance.qs_standard:
                            for attr, val in qs_data.items():
                                setattr(detail_instance.qs_standard, attr, val)
                            detail_instance.qs_standard.save()
                        else:
                            detail_instance.qs_standard = QualitySpecification.objects.create(
                                customer_id=instance.s_cust_sup,
                                shipment_id=instance,
                                **qs_data
                            )
                    elif detail_instance.qs_standard:
                        detail_instance.qs_standard.delete()
                        detail_instance.qs_standard = None

                    for attr, value in detail_data.items():
                        setattr(detail_instance, attr, value)
                    detail_instance.save()
                    keep_details.append(detail_instance.id)
                else:
                    detail_data.pop('sd_pid', None)
                    qs_instance = None
                    if qs_data:
                        qs_instance = QualitySpecification.objects.create(
                            customer_id=instance.s_cust_sup,
                            shipment_id=instance,
                            **qs_data
                        )
                    new_detail = TblShipmentDetails.objects.create(sd_pid=instance.id, qs_standard=qs_instance, **detail_data)
                    keep_details.append(new_detail.id)
                    
            for detail_id, detail_instance in existing_details.items():
                if detail_id not in keep_details:
                    if detail_instance.qs_standard:
                        detail_instance.qs_standard.delete()
                    detail_instance.delete()
                    
        return instance

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        grouped_details = self.context.get('grouped_details', {})
        if instance.id in grouped_details:
            details = grouped_details[instance.id]
        else:
            details = TblShipmentDetails.objects.filter(sd_pid=instance.id)
        representation['TblShipmentDetails'] = TblShipmentDetailsSerializer(details, many=True).data
        representation['testreport'] = MediaListSerializer(instance.testreport.all(), many=True).data
        representation['shipment_document'] = MediaListSerializer(instance.shipment_document.all(), many=True).data
        
        schedules = get_shipment_schedules(instance)
        schedules_rep = [represent_detailed_schedule(sch) for sch in schedules]
        representation['s_schedule_details'] = schedules_rep
        representation['s_schedules'] = schedules_rep

        _populate_shipment_order_fields(instance, representation, schedules, details=details)

        representation['s_cust_sup'] = represent_company(instance.s_cust_sup)
        representation['s_supplier_id'] = represent_company(instance.s_supplier_id)
        representation['s_sales_person'] = represent_sales_person(instance.s_sales_person)
        representation['forwarder'] = represent_forwarder(getattr(instance, 'forwarder', None))
        representation['s_mother_vessel_id'] = represent_forwarder(getattr(instance, 's_mother_vessel_id', None))
        representation['created_by'] = represent_user(instance.created_by)
        representation['last_updated_by'] = represent_user(instance.last_updated_by)
        representation['deleted_by'] = represent_user(instance.deleted_by)
        _sync_shipment_dn_comm_status(instance, representation)
        return representation

class TblShipmentDetailsAdditionalSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblShipmentDetails
        fields = '__all__'
        depth = 1

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        if instance.sd_schedule_id:
            representation['sd_schedule_id'] = represent_detailed_schedule(instance.sd_schedule_id)
            representation['supplier_po_no'] = getattr(instance.sd_schedule_id, 'sh_supplier_po_no', None)
            order = getattr(instance.sd_schedule_id, 'sh_order_id', None)
            if order:
                representation['supplier_sc_no'] = getattr(order, 'so_sup_scno', None)
                representation['customer_po_no'] = getattr(order, 'so_cus_pono', None)
                representation['order_id'] = represent_master_order(order)
                representation['order_no'] = getattr(order, 'so_code', None)
        return representation

class TblShipmentHeaderAdditionalSerializer(serializers.ModelSerializer):
    TblShipmentDetails = serializers.SerializerMethodField()

    class Meta:
        model = TblShipmentHeader
        fields = '__all__'
        depth = 1

    @extend_schema_field(TblShipmentDetailsAdditionalSerializer(many=True))
    def get_TblShipmentDetails(self, obj):
        grouped_details = self.context.get('grouped_details', {})
        details = grouped_details.get(obj.id, [])
        return TblShipmentDetailsAdditionalSerializer(details, many=True).data

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        representation['testreport'] = MediaListSerializer(instance.testreport.all(), many=True).data
        representation['shipment_document'] = MediaListSerializer(instance.shipment_document.all(), many=True).data
        
        schedules = get_shipment_schedules(instance)
        schedules_rep = [represent_detailed_schedule(sch) for sch in schedules]
        representation['s_schedule_details'] = schedules_rep
        representation['s_schedules'] = schedules_rep

        details = self.context.get('grouped_details', {}).get(instance.id, [])
        _populate_shipment_order_fields(instance, representation, schedules, details=details)

        representation['s_cust_sup'] = represent_company(instance.s_cust_sup)
        representation['s_supplier_id'] = represent_company(instance.s_supplier_id)
        representation['s_sales_person'] = represent_sales_person(instance.s_sales_person)
        representation['forwarder'] = represent_forwarder(getattr(instance, 'forwarder', None))
        representation['s_mother_vessel_id'] = represent_forwarder(getattr(instance, 's_mother_vessel_id', None))
        representation['created_by'] = represent_user(instance.created_by)
        representation['last_updated_by'] = represent_user(instance.last_updated_by)
        representation['deleted_by'] = represent_user(instance.deleted_by)
        _sync_shipment_dn_comm_status(instance, representation)
        return representation

#=====================================================================Debit Note===#
def _compute_debit_note_statuses(instance, representation):
    shipment_rep = representation.get('dn_shipment_id')
    has_commission = False
    if instance.dn_shipment_id:
        if getattr(instance.dn_shipment_id, 's_commission_recieved_status', False):
            has_commission = True
        elif hasattr(instance.dn_shipment_id, 'CR_ShipmentIDinTblShipmentHeader') and instance.dn_shipment_id.CR_ShipmentIDinTblShipmentHeader.filter(deleted=False).exists():
            has_commission = True
        elif TblCommissionrecieve.objects.filter(cr_shipment_id=instance.dn_shipment_id, deleted=False).exists():
            has_commission = True

    if has_commission:
        computed_status = "COMPLETED"
        overall_status = "RECEIVED"
    elif instance.approvalstatus in ['CANCELLED', 'REJECTED']:
        computed_status = instance.approvalstatus
        overall_status = instance.approvalstatus
    elif instance.approvalstatus == 'APPROVED':
        computed_status = "COMPLETED"
        overall_status = "APPROVED"
    elif not instance.approvalflow or instance.approvalstatus is None:
        computed_status = "COMPLETED"
        overall_status = "GENERATED"
    elif instance.dn_status == 1:
        computed_status = "COMPLETED"
        overall_status = "GENERATED"
    else:
        computed_status = "PENDING"
        overall_status = "PENDING"

    is_completed_or_received = (has_commission or computed_status == "COMPLETED")
    representation['status'] = computed_status
    representation['overall_status'] = overall_status
    representation['commission_status'] = 'received' if is_completed_or_received else 'pending'
    if shipment_rep:
        if is_completed_or_received:
            shipment_rep['s_commission_recieved_status'] = True
        shipment_rep['s_debit_note_status'] = True

class TblGeneratedebitnoteSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblGeneratedebitnote
        fields = '__all__'

    def create(self, validated_data):
        instance = super().create(validated_data)
        if instance.dn_shipment_id:
            try:
                shipment = instance.dn_shipment_id
                shipment.s_debit_note_status = True
                shipment.save(update_fields=['s_debit_note_status'])
            except Exception:
                pass
        return instance

    def update(self, instance, validated_data):
        if getattr(instance, 'approvalstatus', None) == 'CANCELLED' and 'approvalstatus' not in validated_data:
            instance.approvalstatus = 'PENDING'
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        if instance.dn_shipment_id:
            try:
                shipment = instance.dn_shipment_id
                shipment.s_debit_note_status = True
                shipment.save(update_fields=['s_debit_note_status'])
            except Exception:
                pass
        return instance

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        representation['dn_shipment_id'] = represent_detailed_shipment(instance.dn_shipment_id)
        representation['created_by'] = represent_user(instance.created_by)
        representation['last_updated_by'] = represent_user(instance.last_updated_by)
        representation['deleted_by'] = represent_user(instance.deleted_by)
        representation['dn_currency'] = represent_currency(instance.dn_currency)
        representation['currency'] = representation['dn_currency']
        _compute_debit_note_statuses(instance, representation)
        return representation

class TblGeneratedebitnoteAdditionalSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblGeneratedebitnote
        fields = '__all__'
        depth = 1

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        representation['dn_shipment_id'] = represent_detailed_shipment(instance.dn_shipment_id)
        representation['created_by'] = represent_user(instance.created_by)
        representation['last_updated_by'] = represent_user(instance.last_updated_by)
        representation['deleted_by'] = represent_user(instance.deleted_by)
        representation['dn_currency'] = represent_currency(instance.dn_currency)
        representation['currency'] = representation['dn_currency']
        _compute_debit_note_statuses(instance, representation)
        return representation

#=====================================================================Commission Received===#
class TblCommissionrecieveSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblCommissionrecieve
        fields = '__all__'

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        representation['cr_shipment_id'] = represent_detailed_shipment(instance.cr_shipment_id)
        representation['created_by'] = represent_user(instance.created_by)
        representation['last_updated_by'] = represent_user(instance.last_updated_by)
        representation['deleted_by'] = represent_user(instance.deleted_by)
        return representation

class TblCommissionrecieveAdditionalSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblCommissionrecieve
        fields = '__all__'
        depth = 1

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        representation['cr_shipment_id'] = represent_detailed_shipment(instance.cr_shipment_id)
        representation['created_by'] = represent_user(instance.created_by)
        representation['last_updated_by'] = represent_user(instance.last_updated_by)
        representation['deleted_by'] = represent_user(instance.deleted_by)
        return representation


#================================================Quality Specification=================#
class QualitySpecificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = QualitySpecification
        fields = '__all__'

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        
        # customer_id (id, com_code, com_displayname, com_email, com_phone)
        customer = instance.customer_id
        if customer:
            representation['customer_id'] = represent_company(customer)
        else:
            representation['customer_id'] = None

        # order_id (id, so_code)
        order = instance.order_id
        if order:
            representation['order_id'] = {
                'id': order.id,
                'so_code': order.so_code if hasattr(order, 'so_code') else '',
            }
        else:
            representation['order_id'] = None

        # shipment_id
        shipment = instance.shipment_id
        if shipment:
            if instance.standard_type == 'Supplier':
                representation['shipment_id'] = {
                    'id': shipment.id,
                    's_code': shipment.s_code,
                    's_type': shipment.s_type,
                    's_inv_no': shipment.s_inv_no,
                    's_inv_date': shipment.s_inv_date.isoformat() if shipment.s_inv_date else None,
                    's_inv_amt': float(shipment.s_inv_amt) if shipment.s_inv_amt is not None else 0.0,
                }
            else:
                representation['shipment_id'] = {
                    'id': shipment.id,
                    's_code': shipment.s_code,
                }
        else:
            representation['shipment_id'] = None

        return representation


#================================Transaction Workflow Response Serializers================================#
class EnquiryDetailResponseSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    product_id = serializers.IntegerField(allow_null=True)
    product_name = serializers.CharField()
    quantity = serializers.FloatField()
    description = serializers.CharField(allow_blank=True, allow_null=True)

class EnquiryResponseSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    enquiry_number = serializers.CharField()
    enquiry_date = serializers.DateTimeField(allow_null=True)
    customer_id = serializers.IntegerField(allow_null=True)
    customer_name = serializers.CharField()
    enquiry_type = serializers.IntegerField()
    status = serializers.CharField()
    created_date = serializers.DateTimeField(allow_null=True)
    updated_date = serializers.DateTimeField(allow_null=True)
    details = EnquiryDetailResponseSerializer(many=True)

class SupplierOfferDetailResponseSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    product_id = serializers.IntegerField(allow_null=True)
    product_name = serializers.CharField()
    quantity = serializers.FloatField()
    rate = serializers.FloatField()

class SupplierOfferResponseSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    offer_number = serializers.CharField()
    offer_date = serializers.DateTimeField(allow_null=True)
    offer_code = serializers.CharField()
    description = serializers.CharField(allow_blank=True, allow_null=True)
    validity_date = serializers.DateTimeField(allow_null=True)
    validity_days = serializers.FloatField()
    supplier_id = serializers.IntegerField(allow_null=True)
    supplier_name = serializers.CharField()
    status = serializers.CharField()
    details = SupplierOfferDetailResponseSerializer(many=True)

class CustomerOfferDetailResponseSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    product_id = serializers.IntegerField(allow_null=True)
    product_name = serializers.CharField()
    uom = serializers.CharField(allow_blank=True, allow_null=True)
    rate = serializers.FloatField()
    quantity = serializers.FloatField()
    amount = serializers.FloatField()

class CustomerOfferResponseSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    offer_number = serializers.CharField()
    offer_date = serializers.DateTimeField(allow_null=True)
    customer_id = serializers.IntegerField(allow_null=True)
    customer_name = serializers.CharField()
    amount = serializers.FloatField()
    status = serializers.CharField()
    details = CustomerOfferDetailResponseSerializer(many=True)

class CustomerOrderDetailResponseSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    product_id = serializers.IntegerField(allow_null=True)
    product_name = serializers.CharField()
    quantity = serializers.FloatField()
    rate = serializers.FloatField()
    selling_price = serializers.FloatField()
    amount = serializers.FloatField()
    uom = serializers.CharField(allow_blank=True, allow_null=True)

class CustomerOrderResponseSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    order_number = serializers.CharField()
    order_date = serializers.DateTimeField(allow_null=True)
    customer_id = serializers.IntegerField(allow_null=True)
    customer_name = serializers.CharField()
    amount = serializers.FloatField()
    status = serializers.CharField()
    details = CustomerOrderDetailResponseSerializer(many=True)

class ScheduleResponseSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    schedule_number = serializers.CharField()
    schedule_date = serializers.DateTimeField(allow_null=True)
    customer_order_id = serializers.IntegerField(allow_null=True)
    planned_date = serializers.DateTimeField(allow_null=True)
    product_id = serializers.IntegerField(allow_null=True)
    product_name = serializers.CharField()
    order_quantity = serializers.FloatField()
    scheduled_quantity = serializers.FloatField()
    status = serializers.BooleanField()

class ShipmentDetailResponseSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    product_id = serializers.IntegerField(allow_null=True)
    product_name = serializers.CharField()
    scheduled_quantity = serializers.FloatField()
    quantity = serializers.FloatField()

class ShipmentResponseSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    shipment_number = serializers.CharField()
    shipment_date = serializers.DateTimeField(allow_null=True)
    schedule_id = serializers.CharField(allow_null=True)
    customer_id = serializers.IntegerField(allow_null=True)
    customer_name = serializers.CharField()
    amount = serializers.FloatField()
    status = serializers.CharField()
    details = ShipmentDetailResponseSerializer(many=True)

class DebitNoteResponseSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    debit_note_number = serializers.CharField()
    shipment_id = serializers.IntegerField(allow_null=True)
    amount = serializers.FloatField()
    status = serializers.CharField()

class CommissionReceivedResponseSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    commission_code = serializers.CharField()
    shipment_id = serializers.IntegerField(allow_null=True)
    shipment_amount = serializers.FloatField()
    commission_amount = serializers.FloatField()
    commission_received = serializers.FloatField()
    date = serializers.DateTimeField(allow_null=True)

class WorkflowStageResponseSerializer(serializers.Serializer):
    code = serializers.CharField()
    name = serializers.CharField()
    status = serializers.CharField()
    record_exists = serializers.BooleanField()
    records = serializers.ListField(child=serializers.DictField())

class CurrentStageResponseSerializer(serializers.Serializer):
    code = serializers.CharField()
    name = serializers.CharField()
    status = serializers.CharField()
    record_id = serializers.IntegerField(allow_null=True)

class PreviousStageResponseSerializer(serializers.Serializer):
    code = serializers.CharField()
    name = serializers.CharField()
    status = serializers.CharField()
    record_id = serializers.IntegerField(allow_null=True)

class PreviousStageHistoryResponseSerializer(serializers.Serializer):
    code = serializers.CharField()
    name = serializers.CharField()
    record_id = serializers.IntegerField()

class NextStageResponseSerializer(serializers.Serializer):
    code = serializers.CharField()
    name = serializers.CharField()
    status = serializers.CharField()

class TransactionWorkflowResponseSerializer(serializers.Serializer):
    success = serializers.BooleanField()
    transaction_id = serializers.IntegerField()
    current_stage = CurrentStageResponseSerializer()
    previous_stage = PreviousStageResponseSerializer(allow_null=True)
    previous_stages = PreviousStageHistoryResponseSerializer(many=True)
    next_stages = NextStageResponseSerializer(many=True)
    workflow = WorkflowStageResponseSerializer(many=True)

class TransactionWorkflowErrorResponseSerializer(serializers.Serializer):
    success = serializers.BooleanField(default=False)
    message = serializers.CharField()


class TblOrderDetailsHistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = TblOrderDetailsHistory
        fields = '__all__'
        depth = 1

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        representation['product_id'] = represent_product(instance.product_id)
        representation['category_id'] = represent_product_group(instance.category_id)
        return representation

class TblMasterOrderHistorySerializer(serializers.ModelSerializer):
    lines = TblOrderDetailsHistorySerializer(many=True, read_only=True)

    class Meta:
        model = TblMasterOrderHistory
        fields = '__all__'
        depth = 1

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        representation['so_cutomer_id'] = represent_company(instance.so_cutomer_id)
        representation['so_supplier_id'] = represent_company(instance.so_supplier_id)
        representation['so_sales_person_id'] = represent_user(instance.so_sales_person_id)
        representation['so_cus_payment_term_id'] = represent_payment_terms(instance.so_cus_payment_term_id)
        representation['archived_by'] = represent_user(instance.archived_by)
        return representation


#=============================== Request For Quotation (RFQ) ================================#
class TblRfqAgencySerializer(serializers.ModelSerializer):
    customer_detail = serializers.SerializerMethodField(read_only=True)
    supplier_detail = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = TblRfqAgency
        fields = '__all__'

    def get_customer_detail(self, obj):
        return represent_company(obj.customer_id) if obj.customer_id else None

    def get_supplier_detail(self, obj):
        return represent_company(obj.supplier_id) if obj.supplier_id else None

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        if instance.customer_id:
            representation['customer_id'] = represent_company(instance.customer_id)
        if instance.supplier_id:
            representation['supplier_id'] = represent_company(instance.supplier_id)
        if instance.enquiry_id:
            representation['enquiry_id'] = {
                'id': instance.enquiry_id.id,
                'e_code': instance.enquiry_id.e_code,
                'e_date': instance.enquiry_id.e_date
            }
        representation['created_by'] = represent_user(instance.created_by)
        representation['last_updated_by'] = represent_user(instance.last_updated_by)
        return representation


class GenerateRfqAgencySerializer(serializers.Serializer):
    enquiry_id = serializers.IntegerField(required=True)
    supplier_ids = serializers.ListField(child=serializers.IntegerField(), required=False, default=list)
    contact_ids = serializers.ListField(child=serializers.IntegerField(), required=False, default=list)
    recipient_emails = serializers.ListField(child=serializers.CharField(), required=False, default=list)
    email_subject = serializers.CharField(required=False, allow_blank=True, default='')
    remarks = serializers.CharField(required=False, allow_blank=True, default='')
    products_data = serializers.ListField(required=False, default=list)
    custom_html = serializers.CharField(required=False, allow_blank=True, default='')
    email_content = serializers.DictField(required=False, default=dict)


class AgencyApprovalStatusResponseSerializer(serializers.Serializer):
    success = serializers.BooleanField()
    has_approval = serializers.BooleanField()
    approvalflow = serializers.BooleanField()
    stage_type = serializers.CharField()
    app_name = serializers.CharField()
    model_name = serializers.CharField()
    document_id = serializers.IntegerField()
    document_code = serializers.CharField()
    is_deleted = serializers.BooleanField()
    current_status = serializers.CharField()
    current_status_display = serializers.CharField()
    can_approve = serializers.BooleanField()
    can_request_reapproval = serializers.BooleanField()
    has_delete_approval = serializers.BooleanField()
    active_request = serializers.DictField(allow_null=True)
    latest_round = serializers.DictField(allow_null=True)
    summary = serializers.DictField()
    configured_workflows = serializers.ListField(child=serializers.DictField())
    rounds = serializers.ListField(child=serializers.DictField())
    comments_feed = serializers.ListField(child=serializers.DictField())


class AgencyApprovalReapprovalRequestSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=['reapproval', 'delete_approval'], required=False, default='reapproval')
    comments = serializers.CharField(required=False, allow_blank=True, default='')




