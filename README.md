# Backend de ¿Dónde queda?

Servidor autoadministrado para usuarios, verificación de correo y progreso de
estudio. Utiliza Python y SQLite, sin dependencias externas.

## Organización

```text
app/
├── config.py                 Configuración y variables de entorno
├── database.py               Esquema, conexión y migraciones SQLite
├── security.py               Contraseñas, códigos y tokens
├── mailer.py                 Envío de correos SMTP
├── errors.py                 Errores controlados de la API
├── http_handler.py           Rutas y respuestas HTTP
└── services/
    ├── auth_service.py       Registro, verificación y sesiones
    └── study_service.py      Guardado y consulta del progreso

server.py                     Punto de arranque
```

Las rutas HTTP delegan las reglas de negocio a los servicios; los servicios
utilizan las capas de seguridad, correo y base de datos.

## Requisitos

- Python 3.11 o superior, o Docker.
- Una cuenta SMTP para enviar códigos de verificación.
- Una dirección accesible desde los teléfonos de los alumnos.

## Configuración inicial

1. Copia `.env.example` como `.env`:

```powershell
Copy-Item .env.example .env
```

2. Edita `.env` y configura el correo SMTP.
3. Genera una clave privada con:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

4. Coloca el resultado en `DONDEQUEDA_CODE_PEPPER`.

El archivo `.env` contiene secretos y está excluido por `.gitignore`. No debe
enviarse a los alumnos ni subirse al repositorio.

### Configuración con Gmail

La cuenta debe tener verificación en dos pasos. En la seguridad de la cuenta de
Google se genera una **contraseña de aplicación**, que se utiliza en
`DONDEQUEDA_SMTP_PASSWORD`. No debe utilizarse la contraseña normal.

```env
DONDEQUEDA_EMAIL_MODE=smtp
DONDEQUEDA_SMTP_HOST=smtp.gmail.com
DONDEQUEDA_SMTP_PORT=587
DONDEQUEDA_SMTP_USER=administrador@gmail.com
DONDEQUEDA_SMTP_PASSWORD=contraseña-de-aplicacion
DONDEQUEDA_EMAIL_FROM=administrador@gmail.com
```

## Ejecutar con Python

```powershell
python server.py
```

Comprueba el servidor en `http://localhost:8080/api/health`. Debe responder:

```json
{"status":"ok"}
```

## Ejecutar con Docker

Después de crear `.env`:

```powershell
docker compose up -d --build
```

La base de datos queda guardada en el volumen `dondequeda_data`. Para detener
el servicio sin eliminar la información:

```powershell
docker compose down
```

No utilices `docker compose down -v`, porque eliminaría el volumen de datos.

## Acceso de los alumnos

En una red escolar local, el administrador puede utilizar la IP de la
computadora, por ejemplo `http://192.168.1.20:8080`, y permitir el puerto 8080
en el firewall.

Si los alumnos se conectarán desde otras redes, el backend debe publicarse en
un servidor con dominio y HTTPS. La URL pública se configura en la compilación
de la aplicación Android.

## Verificación de cuentas

- El código contiene 6 dígitos.
- Vence después de 10 minutos.
- Permite un máximo de 5 intentos.
- El reenvío está limitado a una vez por minuto.
- Los códigos se almacenan protegidos mediante hash.
- Una cuenta no puede iniciar sesión antes de verificar el correo.

El modo `console` existe únicamente para pruebas técnicas explícitas. Para un
entorno utilizado por alumnos debe mantenerse `DONDEQUEDA_EMAIL_MODE=smtp`.

## Base de datos y respaldos

Sin Docker, la base se guarda en la ruta indicada por `DONDEQUEDA_DB`. Para
respaldarla, detén temporalmente el backend y copia `dondequeda.db` a una
ubicación segura. La base se crea y actualiza automáticamente sin eliminar los
usuarios existentes.

## Pruebas

```powershell
python -m unittest -v
```

Las pruebas utilizan una base temporal y no modifican la base real.

## Endpoints principales

- `POST /api/auth/register`
- `POST /api/auth/verify-email`
- `POST /api/auth/resend-code`
- `POST /api/auth/login`
- `POST /api/auth/logout`
- `GET /api/me`
- `POST /api/study-sessions`
- `GET /api/study-summary`
- `GET /api/health`

Las rutas privadas utilizan `Authorization: Bearer <token>`.
