from django.db import models
from django.conf import settings

# Create your models here.
#============================Mail system===============================================#

class TblMailinbox(models.Model):
    mi_id = models.DecimalField(db_column='MI_ID', max_digits=18, decimal_places=0)
    mi_uid = models.TextField(db_column='MI_UID', null=True, blank=True)
    mi_subject = models.TextField(db_column='MI_Subject', null=True, blank=True)
    mi_message = models.TextField(db_column='MI_Message', null=True, blank=True)
    mi_address = models.TextField(db_column='MI_Address', null=True, blank=True)
    mi_name = models.TextField(db_column='MI_Name', null=True, blank=True)
    mi_date = models.DateTimeField(db_column='MI_Date', null=True, blank=True)
    mi_read_status = models.IntegerField(db_column='MI_ReadStatus')
    mi_user_id = models.DecimalField(db_column='MI_UserId', max_digits=18, decimal_places=0)
    created_by = models.DecimalField(db_column='CREATED_BY', max_digits=18, decimal_places=0, null=True, blank=True)
    created_date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
    last_updated_by = models.DecimalField(db_column='LAST_UPDATED_BY', max_digits=18, decimal_places=0, null=True, blank=True)
    last_updated_date = models.DateTimeField(db_column='LAST_UPDATED_DATE', null=True, blank=True)
    deleted_by = models.DecimalField(db_column='DELETED_BY', max_digits=18, decimal_places=0, null=True, blank=True)
    deleted_date = models.DateTimeField(db_column='DELETED_DATE', null=True, blank=True)
    deleted = models.BooleanField(default=False, db_column='DELETED', null=True, blank=True)
    com_key = models.DecimalField(db_column='COM_KEY', max_digits=18, decimal_places=0)
    mi_attachment = models.BooleanField(db_column='MI_Attachment', null=True, blank=True)
    mi_cc = models.TextField(db_column='MI_cc', null=True, blank=True)
    mi_to = models.TextField(db_column='MI_To', null=True, blank=True)
    class Meta:
        db_table = 'Tbl_MailInbox'
        verbose_name = 'TblMailinbox'
        verbose_name_plural = 'TblMailinboxs'

    def __str__(self):
        return str(self.id)

class TblMailsent(models.Model):
    mst_id = models.DecimalField(db_column='MST_ID', max_digits=18, decimal_places=0)
    mst_subject = models.TextField(db_column='MST_Subject', null=True, blank=True)
    mst_message = models.TextField(db_column='MST_Message', null=True, blank=True)
    mst_cc = models.TextField(db_column='MST_cc', null=True, blank=True)
    mst_to = models.TextField(db_column='MST_To', null=True, blank=True)
    mst_attachment = models.BooleanField(db_column='MST_Attachment', null=True, blank=True)
    mst_date = models.DateTimeField(db_column='MST_Date', null=True, blank=True)
    mst_user_id = models.DecimalField(db_column='MST_UserId', max_digits=18, decimal_places=0)
    created_by = models.DecimalField(db_column='CREATED_BY', max_digits=18, decimal_places=0, null=True, blank=True)
    created_date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
    last_updated_by = models.DecimalField(db_column='LAST_UPDATED_BY', max_digits=18, decimal_places=0, null=True, blank=True)
    last_updated_date = models.DateTimeField(db_column='LAST_UPDATED_DATE', null=True, blank=True)
    deleted_by = models.DecimalField(db_column='DELETED_BY', max_digits=18, decimal_places=0, null=True, blank=True)
    deleted_date = models.DateTimeField(db_column='DELETED_DATE', null=True, blank=True)
    deleted = models.BooleanField(default=False, db_column='DELETED', null=True, blank=True)
    com_key = models.DecimalField(db_column='COM_KEY', max_digits=18, decimal_places=0)
    class Meta:
        db_table = 'Tbl_MailSent'
        verbose_name = 'TblMailsent'
        verbose_name_plural = 'TblMailsents'

    def __str__(self):
        return str(self.id)

