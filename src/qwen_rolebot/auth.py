"""Local account and permission service."""

from __future__ import annotations

import hashlib
import hmac
import os
from dataclasses import dataclass

from .db import Database


DEFAULT_ADMIN_USER = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123456"


class AuthError(RuntimeError):
    """Raised for local account and permission failures."""


def hash_password(password: str, iterations: int = 200_000) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"pbkdf2_sha256${iterations}${salt.hex()}${digest.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, iteration_text, salt_hex, digest_hex = encoded.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt_hex),
            int(iteration_text),
        )
        return hmac.compare_digest(digest.hex(), digest_hex)
    except (ValueError, OSError):
        return False


@dataclass(frozen=True)
class UserSession:
    user_id: int
    username: str
    role: str

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


class AuthService:
    def __init__(self, db: Database):
        self.db = db

    def ensure_default_admin(self) -> None:
        if self.db.get_user_by_username(DEFAULT_ADMIN_USER):
            return
        self.db.add_user(DEFAULT_ADMIN_USER, hash_password(DEFAULT_ADMIN_PASSWORD), "admin")
        self.db.log_event("INFO", "auth", "created default admin account")

    def register(self, username: str, password: str, role: str = "user") -> int:
        username = username.strip()
        if not username or len(username) < 3:
            raise AuthError("用户名至少需要 3 个字符。")
        if len(password) < 6:
            raise AuthError("密码至少需要 6 个字符。")
        if role not in {"admin", "user"}:
            raise AuthError("用户角色不合法。")
        if self.db.get_user_by_username(username):
            raise AuthError("用户名已存在。")
        user_id = self.db.add_user(username, hash_password(password), role)
        self.db.log_event("INFO", "auth", f"registered user: {username}")
        return user_id

    def login(self, username: str, password: str) -> UserSession:
        user = self.db.get_user_by_username(username.strip())
        if not user or not verify_password(password, user["password_hash"]):
            raise AuthError("用户名或密码错误。")
        if not int(user["active"]):
            raise AuthError("该账号已被停用。")
        self.db.log_event("INFO", "auth", f"user logged in: {user['username']}")
        return UserSession(int(user["id"]), user["username"], user["role"])

    def change_password(self, session: UserSession, old_password: str, new_password: str) -> None:
        user = self.db.get_user_by_id(session.user_id)
        if not user or not verify_password(old_password, user["password_hash"]):
            raise AuthError("原密码不正确。")
        if len(new_password) < 6:
            raise AuthError("新密码至少需要 6 个字符。")
        self.db.update_password(session.user_id, hash_password(new_password))
        self.db.log_event("INFO", "auth", f"password changed: {session.username}")
