import smtplib
import re
import logging
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders
from email.header import Header
from email.utils import formatdate, make_msgid
from typing import List, Tuple, Optional, Union

logger = logging.getLogger(__name__)

import time
from django.db import close_old_connections, connection

_cached_setup = None
_cached_setup_timestamp = 0
_SETUP_CACHE_TTL = 60  # Cache setup for 60s to protect against remote DB latency/reconnection spikes

def get_system_setup(force_refresh: bool = False):
    """
    Retrieves global TblSystemsetup with in-memory caching and automatic
    reconnection fallback for remote PostgreSQL connections.
    """
    global _cached_setup, _cached_setup_timestamp
    now = time.time()
    if not force_refresh and _cached_setup is not None and (now - _cached_setup_timestamp) < _SETUP_CACHE_TTL:
        return _cached_setup

    try:
        close_old_connections()
        from adminapp.models import TblSystemsetup
        setup = TblSystemsetup.objects.first()
        if setup:
            _cached_setup = setup
            _cached_setup_timestamp = now
            return setup
    except Exception as e:
        logger.warning(f"Error fetching TblSystemsetup from database: {e}. Resetting DB connection...")
        try:
            connection.close()
            close_old_connections()
            from adminapp.models import TblSystemsetup
            setup = TblSystemsetup.objects.first()
            if setup:
                _cached_setup = setup
                _cached_setup_timestamp = now
                return setup
        except Exception as retry_err:
            logger.error(f"Failed to query TblSystemsetup on retry: {retry_err}")
            if _cached_setup is not None:
                logger.info("Using cached TblSystemsetup configuration during temporary database interruption.")
                return _cached_setup
            raise

    return _cached_setup

def get_system_smtp_connection(
    host=None,
    port=None,
    username=None,
    password=None,
    use_ssl=None,
    use_tls=None,
    setup=None
):
    if setup is None:
        try:
            setup = get_system_setup()
        except Exception as db_err:
            logger.error(f"Failed retrieving System Setup database record for SMTP connection: {db_err}")
            setup = None
    
    smtp_host = host or (setup.smtphostname if setup else None)
    smtp_port = port if port is not None else ((setup.smtpport if setup else None) or 465)
    smtp_user = username or (setup.emailid if setup else None)
    smtp_pass = password or (setup.emailpassword if setup else None)
    is_ssl = use_ssl if use_ssl is not None else (setup.use_ssl if (setup and setup.use_ssl is not None) else True)
    is_tls = use_tls if use_tls is not None else (setup.use_tls if (setup and setup.use_tls is not None) else False)
    
    if not smtp_host or not smtp_user:
        raise ValueError("System Setup SMTP host or email ID is not configured.")
        
    try:
        smtp_port = int(smtp_port)
    except (ValueError, TypeError):
        smtp_port = 465

    if is_ssl or smtp_port == 465:
        server = smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=15)
    else:
        server = smtplib.SMTP(smtp_host, smtp_port, timeout=15)
        if is_tls or smtp_port == 587:
            server.ehlo()
            server.starttls()
            server.ehlo()
            
    if smtp_user and smtp_pass:
        server.login(smtp_user, smtp_pass)
        
    return server, setup

def test_system_smtp_connection(host=None, port=None, username=None, password=None, use_ssl=None, use_tls=None, setup=None) -> Tuple[bool, str]:
    try:
        server, setup = get_system_smtp_connection(
            host=host,
            port=port,
            username=username,
            password=password,
            use_ssl=use_ssl,
            use_tls=use_tls,
            setup=setup
        )
        try:
            server.quit()
        except Exception:
            pass
        return True, "SMTP connection successfully established and authenticated!"
    except Exception as e:
        logger.error(f"System SMTP connection test failed: {e}")
        return False, str(e)