class TblMailsentattachment(models.Model):
    msta_id = models.DecimalField(db_column='MSTA_ID', max_digits=18, decimal_places=0)
    mst_id = models.DecimalField(db_column='MST_ID', max_digits=18, decimal_places=0)
    msta_path = models.TextField(db_column='MSTA_Path', null=True, blank=True)
    msta_user_id = models.DecimalField(db_column='MSTA_UserId', max_digits=18, decimal_places=0)
    created_by = models.DecimalField(db_column='CREATED_BY', max_digits=18, decimal_places=0, null=True, blank=True)
    created_date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
    last_updated_by = models.DecimalField(db_column='LAST_UPDATED_BY', max_digits=18, decimal_places=0, null=True, blank=True)
    last_updated_date = models.DateTimeField(db_column='LAST_UPDATED_DATE', null=True, blank=True)
    deleted_by = models.DecimalField(db_column='DELETED_BY', max_digits=18, decimal_places=0, null=True, blank=True)
    deleted_date = models.DateTimeField(db_column='DELETED_DATE', null=True, blank=True)
    deleted = models.BooleanField(default=False, db_column='DELETED', null=True, blank=True)
    com_key = models.DecimalField(db_column='COM_KEY', max_digits=18, decimal_places=0)
    class Meta:
        db_table = 'Tbl_MailSentAttachment'
        verbose_name = 'TblMailsentattachment'
        verbose_name_plural = 'TblMailsentattachments'

    def __str__(self):
        return str(self.id)

class TblMailsettings(models.Model):
    email_settings_id = models.DecimalField(db_column='EMAIL_SETTINGS_ID', max_digits=18, decimal_places=0)
    smtp_server = models.TextField(db_column='SMTP_SERVER', null=True, blank=True)
    smtp_port = models.IntegerField(db_column='SMTP_PORT', null=True, blank=True)
    smtp_user = models.TextField(db_column='SMTP_USER', null=True, blank=True)
    smtp_pass = models.TextField(db_column='SMTP_PASS', null=True, blank=True)
    ssl_required = models.BooleanField(db_column='SSL_REQUIRED', null=True, blank=True)
    pop3_server = models.TextField(db_column='POP3_SERVER', null=True, blank=True)
    pop3_port = models.IntegerField(db_column='POP3_PORT', null=True, blank=True)
    pop3_user = models.TextField(db_column='POP3_USER', null=True, blank=True)
    pop3_pass = models.TextField(db_column='POP3_PASS', null=True, blank=True)
    com_key = models.DecimalField(db_column='COM_KEY', max_digits=18, decimal_places=0)
    max_size = models.IntegerField(db_column='MAX_SIZE', null=True, blank=True)
    check_interval = models.IntegerField(db_column='CHECK_INTERVAL', null=True, blank=True)
    class Meta:
        db_table = 'Tbl_MailSettings'
        verbose_name = 'TblMailsettings'
        verbose_name_plural = 'TblMailsettingss'

    def __str__(self):
        return str(self.id)

class TblMailattachment(models.Model):
    ma_id = models.DecimalField(db_column='MA_ID', max_digits=18, decimal_places=0)
    mi_id = models.DecimalField(db_column='MI_ID', max_digits=18, decimal_places=0)
    ma_path = models.TextField(db_column='MA_Path', null=True, blank=True)
    ma_user_id = models.DecimalField(db_column='MA_UserId', max_digits=18, decimal_places=0)
    created_by = models.DecimalField(db_column='CREATED_BY', max_digits=18, decimal_places=0, null=True, blank=True)
    created_date = models.DateTimeField(db_column='CREATED_DATE', null=True, blank=True)
    last_updated_by = models.DecimalField(db_column='LAST_UPDATED_BY', max_digits=18, decimal_places=0, null=True, blank=True)
    last_updated_date = models.DateTimeField(db_column='LAST_UPDATED_DATE', null=True, blank=True)
    deleted_by = models.DecimalField(db_column='DELETED_BY', max_digits=18, decimal_places=0, null=True, blank=True)
    deleted_date = models.DateTimeField(db_column='DELETED_DATE', null=True, blank=True)
    deleted = models.BooleanField(default=False, db_column='DELETED', null=True, blank=True)
    com_key = models.DecimalField(db_column='COM_KEY', max_digits=18, decimal_places=0)
    class Meta:
        db_table = 'Tbl_MailAttachment'
        verbose_name = 'TblMailattachment'
        verbose_name_plural = 'TblMailattachments'

    def __str__(self):
        return str(self.id)


