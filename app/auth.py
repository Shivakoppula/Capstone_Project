import argparse
from contextlib import contextmanager
from dataclasses import dataclass
import getpass
import hashlib
import hmac
import logging
import os
from pathlib import Path
import secrets
import sqlite3
import time
from threading import BoundedSemaphore
from typing import Iterator, Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

logger = logging.getLogger(__name__)
Role = Literal["operator", "viewer"]
_password_checks = BoundedSemaphore(2)


@dataclass(frozen=True)
class AuthSettings:
    database: Path
    origins: frozenset[str]
    secure: bool
    session_seconds: int = 28800

    @property
    def cookie_name(self) -> str:
        return "__Host-netpulse_session" if self.secure else "netpulse_session"

    @classmethod
    def from_env(cls) -> "AuthSettings":
        environment = os.getenv("NETPULSE_ENV", "development")
        if environment not in {"development", "production"}:
            raise ValueError("NETPULSE_ENV must be development or production")
        secure = environment == "production"
        origins = frozenset(
            value.strip()
            for value in os.getenv(
                "NETPULSE_ALLOWED_ORIGINS",
                "http://localhost:8080,http://127.0.0.1:8080,"
                "http://localhost:5173,http://127.0.0.1:5173",
            ).split(",")
            if value.strip()
        )
        if not origins:
            raise ValueError("NETPULSE_ALLOWED_ORIGINS cannot be empty")
        for origin in origins:
            parsed = urlsplit(origin)
            if (
                parsed.scheme not in {"http", "https"} or not parsed.hostname
                or parsed.username or parsed.password or parsed.path
                or parsed.query or parsed.fragment
                or (secure and parsed.scheme != "https")
                or (
                    not secure
                    and parsed.hostname not in {"localhost", "127.0.0.1", "::1", "testserver"}
                )
            ):
                raise ValueError("Configure exact HTTPS origins for production or loopback origins for development")
        database = Path(os.getenv("NETPULSE_AUTH_DB", ".netpulse/auth.sqlite3"))
        return cls(database=database, origins=origins, secure=secure)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=32768, r=8, p=3, maxmem=67108864,
    )
    return f"{salt.hex()}:{derived.hex()}"


def verify_password(password: str, stored: str) -> bool:
    salt, expected = stored.split(":", 1)
    actual = hashlib.scrypt(
        password.encode("utf-8"), salt=bytes.fromhex(salt),
        n=32768, r=8, p=3, maxmem=67108864,
    )
    return hmac.compare_digest(actual.hex(), expected)


class SessionUser(BaseModel):
    username: str
    role: Role


