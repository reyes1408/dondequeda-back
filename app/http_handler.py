import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse

from app.errors import ApiError
from app.security import public_user
from app.services import auth_service, study_service


class ApiHandler(BaseHTTPRequestHandler):
    server_version = "DondeQueda/1.0"

    def log_message(self, fmt: str, *args) -> None:
        print(f"[{self.log_date_time_string()}] {fmt % args}")

    def send_json(self, status: int, body: dict | list) -> None:
        payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()
        self.wfile.write(payload)

    def read_json(self) -> dict:
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 1_000_000:
                raise ValueError
            value = json.loads(self.rfile.read(length))
            if not isinstance(value, dict):
                raise ValueError
            return value
        except (ValueError, json.JSONDecodeError) as error:
            raise ApiError(HTTPStatus.BAD_REQUEST, "Datos inválidos") from error

    def execute(self, action, success_status: int = HTTPStatus.OK) -> None:
        try:
            self.send_json(success_status, action())
        except ApiError as error:
            self.send_json(error.status, error.as_json())
        except Exception:
            self.send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "Error interno del servidor"})

    def authenticated(self):
        return auth_service.authenticate(self.headers.get("Authorization", ""))

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_json(HTTPStatus.NO_CONTENT, {})

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path == "/api/health":
            self.send_json(HTTPStatus.OK, {"status": "ok"})
            return

        def route():
            user, _ = self.authenticated()
            if parsed.path == "/api/me":
                return {"user": public_user(user)}
            if parsed.path == "/api/study-summary":
                return study_service.summary(user["id"], parse_qs(parsed.query))
            raise ApiError(HTTPStatus.NOT_FOUND, "Ruta no encontrada")

        self.execute(route)

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        public_routes = {
            "/api/auth/register": (auth_service.register, HTTPStatus.CREATED),
            "/api/auth/login": (auth_service.login, HTTPStatus.OK),
            "/api/auth/verify-email": (auth_service.verify_email, HTTPStatus.OK),
            "/api/auth/resend-code": (auth_service.resend_code, HTTPStatus.OK),
        }
        if path in public_routes:
            service, status = public_routes[path]
            self.execute(lambda: service(self.read_json()), status)
            return

        def private_route():
            user, token_hash = self.authenticated()
            if path == "/api/auth/logout":
                self.read_json()
                return auth_service.logout(token_hash)
            if path == "/api/study-sessions":
                return study_service.save_session(user["id"], self.read_json())
            raise ApiError(HTTPStatus.NOT_FOUND, "Ruta no encontrada")

        status = HTTPStatus.CREATED if path == "/api/study-sessions" else HTTPStatus.OK
        self.execute(private_route, status)
