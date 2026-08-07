import smtplib
import ssl
from email.message import EmailMessage

from app import config


class EmailDeliveryError(Exception):
    pass


def send_verification_code(email: str, name: str, code: str) -> None:
    if config.EMAIL_MODE == "console":
        print(f"[EMAIL] Código para {email}: {code}", flush=True)
        return
    message = EmailMessage()
    message["Subject"] = "Tu código de verificación de ¿Dónde queda?"
    message["From"] = config.EMAIL_FROM
    message["To"] = email
    message.set_content(
        f"Hola {name},\n\nTu código de verificación es: {code}\n\n"
        f"El código vence en {config.CODE_EXPIRATION_MINUTES} minutos."
    )
    try:
        with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=15) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            smtp.login(config.SMTP_USER, config.SMTP_PASSWORD)
            smtp.send_message(message)
    except (OSError, RuntimeError, smtplib.SMTPException) as error:
        raise EmailDeliveryError("No se pudo enviar el correo") from error
