"""Create an administrator account; the password is requested without echoing."""

import getpass
import hashlib
import re
import secrets
import sqlite3

from server import DB_PATH, PASSWORD_ITERATIONS, initialize_database


def main() -> None:
    initialize_database()
    email = input("Admin email: ").strip().lower()
    if len(email) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        print("Please enter a valid email address.")
        return
    password = getpass.getpass("Create a password (at least 12 characters): ")
    if len(password) < 12:
        print("Use a password with at least 12 characters.")
        return
    confirmation = getpass.getpass("Re-enter the password: ")
    if password != confirmation:
        print("The passwords did not match.")
        return

    salt = secrets.token_bytes(16)
    password_hash = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PASSWORD_ITERATIONS).hex()
    try:
        with sqlite3.connect(DB_PATH) as connection:
            connection.execute(
                "INSERT INTO admins (email, password_salt, password_hash, created_at) VALUES (?, ?, ?, datetime('now'))",
                (email, salt.hex(), password_hash),
            )
            connection.commit()
    except sqlite3.IntegrityError:
        print("An admin with that email already exists.")
        return
    print(f"Admin account created for {email}.")
    print("Keep the password private. Sign in at http://127.0.0.1:8000/admin.html after starting the site.")


if __name__ == "__main__":
    main()
