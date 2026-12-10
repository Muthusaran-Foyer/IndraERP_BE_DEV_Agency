import re
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders
from email.header import Header
from email.utils import formatdate, make_msgid
from typing import List, Tuple, Optional
from ..models import EmailConfiguration
from .crypto import decrypt_password

def get_smtp_connection(config: EmailConfiguration, password_override: Optional[str] = None) -> smtplib.SMTP:
    password = password_override if password_override is not None else decrypt_password(config.encrypted_password)
    
    if config.use_ssl:
        server = smtplib.SMTP_SSL(config.outgoing_server, config.outgoing_port, timeout=10)
    else:
        server = smtplib.SMTP(config.outgoing_server, config.outgoing_port, timeout=10)
        if config.use_tls:
            server.ehlo()
            server.starttls()
            server.ehlo()
            
    if config.username and password:
        server.login(config.username, password)
    return server

def test_smtp_connection(config: EmailConfiguration, password: str) -> Tuple[bool, str]:
    try:
        server = get_smtp_connection(config, password_override=password)
        server.quit()
        return True, "SMTP Connection successful."
    except Exception as e:
        return False, f"SMTP Connection failed: {str(e)}"

def send_smtp_email(
    config: EmailConfiguration,
    to_emails: List[str],
    subject: str,
    body: str,
    html_body: Optional[str] = None,
    cc_emails: Optional[List[str]] = None,
    bcc_emails: Optional[List[str]] = None,
    attachments: Optional[List[Tuple[str, bytes, str]]] = None # list of (filename, file_content, content_type)
) -> str:
    server = get_smtp_connection(config)
    try:
        msg = MIMEMultipart('alternative') if not attachments else MIMEMultipart('mixed')
        
        # Proper UTF-8 subject header encoding
        msg['Subject'] = Header(subject, 'utf-8')
        msg['From'] = f"{config.display_name or config.email_address} <{config.email_address}>"
        msg['To'] = ", ".join(to_emails)
        msg['Date'] = formatdate(localtime=True)
        
        # Valid Message-ID to satisfy spam filters
        domain = config.email_address.split('@')[-1] if ('@' in (config.email_address or '')) else 'foyertech.com'
        msg_id = make_msgid(domain=domain)
        msg['Message-ID'] = msg_id
        
        all_recipients = list(to_emails)
        if cc_emails:
            msg['Cc'] = ", ".join(cc_emails)
            all_recipients.extend(cc_emails)
        if bcc_emails:
            msg['Bcc'] = ", ".join(bcc_emails)
            all_recipients.extend(bcc_emails)
            
        # Create the body parts
        body_part = MIMEMultipart('alternative') if attachments else msg
        
        # Clean text/plain extraction to ensure spam filters do not detect raw HTML in text/plain
        plain_text = body or ""
        if '<html' in plain_text.lower() or '<table' in plain_text.lower() or '<style' in plain_text.lower():
            plain_text = re.sub(r'(?is)<style.*?>.*?</style>', '', plain_text)
            plain_text = re.sub(r'(?is)<script.*?>.*?</script>', '', plain_text)
            plain_text = re.sub(r'<[^>]+>', ' ', plain_text)
            plain_text = re.sub(r'\s+', ' ', plain_text).strip()
        elif not plain_text and html_body:
            plain_text = re.sub(r'(?is)<style.*?>.*?</style>', '', html_body)
            plain_text = re.sub(r'(?is)<script.*?>.*?</script>', '', plain_text)
            plain_text = re.sub(r'<[^>]+>', ' ', plain_text)
            plain_text = re.sub(r'\s+', ' ', plain_text).strip()

        if plain_text:
            body_part.attach(MIMEText(plain_text, 'plain', 'utf-8'))
        if html_body:
            body_part.attach(MIMEText(html_body, 'html', 'utf-8'))
            
        if attachments:
            msg.attach(body_part)
            for file_name, file_content, content_type in attachments:
                maintype, subtype = (content_type or 'application/octet-stream').split('/', 1)
                part = MIMEBase(maintype, subtype)
                part.set_payload(file_content)
                encoders.encode_base64(part)
                part.add_header('Content-Disposition', f'attachment; filename="{file_name}"')
                msg.attach(part)
                
        server.sendmail(config.email_address, all_recipients, msg.as_string())
        return msg_id
    finally:
        server.quit()
