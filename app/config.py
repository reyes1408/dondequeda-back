import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def load_environment_file(path: Path) -> None:
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_environment_file(BASE_DIR / ".env")

HOST = os.getenv("DONDEQUEDA_HOST", "0.0.0.0")
PORT = int(os.getenv("DONDEQUEDA_PORT", "8080"))
configured_db_path = Path(os.getenv("DONDEQUEDA_DB", "dondequeda.db"))
DB_PATH = configured_db_path if configured_db_path.is_absolute() else BASE_DIR / configured_db_path

EMAIL_MODE = os.getenv("DONDEQUEDA_EMAIL_MODE", "smtp").lower()
SMTP_HOST = os.getenv("DONDEQUEDA_SMTP_HOST", "")
SMTP_PORT = int(os.getenv("DONDEQUEDA_SMTP_PORT", "587"))
SMTP_USER = os.getenv("DONDEQUEDA_SMTP_USER", "")
SMTP_PASSWORD = os.getenv("DONDEQUEDA_SMTP_PASSWORD", "")
EMAIL_FROM = os.getenv("DONDEQUEDA_EMAIL_FROM", SMTP_USER)

CODE_PEPPER = os.getenv("DONDEQUEDA_CODE_PEPPER", "change-me-in-production")
CODE_EXPIRATION_MINUTES = 10
MAX_CODE_ATTEMPTS = 5
RESEND_WAIT_SECONDS = 60


def validate_configuration() -> None:
    if EMAIL_MODE not in {"smtp", "console"}:
        raise RuntimeError("DONDEQUEDA_EMAIL_MODE debe ser 'smtp' o 'console'")
    if EMAIL_MODE == "smtp":
        required = {
            "DONDEQUEDA_SMTP_HOST": SMTP_HOST,
            "DONDEQUEDA_SMTP_USER": SMTP_USER,
            "DONDEQUEDA_SMTP_PASSWORD": SMTP_PASSWORD,
            "DONDEQUEDA_EMAIL_FROM": EMAIL_FROM,
        }
        missing = [key for key, value in required.items() if not value]
        if missing:
            raise RuntimeError("Faltan variables SMTP: " + ", ".join(missing))
    if CODE_PEPPER == "change-me-in-production":
        raise RuntimeError("Configura DONDEQUEDA_CODE_PEPPER con una clave secreta")