def send_system_email(
    to_emails: List[str],
    subject: str,
    body: str,
    html_body: Optional[str] = None,
    cc_emails: Optional[List[str]] = None,
    bcc_emails: Optional[List[str]] = None,
    attachments: Optional[List[Tuple[str, bytes, str]]] = None,
    setup: Optional[object] = None,
    from_email: Optional[str] = None
) -> Tuple[bool, str]:
    """
    Central email dispatching for ALL notifications, approvals, and reminders
    strictly using the System Setup Email & SMTP Node configuration.
    """
    if not to_emails:
        return False, "No recipient emails provided"

    # Filter out empty or None emails
    to_emails = [e.strip() for e in to_emails if e and str(e).strip()]
    cc_emails = [e.strip() for e in (cc_emails or []) if e and str(e).strip()]
    bcc_emails = [e.strip() for e in (bcc_emails or []) if e and str(e).strip()]

    if not to_emails:
        return False, "No valid recipient email addresses found"

    try:
        if setup is None:
            try:
                setup = get_system_setup()
            except Exception as db_err:
                logger.error(f"Failed retrieving System Setup configuration from database: {db_err}")
                return False, f"Database connectivity error retrieving System Setup: {db_err}"

        sender_addr = (from_email or (setup.emailid if setup else None) or '').strip()
        if not setup or not setup.smtphostname or not (setup.emailid or sender_addr):
            raise ValueError("System Setup SMTP configuration is incomplete or missing in admin settings.")
            
        if not sender_addr:
            sender_addr = setup.emailid.strip()

        if setup and setup.notification_prefix and setup.notification_prefix.strip():
            prefix = setup.notification_prefix.strip()
            if not subject.startswith(prefix):
                subject = f"{prefix} {subject}"

        server, _ = get_system_smtp_connection(setup=setup)
        try:
            msg = MIMEMultipart('alternative') if not attachments else MIMEMultipart('mixed')
            msg['Subject'] = Header(subject, 'utf-8')
            sender_display = setup.sender_name or setup.company_name or 'Indra ERP'
            msg['From'] = f"{sender_display} <{sender_addr}>"
            msg['To'] = ", ".join(to_emails)
            msg['Date'] = formatdate(localtime=True)
            
            domain = sender_addr.split('@')[-1] if ('@' in sender_addr) else 'foyertech.com'
            msg['Message-ID'] = make_msgid(domain=domain)
            
            all_recipients = list(to_emails)
            if cc_emails:
                msg['Cc'] = ", ".join(cc_emails)
                all_recipients.extend(cc_emails)
            if bcc_emails:
                msg['Bcc'] = ", ".join(bcc_emails)
                all_recipients.extend(bcc_emails)
                
            body_part = MIMEMultipart('alternative') if attachments else msg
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
                    
            server.sendmail(sender_addr, all_recipients, msg.as_string())
            logger.info(f"System email sent successfully via System Setup SMTP ({sender_addr}) to {to_emails}")
            return True, "Email sent successfully"
        finally:
            try:
                server.quit()
            except Exception:
                pass
    except Exception as e:
        logger.error(f"Failed sending system email via System Setup SMTP: {str(e)}", exc_info=True)
        # Fallback to standard Django mail if available
        try:
            from django.core.mail import send_mail
            from django.conf import settings
            fb_from = sender_addr or (setup.emailid if setup else None) or getattr(settings, 'DEFAULT_FROM_EMAIL', 'kavitha@foyertech.com')
            fb_sender = (setup.sender_name or setup.company_name) if setup else None
            fb_from_header = f"{fb_sender} <{fb_from}>" if fb_sender else fb_from
            send_mail(
                subject=subject,
                message=body or "",
                from_email=fb_from_header,
                recipient_list=to_emails,
                html_message=html_body,
                fail_silently=False
            )
            logger.info(f"Fallback send_mail succeeded for to_emails={to_emails}")
            return True, "Email sent via fallback"
        except Exception as fb_err:
            logger.error(f"Fallback send_mail also failed: {fb_err}")
            return False, f"{str(e)} (Fallback error: {str(fb_err)})"


def send_test_email(to_email: str, test_type: str = 'NOTIFICATION') -> Tuple[bool, str]:
    """
    Sends an actual test notification or test approval email to verify
    System Setup SMTP delivery and email-based actions.
    """
    setup = get_system_setup()
    company_name = setup.company_name if (setup and setup.company_name) else "Indra ERP"
    sender_email = setup.emailid if (setup and setup.emailid) else "kavitha@foyertech.com"
    base_url = (setup.system_base_url if (setup and setup.system_base_url) else "http://localhost:8000").rstrip('/')

    if test_type.upper() == 'APPROVAL':
        subject = f"Approval Required: Purchase Order #PO-TEST-9001"
        plain_body = (
            f"Hello,\n\nAn approval request requires your action in Indra ERP.\n"
            f"Document: Purchase Order #PO-TEST-9001\n"
            f"Requested By: John Doe (Procurement Dept)\n"
            f"For What: Eurotextiles GmbH & Co. KK\n"
            f"Amount: EUR 12,450.00\n"
            f"Stage: Step 1 Approval\n\n"
            f"Please log in to the Indra ERP portal to review and approve."
        )
        html_body = f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"></head>
