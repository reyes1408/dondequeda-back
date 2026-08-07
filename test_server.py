import json
import os
import re
import sqlite3
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

temporary_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
temporary_db.close()
os.environ["DONDEQUEDA_DB"] = temporary_db.name

from app import config, mailer, security  # noqa: E402
from app.database import connect, init_db  # noqa: E402
from app.http_handler import ApiHandler  # noqa: E402


class BackendSecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        config.DB_PATH = Path(temporary_db.name)
        init_db()
        cls.sent_codes = {}
        cls.original_sender = mailer.send_verification_code
        mailer.send_verification_code = lambda email, name, code: cls.sent_codes.__setitem__(email, code)
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), ApiHandler)
        cls.base_url = f"http://127.0.0.1:{cls.httpd.server_address[1]}"
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.thread.join(timeout=2)
        mailer.send_verification_code = cls.original_sender
        Path(temporary_db.name).unlink(missing_ok=True)

    @classmethod
    def post(cls, path, body, expected_error=None, headers=None):
        request_headers = {"Content-Type": "application/json"}
        request_headers.update(headers or {})
        request = urllib.request.Request(
            cls.base_url + path,
            data=json.dumps(body).encode(),
            headers=request_headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=3) as response:
                return response.status, json.loads(response.read())
        except urllib.error.HTTPError as error:
            try:
                payload = json.loads(error.read())
                if expected_error is None:
                    raise
                return error.code, payload
            finally:
                error.close()

    @classmethod
    def get(cls, path, headers=None):
        request = urllib.request.Request(cls.base_url + path, headers=headers or {}, method="GET")
        with urllib.request.urlopen(request, timeout=3) as response:
            return response.status, json.loads(response.read())

    def test_password_hash_is_salted_and_verifiable(self):
        first = security.hash_password("una-clave-segura")
        second = security.hash_password("una-clave-segura")
        self.assertNotEqual(first, second)
        self.assertTrue(security.verify_password("una-clave-segura", first))
        self.assertFalse(security.verify_password("otra-clave", first))

    def test_database_enforces_unique_emails(self):
        with connect() as db:
            db.execute(
                "INSERT INTO users(name,email,password_hash,created_at) VALUES(?,?,?,?)",
                ("Ana", "ana@example.com", "hash", security.utc_now()),
            )
            with self.assertRaises(Exception):
                db.execute(
                    "INSERT INTO users(name,email,password_hash,created_at) VALUES(?,?,?,?)",
                    ("Otra Ana", "ANA@example.com", "hash", security.utc_now()),
                )

    def test_verification_code_is_six_digits_and_is_not_stored_in_plain_text(self):
        with connect() as db:
            cursor = db.execute(
                "INSERT INTO users(name,email,password_hash,created_at) VALUES(?,?,?,?)",
                ("Luis", "luis@example.com", "hash", security.utc_now()),
            )
            code = security.create_verification_code(db, cursor.lastrowid)
            stored = db.execute(
                "SELECT code_hash FROM email_verification_codes WHERE user_id=?", (cursor.lastrowid,)
            ).fetchone()["code_hash"]
            self.assertTrue(re.fullmatch(r"\d{6}", code))
            self.assertNotEqual(code, stored)
            self.assertEqual(security.hash_verification_code(cursor.lastrowid, code), stored)

    def test_new_users_are_unverified_by_default(self):
        with connect() as db:
            cursor = db.execute(
                "INSERT INTO users(name,email,password_hash,created_at) VALUES(?,?,?,?)",
                ("Eva", "eva@example.com", "hash", security.utc_now()),
            )
            user = db.execute("SELECT * FROM users WHERE id=?", (cursor.lastrowid,)).fetchone()
            self.assertEqual(0, user["email_verified"])

    def test_complete_registration_requires_email_verification(self):
        email = "registro@example.com"
        status, registration = self.post("/api/auth/register", {
            "name": "Registro", "email": email, "password": "segura123"
        })
        self.assertEqual(201, status)
        self.assertTrue(registration["verificationRequired"])
        self.assertNotIn("token", registration)

        status, blocked = self.post(
            "/api/auth/login", {"email": email, "password": "segura123"}, expected_error=403
        )
        self.assertEqual(403, status)
        self.assertEqual("EMAIL_NOT_VERIFIED", blocked["code"])

        status, verified = self.post("/api/auth/verify-email", {
            "email": email, "code": self.sent_codes[email]
        })
        self.assertEqual(200, status)
        self.assertIn("token", verified)

        status, login = self.post("/api/auth/login", {
            "email": email, "password": "segura123"
        })
        self.assertEqual(200, status)
        self.assertIn("token", login)

        auth = {"Authorization": f"Bearer {login['token']}"}
        status, _ = self.post("/api/study-sessions", {
            "clientSessionId": "integration-session",
            "countryId": "mx",
            "studiedOn": "2026-08-07",
            "durationSeconds": 90,
            "correctAnswers": 8,
            "totalQuestions": 10,
        }, headers=auth)
        self.assertEqual(201, status)
        status, summary = self.get(
            "/api/study-summary?start=2026-08-04&end=2026-08-10", headers=auth
        )
        self.assertEqual(200, status)
        self.assertEqual(90, summary["days"][0]["seconds"])

    def test_existing_database_is_migrated_without_deleting_users(self):
        old_file = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        old_file.close()
        old_path = Path(old_file.name)
        original_path = config.DB_PATH
        try:
            raw = sqlite3.connect(old_path)
            raw.execute(
                "CREATE TABLE users(id INTEGER PRIMARY KEY,name TEXT NOT NULL,email TEXT NOT NULL UNIQUE,password_hash TEXT NOT NULL,created_at TEXT NOT NULL)"
            )
            raw.execute(
                "INSERT INTO users VALUES(1,'Anterior','anterior@example.com','hash',?)",
                (security.utc_now(),),
            )
            raw.commit()
            raw.close()
            config.DB_PATH = old_path
            init_db()
            with connect() as db:
                columns = {row["name"] for row in db.execute("PRAGMA table_info(users)")}
                user = db.execute("SELECT * FROM users WHERE id=1").fetchone()
                self.assertIn("email_verified", columns)
                self.assertEqual("anterior@example.com", user["email"])
                self.assertEqual(0, user["email_verified"])
        finally:
            config.DB_PATH = original_path
            old_path.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
