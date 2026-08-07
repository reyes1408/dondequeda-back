import hashlib
import hmac
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone

from app import config


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 310_000)
    return f"pbkdf2_sha256$310000${salt.hex()}${digest.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, iterations, salt_hex, expected_hex = encoded.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        actual = hashlib.pbkdf2_hmac(
            "sha256", password.encode(), bytes.fromhex(salt_hex), int(iterations)
        )
        return hmac.compare_digest(actual, bytes.fromhex(expected_hex))
    except (ValueError, TypeError):
        return False


def hash_verification_code(user_id: int, code: str) -> str:
    value = f"{config.CODE_PEPPER}:{user_id}:{code}".encode()
    return hashlib.sha256(value).hexdigest()


def create_verification_code(db: sqlite3.Connection, user_id: int) -> str:
    code = f"{secrets.randbelow(1_000_000):06d}"
    now = datetime.now(timezone.utc)
    expires = now + timedelta(minutes=config.CODE_EXPIRATION_MINUTES)
    db.execute(
        """
        INSERT INTO email_verification_codes(user_id, code_hash, expires_at, attempts, created_at)
        VALUES (?, ?, ?, 0, ?)
        ON CONFLICT(user_id) DO UPDATE SET
            code_hash=excluded.code_hash, expires_at=excluded.expires_at,
            attempts=0, created_at=excluded.created_at
        """,
        (user_id, hash_verification_code(user_id, code), expires.isoformat(), now.isoformat()),
    )
    return code


def create_token(db: sqlite3.Connection, user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    db.execute(
        "INSERT INTO auth_tokens(token_hash, user_id, created_at) VALUES (?, ?, ?)",
        (token_hash, user_id, utc_now()),
    )
    return token


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def public_user(row: sqlite3.Row) -> dict:
    return {"id": row["id"], "name": row["name"], "email": row["email"]}
