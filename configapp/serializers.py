from rest_framework import serializers
from decimal import Decimal
from .models import *

class TblMasterUomSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblMasterUom
        fields = '__all__'

def represent_user(user_instance):
    if not user_instance:
        return None
    if hasattr(user_instance, 'id') and hasattr(user_instance, 'username'):
        u = user_instance
    else:
        try:
            val_str = str(user_instance).split('.')[0].strip()
            if val_str.isdigit():
                from django.contrib.auth import get_user_model
                User = get_user_model()
                u = User.objects.get(id=int(val_str))
            else:
                return None
        except Exception:
            return {"id": int(val_str)} if ('val_str' in locals() and val_str.isdigit()) else None

    display_name = getattr(u, 'display_name', None)
    if not display_name:
        full = f"{getattr(u, 'first_name', '') or ''} {getattr(u, 'last_name', '') or ''}".strip()
        display_name = full if full else getattr(u, 'username', '')

    return {
        "id": u.id,
        "username": getattr(u, 'username', ''),
        "display_name": display_name,
        "first_name": getattr(u, 'first_name', '') or '',
        "last_name": getattr(u, 'last_name', '') or '',
        "email": getattr(u, 'email', None),
        "user_code": getattr(u, 'user_code', None),
        "designation": getattr(u, 'designation', None),
    }

def represent_users_by_csv(user_ids_str):
    if not user_ids_str:
        return []
    from django.contrib.auth import get_user_model
    User = get_user_model()
    ids = [x.strip() for x in str(user_ids_str).split(',') if x.strip() and x.strip().isdigit()]
    if not ids:
        return []
    users = {u.id: u for u in User.objects.filter(id__in=[int(x) for x in ids])}
    result = []
    for x in ids:
        uid = int(x)
        if uid in users:
            result.append(represent_user(users[uid]))
        else:
            result.append({"id": uid})
    return result

class TblSalesOrganizationSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblSalesOrganization
        fields = '__all__'

    def to_internal_value(self, data):
        if isinstance(data, dict):
            data = data.copy()
            for field in ['created_by', 'last_updated_by', 'deleted_by']:
                if field in data and isinstance(data[field], dict) and 'id' in data[field]:
                    data[field] = data[field]['id']
        return super().to_internal_value(data)

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        created_user = represent_user(instance.created_by)
        representation['created_by'] = created_user
        representation['created_user'] = created_user
        representation['last_updated_by'] = represent_user(instance.last_updated_by)
        representation['deleted_by'] = represent_user(instance.deleted_by)

        if instance.org_head_id:
            representation['org_head'] = represent_user(instance.org_head_id)
        else:
            representation['org_head'] = None

        if instance.org_employee_ids:
            representation['org_employees'] = represent_users_by_csv(instance.org_employee_ids)
        else:
            representation['org_employees'] = []

        if instance.org_parent_id:
            try:
                parent = TblSalesOrganization.objects.filter(id=int(instance.org_parent_id)).first()
                representation['org_parent'] = {
                    "id": parent.id,
                    "org_code": parent.org_code,
                    "org_name": parent.org_name
                } if parent else None
            except Exception:
                representation['org_parent'] = None
        else:
            representation['org_parent'] = None

        return representation

class TblSalesTargetSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblSalesTarget
        fields = '__all__'

from mediaapp.serializers import MediaListSerializer

class TblMasterCompanycontactsSerializer(serializers.ModelSerializer):
    com_name = serializers.CharField(source='com.com_name', read_only=True)
    com_displayname = serializers.CharField(source='com.com_displayname', read_only=True)

    class Meta:
        model = TblMasterCompanycontacts
        fields = '__all__'

class TblMasterCompanybankSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblMasterCompanybank
        fields = '__all__'

