from rest_framework import serializers
from .models import *

class TblMailinboxSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblMailinbox
        fields = '__all__'

class TblMailsentSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblMailsent
        fields = '__all__'

class TblMailsentattachmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblMailsentattachment
        fields = '__all__'

class TblMailsettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblMailsettings
        fields = '__all__'

class TblMailattachmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblMailattachment
        fields = '__all__'


#============================New Mail Module Serializers===============================#

class EmailConfigurationSerializer(serializers.ModelSerializer):
    password = serializers.CharField(required=False, allow_blank=True)

    class Meta:
        model = EmailConfiguration
        fields = [
            'id', 'user', 'email_address', 'display_name',
            'incoming_server', 'incoming_port', 'outgoing_server', 'outgoing_port',
            'username', 'password', 'use_ssl', 'use_tls', 'is_active',
            'created_by', 'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'user', 'created_by', 'created_at', 'updated_at']

    def create(self, validated_data):
        password = validated_data.pop('password', '')
        from .services.crypto import encrypt_password
        validated_data['encrypted_password'] = encrypt_password(password)
        request = self.context.get('request')
        if request and request.user:
            validated_data['user'] = request.user
            validated_data['created_by'] = request.user
        return super().create(validated_data)

    def update(self, instance, validated_data):
        password = validated_data.pop('password', None)
        if password is not None:
            from .services.crypto import encrypt_password
            validated_data['encrypted_password'] = encrypt_password(password)
        return super().update(instance, validated_data)

    def to_representation(self, instance):
        ret = super().to_representation(instance)
        if instance.encrypted_password:
            from .services.crypto import decrypt_password
            ret['password'] = decrypt_password(instance.encrypted_password)
        else:
            ret['password'] = ''
        return ret

class MailFolderSerializer(serializers.ModelSerializer):
    class Meta:
        model = MailFolder
        fields = ['id', 'tenant_id', 'folder_name', 'folder_type', 'is_system_folder', 'created_at']
        read_only_fields = ['id', 'tenant_id', 'is_system_folder', 'created_at']

    def create(self, validated_data):
        request = self.context.get('request')
        if request and request.user:
            validated_data['tenant_id'] = request.user.com_key
        return super().create(validated_data)

class EmailAttachmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = EmailAttachment
        fields = ['id', 'email_message', 'file_name', 'file_path', 'file_size', 'content_type', 'created_at']
        read_only_fields = ['id', 'created_at']

class EmailMessageSerializer(serializers.ModelSerializer):
    attachments = EmailAttachmentSerializer(many=True, read_only=True)

    class Meta:
        model = EmailMessage
        fields = [
            'id', 'tenant_id', 'email_configuration', 'message_id', 'folder',
            'from_email', 'to_email', 'cc_email', 'bcc_email', 'subject',
            'body', 'html_body', 'is_read', 'is_starred', 'is_spam', 'is_deleted',
            'received_date', 'sent_date', 'created_at', 'attachments'
        ]
        read_only_fields = ['id', 'tenant_id', 'message_id', 'created_at']

class TestConnectionSerializer(serializers.Serializer):
    incoming_server = serializers.CharField()
    incoming_port = serializers.IntegerField(default=993)
    outgoing_server = serializers.CharField()
    outgoing_port = serializers.IntegerField(default=465)
    username = serializers.CharField()
    password = serializers.CharField(required=False, allow_blank=True, default='')
    use_ssl = serializers.BooleanField(default=True)
    use_tls = serializers.BooleanField(default=False)
    config_id = serializers.IntegerField(required=False, allow_null=True)

class SendEmailSerializer(serializers.Serializer):
    email_configuration_id = serializers.IntegerField()
    to_email = serializers.ListField(child=serializers.EmailField())
    cc_email = serializers.ListField(child=serializers.EmailField(), required=False, allow_empty=True)
    bcc_email = serializers.ListField(child=serializers.EmailField(), required=False, allow_empty=True)
    subject = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
    body = serializers.CharField(required=False, allow_blank=True, default="")
    html_body = serializers.CharField(required=False, allow_blank=True, default="")