<body style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background-color: #f1f5f9; padding: 32px 16px; margin: 0; color: #1e293b;">
    <div style="max-width: 580px; margin: 0 auto; background: #ffffff; border-radius: 16px; overflow: hidden; box-shadow: 0 4px 14px rgba(0,0,0,0.06); border: 1px solid #e2e8f0; text-align: left;">
        <div style="background: linear-gradient(135deg, #0f172a, #1e293b); padding: 26px 30px; color: #ffffff;">
            <div style="display: inline-block; background: rgba(59, 130, 246, 0.2); border: 1px solid rgba(147, 197, 253, 0.3); color: #93c5fd; font-size: 11px; font-weight: 700; text-transform: uppercase; padding: 3px 8px; border-radius: 6px; margin-bottom: 8px;">Approval Notice &bull; Step 1</div>
            <h2 style="margin: 0; font-size: 20px; font-weight: 700;">Purchase Order Approval</h2>
            <p style="margin: 4px 0 0; font-size: 13px; color: #94a3b8;">{company_name} &bull; Indra ERP</p>
        </div>
        <div style="padding: 24px 30px;">
            <div style="background-color: #eff6ff; border-left: 4px solid #3b82f6; border-radius: 6px; padding: 12px 16px; margin-bottom: 20px;">
                <p style="margin: 0; font-size: 13px; font-weight: 600; color: #1e3a8a;">
                    Action Required: A purchase order awaits your approval decision.
                </p>
            </div>
            <table style="width: 100%; border-collapse: collapse; margin: 16px 0; font-size: 13px; border: 1px solid #e2e8f0; border-radius: 8px; overflow: hidden;">
                <tr style="background-color: #f8fafc; border-bottom: 1px solid #e2e8f0;">
                    <td style="padding: 10px 14px; color: #64748b; font-weight: 600; width: 38%;">Document Reference</td>
                    <td style="padding: 10px 14px; color: #0f172a; font-weight: 700;"><span style="background: #e0e7ff; color: #3730a3; padding: 2px 6px; border-radius: 4px; font-family: monospace;">PO-TEST-9001</span></td>
                </tr>
                <tr style="border-bottom: 1px solid #e2e8f0;">
                    <td style="padding: 10px 14px; color: #64748b; font-weight: 600;">Requested By (Who)</td>
                    <td style="padding: 10px 14px; color: #0f172a; font-weight: 600;">John Doe (Procurement Dept)</td>
                </tr>
                <tr style="background-color: #f8fafc; border-bottom: 1px solid #e2e8f0;">
                    <td style="padding: 10px 14px; color: #64748b; font-weight: 600;">For What (Vendor / Party)</td>
                    <td style="padding: 10px 14px; color: #0f172a;">Eurotextiles GmbH & Co. KK</td>
                </tr>
                <tr style="border-bottom: 1px solid #e2e8f0;">
                    <td style="padding: 10px 14px; color: #64748b; font-weight: 600;">Total Amount</td>
                    <td style="padding: 10px 14px; color: #059669; font-weight: 700;">EUR 12,450.00</td>
                </tr>
                <tr>
                    <td style="padding: 10px 14px; color: #64748b; font-weight: 600;">Assigned Approver</td>
                    <td style="padding: 10px 14px; color: #334155;">You (Authorized Reviewer)</td>
                </tr>
            </table>

            <div style="background-color: #f8fafc; border: 1px dashed #cbd5e1; border-radius: 10px; padding: 18px; margin: 24px 0 10px 0; text-align: center;">
                <p style="margin: 0 0 12px 0; font-size: 13px; color: #475569; font-weight: 500;">
                    Please log into Indra ERP to review the complete line items and submit your approval.
                </p>
                <a href="{base_url}" style="background: linear-gradient(135deg, #2563eb, #1d4ed8); color: #ffffff; padding: 12px 28px; text-decoration: none; border-radius: 8px; font-weight: 700; font-size: 13px; display: inline-block; box-shadow: 0 4px 10px rgba(37,99,235,0.25);">Log In to Indra ERP to Review &rarr;</a>
            </div>
        </div>
        <div style="background-color: #f8fafc; padding: 14px 30px; text-align: center; border-top: 1px solid #e2e8f0; font-size: 12px; color: #94a3b8;">
            Sent automatically by {company_name} Notification Engine
        </div>
    </div>