class TblMasterCompanydetailsSerializer(serializers.ModelSerializer):
    company_documents_detail = MediaListSerializer(source='company_document', many=True, read_only=True)
    contacts = serializers.SerializerMethodField()
    banks = serializers.SerializerMethodField()

    class Meta:
        model = TblMasterCompanydetails
        fields = '__all__'

    def get_contacts(self, obj):
        qs = obj.tbl_master_companycontacts_com_id_set.exclude(deleted=True).order_by('id')
        return TblMasterCompanycontactsSerializer(qs, many=True).data

    def get_banks(self, obj):
        qs = obj.company_banks.exclude(deleted=True).order_by('id')
        return TblMasterCompanybankSerializer(qs, many=True).data

    def _save_contacts(self, company, raw_contacts, sync_existing=False):
        if not isinstance(raw_contacts, list):
            return
        existing_map = {
            c.id: c
            for c in TblMasterCompanycontacts.objects.filter(com=company).exclude(deleted=True)
        }
        keep_ids = set()
        for item in raw_contacts:
            if not isinstance(item, dict):
                continue
            first_name = str(item.get('first_name') or '').strip()
            last_name = str(item.get('last_name') or '').strip()
            email = str(item.get('email') or '').strip()
            phone = str(item.get('phone') or '').strip()
            mobile = str(item.get('mobile') or '').strip()
            if not any([first_name, last_name, email, phone, mobile]):
                continue

            fields = {
                'title': (item.get('title') or '').strip() or None,
                'first_name': first_name,
                'last_name': last_name,
                'job_title': (item.get('job_title') or '').strip() or None,
                'phone': phone or None,
                'fax': (item.get('fax') or '').strip() or None,
                'mobile': mobile or None,
                'email': email or None,
                'remarks': (item.get('remarks') or '').strip() or None,
                'deleted': False,
            }
            raw_id = item.get('id')
            is_new = bool(item.get('isNew'))
            obj_id = int(raw_id) if (not is_new and raw_id is not None and str(raw_id).isdigit()) else None
            if sync_existing and obj_id and obj_id in existing_map:
                c_obj = existing_map[obj_id]
                for k, v in fields.items():
                    setattr(c_obj, k, v)
                c_obj.save()
                keep_ids.add(c_obj.id)
            else:
                c_obj = TblMasterCompanycontacts.objects.create(com=company, **fields)
                keep_ids.add(c_obj.id)

        if sync_existing:
            for cid, c_obj in existing_map.items():
                if cid not in keep_ids:
                    c_obj.deleted = True
                    c_obj.save(update_fields=['deleted'])

    def _save_banks(self, company, raw_banks, sync_existing=False):
        if not isinstance(raw_banks, list):
            return
        existing_map = {
            b.id: b
            for b in TblMasterCompanybank.objects.filter(b_pid=company).exclude(deleted=True)
        }
        keep_ids = set()
        for item in raw_banks:
            if not isinstance(item, dict):
                continue
            b_name = str(item.get('b_name') or '').strip()
            address = str(item.get('address') or '').strip()
            b_account_no = str(item.get('b_account_no') or '').strip()
            swift = str(item.get('swift') or '').strip()
            blz = str(item.get('blz') or '').strip()
            bic = str(item.get('bic') or '').strip()
            iban = str(item.get('iban') or '').strip()
            if not any([b_name, address, b_account_no, swift, blz, bic, iban]):
                continue

            fields = {
                'b_name': b_name,
                'address': address,
                'b_account_no': b_account_no,
                'swift': swift or None,
                'blz': blz or None,
                'bic': bic or None,
                'iban': iban or None,
                'deleted': False,
            }
            raw_id = item.get('id')
            is_new = bool(item.get('isNew'))
            obj_id = int(raw_id) if (not is_new and raw_id is not None and str(raw_id).isdigit()) else None
            if sync_existing and obj_id and obj_id in existing_map:
                b_obj = existing_map[obj_id]
                for k, v in fields.items():
                    setattr(b_obj, k, v)
                b_obj.save()
                keep_ids.add(b_obj.id)
            else:
                b_obj = TblMasterCompanybank.objects.create(b_pid=company, **fields)
                keep_ids.add(b_obj.id)

        if sync_existing:
            for bid, b_obj in existing_map.items():
                if bid not in keep_ids:
                    b_obj.deleted = True
                    b_obj.save(update_fields=['deleted'])

    def create(self, validated_data):
        company = super().create(validated_data)
        self._save_contacts(company, self.initial_data.get('contacts'), sync_existing=False)
        self._save_banks(company, self.initial_data.get('banks'), sync_existing=False)
        return company

    def update(self, instance, validated_data):
        company = super().update(instance, validated_data)
        if 'contacts' in self.initial_data:
            self._save_contacts(company, self.initial_data.get('contacts'), sync_existing=True)
        if 'banks' in self.initial_data:
            self._save_banks(company, self.initial_data.get('banks'), sync_existing=True)
        return company

class TblMasterCommSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblMasterComm
        fields = '__all__'

class TblProductCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = TblProductCategory
        fields = '__all__'

class TblProductgroupSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblProductgroup
        fields = '__all__'

class TblProductMasterSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblProductMaster
        fields = '__all__'

class TblPaymentTermsSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblPaymentTerms
        fields = '__all__'

def represent_product(product_instance):
    if not product_instance:
        return None
    if hasattr(product_instance, 'id') and hasattr(product_instance, 'p_name'):
        prod = product_instance
    else:
        try:
            prod_id_val = int(str(product_instance).strip())
            prod = TblProductMaster.objects.select_related('p_category_id', 'p_subcategory_id', 'p_uom').filter(id=prod_id_val).first()
        except Exception:
            return None
    if not prod:
        return None

    cat = getattr(prod, 'p_category_id', None)
    subcat = getattr(prod, 'p_subcategory_id', None)
    uom = getattr(prod, 'p_uom', None)
    cat_name = getattr(cat, 'cat_name', None) if cat else None
    p_desc = getattr(prod, 'p_description', None)
    p_name = getattr(prod, 'p_name', None)
    p_code = getattr(prod, 'p_code', None)
    p_art = getattr(prod, 'p_article_no', None)

    return {
        "id": prod.id,
        "p_code": p_code,
        "p_name": p_name,
        "product_name": p_name,
        "p_article_no": p_art,
        "p_short_name": getattr(prod, 'p_short_name', None),
        "p_description": p_desc,
        "description": p_desc,
        "Description": p_desc,
        "category": cat_name,
        "Category": cat_name,
        "category_name": cat_name,
        "category_id": getattr(cat, 'id', None) if cat else None,
        "p_category_id": {
            "id": getattr(cat, 'id', None),
            "cat_name": cat_name,
            "cat_code": getattr(cat, 'cat_code', None),
            "cat_description": getattr(cat, 'cat_description', None),
        } if cat else None,
        "p_subcategory_id": {
            "id": getattr(subcat, 'id', None),
            "pg_name": getattr(subcat, 'pg_name', None),
            "pg_code": getattr(subcat, 'pg_code', None),
        } if subcat else None,
        "p_uom": {
            "id": getattr(uom, 'id', None),
            "uom_name": getattr(uom, 'uom_name', '') if uom else ''
        } if uom else None,
    }


def represent_uom(uom_val):
    if not uom_val:
        return None
    uom_obj = None
    if hasattr(uom_val, 'id') and hasattr(uom_val, 'uom_name'):
        uom_obj = uom_val
    else:
        try:
            val_str = str(uom_val).strip()
            if val_str.isdigit():
                uom_obj = TblMasterUom.objects.filter(id=int(val_str)).first()
            else:
                uom_obj = TblMasterUom.objects.filter(uom_name__iexact=val_str).first()
        except Exception:
            uom_obj = None
    if uom_obj:
        return {
            "id": uom_obj.id,
            "uom_name": uom_obj.uom_name,
            "uom_code": getattr(uom_obj, 'uom_code', None),
        }
    return {
        "id": None,
        "uom_name": str(uom_val)
    }