#============================New Mail Module Models====================================#

class EmailConfiguration(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, db_column='user_id', related_name='email_configurations', null=True, blank=True)
    email_address = models.EmailField(max_length=255)
    display_name = models.CharField(max_length=255, null=True, blank=True)
    incoming_server = models.CharField(max_length=255)
    incoming_port = models.IntegerField(default=993)
    outgoing_server = models.CharField(max_length=255)
    outgoing_port = models.IntegerField(default=465)
    username = models.CharField(max_length=255)
    encrypted_password = models.TextField()
    use_ssl = models.BooleanField(default=True)
    use_tls = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'email_configurations'
        verbose_name = 'EmailConfiguration'
        verbose_name_plural = 'EmailConfigurations'

    def __str__(self):
        return self.email_address

class MailFolder(models.Model):
    FOLDER_TYPES = (
        ('Inbox', 'Inbox'),
        ('Sent', 'Sent'),
        ('Draft', 'Draft'),
        ('Spam', 'Spam'),
        ('Trash', 'Trash'),
        ('Custom', 'Custom'),
    )
    tenant_id = models.BigIntegerField(db_index=True, null=True, blank=True)
    folder_name = models.CharField(max_length=255)
    folder_type = models.CharField(max_length=50, choices=FOLDER_TYPES, default='Custom')
    is_system_folder = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'mail_folders'
        verbose_name = 'MailFolder'
        verbose_name_plural = 'MailFolders'
        unique_together = ('tenant_id', 'folder_name')

    def __str__(self):
        return f"{self.folder_name} ({self.folder_type})"

class EmailMessage(models.Model):
    tenant_id = models.BigIntegerField(db_index=True, null=True, blank=True)
    email_configuration = models.ForeignKey(EmailConfiguration, on_delete=models.CASCADE, related_name='messages')
    message_id = models.CharField(max_length=255, null=True, blank=True, db_index=True)
    folder = models.ForeignKey(MailFolder, on_delete=models.CASCADE, related_name='messages')
    from_email = models.CharField(max_length=255)
    to_email = models.TextField() # comma-separated
    cc_email = models.TextField(null=True, blank=True)
    bcc_email = models.TextField(null=True, blank=True)
    subject = models.CharField(max_length=500, null=True, blank=True)
    body = models.TextField(null=True, blank=True)
    html_body = models.TextField(null=True, blank=True)
    is_read = models.BooleanField(default=False)
    is_starred = models.BooleanField(default=False)
    is_spam = models.BooleanField(default=False)
    is_deleted = models.BooleanField(default=False)
    received_date = models.DateTimeField(null=True, blank=True)
    sent_date = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'email_messages'
        verbose_name = 'EmailMessage'
        verbose_name_plural = 'EmailMessages'

    def __str__(self):
        return self.subject or "No Subject"

class EmailAttachment(models.Model):
    email_message = models.ForeignKey(EmailMessage, on_delete=models.CASCADE, related_name='attachments')
    file_name = models.CharField(max_length=255)
    file_path = models.FileField(upload_to='mail_attachments/')
    file_size = models.IntegerField()
    content_type = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'email_attachments'
        verbose_name = 'EmailAttachment'
        verbose_name_plural = 'EmailAttachments'

    def __str__(self):
        return self.file_name

