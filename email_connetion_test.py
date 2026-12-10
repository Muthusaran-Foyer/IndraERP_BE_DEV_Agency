import imaplib
import smtplib
import ssl
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formatdate, make_msgid
from typing import Dict, Any, Tuple


def check_imap_connection(
    host: str,
    port: int,
    username: str,
    password: str,
    use_ssl: bool = True,
    timeout: int = 15
) -> Tuple[bool, str, Dict[str, Any]]:
    """Tests IMAP receiving connection and login."""
    details = {}
    try:
        context = ssl.create_default_context()
        if use_ssl:
            server = imaplib.IMAP4_SSL(host, port, ssl_context=context, timeout=timeout)
        else:
            server = imaplib.IMAP4(host, port, timeout=timeout)
            server.starttls(ssl_context=context)

        # Login
        status, response = server.login(username, password)
        details["login_response"] = response

        # Check INBOX access
        status, folder_info = server.select("INBOX", readonly=True)
        message_count = int(folder_info[0]) if folder_info and folder_info[0] else 0
        details["inbox_messages"] = message_count

        server.logout()
        return True, f"IMAP connected and authenticated successfully. Total messages in INBOX: {message_count}", details

    except Exception as e:
        return False, f"IMAP Error: {str(e)}", details


def check_smtp_connection(
    host: str,
    port: int,
    username: str,
    password: str,
    use_starttls: bool = True,
    timeout: int = 15
) -> Tuple[bool, str]:
    """Tests SMTP sending connection, STARTTLS handshake, and login."""
    try:
        context = ssl.create_default_context()
        server = smtplib.SMTP(host, port, timeout=timeout)
        server.ehlo()

        if use_starttls:
            server.starttls(context=context)
            server.ehlo()

        server.login(username, password)
        server.quit()
        return True, "SMTP connected and authenticated successfully."

    except Exception as e:
        return False, f"SMTP Error: {str(e)}"


def test_send_email(
    config: Dict[str, Any],
    recipient_email: str,
    subject: str = "Test Email from IndraERP",
    body: str = "This is a test email to verify SMTP configuration."
) -> Tuple[bool, str]:
    """Sends a live test email via SMTP."""
    try:
        context = ssl.create_default_context()
        server = smtplib.SMTP(config["smtp_host"], config["smtp_port"], timeout=15)
        server.ehlo()

        if config.get("smtp_starttls", True):
            server.starttls(context=context)
            server.ehlo()

        server.login(config["username"], config["password"])

        msg = MIMEMultipart()
        msg["From"] = config["email"]
        msg["To"] = recipient_email
        msg["Subject"] = subject
        msg["Date"] = formatdate(localtime=True)
        msg["Message-ID"] = make_msgid(domain=config["email"].split("@")[-1])
        msg.attach(MIMEText(body, "plain", "utf-8"))

        server.send_message(msg)
        server.quit()
        return True, f"Test email sent successfully to {recipient_email}."

    except Exception as e:
        return False, f"Send Error: {str(e)}"


def verify_email_configuration(config: Dict[str, Any], test_send_to: str = None) -> Dict[str, Any]:
    """Comprehensive test for both send and receive capabilities."""
    results = {
        "email": config["email"],
        "imap": {"success": False, "message": ""},
        "smtp": {"success": False, "message": ""},
        "send_test": {"success": False, "message": ""},
    }

    # 1. Test IMAP
    imap_ok, imap_msg, imap_details = check_imap_connection(
        host=config["imap_host"],
        port=config["imap_port"],
        username=config["username"],
        password=config["password"],
        use_ssl=config.get("imap_ssl", True)
    )
    results["imap"]["success"] = imap_ok
    results["imap"]["message"] = imap_msg
    results["imap"]["details"] = imap_details

    # 2. Test SMTP
    smtp_ok, smtp_msg = check_smtp_connection(
        host=config["smtp_host"],
        port=config["smtp_port"],
        username=config["username"],
        password=config["password"],
        use_starttls=config.get("smtp_starttls", True)
    )
    results["smtp"]["success"] = smtp_ok
    results["smtp"]["message"] = smtp_msg

    # 3. Optional live send test
    if smtp_ok and test_send_to:
        send_ok, send_msg = test_send_email(config, recipient_email=test_send_to)
        results["send_test"]["success"] = send_ok
        results["send_test"]["message"] = send_msg
    else:
        results["send_test"]["message"] = "Skipped (requires successful SMTP login and recipient)"

    return results


# ----------------------------------------------------------------------
# Execution with your credentials:
# ----------------------------------------------------------------------
if __name__ == "__main__":
    email_config = {
        "email": "info@eurotextiles.de",
        "username": "info@eurotextiles.de",
        "password": "N)288712732996uz",
        "imap_host": "outlook.office365.com",
        "imap_port": 993,
        "imap_ssl": True,
        "smtp_host": "smtp.office365.com",
        "smtp_port": 587,
        "smtp_starttls": True,
    }

    report = verify_email_configuration(email_config, test_send_to="info@eurotextiles.de")
    print("\n--- Verification Report ---")
    print("IMAP Status :", "PASS" if report["imap"]["success"] else "FAIL", "->", report["imap"]["message"])
    print("SMTP Status :", "PASS" if report["smtp"]["success"] else "FAIL", "->", report["smtp"]["message"])
    print("Send Test   :", "PASS" if report["send_test"]["success"] else "FAIL", "->", report["send_test"]["message"])