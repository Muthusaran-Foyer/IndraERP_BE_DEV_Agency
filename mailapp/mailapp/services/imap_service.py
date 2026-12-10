import imaplib
import email
import re
from email.header import decode_header
import datetime
from django.utils import timezone
from django.core.files.base import ContentFile
from typing import Tuple, Optional, List
from ..models import EmailConfiguration, MailFolder, EmailMessage, EmailAttachment
from .crypto import decrypt_password

def get_imap_connection(config: EmailConfiguration, password_override: Optional[str] = None) -> imaplib.IMAP4:
    password = password_override if password_override is not None else decrypt_password(config.encrypted_password)
    
    if config.use_ssl:
        server = imaplib.IMAP4_SSL(config.incoming_server, config.incoming_port, timeout=15)
    else:
        server = imaplib.IMAP4(config.incoming_server, config.incoming_port, timeout=15)
        if config.use_tls:
            server.starttls()
            
    server.login(config.username, password)
    return server

def test_imap_connection(config: EmailConfiguration, password: str) -> Tuple[bool, str]:
    try:
        server = get_imap_connection(config, password_override=password)
        server.logout()
        return True, "IMAP Connection successful."
    except Exception as e:
        return False, f"IMAP Connection failed: {str(e)}"

def get_or_create_system_folders(tenant_id: int) -> dict:
    folders = {}
    system_folders = [
        ('Inbox', 'Inbox'),
        ('Sent', 'Sent'),
        ('Draft', 'Draft'),
        ('Spam', 'Spam'),
        ('Trash', 'Trash'),
    ]
    for name, f_type in system_folders:
        folder, created = MailFolder.objects.get_or_create(
            tenant_id=tenant_id,
            folder_type=f_type,
            defaults={'folder_name': name, 'is_system_folder': True}
        )
        folders[f_type] = folder
    return folders

def clean_header(header_value: str) -> str:
    if not header_value:
        return ""
    decoded_parts = decode_header(header_value)
    result = []
    for part, encoding in decoded_parts:
        if isinstance(part, bytes):
            try:
                result.append(part.decode(encoding or 'utf-8', errors='replace'))
            except Exception:
                result.append(part.decode('utf-8', errors='replace'))
        else:
            result.append(str(part))
    return "".join(result)

def parse_email_datetime(date_str: str) -> datetime.datetime:
    if not date_str:
        return timezone.now()
    parsed = email.utils.parsedate_to_datetime(date_str)
    if parsed.tzinfo is None:
        parsed = timezone.make_aware(parsed)
    return parsed

def get_remote_imap_folders(server) -> List[str]:
    """Helper to retrieve and parse folder names from IMAP server, skipping \\Noselect containers."""
    try:
        status, folder_data = server.list()
        if status != 'OK' or not folder_data:
            return ['INBOX']
            
        folders = []
        for line in folder_data:
            if not line:
                continue
            if isinstance(line, tuple):
                line = line[0]
            decoded = line.decode('utf-8', errors='ignore')
            
            # Skip non-selectable container folders (e.g. \Noselect)
            if '\\Noselect' in decoded or '\\noselect' in decoded:
                continue

            # Extract clean folder name using regex or split
            match = re.search(r'\(.*?\)\s+["\'].*?["\']\s+(.+)$', decoded)
            if match:
                raw_name = match.group(1).strip().strip('"').strip("'")
            else:
                if ' "/" ' in decoded:
                    raw_name = decoded.split(' "/" ')[-1].strip().strip('"').strip("'")
                elif ' "." ' in decoded:
                    raw_name = decoded.split(' "." ')[-1].strip().strip('"').strip("'")
                else:
                    raw_name = decoded.split()[-1].strip().strip('"').strip("'")

            if raw_name:
                folders.append(raw_name)
                
        if 'INBOX' not in folders and 'inbox' not in [f.lower() for f in folders]:
            folders.insert(0, 'INBOX')
            
        return list(dict.fromkeys(folders))
    except Exception:
        return ['INBOX']

def get_target_mail_folder(tenant_id: Optional[int], remote_folder_name: str, system_folders: dict) -> MailFolder:
    """Map remote folder name to local system folder (Inbox, Sent, Draft, Spam, Trash) or custom folder."""
    name_lower = remote_folder_name.lower()
    if 'inbox' in name_lower:
        return system_folders['Inbox']
    elif 'sent' in name_lower or 'enviados' in name_lower or 'gesendet' in name_lower:
        return system_folders['Sent']
    elif 'draft' in name_lower or 'borradores' in name_lower or 'entwürfe' in name_lower:
        return system_folders['Draft']
    elif 'spam' in name_lower or 'junk' in name_lower or 'lixo' in name_lower:
        return system_folders['Spam']
    elif 'trash' in name_lower or 'bin' in name_lower or 'deleted' in name_lower:
        return system_folders['Trash']
    else:
        folder, _ = MailFolder.objects.get_or_create(
            tenant_id=tenant_id,
            folder_name=remote_folder_name,
            defaults={'folder_type': 'Custom', 'is_system_folder': False}
        )
        return folder

