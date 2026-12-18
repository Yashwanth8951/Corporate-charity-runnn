"""Small standard-library web server and SQLite API for the charity run site."""

from __future__ import annotations

import csv
import hashlib
import hmac
import http.cookies
import io
import json
import os
import re
import secrets
import sqlite3
import threading
import time
from datetime import datetime, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
DB_PATH = DATA_DIR / "registrations.sqlite3"
HOST = os.environ.get("SITE_HOST", "127.0.0.1")
PORT = int(os.environ.get("SITE_PORT", "8000"))
SESSION_TTL = 8 * 60 * 60
PASSWORD_ITERATIONS = 310_000
MAX_BODY_BYTES = 16_384
PACE_LABELS = {"any": "Decide on the day", "walk": "Walk", "jog": "Jog", "run": "Run"}

SESSIONS: dict[str, tuple[str, float]] = {}
ATTEMPTS: dict[str, list[float]] = {}
RATE_LOCK = threading.Lock()


def connect_db() -> sqlite3.Connection:
    connection = sqlite3.connect(DB_PATH, timeout=10)
    connection.row_factory = sqlite3.Row
    return connection


def initialize_database() -> None:
    DATA_DIR.mkdir(exist_ok=True)
    with connect_db() as connection:
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("""CREATE TABLE IF NOT EXISTS admins (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL COLLATE NOCASE UNIQUE,
            password_salt TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        )""")
        connection.execute("""CREATE TABLE IF NOT EXISTS registrations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            email TEXT NOT NULL COLLATE NOCASE UNIQUE,
            team TEXT NOT NULL DEFAULT '',
            pace TEXT NOT NULL,
            updates INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        )""")
        connection.commit()


def origin_is_same_site(handler: SimpleHTTPRequestHandler) -> bool:
    origin = handler.headers.get("Origin", "")
    if not origin:
        return False
    parsed = urlsplit(origin)
    host = handler.headers.get("Host", "")
    return parsed.scheme in ("http", "https") and parsed.netloc == host and parsed.path == "" and not parsed.query and not parsed.fragment


def rate_allowed(key: str, *, limit: int, window_seconds: int) -> bool:
    now = time.time()
    with RATE_LOCK:
        recent = [stamp for stamp in ATTEMPTS.get(key, []) if now - stamp < window_seconds]
        if len(recent) >= limit:
            ATTEMPTS[key] = recent
            return False
        recent.append(now)
        ATTEMPTS[key] = recent
        return True


