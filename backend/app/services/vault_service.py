import base64
import hashlib
from typing import Optional
from cryptography.fernet import Fernet, InvalidToken
from backend.app.core.config import settings

ENC_PREFIX = "enc:v1:"


def _get_fernet() -> Fernet:
    """Build Fernet cipher from VAULT_ENCRYPTION_KEY or deterministic SECRET_KEY derivation."""
    configured = getattr(settings, "VAULT_ENCRYPTION_KEY", "") or ""
    if configured:
        try:
            return Fernet(configured.encode("utf-8"))
        except Exception:
            # Derive valid 32-byte Fernet key if arbitrary passphrase provided
            digest = hashlib.sha256(configured.encode("utf-8")).digest()
            return Fernet(base64.urlsafe_b64encode(digest))

    seed = f"{settings.SECRET_KEY}:{settings.JWT_SECRET}:trevasq-vault-v1"
    digest = hashlib.sha256(seed.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def is_encrypted(value: Optional[str]) -> bool:
    return bool(value and isinstance(value, str) and value.startswith(ENC_PREFIX))


def encrypt_secret(plaintext: Optional[str]) -> Optional[str]:
    if plaintext is None or plaintext == "":
        return plaintext
    if is_encrypted(plaintext):
        return plaintext
    token = _get_fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")
    return f"{ENC_PREFIX}{token}"


def decrypt_secret(ciphertext: Optional[str]) -> Optional[str]:
    if ciphertext is None or ciphertext == "":
        return ciphertext
    if not is_encrypted(ciphertext):
        # Backwards compatibility for plaintext legacy settings in trevasq.db
        return ciphertext
    raw_token = ciphertext[len(ENC_PREFIX):]
    try:
        return _get_fernet().decrypt(raw_token.encode("utf-8")).decode("utf-8")
    except InvalidToken:
        return ""
