"""Punto de arranque del backend de ¿Dónde queda?"""

from http.server import ThreadingHTTPServer

from app import config
from app.database import init_db
from app.http_handler import ApiHandler


def main() -> None:
    config.validate_configuration()
    init_db()
    server = ThreadingHTTPServer((config.HOST, config.PORT), ApiHandler)
    print(f"¿Dónde queda? API escuchando en http://{config.HOST}:{config.PORT}")
    print(f"Base de datos: {config.DB_PATH}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor detenido")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
