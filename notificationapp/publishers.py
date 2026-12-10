import logging
import datetime
import json
from decimal import Decimal
from django.db import transaction
from django.apps import apps
from notificationapp.services.notification_service import NotificationService

logger = logging.getLogger(__name__)

class EventTypes:
    ENQUIRY_CREATED = "ENQUIRY_CREATED"
    ORDER_CREATED = "order.created"
    # Additional event types can be added here in the future

class EventPublisher:
    @staticmethod
    def publish(event_type: str, instance, user=None, tenant=None):
        print("==========================================")
        print("[EventPublisher] publish() CALLED")
        print("Event Type:", event_type)
        print("Instance PK:", instance.pk)
        print("==========================================")
        """
        Publishes a notification event to Kafka on transaction commit.
        Automatically serializes the model instance's fields.
        """
        model_pk = instance.pk
        app_label = instance._meta.app_label
        model_name = instance._meta.model_name
        
        def publish_task():
            try:
                print("==========================================")
                print("[EventPublisher] publish_task() STARTED")
                print("Event Type:", event_type)
                print("Model PK:", model_pk)
                print("==========================================")
                # Retrieve fresh instance from DB to ensure fully populated attributes
                ModelClass = apps.get_model(app_label, model_name)
                try:
                    fresh_instance = ModelClass.objects.get(pk=model_pk)
                except ModelClass.DoesNotExist:
                    # Fallback to the passed instance if the object was deleted
                    fresh_instance = instance
                
                # Auto-serialize model instance fields
                data = {}
                for field in fresh_instance._meta.fields:
                    val = getattr(fresh_instance, field.name)
                    if val is None:
                        data[field.name] = None
                        continue
                        
                    if isinstance(val, (datetime.datetime, datetime.date)):
                        data[field.name] = val.isoformat()
                    elif isinstance(val, Decimal):
                        data[field.name] = float(val)
                    elif hasattr(val, 'pk'): # ForeignKey relation
                        data[field.name] = val.pk
                        if hasattr(val, 'email'):
                            data[f"{field.name}_email"] = val.email
                        if hasattr(val, 'username'):
                            data[f"{field.name}_username"] = val.username
                        
                        # Standardized/friendly name resolution for foreign keys
                        friendly_name = None
                        if hasattr(val, 'get_full_name') and callable(val.get_full_name):
                            try:
                                friendly_name = val.get_full_name()
                            except Exception:
                                pass
                        if not friendly_name:
                            for attr in ['com_name', 'org_name', 'name', 'username', 'email']:
                                if hasattr(val, attr):
                                    attr_val = getattr(val, attr)
                                    if attr_val:
                                        friendly_name = str(attr_val)
                                        break
                        if friendly_name:
                            data[f"{field.name}_name"] = friendly_name
                            
                            # Generic alias mapping based on field name suffix
                            fname_lower = field.name.lower()
                            if 'customer' in fname_lower:
                                data['customer_name'] = friendly_name
                            if 'sales_person' in fname_lower or 'salesperson' in fname_lower:
                                data['sales_person_name'] = friendly_name
                            if fname_lower == 'created_by':
                                data['created_by_name'] = friendly_name
                    else:
                        try:
                            json.dumps(val)
                            data[field.name] = val
                        except TypeError:
                            data[field.name] = str(val)
                            
                # Include standard identifiers
                data['id'] = model_pk

                # Auto-detect document reference / Autogen code
                doc_code = None
                for code_field in [
                    'schedule_code', 'cr_code', 'rfq_code', 'e_code', 'q_code',
                    'so_code', 'po_code', 's_code', 'sh_code', 'inv_code',
                    'invoice_no', 'order_no', 'receipt_no', 'code', 'reference_no', 'voucher_no'
                ]:
                    if hasattr(fresh_instance, code_field):
                        c_val = getattr(fresh_instance, code_field)
                        if c_val:
                            doc_code = str(c_val).strip()
                            break
                if doc_code:
                    data['document_reference'] = doc_code
                    data['code'] = doc_code
                else:
                    data['document_reference'] = str(model_pk)

                # Specialized enrichment for Agency Commission Received
                if hasattr(fresh_instance, 'cr_commission_recieved') and fresh_instance.cr_commission_recieved is not None:
                    try:
                        data['amount_received'] = f"{float(fresh_instance.cr_commission_recieved):,.2f}"
                        data['total_value'] = f"{float(fresh_instance.cr_commission_recieved):,.2f}"
                    except Exception:
                        pass
                if hasattr(fresh_instance, 'cr_commission_amount') and fresh_instance.cr_commission_amount is not None:
                    try:
                        data['commission_amount'] = f"{float(fresh_instance.cr_commission_amount):,.2f}"
                    except Exception:
                        pass
                if hasattr(fresh_instance, 'cr_shipment_amount') and fresh_instance.cr_shipment_amount is not None:
                    try:
                        data['shipment_amount'] = f"{float(fresh_instance.cr_shipment_amount):,.2f}"
                    except Exception:
                        pass
                if hasattr(fresh_instance, 'cr_shipment_id') and fresh_instance.cr_shipment_id:
                    shipment = fresh_instance.cr_shipment_id
                    data['shipment_code'] = getattr(shipment, 's_code', None) or getattr(shipment, 'sh_code', None) or str(shipment.id)
                    cust = getattr(shipment, 's_cust_sup', None) or getattr(shipment, 's_supplier_id', None)
                    if cust:
                        cust_name = getattr(cust, 'com_name', None) or getattr(cust, 'com_displayname', None) or getattr(cust, 'name', None) or str(cust)
                        data['customer_name'] = cust_name
                        data['party_name'] = cust_name
                    sp = getattr(shipment, 's_sales_person', None)
                    if sp:
                        data['sales_person_name'] = sp.get_full_name() if hasattr(sp, 'get_full_name') and callable(sp.get_full_name) else str(sp)
                
                # Determine tenant id
                if tenant is not None:
                    data['tenant_id'] = tenant
                elif hasattr(fresh_instance, 'com_key'):
                    data['tenant_id'] = int(fresh_instance.com_key) if fresh_instance.com_key else None
                elif hasattr(fresh_instance, 'tenant_id'):
                    data['tenant_id'] = int(fresh_instance.tenant_id) if fresh_instance.tenant_id else None
                
                # Determine creator/user
                if user is not None:
                    data['creator_id'] = user.pk if hasattr(user, 'pk') else user
                    if hasattr(user, 'email'):
                        data['creator_email'] = user.email
                elif hasattr(fresh_instance, 'created_by') and fresh_instance.created_by:
                    data['creator_id'] = fresh_instance.created_by.pk if hasattr(fresh_instance.created_by, 'pk') else fresh_instance.created_by
                    if hasattr(fresh_instance.created_by, 'email'):
                        data['creator_email'] = fresh_instance.created_by.email

                # Resolve creator name
                if 'created_by_name' not in data:
                    creator_user = None
                    if user is not None and hasattr(user, 'pk'):
                        creator_user = user
                    elif hasattr(fresh_instance, 'created_by') and fresh_instance.created_by:
                        creator_user = fresh_instance.created_by
                    
                    if creator_user:
                        creator_name = None
                        if hasattr(creator_user, 'get_full_name') and callable(creator_user.get_full_name):
                            try:
                                creator_name = creator_user.get_full_name()
                            except Exception:
                                pass
                        if not creator_name:
                            creator_name = getattr(creator_user, 'username', getattr(creator_user, 'email', None))
                        if creator_name:
                            data['created_by_name'] = str(creator_name)
                        
                # Auto-detect total_value of the instance
                total_val = None
                for attr in ['q_total_value', 'otoi_invoice_amount', 's_inv_amt', 'so_total_value', 'total_value']:
                    if hasattr(fresh_instance, attr):
                        val_attr = getattr(fresh_instance, attr)
                        if val_attr is not None:
                            try:
                                total_val = float(val_attr)
                            except (ValueError, TypeError):
                                pass
                            break
                
                # Fallback: Check if it has related details (Enquiry/Order details) to aggregate quantity
                if total_val is None:
                    for rel_name in ['TblEnquiryheaderindetails', 'enquirydetails', 'orderdetails', 'TblQuotationheaderinQuotationdetails']:
                        if hasattr(fresh_instance, rel_name):
                            try:
                                rel_mgr = getattr(fresh_instance, rel_name)
                                if hasattr(rel_mgr, 'aggregate'):
                                    from django.db.models import Sum
                                    qty_sum = rel_mgr.aggregate(total=Sum('quantity'))['total']
                                    if qty_sum is None:
                                        qty_sum = rel_mgr.aggregate(total=Sum('ed_quantity'))['total']
                                    if qty_sum is None:
                                        qty_sum = rel_mgr.aggregate(total=Sum('qd_quantity'))['total']
                                    if qty_sum is not None:
                                        total_val = float(qty_sum)
                                        break
                            except Exception:
                                pass

                if total_val is not None:
                    is_qty = False
                    for rel_name in ['TblEnquiryheaderindetails', 'enquirydetails', 'orderdetails']:
                        if hasattr(fresh_instance, rel_name):
                            is_qty = True
                            break
                    
                    if is_qty:
                        data['total_value'] = f"{total_val:,.0f} units"
                    else:
                        currency = ""
                        for curr_attr in ['q_currency_code', 'currency_code', 'so_cus_currency']:
                            if hasattr(fresh_instance, curr_attr):
                                curr_val = getattr(fresh_instance, curr_attr)
                                if curr_val:
                                    currency = f"{curr_val} "
                                    break
                        data['total_value'] = f"{currency}{total_val:,.2f}"

                service = NotificationService()
                service.publish_notification_event(event_type, data)
                logger.info(f"EventPublisher: Published {event_type} event for {app_label}.{model_name} PK {model_pk}")
            except Exception as e:
                logger.error(f"EventPublisher: Failed to publish event {event_type} for PK {model_pk}: {str(e)}", exc_info=True)
                
        try:
            if transaction.get_connection().in_atomic_block:
                transaction.on_commit(publish_task)
            else:
                publish_task()
        except Exception:
            publish_task()
