"""Password hashing (PBKDF2, stdlib only) and login token helpers."""

import hashlib
import hmac
import os
import re
import secrets

USERNAME_RE = re.compile(r"^[a-zA-Z0-9_]{3,20}$")


def valid_username(name: str) -> bool:
    return bool(USERNAME_RE.match(name or ""))


def valid_password(pw: str) -> bool:
    return isinstance(pw, str) and 4 <= len(pw) <= 128


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 200_000)
    return f"pbkdf2$200000${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, iters, salt_hex, dk_hex = stored.split("$")
        dk = hashlib.pbkdf2_hmac(
            "sha256", password.encode(), bytes.fromhex(salt_hex), int(iters)
        )
        return hmac.compare_digest(dk.hex(), dk_hex)
    except Exception:
        return False


_DUMMY_HASH = hash_password("calai_timing_pad_secret")


def verify_password_constant_time(password: str, stored: str | None) -> bool:
    """Verify password with constant-time PBKDF2 work even when user doesn't exist."""
    if not stored:
        verify_password(password or "", _DUMMY_HASH)
        return False
    return verify_password(password or "", stored)


def make_token() -> str:
    return secrets.token_urlsafe(32)