class AuthStore:
    def __init__(self, settings: AuthSettings):
        self.settings = settings
        self._dummy_hash = hash_password(secrets.token_urlsafe(32))

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.settings.database, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def initialize(self) -> None:
        self.settings.database.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        try:
            descriptor = os.open(self.settings.database, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            pass
        else:
            os.close(descriptor)
        with self.connection() as connection:
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS users (
                    username TEXT PRIMARY KEY,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL CHECK (role IN ('operator', 'viewer')),
                    disabled INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS sessions (
                    token_hash TEXT PRIMARY KEY,
                    username TEXT NOT NULL REFERENCES users(username) ON DELETE CASCADE,
                    expires_at INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS sessions_expiry ON sessions(expires_at);
                CREATE TABLE IF NOT EXISTS login_attempts (
                    bucket TEXT PRIMARY KEY,
                    attempts INTEGER NOT NULL,
                    expires_at INTEGER NOT NULL
                );
            """)

    def create_user(self, username: str, password: str, role: Role) -> None:
        if not username or username != username.strip() or len(username) > 64:
            raise ValueError("Username must contain 1-64 characters without surrounding whitespace")
        if len(password) < 12 or len(password) > 128 or not password.strip():
            raise ValueError("Password must contain 12-128 characters and cannot be blank")
        if role not in {"operator", "viewer"}:
            raise ValueError("Role must be operator or viewer")
        password_hash = hash_password(password)
        with self.connection() as connection:
            connection.execute(
                "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
                (username, password_hash, role),
            )

    def disable_user(self, username: str) -> None:
        with self.connection() as connection:
            result = connection.execute("UPDATE users SET disabled = 1 WHERE username = ?", (username,))
            if result.rowcount != 1:
                raise ValueError("User does not exist")
            connection.execute("DELETE FROM sessions WHERE username = ?", (username,))

    def authenticate(self, username: str, password: str, address: str) -> tuple[SessionUser, str]:
        now = int(time.time())
        bucket = hashlib.sha256(f"{address}\0{username}".encode()).hexdigest()
        address_bucket = hashlib.sha256(f"address\0{address}".encode()).hexdigest()
        throttled = False
        with self.connection() as connection:
            connection.execute("DELETE FROM login_attempts WHERE expires_at <= ?", (now,))
            for key, limit in [(bucket, 5), (address_bucket, 100)]:
                connection.execute(
                    "INSERT INTO login_attempts VALUES (?, 1, ?) "
                    "ON CONFLICT(bucket) DO UPDATE SET attempts = attempts + 1",
                    (key, now + 300),
                )
                attempts = connection.execute(
                    "SELECT attempts FROM login_attempts WHERE bucket = ?", (key,),
                ).fetchone()["attempts"]
                throttled = throttled or attempts > limit
            user = connection.execute(
                "SELECT username, role, password_hash, disabled FROM users WHERE username = ?",
                (username,),
            ).fetchone()
        if throttled:
            logger.warning("Sign-in throttled")
            raise HTTPException(429, "Too many sign-in attempts. Try again later.", headers={"Retry-After": "300"})
        if not _password_checks.acquire(blocking=False):
            raise HTTPException(429, "Sign-in is busy. Try again shortly.", headers={"Retry-After": "1"})
        try:
            valid = verify_password(password, user["password_hash"] if user else self._dummy_hash)
        finally:
            _password_checks.release()
        if not valid or user is None or user["disabled"]:
            logger.warning("Sign-in rejected")
            raise HTTPException(401, "Invalid username or password")
        token = secrets.token_urlsafe(32)
        with self.connection() as connection:
            connection.execute("DELETE FROM login_attempts WHERE bucket = ?", (bucket,))
            connection.execute("DELETE FROM sessions WHERE expires_at <= ?", (now,))
            connection.execute(
                "INSERT INTO sessions VALUES (?, ?, ?)",
                (hashlib.sha256(token.encode()).hexdigest(), username, now + self.settings.session_seconds),
            )
        return SessionUser(username=user["username"], role=user["role"]), token

    def session_user(self, token: str) -> SessionUser | None:
        if len(token) != 43:
            return None
        with self.connection() as connection:
            user = connection.execute(
                "SELECT users.username, users.role FROM sessions JOIN users USING (username) "
                "WHERE token_hash = ? AND expires_at > ? AND disabled = 0",
                (hashlib.sha256(token.encode()).hexdigest(), int(time.time())),
            ).fetchone()
        return SessionUser(username=user["username"], role=user["role"]) if user else None

    def revoke(self, token: str) -> None:
        with self.connection() as connection:
            connection.execute(
                "DELETE FROM sessions WHERE token_hash = ?", (hashlib.sha256(token.encode()).hexdigest(),),
            )


def require_origin(request: Request) -> None:
    if request.headers.get("origin") not in request.app.state.auth_store.settings.origins:
        raise HTTPException(403, "Request origin is not allowed")


def require_user(request: Request) -> SessionUser:
    store: AuthStore = request.app.state.auth_store
    token = request.cookies.get(store.settings.cookie_name, "")
    user = store.session_user(token)
    if user is None:
        raise HTTPException(401, "Sign in to continue")
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        require_origin(request)
    return user


def require_operator(user: SessionUser = Depends(require_user)) -> SessionUser:
    if user.role != "operator":
        raise HTTPException(403, "Operator access is required")
    return user


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/login", response_model=SessionUser)
def login(payload: LoginRequest, request: Request, response: Response) -> SessionUser:
    require_origin(request)
    store: AuthStore = request.app.state.auth_store
    address = request.client.host if request.client else "unknown"
    user, token = store.authenticate(payload.username, payload.password, address)
    old_token = request.cookies.get(store.settings.cookie_name)
    if old_token:
        store.revoke(old_token)
    response.set_cookie(
        store.settings.cookie_name, token, max_age=store.settings.session_seconds,
        httponly=True, secure=store.settings.secure, samesite="strict", path="/",
    )
    logger.info("Sign-in succeeded")
    return user


@router.get("/session", response_model=SessionUser)
def session(user: SessionUser = Depends(require_user)) -> SessionUser:
    return user


@router.post("/logout")
def logout(request: Request, response: Response, user: SessionUser = Depends(require_user)) -> dict[str, str]:
    store: AuthStore = request.app.state.auth_store
    store.revoke(request.cookies[store.settings.cookie_name])
    response.delete_cookie(
        store.settings.cookie_name, path="/", secure=store.settings.secure,
        httponly=True, samesite="strict",
    )
    logger.info("Sign-out succeeded")
    return {"status": "signed out"}


def main() -> None:
    from dotenv import load_dotenv

    load_dotenv()
    parser = argparse.ArgumentParser(description="Manage local NetPulse sign-in accounts")
    parser.add_argument("action", choices=["create-user", "disable-user"])
    args = parser.parse_args()
    store = AuthStore(AuthSettings.from_env())
    store.initialize()
    username = input("Username: ").strip()
    try:
        if args.action == "create-user":
            role = input("Role (operator/viewer): ").strip()
            if role not in {"operator", "viewer"}:
                parser.error("Choose operator or viewer")
            password = getpass.getpass("Password (at least 12 characters): ")
            if password != getpass.getpass("Confirm password: "):
                parser.error("Passwords do not match")
            store.create_user(username, password, role)
            print("Account created.")
        else:
            store.disable_user(username)
            print("Account disabled and its sessions revoked.")
    except (ValueError, sqlite3.IntegrityError) as error:
        parser.exit(1, f"Account operation failed: {error}\n")


if __name__ == "__main__":
    main()
