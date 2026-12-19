"""Password hashing and access tokens."""
import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt

PBKDF2_ITERATIONS = 600_000
TOKEN_LIFETIME = timedelta(hours=8)
SECRET_FILE = Path(__file__).resolve().parent.parent / ".jwt_secret"


def _load_secret() -> str:
    """JWT_SECRET if set; otherwise a random secret generated once per installation (the file is not in Git)."""
    if value := os.getenv("JWT_SECRET"):
        return value
    if not SECRET_FILE.exists():
        SECRET_FILE.write_text(secrets.token_hex(32))
    return SECRET_FILE.read_text().strip()


SECRET = _load_secret()


def _derive(password: str, salt: bytes, iterations: int) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations)


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    return f"{PBKDF2_ITERATIONS}:{salt.hex()}:{_derive(password, salt, PBKDF2_ITERATIONS).hex()}"


def verify_password(password: str, stored: str) -> bool:
    iterations, salt, expected = stored.split(":")
    return hmac.compare_digest(_derive(password, bytes.fromhex(salt), int(iterations)).hex(), expected)


def create_token(user_id: int, role: str) -> str:
    payload = {"sub": str(user_id), "role": role, "exp": datetime.now(timezone.utc) + TOKEN_LIFETIME}
    return jwt.encode(payload, SECRET, algorithm="HS256")


def decode_token(token: str) -> dict:
    return jwt.decode(token, SECRET, algorithms=["HS256"])
