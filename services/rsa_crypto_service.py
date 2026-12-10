import os
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.primitives import hashes, serialization
import base64
import logging

logger = logging.getLogger(__name__)

KEY_DIR = Path(__file__).resolve().parent.parent / 'core'
PRIV_KEY_FILE = KEY_DIR / 'rsa_auth_private.pem'
PUB_KEY_FILE = KEY_DIR / 'rsa_auth_public.pem'

_cached_priv_key = None
_cached_pub_key = None


def get_or_create_rsa_keys():
    global _cached_priv_key, _cached_pub_key
    if _cached_priv_key is not None and _cached_pub_key is not None:
        return _cached_priv_key, _cached_pub_key

    if PRIV_KEY_FILE.exists() and PUB_KEY_FILE.exists():
        try:
            with open(PRIV_KEY_FILE, 'rb') as f:
                _cached_priv_key = serialization.load_pem_private_key(f.read(), password=None)
            with open(PUB_KEY_FILE, 'rb') as f:
                _cached_pub_key = serialization.load_pem_public_key(f.read())
            return _cached_priv_key, _cached_pub_key
        except Exception as e:
            logger.error(f"Error loading existing RSA key files: {e}. Generating new keypair...")

    # Generate persistent 2048-bit RSA keypair
    _cached_priv_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    _cached_pub_key = _cached_priv_key.public_key()

    priv_pem = _cached_priv_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption()
    )
    pub_pem = _cached_pub_key.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo
    )

    try:
        KEY_DIR.mkdir(parents=True, exist_ok=True)
        with open(PRIV_KEY_FILE, 'wb') as f:
            f.write(priv_pem)
        with open(PUB_KEY_FILE, 'wb') as f:
            f.write(pub_pem)
    except Exception as e:
        logger.warning(f"Could not persist RSA keys to disk: {e}")

    return _cached_priv_key, _cached_pub_key


def get_public_key_pem() -> str:
    """Returns the RSA Public Key in SubjectPublicKeyInfo PEM format."""
    _, pub_key = get_or_create_rsa_keys()
    return pub_key.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo
    ).decode('utf-8')


def decrypt_password(encrypted_b64: str) -> str:
    """Decrypts base64-encoded RSA-OAEP SHA256 ciphertext into plaintext."""
    if not encrypted_b64:
        return ""
    try:
        priv_key, _ = get_or_create_rsa_keys()
        ciphertext = base64.b64decode(encrypted_b64)
        decrypted = priv_key.decrypt(
            ciphertext,
            padding.OAEP(
                mgf=padding.MGF1(algorithm=hashes.SHA256()),
                algorithm=hashes.SHA256(),
                label=None
            )
        )
        return decrypted.decode('utf-8')
    except Exception as e:
        logger.error(f"Failed to decrypt RSA payload: {e}")
        return ""