class SiteHandler(SimpleHTTPRequestHandler):
    server_version = "RunForGood/1.0"
    sys_version = ""

    def end_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-src https://www.google.com https://maps.google.com; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'")
        super().end_headers()

    def send_json(self, status: int, payload: dict, headers: dict[str, str] | None = None) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        if headers:
            for name, value in headers.items():
                self.send_header(name, value)
        self.end_headers()
        self.wfile.write(raw)

    def read_json(self) -> dict:
        if self.headers.get_content_type() != "application/json":
            raise ValueError("Send this request as JSON.")
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError as exc:
            raise ValueError("Invalid request size.") from exc
        if size < 1 or size > MAX_BODY_BYTES:
            raise ValueError("Request is empty or too large.")
        try:
            value = json.loads(self.rfile.read(size).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("Request body is not valid JSON.") from exc
        if not isinstance(value, dict):
            raise ValueError("Request body must be an object.")
        return value

    def session_email(self) -> str | None:
        cookie = http.cookies.SimpleCookie()
        try:
            cookie.load(self.headers.get("Cookie", ""))
            token = cookie.get("runforgood_session")
            if not token:
                return None
            record = SESSIONS.get(token.value)
            if not record:
                return None
            email, expires = record
            if expires < time.time():
                SESSIONS.pop(token.value, None)
                return None
            return email
        except (http.cookies.CookieError, AttributeError):
            return None

    def require_admin(self) -> str | None:
        email = self.session_email()
        if not email:
            self.send_json(401, {"error": "Please sign in to continue."})
        return email

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        if path == "/api/session":
            email = self.session_email()
            if not email:
                self.send_json(401, {"error": "Not signed in."})
                return
            self.send_json(200, {"email": email})
            return
        if path == "/api/registrations":
            if not self.require_admin():
                return
            with connect_db() as connection:
                rows = connection.execute("SELECT full_name, email, team, pace, updates, created_at FROM registrations ORDER BY created_at DESC, id DESC").fetchall()
            output = []
            for row in rows:
                created_at = datetime.fromisoformat(row["created_at"])
                output.append({
                    "fullName": row["full_name"], "email": row["email"], "team": row["team"],
                    "pace": row["pace"], "paceLabel": PACE_LABELS.get(row["pace"], row["pace"]),
                    "updates": bool(row["updates"]), "createdAt": row["created_at"],
                    "createdAtLabel": created_at.strftime("%b %d, %Y %H:%M UTC")
                })
            self.send_json(200, {"registrations": output})
            return
        if path == "/api/export.csv":
            if not self.require_admin():
                return
            with connect_db() as connection:
                rows = connection.execute("SELECT created_at, full_name, email, team, pace, updates FROM registrations ORDER BY created_at DESC, id DESC").fetchall()
            buffer = io.StringIO(newline="")
            writer = csv.writer(buffer)
            writer.writerow(["Registered (UTC)", "Full name", "Email", "Team", "Participation", "Email updates"])
            for row in rows:
                writer.writerow([row["created_at"], *[self.csv_safe(value) for value in (row["full_name"], row["email"], row["team"], PACE_LABELS.get(row["pace"], row["pace"]), "Yes" if row["updates"] else "No")]])
            raw = buffer.getvalue().encode("utf-8-sig")
            self.send_response(200)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Disposition", 'attachment; filename="run-for-good-registrations.csv"')
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)
            return
        super().do_GET()

    def do_POST(self) -> None:
        path = urlsplit(self.path).path
        if not origin_is_same_site(self):
            self.send_json(403, {"error": "Request origin could not be verified. Reload the page and try again."})
            return
        if path == "/api/registrations":
            self.create_registration()
        elif path == "/api/login":
            self.login()
        elif path == "/api/logout":
            self.logout()
        else:
            self.send_json(404, {"error": "Not found."})

    def create_registration(self) -> None:
        if not rate_allowed(f"registration:{self.client_address[0]}", limit=8, window_seconds=600):
            self.send_json(429, {"error": "Too many attempts. Please wait a few minutes and try again."})
            return
        try:
            data = self.read_json()
        except ValueError as exc:
            self.send_json(400, {"error": str(exc)})
            return

        full_name = " ".join(str(data.get("fullName", "")).split())
        email = str(data.get("email", "")).strip().lower()
        team = " ".join(str(data.get("team", "")).split())
        pace = data.get("pace", "any")
        updates = data.get("updates", False)
        if not full_name or len(full_name) > 100:
            self.send_json(400, {"error": "Enter your name (up to 100 characters)."})
            return
        if len(email) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
            self.send_json(400, {"error": "Enter a valid email address."})
            return
        if len(team) > 100:
            self.send_json(400, {"error": "Team or department must be 100 characters or fewer."})
            return
        if not isinstance(pace, str) or pace not in PACE_LABELS:
            self.send_json(400, {"error": "Choose a valid participation option."})
            return
        if not isinstance(updates, bool):
            self.send_json(400, {"error": "The email updates choice is invalid."})
            return

        created_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        try:
            with connect_db() as connection:
                connection.execute("INSERT INTO registrations (full_name, email, team, pace, updates, created_at) VALUES (?, ?, ?, ?, ?, ?)", (full_name, email, team, pace, int(updates), created_at))
                connection.commit()
        except sqlite3.IntegrityError:
            self.send_json(409, {"error": "This email is already registered. Contact the event organizer if you need to change your details."})
            return
        except sqlite3.Error:
            self.send_json(500, {"error": "We could not save your registration right now. Please try again."})
            return
        self.send_json(201, {"message": "You’re registered! Your details have been saved. We’ll share event updates once they’re confirmed."})

    def login(self) -> None:
        ip = self.client_address[0]
        if not rate_allowed(f"login:{ip}", limit=12, window_seconds=900):
            self.send_json(429, {"error": "Too many sign-in attempts. Wait 15 minutes before trying again."})
            return
        try:
            data = self.read_json()
        except ValueError as exc:
            self.send_json(400, {"error": str(exc)})
            return
        email = str(data.get("email", "")).strip().lower()
        password = data.get("password", "")
        if len(email) > 254 or not isinstance(password, str) or len(password) > 200:
            self.send_json(400, {"error": "Enter a valid email and password."})
            return
        with connect_db() as connection:
            admin = connection.execute("SELECT email, password_salt, password_hash FROM admins WHERE email = ?", (email,)).fetchone()
        valid = False
        if admin:
            check = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(admin["password_salt"]), PASSWORD_ITERATIONS).hex()
            valid = hmac.compare_digest(check, admin["password_hash"])
        if not valid:
            self.send_json(401, {"error": "Email or password is incorrect."})
            return
        token = secrets.token_urlsafe(32)
        SESSIONS[token] = (admin["email"], time.time() + SESSION_TTL)
        cookie = f"runforgood_session={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age={SESSION_TTL}"
        if os.environ.get("COOKIE_SECURE", "0") == "1":
            cookie += "; Secure"
        self.send_json(200, {"email": admin["email"]}, {"Set-Cookie": cookie})

    def logout(self) -> None:
        cookie = http.cookies.SimpleCookie()
        try:
            cookie.load(self.headers.get("Cookie", ""))
            token = cookie.get("runforgood_session")
            if token:
                SESSIONS.pop(token.value, None)
        except http.cookies.CookieError:
            pass
        self.send_json(200, {"message": "Signed out."}, {"Set-Cookie": "runforgood_session=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0"})

    @staticmethod
    def csv_safe(value: str) -> str:
        text = str(value)
        if text.lstrip().startswith(("=", "+", "-", "@")):
            return "'" + text
        return text

    def log_message(self, format: str, *args) -> None:
        # Avoid writing request bodies or personal data to logs.
        super().log_message(format, *args)


def main() -> None:
    initialize_database()
    handler = partial(SiteHandler, directory=str(ROOT))
    server = ThreadingHTTPServer((HOST, PORT), handler)
    print(f"Run for Good website: http://{HOST}:{PORT}")
    print("Press Ctrl+C to stop the local server.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping server…")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