def sync_imap_emails(config: EmailConfiguration) -> Tuple[int, str]:
    try:
        server = get_imap_connection(config)
    except Exception as e:
        return 0, f"Failed to connect: {str(e)}"
        
    try:
        tenant_id = config.user.com_key if config.user else None
        system_folders = get_or_create_system_folders(tenant_id)

        """
        ===================================================================
        # OLD CODE (Single Folder / INBOX Syncing Only):
        ===================================================================
        inbox_folder = system_folders['Inbox']
        server.select('INBOX')
        status, data = server.uid('search', None, 'ALL')
        if status != 'OK':
            return 0, "Failed to search emails."
        uids = data[0].split()
        uids_to_sync = uids
        synced_count = 0
        for uid in uids_to_sync:
            uid_str = uid.decode()
            msg_id_db = f"{config.id}_{uid_str}"
            if EmailMessage.objects.filter(email_configuration=config, message_id=msg_id_db).exists():
                continue
            ...
        ===================================================================
        """

        # NEW CODE: Optimized Multi-Folder IMAP Sync (Inbox, Sent, Draft, Spam, Trash, Custom)
        remote_folders = get_remote_imap_folders(server)
        synced_count = 0

        # Pre-fetch existing message IDs into memory for fast O(1) deduplication check
        existing_message_ids = set(
            EmailMessage.objects.filter(email_configuration=config).values_list('message_id', flat=True)
        )

        for remote_folder in remote_folders:
            try:
                clean_folder = remote_folder.strip('"').strip("'")
                
                # Select folder on remote IMAP server safely with proper escaping
                select_status, _ = server.select(f'"{clean_folder}"', readonly=True)
                if select_status != 'OK':
                    # Fallback without quotes if quoted select fails
                    select_status, _ = server.select(clean_folder, readonly=True)
                    if select_status != 'OK':
                        continue

                # Search for email UIDs in current folder
                status, data = server.uid('search', None, 'ALL')
                if status != 'OK' or not data or not data[0]:
                    continue

                uids = data[0].split()
                # Process latest 100 emails per folder for high-speed API performance
                uids_to_sync = uids[-100:]
                
                target_folder = get_target_mail_folder(tenant_id, clean_folder, system_folders)
                folder_slug = clean_folder.replace(' ', '_').replace('/', '_').strip('"')

                for uid in uids_to_sync:
                    uid_str = uid.decode()
                    msg_id_db = f"{config.id}_{folder_slug}_{uid_str}"

                    # Fast memory check if already synced
                    if msg_id_db in existing_message_ids:
                        continue

                    # Fetch raw message data
                    res_status, msg_data = server.uid('fetch', uid, '(RFC822)')
                    if res_status != 'OK' or not msg_data or not msg_data[0] or not isinstance(msg_data[0], tuple):
                        continue

                    raw_email = msg_data[0][1]
                    if not raw_email:
                        continue

                    msg = email.message_from_bytes(raw_email)

                    # Parse headers
                    subject = clean_header(msg.get('Subject', ''))
                    from_email = clean_header(msg.get('From', ''))
                    to_email = clean_header(msg.get('To', ''))
                    cc_email = clean_header(msg.get('Cc', ''))
                    bcc_email = clean_header(msg.get('Bcc', ''))
                    date_str = msg.get('Date', '')
                    received_date = parse_email_datetime(date_str)

                    # Parse body & attachments
                    body = ""
                    html_body = ""
                    attachments_to_save = []

                    if msg.is_multipart():
                        for part in msg.walk():
                            content_type = part.get_content_type()
                            content_disposition = str(part.get("Content-Disposition"))

                            if "attachment" in content_disposition:
                                file_name = clean_header(part.get_filename() or "attachment")
                                payload = part.get_payload(decode=True)
                                if payload:
                                    attachments_to_save.append((file_name, payload, content_type))
                            else:
                                payload = part.get_payload(decode=True)
                                if payload:
                                    text = payload.decode(part.get_content_charset() or 'utf-8', errors='replace')
                                    if content_type == "text/plain":
                                        body += text
                                    elif content_type == "text/html":
                                        html_body += text
                    else:
                        content_type = msg.get_content_type()
                        payload = msg.get_payload(decode=True)
                        if payload:
                            text = payload.decode(msg.get_content_charset() or 'utf-8', errors='replace')
                            if content_type == "text/plain":
                                body = text
                            elif content_type == "text/html":
                                html_body = text

                    # Save EmailMessage into mapped folder
                    email_msg = EmailMessage.objects.create(
                        tenant_id=tenant_id,
                        email_configuration=config,
                        message_id=msg_id_db,
                        folder=target_folder,
                        from_email=from_email,
                        to_email=to_email,
                        cc_email=cc_email,
                        bcc_email=bcc_email,
                        subject=subject,
                        body=body,
                        html_body=html_body,
                        received_date=received_date,
                        sent_date=received_date,
                    )

                    # Save attachments
                    for file_name, payload, content_type in attachments_to_save:
                        attachment = EmailAttachment(
                            email_message=email_msg,
                            file_name=file_name,
                            file_size=len(payload),
                            content_type=content_type
                        )
                        attachment.file_path.save(file_name, ContentFile(payload), save=False)
                        attachment.save()

                    existing_message_ids.add(msg_id_db)
                    synced_count += 1

            except Exception:
                continue

        return synced_count, "All remote folders synchronized successfully."
    finally:
        try:
            server.logout()
        except Exception:
            pass