</body>
</html>"""
    else:
        subject = f"System Notification Test: SMTP & Email Node Verified"
        plain_body = (
            f"Hello,\n\nThis is a test notification from {company_name}.\n"
            f"Your outgoing SMTP configuration and notification settings in System Setup are verified and operational.\n\n"
            f"Sender Account: {sender_email}\nIndra ERP"
        )
        html_body = f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"></head>
<body style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background-color: #f1f5f9; padding: 30px; margin: 0;">
    <div style="max-width: 580px; margin: 0 auto; background: #ffffff; border-radius: 12px; overflow: hidden; box-shadow: 0 4px 14px rgba(0,0,0,0.06); border: 1px solid #e2e8f0;">
        <div style="background: linear-gradient(135deg, #2563eb, #1d4ed8); padding: 24px 30px; color: #ffffff;">
            <div style="display: inline-block; background: rgba(255,255,255,0.2); color: #fff; font-size: 11px; font-weight: 700; text-transform: uppercase; padding: 3px 8px; border-radius: 6px; margin-bottom: 8px;">System Test Notification</div>
            <h2 style="margin: 0; font-size: 20px; font-weight: 700;">{company_name}</h2>
            <p style="margin: 4px 0 0; font-size: 13px; color: #bfdbfe;">Automated Notification Gateway</p>
        </div>
        <div style="padding: 28px 30px;">
            <div style="display: flex; align-items: center; margin-bottom: 16px;">
                <span style="display: inline-block; width: 10px; height: 10px; background-color: #10b981; border-radius: 50%; margin-right: 8px;"></span>
                <span style="font-size: 14px; font-weight: 700; color: #0f172a;">SMTP Configuration Successfully Verified</span>
            </div>
            <p style="font-size: 14px; color: #475569; line-height: 1.6; margin-top: 0;">
                All system-wide automated email dispatches—including workflow triggers, status alerts, supplier communications, and RFQ dispatches—are routed through this System Setup configuration.
            </p>
            <div style="background-color: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 14px 18px; margin: 20px 0; font-size: 13px;">
                <div style="color: #64748b; font-size: 11px; font-weight: 700; text-transform: uppercase; margin-bottom: 6px;">Sender Account Details</div>
                <div style="color: #0f172a; font-weight: 600;">{sender_email}</div>
                <div style="color: #64748b; font-size: 12px; margin-top: 4px;">Host: {setup.smtphostname if setup else 'Configured Host'} | Port: {setup.smtpport if setup else 465}</div>
            </div>
        </div>
        <div style="background-color: #f8fafc; padding: 16px 30px; text-align: center; border-top: 1px solid #e2e8f0; font-size: 12px; color: #94a3b8;">
            Sent automatically by {company_name} Notification Engine
        </div>
    </div>
</body>
</html>"""

    return send_system_email(
        to_emails=[to_email],
        subject=subject,
        body=plain_body,
        html_body=html_body,
        setup=setup
    )


