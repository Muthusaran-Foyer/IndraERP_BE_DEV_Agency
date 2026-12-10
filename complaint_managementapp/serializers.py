from rest_framework import serializers
from django.conf import settings
from django.contrib.auth import get_user_model
from .models import Complaint, ComplaintHistory
from mediaapp.serializers import MediaListSerializer
import re

User = get_user_model()


class ComplaintUserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ('id', 'username', 'first_name', 'last_name', 'email', 'display_name')


class ComplaintHistorySerializer(serializers.ModelSerializer):
    updated_by_name = serializers.CharField(source='updated_by.display_name', read_only=True, default='')

    class Meta:
        model = ComplaintHistory
        fields = ['id', 'complaint', 'old_status', 'new_status', 'comments', 'updated_by', 'updated_by_name', 'created_at']
        read_only_fields = ['id', 'created_at']


class ComplaintSerializer(serializers.ModelSerializer):
    history = ComplaintHistorySerializer(many=True, read_only=True)
    comments = serializers.CharField(write_only=True, required=False, allow_blank=True, default='')
    reporting_manager_detail = ComplaintUserSerializer(source='reporting_manager', read_only=True)
    ticket_responsible_person_detail = ComplaintUserSerializer(source='ticket_responsible_person', read_only=True)

    class Meta:
        model = Complaint
        fields = [
            'id', 'complaint_no', 'complaint_type', 'customer', 'supplier',
            'agency_order', 'agency_shipment', 'agency_schedule',
            'complaint_date', 'category', 'priority', 'status', 'subject', 'description',
            'supplier_reply', 'root_cause', 'corrective_action', 'closed_date', 'remarks',
            'reporting_manager', 'reporting_manager_detail',
            'ticket_responsible_person', 'ticket_responsible_person_detail',
            'created_by', 'updated_by', 'created_at', 'updated_at', 'is_active',
            'complaintattachment', 'history', 'comments'
        ]
        read_only_fields = ['id', 'complaint_no', 'created_by', 'updated_by', 'created_at', 'updated_at', 'is_active']

    def validate(self, data):
        # Retrieve values from incoming data or existing instance (for partial updates)
        agency_order = data.get('agency_order', self.instance.agency_order if self.instance else None)
        agency_shipment = data.get('agency_shipment', self.instance.agency_shipment if self.instance else None)
        agency_schedule = data.get('agency_schedule', self.instance.agency_schedule if self.instance else None)
        
        customer = data.get('customer', self.instance.customer if self.instance else None)
        supplier = data.get('supplier', self.instance.supplier if self.instance else None)

        # 1. Validate Agency Shipment & Order
        if agency_order and agency_shipment:
            if agency_shipment.s_order_code and agency_order.so_code and agency_shipment.s_order_code != agency_order.so_code:
                raise serializers.ValidationError({"agency_shipment": "The selected shipment does not belong to the selected order."})
            
            from agencyapp.models import TblShipmentDetails
            has_matching_details = TblShipmentDetails.objects.filter(
                sd_pid=agency_shipment.id,
                sd_order_detail_id__agen_trad_po_id=agency_order.id
            ).exists()
            if not has_matching_details:
                if not agency_shipment.s_order_code or not agency_order.so_code or agency_shipment.s_order_code != agency_order.so_code:
                    raise serializers.ValidationError({"agency_shipment": "The selected shipment does not belong to the selected order."})

        # 2. Validate Agency Schedule & Shipment
        if agency_shipment and agency_schedule:
            from agencyapp.models import TblShipmentDetails
            belongs = TblShipmentDetails.objects.filter(
                sd_pid=agency_shipment.id,
                sd_schedule_id=agency_schedule.id
            ).exists()
            if not belongs:
                raise serializers.ValidationError({"agency_schedule": "The selected schedule does not belong to the selected shipment."})

        # 3. Validate Agency Customer & Supplier match the Order
        if agency_order:
            if customer and agency_order.so_cutomer_id_id != customer.id:
                raise serializers.ValidationError({"customer": "The selected agency order does not belong to the selected customer."})
            if supplier and agency_order.so_supplier_id_id != supplier.id:
                raise serializers.ValidationError({"supplier": "The selected agency order does not belong to the selected supplier."})

        return data

    def create(self, validated_data):
        comments = validated_data.pop('comments', '')
        complaintattachment = validated_data.pop('complaintattachment', [])
        request = self.context.get('request')
        user = request.user if request else None
        
        instance = Complaint(**validated_data)
        if user:
            instance.created_by = user
            instance.updated_by = user
            instance._updated_by = user
        instance._comments = comments or "Complaint registered"
        instance.save()

        if complaintattachment:
            instance.complaintattachment.set(complaintattachment)
            
        return instance

    def update(self, instance, validated_data):
        comments = validated_data.pop('comments', '')
        complaintattachment = validated_data.pop('complaintattachment', None)
        request = self.context.get('request')
        user = request.user if request else None
        
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
            
        if user:
            instance.updated_by = user
            instance._updated_by = user
        instance._comments = comments or f"Status updated to {instance.status}"
        instance.save()
        
        if complaintattachment is not None:
            instance.complaintattachment.set(complaintattachment)
            
        return instance

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        
        # Nested Customer representation
        customer = instance.customer
        if customer:
            representation['customer'] = {
                'id': customer.id,
                'com_name': customer.com_name,
                'com_displayname': customer.com_displayname,
                'com_email': customer.com_email,
                'com_phone': customer.com_phone,
                'com_code': customer.com_code
            }
        else:
            representation['customer'] = None

        # Nested Supplier representation
        supplier = instance.supplier
        if supplier:
            representation['supplier'] = {
                'id': supplier.id,
                'com_name': supplier.com_name,
                'com_displayname': supplier.com_displayname,
                'com_email': supplier.com_email,
                'com_phone': supplier.com_phone,
                'com_code': supplier.com_code
            }
        else:
            representation['supplier'] = None

        # Nested complaintattachment representation
        representation['complaintattachment'] = MediaListSerializer(instance.complaintattachment.all(), many=True).data

        # Nested Agency Order representation
        agency_order = instance.agency_order
        if agency_order:
            representation['agency_order'] = {
                'id': agency_order.id,
                'so_code': agency_order.so_code,
                'so_order_date': agency_order.so_order_date
            }
        else:
            representation['agency_order'] = None

        # Nested Agency Shipment representation
        agency_shipment = instance.agency_shipment
        if agency_shipment:
            representation['agency_shipment'] = {
                'id': agency_shipment.id,
                's_code': agency_shipment.s_code,
                's_etd': agency_shipment.s_etd,
                's_eta': agency_shipment.s_eta
            }
        else:
            representation['agency_shipment'] = None

        # Nested Agency Schedule representation
        agency_schedule = instance.agency_schedule
        if agency_schedule:
            representation['agency_schedule'] = {
                'id': agency_schedule.id,
                'sh_code': agency_schedule.sh_code,
                'sh_date': agency_schedule.sh_date
            }
        else:
            representation['agency_schedule'] = None

        return representation
