"""Export non-sensitive registered user records for project documentation."""

from __future__ import annotations

from pathlib import Path

from .app_paths import get_paths
from .auth import DEFAULT_ADMIN_PASSWORD, DEFAULT_ADMIN_USER, verify_password
from .db import Database


def export_registered_users(db: Database, output_path: Path | None = None) -> Path:
    path = output_path or (get_paths().root / "docs" / "注册用户登记.md")
    path.parent.mkdir(parents=True, exist_ok=True)
    users = db.list_users()
    lines = [
        "# 注册用户登记",
        "",
        "这份文档用于课程展示和本机账户登记。系统实际只保存密码哈希；除默认管理员初始密码外，普通用户密码不会被程序反向导出。",
        "",
        "| ID | 用户名 | 角色 | 状态 | 注册时间 | 密码/备注 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for user in users:
        active = "启用" if int(user.get("active", 0)) else "停用"
        role = "管理员" if user.get("role") == "admin" else "普通用户"
        password_note = password_note_for_user(db, str(user.get("username", "")))
        lines.append(
            f"| {user.get('id', '')} | {user.get('username', '')} | {role} | {active} | {user.get('created_at', '')} | {password_note} |"
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def password_note_for_user(db: Database, username: str) -> str:
    if username == DEFAULT_ADMIN_USER:
        user = db.get_user_by_username(username)
        if user and verify_password(DEFAULT_ADMIN_PASSWORD, str(user.get("password_hash", ""))):
            return DEFAULT_ADMIN_PASSWORD
        return "已修改，未登记明文"
    return "未保存明文，需要重置或手动登记"
