import base64
import hashlib
from django.conf import settings
from cryptography.fernet import Fernet

def get_cipher():
    # Derive a 32-byte key from Django's SECRET_KEY
    key_hash = hashlib.sha256(settings.SECRET_KEY.encode()).digest()
    fernet_key = base64.urlsafe_b64encode(key_hash)
    return Fernet(fernet_key)

def encrypt_password(password: str) -> str:
    if not password:
        return ""
    cipher = get_cipher()
    return cipher.encrypt(password.encode()).decode()

def decrypt_password(encrypted_password: str) -> str:
    if not encrypted_password:
        return ""
    cipher = get_cipher()
    try:
        return cipher.decrypt(encrypted_password.encode()).decode()
    except Exception:
        return ""