def build_rfq_email_content(
    rfq_code: str,
    enquiry_ref: str,
    products_data: list,
    remarks: str = "",
    supplier_name: str = "Supplier",
    salutation: Optional[str] = None,
    intro_text: Optional[str] = None,
    guidelines: Optional[Union[str, List[str]]] = None,
    closing_note: Optional[str] = None,
    regards_text: Optional[str] = None,
    signature_team: Optional[str] = None,
    signature_company: Optional[str] = None,
    custom_html: Optional[str] = None
) -> Tuple[str, str, str]:
    """
    Builds subject, plain text body, and professional HTML email for Request for Quotation (RFQ).
    Strictly excludes customer name to maintain commercial confidentiality.
    Includes S.No (serial number), Product name & description, UOM, and Quantity in an elegant table.
    Allows full customizability of salutation, intro text, quotation guidelines, closing note, and regards/signature.
    Returns (subject, plain_text, html_body).
    """
    subject = f"Request for Quotation (RFQ): {rfq_code} (Ref: {enquiry_ref})"

    table_rows = []
    plain_items = []

    for idx, item in enumerate(products_data or [], 1):
        p_name = item.get('product_name') or item.get('product_code') or "Requested Item"
        p_code = item.get('product_code') or ""
        p_desc = item.get('description') or ""
        uom = item.get('uom') or "Mtrs"
        qty = item.get('quantity', 1.0)
        try:
            qty_fmt = f"{float(qty):,.2f}".rstrip('0').rstrip('.')
        except Exception:
            qty_fmt = str(qty)

        title_display = f"{p_code} - {p_name}" if p_code and p_code != p_name else p_name
        desc_html = f'<div style="font-size: 11px; color: #64748b; margin-top: 3px; font-style: italic;">{p_desc}</div>' if p_desc else ''

        bg_color = "#ffffff" if idx % 2 != 0 else "#f8fafc"

        table_rows.append(f"""
        <tr style="background-color: {bg_color};">
            <td style="width: 36px; padding: 10px 6px; text-align: center; border-bottom: 1px solid #e2e8f0; font-size: 12px; font-weight: 600; color: #64748b; vertical-align: top;">{idx}</td>
            <td style="padding: 10px 10px; text-align: left; border-bottom: 1px solid #e2e8f0; font-size: 13px; color: #0f172a; vertical-align: top; word-break: break-word; overflow-wrap: break-word;">
                <div style="font-weight: 600; color: #1e293b; line-height: 1.4; word-break: break-word; overflow-wrap: break-word;">{title_display}</div>
                {desc_html}
            </td>
            <td style="width: 70px; padding: 10px 6px; text-align: center; border-bottom: 1px solid #e2e8f0; font-size: 12px; color: #334155; font-weight: 600; vertical-align: top; white-space: nowrap;">{uom}</td>
            <td style="width: 90px; padding: 10px 8px; text-align: right; border-bottom: 1px solid #e2e8f0; font-size: 13px; font-weight: 700; color: #0f172a; vertical-align: top; white-space: nowrap;">{qty_fmt}</td>
        </tr>
        """)

        plain_items.append(f"{idx}. {title_display} | UOM: {uom} | Qty: {qty_fmt}" + (f" ({p_desc})" if p_desc else ""))

    rows_html = "".join(table_rows) if table_rows else """
    <tr>
        <td colspan="4" style="padding: 16px; text-align: center; font-size: 13px; color: #94a3b8;">No items specified.</td>
    </tr>
    """

    remarks_html = ""
    if remarks and remarks.strip():
        remarks_html = f"""
        <div style="background-color: #f8fafc; border-left: 3px solid #64748b; padding: 12px 16px; margin: 18px 0; border-radius: 0 6px 6px 0;">
            <div style="font-size: 11px; font-weight: 700; text-transform: uppercase; color: #64748b; margin-bottom: 4px;">Remarks / Special Instructions</div>
            <div style="font-size: 13px; color: #334155;">{remarks.strip()}</div>
        </div>
        """

    # Resolve customizable content defaults
    resolved_salutation = salutation.strip() if salutation and salutation.strip() else f"Dear {supplier_name or 'Supplier'},"
    resolved_intro = intro_text.strip() if intro_text and intro_text.strip() else "We invite you to submit your most competitive quotation for the items detailed below. Please review the specifications, quantities, and provide your pricing and estimated delivery lead time."
    resolved_closing = closing_note.strip() if closing_note and closing_note.strip() else "We look forward to receiving your prompt quotation. For any technical questions, please feel free to reply directly to this email."
    resolved_regards = regards_text.strip() if regards_text and regards_text.strip() else "Best regards,"
    resolved_team = signature_team.strip() if signature_team and signature_team.strip() else "Purchasing & Sourcing Team"
    resolved_company = signature_company.strip() if signature_company and signature_company.strip() else "Indra ERP System"

    # Guidelines parsing
    guidelines_items = []
    if isinstance(guidelines, list):
        guidelines_items = [g.strip() for g in guidelines if str(g).strip()]
    elif isinstance(guidelines, str) and guidelines.strip():
        for line in guidelines.strip().split('\n'):
            cleaned = line.strip().lstrip('•-*').strip()
            if cleaned:
                guidelines_items.append(cleaned)
    else:
        guidelines_items = [
            "Please provide unit prices excluding and including applicable taxes.",
            "State estimated delivery time / readiness date from order confirmation.",
            "Specify price validity period and standard payment terms."
        ]

    guidelines_li_html = "".join(f"<li>{item}</li>" for item in guidelines_items)
    guidelines_plain = "\n".join(f"- {item}" for item in guidelines_items)

    plain_body = f"""{resolved_salutation}

{resolved_intro}

RFQ Code: {rfq_code}
Reference: {enquiry_ref}

Requested Items:
{chr(10).join(plain_items)}

{f'Remarks: {remarks.strip()}' if remarks and remarks.strip() else ''}

Quotation Guidelines:
{guidelines_plain}

{resolved_closing}

{resolved_regards}
{resolved_team}
{resolved_company}
"""

    if custom_html and custom_html.strip():
        html_body = custom_html.strip()
    else:
        html_body = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Request for Quotation - {rfq_code}</title>
