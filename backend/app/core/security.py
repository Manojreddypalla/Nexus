import base64
import hashlib
import ipaddress
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterable, Optional
from urllib.parse import urlparse

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
import jwt
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings

_ph = PasswordHasher()


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return _ph.verify(hashed_password, plain_password)
    except (VerifyMismatchError, Exception):
        return False


def create_access_token(subject: str, extra: Optional[Dict[str, Any]] = None, expires_minutes: Optional[int] = None) -> str:
    settings = get_settings()
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=expires_minutes or settings.NEXUS_ACCESS_TOKEN_EXPIRE_MINUTES
    )
    payload: Dict[str, Any] = {"sub": subject, "exp": expire, "iat": datetime.now(timezone.utc)}
    if extra:
        payload.update(extra)
    return jwt.encode(payload, settings.NEXUS_SECRET_KEY, algorithm="HS256")


def decode_access_token(token: str) -> Optional[Dict[str, Any]]:
    settings = get_settings()
    try:
        return jwt.decode(token, settings.NEXUS_SECRET_KEY, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None


def _get_fernet() -> Fernet:
    settings = get_settings()
    if settings.NEXUS_CREDENTIAL_KEY:
        key_bytes = settings.NEXUS_CREDENTIAL_KEY.encode("utf-8")
        return Fernet(key_bytes)
    digest = hashlib.sha256(settings.NEXUS_SECRET_KEY.encode("utf-8")).digest()
    fernet_key = base64.urlsafe_b64encode(digest)
    return Fernet(fernet_key)


def encrypt_secret(plaintext: str) -> str:
    if not plaintext:
        return ""
    return _get_fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str) -> str:
    if not ciphertext:
        return ""
    try:
        return _get_fernet().decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken:
        return ""


def validate_service_url(url: str) -> str:
    """Validate an external or LAN service URL.

    Explicitly permits private-network addresses (10.x, 192.168.x, 172.16-31.x, localhost)
    while blocking non-HTTP schemes and cloud metadata link-local addresses (169.254.0.0/16).
    """
    cleaned = url.strip().rstrip("/")
    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("Service URL must use http:// or https://")
    if not parsed.netloc or not parsed.hostname:
        raise ValueError("Service URL must include a valid hostname or IP")

    host = parsed.hostname
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_link_local:
            raise ValueError("Link-local metadata addresses are not permitted")
    except ValueError as exc:
        if "not permitted" in str(exc):
            raise
        # Hostname (not an IP literal) - allow standard hostnames and .local
    return cleaned


def sanitize_log_message(message: str, secrets: Iterable[str] = ()) -> str:
    result = message
    for secret in secrets:
        if secret and len(secret) >= 4:
            result = result.replace(secret, "***REDACTED***")
    # Redact common query/header token patterns
    result = re.sub(r"(key|token|api_key|apikey|password|X-Emby-Token|X-API-Key)=([^&\s]+)", r"\1=***REDACTED***", result, flags=re.IGNORECASE)
    return result
