import hmac
import re
import sqlite3
from datetime import datetime, timezone
from http import HTTPStatus

from app import config, mailer, security
from app.database import connect
from app.errors import ApiError

EMAIL_PATTERN = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def register(data: dict) -> dict:
    name = str(data.get("name", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))
    if len(name) < 2:
        raise ApiError(HTTPStatus.BAD_REQUEST, "Escribe tu nombre")
    if not EMAIL_PATTERN.match(email):
        raise ApiError(HTTPStatus.BAD_REQUEST, "Correo no válido")
    if len(password) < 8:
        raise ApiError(HTTPStatus.BAD_REQUEST, "La contraseña debe tener al menos 8 caracteres")
    try:
        with connect() as db:
            cursor = db.execute(
                "INSERT INTO users(name,email,password_hash,email_verified,created_at) VALUES(?,?,?,0,?)",
                (name, email, security.hash_password(password), security.utc_now()),
            )
            user = db.execute("SELECT * FROM users WHERE id = ?", (cursor.lastrowid,)).fetchone()
            code = security.create_verification_code(db, user["id"])
            mailer.send_verification_code(user["email"], user["name"], code)
    except sqlite3.IntegrityError as error:
        raise ApiError(HTTPStatus.CONFLICT, "Ya existe una cuenta con ese correo", "EMAIL_ALREADY_EXISTS") from error
    except mailer.EmailDeliveryError as error:
        raise ApiError(HTTPStatus.SERVICE_UNAVAILABLE, "No se pudo enviar el código de verificación", "EMAIL_DELIVERY_FAILED") from error
    return {
        "verificationRequired": True,
        "email": user["email"],
        "message": "Revisa tu correo e ingresa el código de verificación",
    }


def login(data: dict) -> dict:
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))
    with connect() as db:
        user = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if not user or not security.verify_password(password, user["password_hash"]):
            raise ApiError(HTTPStatus.UNAUTHORIZED, "Correo o contraseña incorrectos")
        if not user["email_verified"]:
            raise ApiError(HTTPStatus.FORBIDDEN, "Debes verificar tu correo antes de iniciar sesión", "EMAIL_NOT_VERIFIED")
        token = security.create_token(db, user["id"])
    return {"user": security.public_user(user), "token": token}


def verify_email(data: dict) -> dict:
    email = str(data.get("email", "")).strip().lower()
    code = str(data.get("code", "")).strip()
    if not EMAIL_PATTERN.match(email) or not re.fullmatch(r"\d{6}", code):
        raise ApiError(HTTPStatus.BAD_REQUEST, "El código debe tener 6 dígitos")
    with connect() as db:
        user = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if not user:
            raise ApiError(HTTPStatus.BAD_REQUEST, "Código inválido o vencido")
        if user["email_verified"]:
            raise ApiError(HTTPStatus.CONFLICT, "El correo ya fue verificado")
        verification = db.execute(
            "SELECT * FROM email_verification_codes WHERE user_id = ?", (user["id"],)
        ).fetchone()
        now = datetime.now(timezone.utc)
        if not verification or datetime.fromisoformat(verification["expires_at"]) < now:
            raise ApiError(HTTPStatus.BAD_REQUEST, "El código venció. Solicita uno nuevo", "CODE_EXPIRED")
        if verification["attempts"] >= config.MAX_CODE_ATTEMPTS:
            raise ApiError(
                HTTPStatus.TOO_MANY_REQUESTS,
                "Demasiados intentos. Solicita un código nuevo",
                "TOO_MANY_ATTEMPTS",
            )
        expected = security.hash_verification_code(user["id"], code)
        if not hmac.compare_digest(expected, verification["code_hash"]):
            db.execute(
                "UPDATE email_verification_codes SET attempts=attempts+1 WHERE user_id=?",
                (user["id"],),
            )
            db.commit()
            raise ApiError(HTTPStatus.BAD_REQUEST, "Código incorrecto")
        db.execute("UPDATE users SET email_verified=1 WHERE id=?", (user["id"],))
        db.execute("DELETE FROM email_verification_codes WHERE user_id=?", (user["id"],))
        token = security.create_token(db, user["id"])
        user = db.execute("SELECT * FROM users WHERE id=?", (user["id"],)).fetchone()
    return {"user": security.public_user(user), "token": token}


def resend_code(data: dict) -> dict:
    email = str(data.get("email", "")).strip().lower()
    if not EMAIL_PATTERN.match(email):
        raise ApiError(HTTPStatus.BAD_REQUEST, "Correo no válido")
    try:
        with connect() as db:
            user = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
            if not user or user["email_verified"]:
                return {"message": "Si la cuenta está pendiente, se enviará un código"}
            previous = db.execute(
                "SELECT created_at FROM email_verification_codes WHERE user_id=?", (user["id"],)
            ).fetchone()
            if previous:
                elapsed = (
                    datetime.now(timezone.utc) - datetime.fromisoformat(previous["created_at"])
                ).total_seconds()
                if elapsed < config.RESEND_WAIT_SECONDS:
                    wait = int(config.RESEND_WAIT_SECONDS - elapsed) + 1
                    raise ApiError(HTTPStatus.TOO_MANY_REQUESTS, f"Espera {wait} segundos para reenviar", "RESEND_TOO_SOON")
            code = security.create_verification_code(db, user["id"])
            mailer.send_verification_code(user["email"], user["name"], code)
    except mailer.EmailDeliveryError as error:
        raise ApiError(HTTPStatus.SERVICE_UNAVAILABLE, "No se pudo enviar el código de verificación", "EMAIL_DELIVERY_FAILED") from error
    return {"message": "Código enviado"}


def authenticate(authorization: str) -> tuple[sqlite3.Row, str]:
    if not authorization.startswith("Bearer "):
        raise ApiError(HTTPStatus.UNAUTHORIZED, "Sesión no válida")
    token = authorization.removeprefix("Bearer ").strip()
    hashed = security.token_hash(token)
    with connect() as db:
        user = db.execute(
            """
            SELECT users.* FROM users
            JOIN auth_tokens ON auth_tokens.user_id=users.id
            WHERE auth_tokens.token_hash=? AND users.email_verified=1
            """,
            (hashed,),
        ).fetchone()
    if not user:
        raise ApiError(HTTPStatus.UNAUTHORIZED, "Sesión no válida")
    return user, hashed


def logout(token_hash: str) -> dict:
    with connect() as db:
        db.execute("DELETE FROM auth_tokens WHERE token_hash=?", (token_hash,))
    return {"message": "Sesión cerrada"}