def _process_store_detail_item(detail_dict, store_instance):
    if not isinstance(detail_dict, dict):
        return None
    data = detail_dict.copy()

    # Resolve product
    itemcode = data.pop('sd_itemcode', None) or data.pop('product_id', None) or data.pop('product', None)
    if isinstance(itemcode, dict):
        itemcode = itemcode.get('id')
    prod_obj = None
    if itemcode:
        try:
            prod_obj = TblProductMaster.objects.filter(id=int(itemcode)).first()
        except (ValueError, TypeError):
            pass

    desc = data.get('sd_item_description') or data.get('description') or (getattr(prod_obj, 'p_name', '') if prod_obj else '')
    uom = data.get('sd_uom') or data.get('uom') or (getattr(getattr(prod_obj, 'p_uom', None), 'uom_name', '') if prod_obj else '')

    opening_stock = data.get('sd_opening_stock') if data.get('sd_opening_stock') is not None else data.get('opening_stock', 0)
    opening_rate = data.get('sd_opening_rate') if data.get('sd_opening_rate') is not None else data.get('opening_rate', 0)

    current_stock = data.get('sd_current_stock') if data.get('sd_current_stock') is not None else data.get('current_stock')
    if current_stock is None or current_stock == '':
        current_stock = opening_stock

    closing_stock = data.get('sd_closing_stock') if data.get('sd_closing_stock') is not None else data.get('closing_stock')
    if closing_stock is None or closing_stock == '':
        closing_stock = current_stock

    return {
        'sd_sm_id': store_instance,
        'sd_itemcode': prod_obj,
        'sd_item_description': str(desc or ''),
        'sd_uom': str(uom or 'Nos'),
        'sd_opening_stock': Decimal(str(opening_stock or 0.0)),
        'sd_opening_rate': Decimal(str(opening_rate or 0.0)),
        'sd_current_stock': Decimal(str(current_stock or 0.0)),
        'sd_closing_stock': Decimal(str(closing_stock or 0.0)),
    }


class TblStoredetailsSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblStoredetails
        fields = '__all__'

    def to_internal_value(self, data):
        if isinstance(data, dict):
            data = data.copy()
            for field in ['sd_sm_id', 'sd_itemcode']:
                if field in data and isinstance(data[field], dict) and 'id' in data[field]:
                    data[field] = data[field]['id']

            # Map clean frontend aliases to sd_* model fields
            if 'product_id' in data and 'sd_itemcode' not in data:
                data['sd_itemcode'] = data['product_id']
            elif 'product' in data and 'sd_itemcode' not in data:
                p = data['product']
                data['sd_itemcode'] = p.get('id') if isinstance(p, dict) else p

            if 'store_id' in data and 'sd_sm_id' not in data:
                data['sd_sm_id'] = data['store_id']
            elif 'store' in data and 'sd_sm_id' not in data:
                s = data['store']
                data['sd_sm_id'] = s.get('id') if isinstance(s, dict) else s

            if 'opening_stock' in data and 'sd_opening_stock' not in data:
                data['sd_opening_stock'] = data['opening_stock']
            if 'opening_rate' in data and 'sd_opening_rate' not in data:
                data['sd_opening_rate'] = data['opening_rate']
            if 'current_stock' in data and 'sd_current_stock' not in data:
                data['sd_current_stock'] = data['current_stock']
            if 'closing_stock' in data and 'sd_closing_stock' not in data:
                data['sd_closing_stock'] = data['closing_stock']
            if 'item_description' in data and 'sd_item_description' not in data:
                data['sd_item_description'] = data['item_description']
            if 'uom' in data and 'sd_uom' not in data:
                data['sd_uom'] = data['uom']

            # Auto-default current_stock and closing_stock
            opening_stock = data.get('sd_opening_stock')
            current_stock = data.get('sd_current_stock')
            closing_stock = data.get('sd_closing_stock')

            if current_stock is None or current_stock == '':
                if opening_stock is not None and opening_stock != '':
                    data['sd_current_stock'] = opening_stock
                else:
                    data['sd_current_stock'] = '0.000'

            if closing_stock is None or closing_stock == '':
                if data.get('sd_current_stock') is not None:
                    data['sd_closing_stock'] = data['sd_current_stock']
                elif opening_stock is not None and opening_stock != '':
                    data['sd_closing_stock'] = opening_stock
                else:
                    data['sd_closing_stock'] = '0.000'

        return super().to_internal_value(data)

    def create(self, validated_data):
        if validated_data.get('sd_current_stock') is None:
            validated_data['sd_current_stock'] = validated_data.get('sd_opening_stock') or Decimal('0.000')
        if validated_data.get('sd_closing_stock') is None:
            validated_data['sd_closing_stock'] = validated_data.get('sd_current_stock') or Decimal('0.000')
        return super().create(validated_data)

    def update(self, instance, validated_data):
        if 'sd_current_stock' in validated_data and 'sd_closing_stock' not in validated_data:
            validated_data['sd_closing_stock'] = validated_data['sd_current_stock']
        return super().update(instance, validated_data)

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        
        # Product FK details
        if instance.sd_itemcode:
            prod_rep = represent_product(instance.sd_itemcode)
            representation['sd_itemcode'] = prod_rep
            representation['sd_itemcode_id'] = instance.sd_itemcode_id
            representation['product'] = prod_rep
            representation['product_id'] = instance.sd_itemcode_id
            representation['product_name'] = prod_rep.get('p_name') if prod_rep else None
            representation['product_code'] = prod_rep.get('p_code') if prod_rep else None
            representation['description'] = prod_rep.get('p_description') if prod_rep else None
            representation['category'] = prod_rep.get('category') if prod_rep else None
        else:
            representation['sd_itemcode_id'] = None
            representation['product'] = None
            representation['product_id'] = None
            representation['product_name'] = None
            representation['product_code'] = None

        # UOM details
        if instance.sd_uom:
            representation['uom_details'] = represent_uom(instance.sd_uom)

        # Store Master FK details
        if instance.sd_sm_id:
            sm = instance.sd_sm_id
            representation['sd_sm_id'] = {
                "id": sm.id,
                "sm_code": sm.sm_code,
                "sm_name": sm.sm_name
            }
            representation['sd_sm_id_id'] = instance.sd_sm_id_id
        else:
            representation['sd_sm_id_id'] = None

        # Format stock numbers consistently and provide aliases
        curr_stock = instance.sd_current_stock
        if curr_stock is None:
            curr_stock = instance.sd_opening_stock or Decimal('0.000')
        closing_stock = instance.sd_closing_stock
        if closing_stock is None:
            closing_stock = curr_stock

        representation['sd_current_stock'] = f"{Decimal(str(curr_stock)):.3f}"
        representation['sd_closing_stock'] = f"{Decimal(str(closing_stock)):.3f}"
        representation['current_stock'] = representation['sd_current_stock']
        representation['closing_stock'] = representation['sd_closing_stock']
        representation['opening_stock'] = f"{Decimal(str(instance.sd_opening_stock or 0.0)):.3f}"
        representation['opening_rate'] = f"{Decimal(str(instance.sd_opening_rate or 0.0)):.3f}"

        return representation