</head>
<body style="margin: 0; padding: 24px 0; background-color: #f1f5f9; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; -webkit-font-smoothing: antialiased;">
    <div style="max-width: 640px; margin: 0 auto; background-color: #ffffff; border-radius: 10px; overflow: hidden; box-shadow: 0 4px 14px rgba(0,0,0,0.06); border: 1px solid #e2e8f0;">
        
        <!-- Header -->
        <div style="background: linear-gradient(135deg, #0f172a 0%, #1e293b 100%); padding: 24px 28px; color: #ffffff;">
            <div style="margin-bottom: 6px;">
                <span style="display: inline-block; background-color: rgba(255, 255, 255, 0.15); color: #93c5fd; font-size: 11px; font-weight: 700; text-transform: uppercase; padding: 3px 8px; border-radius: 4px; letter-spacing: 0.5px;">Official Inquiry</span>
            </div>
            <h1 style="margin: 4px 0 0; font-size: 20px; font-weight: 700; color: #ffffff; letter-spacing: -0.3px;">Request for Quotation (RFQ)</h1>
            <p style="margin: 4px 0 0; font-size: 13px; color: #cbd5e1;">Reference: <strong style="color: #38bdf8;">{rfq_code}</strong> &bull; Ref: <strong style="color: #ffffff;">{enquiry_ref}</strong></p>
        </div>

        <!-- Content Body -->
        <div style="padding: 24px 28px;">
            <p style="margin: 0 0 14px; font-size: 14px; color: #334155; line-height: 1.5; font-weight: 600;">
                {resolved_salutation}
            </p>
            <p style="margin: 0 0 20px; font-size: 13px; color: #475569; line-height: 1.6;">
                {resolved_intro}
            </p>

            <!-- Products Table -->
            <table style="width: 100%; table-layout: fixed; border-collapse: collapse; margin: 18px 0; border: 1px solid #e2e8f0; border-radius: 6px; overflow: hidden;">
                <thead>
                    <tr style="background-color: #0f172a; color: #ffffff;">
                        <th style="width: 36px; padding: 10px 6px; text-align: center; font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.5px;">#</th>
                        <th style="padding: 10px 10px; text-align: left; font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.5px;">Product &amp; Specifications</th>
                        <th style="width: 70px; padding: 10px 6px; text-align: center; font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.5px; white-space: nowrap;">UOM</th>
                        <th style="width: 90px; padding: 10px 8px; text-align: right; font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.5px; white-space: nowrap;">Quantity</th>
                    </tr>
                </thead>
                <tbody>
                    {rows_html}
                </tbody>
            </table>

            {remarks_html}

            <!-- Instructions Box -->
            <div style="background-color: #eff6ff; border: 1px solid #bfdbfe; border-radius: 8px; padding: 14px 18px; margin: 20px 0;">
                <div style="font-size: 12px; font-weight: 700; color: #1e40af; margin-bottom: 6px; text-transform: uppercase; letter-spacing: 0.3px;">Quotation Guidelines</div>
                <ul style="margin: 0; padding-left: 18px; font-size: 12px; color: #1e3a8a; line-height: 1.6;">
                    {guidelines_li_html}
                </ul>
            </div>

            <p style="margin: 20px 0 0; font-size: 13px; color: #475569; line-height: 1.5;">
                {resolved_closing}
            </p>

            <div style="margin-top: 24px; padding-top: 18px; border-top: 1px solid #e2e8f0; font-size: 13px; color: #334155;">
                <p style="margin: 0 0 4px; color: #64748b; font-size: 12px;">{resolved_regards}</p>
                <p style="margin: 0; font-weight: 700; color: #0f172a;">{resolved_team}</p>
                <p style="margin: 2px 0 0; color: #64748b; font-size: 12px;">{resolved_company}</p>
            </div>
        </div>

        <!-- Footer -->
        <div style="background-color: #f8fafc; padding: 14px 28px; text-align: center; border-top: 1px solid #e2e8f0; font-size: 11px; color: #94a3b8;">
            This Request for Quotation was generated automatically by Indra ERP. Confidentiality Notice: The contents of this document are intended solely for the recipient supplier.
        </div>
    </div>
</body>
</html>"""

    return subject, plain_body, html_body