class TblStoremasterSerializer(serializers.ModelSerializer):
    SD_SM_IDinTblStoredetails = TblStoredetailsSerializer(many=True, required=False)

    class Meta:
        model = TblStoremaster
        fields = '__all__'

    def to_internal_value(self, data):
        if isinstance(data, dict):
            data = data.copy()
            for field in ['sm_store_user', 'sm_entered_by', 'sm_updated_by']:
                if field in data and isinstance(data[field], dict) and 'id' in data[field]:
                    data[field] = data[field]['id']
        return super().to_internal_value(data)

    def create(self, validated_data):
        details_data = validated_data.pop('SD_SM_IDinTblStoredetails', None)
        if details_data is None and hasattr(self, 'initial_data'):
            details_data = self.initial_data.get('store_details') or self.initial_data.get('storedetails') or self.initial_data.get('SD_SM_IDinTblStoredetails')
        
        instance = TblStoremaster.objects.create(**validated_data)
        if details_data:
            if isinstance(details_data, dict):
                details_data = [details_data]
            for detail in details_data:
                cleaned = _process_store_detail_item(detail, instance)
                if cleaned:
                    TblStoredetails.objects.create(**cleaned)
        return instance

    def update(self, instance, validated_data):
        details_data = validated_data.pop('SD_SM_IDinTblStoredetails', None)
        if details_data is None and hasattr(self, 'initial_data') and any(k in self.initial_data for k in ['store_details', 'storedetails', 'SD_SM_IDinTblStoredetails']):
            details_data = self.initial_data.get('store_details') or self.initial_data.get('storedetails') or self.initial_data.get('SD_SM_IDinTblStoredetails')
        
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()

        if details_data is not None:
            if isinstance(details_data, dict):
                details_data = [details_data]
            
            seen_ids = set()
            for detail in details_data:
                if not isinstance(detail, dict):
                    continue
                detail_id = detail.get('id')
                cleaned = _process_store_detail_item(detail, instance)
                if not cleaned:
                    continue

                if detail_id:
                    existing = instance.SD_SM_IDinTblStoredetails.filter(id=detail_id).first()
                    if existing:
                        seen_ids.add(existing.id)
                        for k, v in cleaned.items():
                            setattr(existing, k, v)
                        existing.save()
                        continue

                new_sd = TblStoredetails.objects.create(**cleaned)
                seen_ids.add(new_sd.id)

            instance.SD_SM_IDinTblStoredetails.exclude(id__in=seen_ids).delete()

        return instance

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        
        # 1. sm_store_user FK details
        store_user_rep = represent_user(instance.sm_store_user)
        representation['sm_store_user'] = store_user_rep
        representation['sm_store_user_id'] = getattr(instance, 'sm_store_user_id', None)
        representation['store_user'] = store_user_rep
        representation['store_user_name'] = store_user_rep.get('display_name') or store_user_rep.get('username') if store_user_rep else None

        # 2. sm_entered_by FK details
        entered_by_rep = represent_user(instance.sm_entered_by)
        representation['sm_entered_by'] = entered_by_rep
        representation['sm_entered_by_id'] = getattr(instance, 'sm_entered_by_id', None)
        representation['entered_by_name'] = entered_by_rep.get('display_name') or entered_by_rep.get('username') if entered_by_rep else None

        # 3. sm_updated_by FK details
        updated_by_rep = represent_user(instance.sm_updated_by)
        representation['sm_updated_by'] = updated_by_rep
        representation['sm_updated_by_id'] = getattr(instance, 'sm_updated_by_id', None)
        representation['updated_by_name'] = updated_by_rep.get('display_name') or updated_by_rep.get('username') if updated_by_rep else None

        # 4. sm_company_key details
        if instance.sm_company_key:
            try:
                com = TblMasterCompanydetails.objects.filter(id=int(instance.sm_company_key)).first()
                if com:
                    company_rep = {
                        "id": com.id,
                        "com_code": getattr(com, 'com_code', None),
                        "com_name": getattr(com, 'com_name', None),
                        "com_displayname": getattr(com, 'com_displayname', None),
                    }
                    representation['company_details'] = company_rep
                    representation['company_name'] = getattr(com, 'com_name', None)
                else:
                    representation['company_details'] = None
                    representation['company_name'] = None
            except Exception:
                representation['company_details'] = None
                representation['company_name'] = None
        else:
            representation['company_details'] = None
            representation['company_name'] = None
        representation['sm_company_key_id'] = instance.sm_company_key

        # 5. Store details section
        details = representation.get('SD_SM_IDinTblStoredetails')
        if details is None:
            try:
                details_qs = instance.SD_SM_IDinTblStoredetails.all()
                details = TblStoredetailsSerializer(details_qs, many=True).data
                representation['SD_SM_IDinTblStoredetails'] = details
            except Exception:
                details = []
                representation['SD_SM_IDinTblStoredetails'] = []
        
        representation['store_details'] = details
        representation['storedetails'] = details
        representation['details'] = details

        return representation

class TblProductcatalogMasterSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblProductcatalogMaster
        fields = '__all__'

class TblProductcatalogSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblProductcatalog
        fields = '__all__'

#================================== Additional Serializers with depth=1 ==================================#
class TblMasterUomAdditionalSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblMasterUom
        fields = '__all__'
        depth = 1

class TblSalesOrganizationAdditionalSerializer(TblSalesOrganizationSerializer):
    class Meta:
        model = TblSalesOrganization
        fields = '__all__'

class TblSalesTargetAdditionalSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblSalesTarget
        fields = '__all__'
        depth = 1

class TblMasterCompanydetailsAdditionalSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblMasterCompanydetails
        fields = '__all__'
        depth = 1

class TblMasterCompanycontactsAdditionalSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblMasterCompanycontacts
        fields = '__all__'
        depth = 1

class TblMasterCompanybankAdditionalSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblMasterCompanybank
        fields = '__all__'
        depth = 1

class TblMasterCommAdditionalSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblMasterComm
        fields = '__all__'
        depth = 1

class TblProductCategoryAdditionalSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblProductCategory
        fields = '__all__'
        depth = 1

class TblProductgroupAdditionalSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblProductgroup
        fields = '__all__'
        depth = 1

class TblProductMasterAdditionalSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblProductMaster
        fields = '__all__'
        depth = 1

class TblPaymentTermsAdditionalSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblPaymentTerms
        fields = '__all__'
        depth = 1

class TblStoremasterAdditionalSerializer(TblStoremasterSerializer):
    class Meta:
        model = TblStoremaster
        fields = '__all__'
        depth = 1

class TblStoredetailsAdditionalSerializer(TblStoredetailsSerializer):
    class Meta:
        model = TblStoredetails
        fields = '__all__'
        depth = 1

class TblProductcatalogMasterAdditionalSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblProductcatalogMaster
        fields = '__all__'
        depth = 1

class TblProductcatalogAdditionalSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblProductcatalog
        fields = '__all__'
        depth = 1


class TblStoremasterDropdownSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblStoremaster
        fields = [
            'id', 'sm_code', 'sm_name', 'sm_store_user', 'sm_country',
            'sm_state', 'sm_city', 'sm_zipcode', 'sm_addressline1', 'sm_addressline2'
        ]

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        user_rep = represent_user(instance.sm_store_user)
        representation['sm_store_user'] = user_rep
        representation['sm_store_user_id'] = getattr(instance, 'sm_store_user_id', None)
        representation['store_user_name'] = user_rep.get('display_name') or user_rep.get('username') if user_rep else None
        return representation

class TblPrintTemplateSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblPrintTemplate
        fields = '__all__'

class TblPrintTemplateAdditionalSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblPrintTemplate
        fields = '__all__'
        depth = 1

class TblForwarderTrackContainerSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblForwarderTrackContainer
        fields = '__all__'

class TblForwarderTrackContainerAdditionalSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblForwarderTrackContainer
        fields = '__all__'
        depth = 1

class TblForwarderTrackContainerDropdownSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblForwarderTrackContainer
        fields = ['id', 'forwarder_code', 'forwarder_name', 'tracking_url', 'status']


#====================================Company CRM Serializers====================================#
from .models import TblCompanyNotes, TblCompanyActivities, TblCompanyHistory, TblCompanyMail


class TblCompanyNotesSerializer(serializers.ModelSerializer):
    created_by_name = serializers.SerializerMethodField()
    contact_name = serializers.SerializerMethodField()
    company_name = serializers.SerializerMethodField()

    class Meta:
        model = TblCompanyNotes
        fields = [
            'id', 'com', 'company_name', 'contact', 'contact_name',
            'subject', 'note_text', 'note_type', 'is_pinned', 'attachment',
            'created_by', 'created_by_name', 'created_date',
            'last_updated_by', 'last_updated_date', 'deleted'
        ]
        read_only_fields = ['id', 'created_date', 'last_updated_date', 'created_by', 'last_updated_by']

    def get_created_by_name(self, obj):
        if obj.created_by:
            return f"{obj.created_by.first_name or ''} {obj.created_by.last_name or ''}".strip() or obj.created_by.username
        return None

    def get_contact_name(self, obj):
        if obj.contact:
            return f"{obj.contact.first_name or ''} {obj.contact.last_name or ''}".strip()
        return None

    def get_company_name(self, obj):
        return obj.com.com_name if obj.com else None


class TblCompanyActivitiesSerializer(serializers.ModelSerializer):
    created_by_name = serializers.SerializerMethodField()
    assigned_to_name = serializers.SerializerMethodField()
    contact_name = serializers.SerializerMethodField()
    company_name = serializers.SerializerMethodField()

    class Meta:
        model = TblCompanyActivities
        fields = [
            'id', 'com', 'company_name', 'contact', 'contact_name',
            'title', 'description', 'activity_type', 'status', 'priority',
            'due_date', 'due_time', 'completed_date',
            'assigned_to', 'assigned_to_name', 'reminder_datetime',
            'created_by', 'created_by_name', 'created_date',
            'last_updated_by', 'last_updated_date', 'deleted'
        ]
        read_only_fields = ['id', 'created_date', 'last_updated_date', 'created_by', 'last_updated_by']

    def get_created_by_name(self, obj):
        if obj.created_by:
            return f"{obj.created_by.first_name or ''} {obj.created_by.last_name or ''}".strip() or obj.created_by.username
        return None

    def get_assigned_to_name(self, obj):
        if obj.assigned_to:
            return f"{obj.assigned_to.first_name or ''} {obj.assigned_to.last_name or ''}".strip() or obj.assigned_to.username
        return None

    def get_contact_name(self, obj):
        if obj.contact:
            return f"{obj.contact.first_name or ''} {obj.contact.last_name or ''}".strip()
        return None

    def get_company_name(self, obj):
        return obj.com.com_name if obj.com else None


class TblCompanyHistorySerializer(serializers.ModelSerializer):
    created_by_name = serializers.SerializerMethodField()
    company_name = serializers.SerializerMethodField()

    class Meta:
        model = TblCompanyHistory
        fields = [
            'id', 'com', 'company_name', 'event_type', 'event_summary',
            'event_details', 'related_model_name', 'related_object_id',
            'created_by', 'created_by_name', 'created_date'
        ]
        read_only_fields = ['id', 'created_date']

    def get_created_by_name(self, obj):
        if obj.created_by:
            return f"{obj.created_by.first_name or ''} {obj.created_by.last_name or ''}".strip() or obj.created_by.username
        return "System"

    def get_company_name(self, obj):
        return obj.com.com_name if obj.com else None


class TblCompanyMailSerializer(serializers.ModelSerializer):
    created_by_name = serializers.SerializerMethodField()
    contact_name = serializers.SerializerMethodField()
    company_name = serializers.SerializerMethodField()

    class Meta:
        model = TblCompanyMail
        fields = [
            'id', 'com', 'company_name', 'contact', 'contact_name',
            'sender_email', 'recipient_email', 'cc_email', 'bcc_email',
            'subject', 'body_html', 'body_text', 'direction', 'status',
            'sent_date', 'attachments', 'message_id',
            'created_by', 'created_by_name', 'created_date',
            'last_updated_by', 'last_updated_date', 'deleted'
        ]
        read_only_fields = ['id', 'created_date', 'last_updated_date', 'created_by', 'last_updated_by']

    def get_created_by_name(self, obj):
        if obj.created_by:
            return f"{obj.created_by.first_name or ''} {obj.created_by.last_name or ''}".strip() or obj.created_by.username
        return None

    def get_contact_name(self, obj):
        if obj.contact:
            return f"{obj.contact.first_name or ''} {obj.contact.last_name or ''}".strip()
        return None

    def get_company_name(self, obj):
        return obj.com.com_name if obj.com else None


class CompanyMailSendSerializer(serializers.Serializer):
    company_id = serializers.IntegerField(required=True, help_text="Target Company ID (COM_ID)")
    contact_id = serializers.IntegerField(required=False, allow_null=True, help_text="Optional Target Contact ID")
    recipient_email = serializers.EmailField(required=True, help_text="Recipient Email Address")
    cc_email = serializers.CharField(required=False, allow_blank=True, help_text="Comma-separated CC Email Addresses")
    bcc_email = serializers.CharField(required=False, allow_blank=True, help_text="Comma-separated BCC Email Addresses")
    subject = serializers.CharField(required=True, max_length=500, help_text="Email Subject Line")
    body_html = serializers.CharField(required=True, help_text="HTML Email Content")
    attachments = serializers.ListField(
        child=serializers.CharField(),
        required=False,
        default=list,
        help_text="List of attachment file paths or URLs"
    )


