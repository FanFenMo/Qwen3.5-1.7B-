"""Tkinter user interface for the role-play bot."""

from __future__ import annotations

import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Any

from .app_paths import ensure_runtime_dirs
from .auth import AuthError, AuthService, UserSession
from .crawler import (
    RoleCrawlerPlanner,
    crawl_clean_export,
    default_output_path,
    default_url_file_for_role,
    discover_crawl_candidates,
    load_urls_from_file,
    safe_role_filename,
)
from .db import Database
from .llm_core import LocalLLM
from .logging_config import setup_logging
from .memory import MemoryService
from .role_dataset_builder import default_roleplay_dataset_path
from .role_cards import RoleCardService, default_adapter_path_for_role
from .role_research import RoleResearchConfig, research_role
from .tool_executor import ToolExecutor
from .training import FineTuneConfig, train_qwen_lora
from .user_registry import export_registered_users


class RoleBotApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("百答 - Qwen3-1.7B")
        self.geometry("980x680")
        self.minsize(860, 560)

        self.paths = ensure_runtime_dirs()
        self.logger = setup_logging()
        self.db = Database(self.paths.db_path)
        self.db.initialize()
        self.auth = AuthService(self.db)
        self.auth.ensure_default_admin()
        self.role_service = RoleCardService(self.db)
        self.role_service.ensure_defaults()
        self.memory_service = MemoryService(self.db)
        self.tool_executor = ToolExecutor(self.db)
        self.llm = LocalLLM()

        self.session: UserSession | None = None
        self.role_cards: list[dict[str, Any]] = []
        self.role_name_var = tk.StringVar()
        self.login_username = tk.StringVar()
        self.login_password = tk.StringVar()

        self.show_login()
        self.clean_demo_chat_noise()
        self.refresh_user_registry()

    def clear(self) -> None:
        for child in self.winfo_children():
            child.destroy()

    def show_login(self) -> None:
        self.clear()
        frame = ttk.Frame(self, padding=30)
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text="百答", font=("Microsoft YaHei UI", 20, "bold")).pack(anchor="w")
        ttk.Label(
            frame,
            text="使用本地账户登录，或在本机注册普通用户。",
        ).pack(anchor="w", pady=(8, 24))

        form = ttk.Frame(frame)
        form.pack(anchor="w")
        ttk.Label(form, text="用户名").grid(row=0, column=0, sticky="w", pady=6)
        ttk.Entry(form, textvariable=self.login_username, width=30).grid(row=0, column=1, pady=6)
        ttk.Label(form, text="密码").grid(row=1, column=0, sticky="w", pady=6)
        ttk.Entry(form, textvariable=self.login_password, width=30, show="*").grid(row=1, column=1, pady=6)

        buttons = ttk.Frame(frame)
        buttons.pack(anchor="w", pady=18)
        ttk.Button(buttons, text="登录", command=self.handle_login).pack(side="left", padx=(0, 8))
        ttk.Button(buttons, text="注册普通用户", command=self.handle_register).pack(side="left")

    def handle_login(self) -> None:
        try:
            self.session = self.auth.login(self.login_username.get(), self.login_password.get())
        except AuthError as exc:
            messagebox.showerror("登录失败", str(exc))
            return
        self.show_main()

    def handle_register(self) -> None:
        try:
            self.auth.register(self.login_username.get(), self.login_password.get(), "user")
        except AuthError as exc:
            messagebox.showerror("注册失败", str(exc))
            return
        self.refresh_user_registry()
        messagebox.showinfo("注册成功", "普通用户已创建，可以直接登录。")

    def clean_demo_chat_noise(self) -> None:
        removed = self.db.delete_test_chat_messages()
        if removed:
            self.db.log_event("INFO", "chat", f"removed demo smoke test messages: {removed}")

    def refresh_user_registry(self) -> None:
        path = export_registered_users(self.db)
        self.db.log_event("INFO", "user", f"exported registered user registry: {path}")

    def show_main(self) -> None:
        self.clear()
        self.refresh_role_cards()

        header = ttk.Frame(self, padding=(14, 10))
        header.pack(fill="x")
        ttk.Label(
            header,
            text=f"当前用户：{self.session.username}（{self.session.role}）",
            font=("Microsoft YaHei UI", 11, "bold"),
        ).pack(side="left")
        ttk.Button(header, text="修改密码", command=self.show_change_password).pack(side="right", padx=(8, 0))
        ttk.Button(header, text="退出登录", command=self.show_login).pack(side="right")

        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self.build_chat_tab()
        self.build_role_tab()
        self.build_crawler_tab()
        self.build_training_tab()
        if self.session and self.session.is_admin:
            self.build_admin_tab()

    def refresh_role_cards(self) -> None:
        self.role_cards = self.role_service.list_cards()
        if self.role_cards and not self.role_name_var.get():
            self.role_name_var.set(self.role_cards[0]["name"])

    def current_role_card(self) -> dict[str, Any]:
        for card in self.role_cards:
            if card["name"] == self.role_name_var.get():
                return card
        return self.role_cards[0]

    def role_card_by_name(self, name: str) -> dict[str, Any]:
        for card in self.role_cards:
            if card["name"] == name:
                return card
        return self.role_cards[0]

    def build_chat_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=12)
        self.notebook.add(tab, text="聊天")

        top = ttk.Frame(tab)
        top.pack(fill="x")
        ttk.Label(top, text="角色卡").pack(side="left")
        self.role_combo = ttk.Combobox(
            top,
            textvariable=self.role_name_var,
            values=[card["name"] for card in self.role_cards],
            state="readonly",
            width=24,
        )
        self.role_combo.pack(side="left", padx=8)
        ttk.Button(top, text="刷新历史", command=self.refresh_chat_history).pack(side="left")

        self.chat_text = tk.Text(tab, height=22, wrap="word", state="disabled")
        self.chat_text.pack(fill="both", expand=True, pady=10)

        input_frame = ttk.Frame(tab)
        input_frame.pack(fill="x")
        self.chat_input = tk.Text(input_frame, height=4, wrap="word")
        self.chat_input.pack(side="left", fill="x", expand=True)
        ttk.Button(input_frame, text="发送", command=self.handle_send).pack(side="left", padx=(10, 0), fill="y")

        self.refresh_chat_history()

    def refresh_chat_history(self) -> None:
        if not self.session:
            return
        self.chat_text.configure(state="normal")
        self.chat_text.delete("1.0", "end")
        messages = [
            item
            for item in self.db.get_recent_messages(self.session.user_id, limit=80)
            if str(item.get("content", "")).strip().lower() not in {"smoke test", "smoketest"}
        ][-30:]
        for item in messages:
            label = "你" if item["sender"] == "user" else "助手"
            self.chat_text.insert("end", f"{label}：{item['content']}\n\n")
        self.chat_text.configure(state="disabled")
        self.chat_text.see("end")

    def append_chat(self, label: str, content: str) -> None:
        self.chat_text.configure(state="normal")
        self.chat_text.insert("end", f"{label}：{content}\n\n")
        self.chat_text.configure(state="disabled")
        self.chat_text.see("end")

    def handle_send(self) -> None:
        if not self.session:
            return
        message = self.chat_input.get("1.0", "end").strip()
        if not message:
            return
        if message.strip().lower() in {"smoke test", "smoketest"}:
            self.chat_input.delete("1.0", "end")
            self.clean_demo_chat_noise()
            self.refresh_chat_history()
            return
        self.chat_input.delete("1.0", "end")
        role_card = self.current_role_card()
        role_card_id = int(role_card["id"])
        self.db.add_chat_message(self.session.user_id, role_card_id, "user", message)
        self.append_chat("你", message)

        memory_summary = self.memory_service.maybe_update_summary(self.session.user_id, role_card_id)
        history = self.db.get_recent_messages(self.session.user_id, limit=4, role_card_id=role_card_id)
        result = self.llm.chat(message, role_card, history, memory_summary=memory_summary)
        reply = result.text
        if result.tool_request:
            tool_result = self.tool_executor.execute(
                self.session.user_id,
                result.tool_request["name"],
                result.tool_request.get("args", {}),
            )
            reply += "\n\n工具结果：" + tool_result.message
        self.db.add_chat_message(self.session.user_id, role_card_id, "assistant", reply)
        self.memory_service.maybe_update_summary(self.session.user_id, role_card_id)
        self.append_chat("助手", reply)

    def build_role_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=12)
        self.notebook.add(tab, text="角色卡")

        current_card = self.current_role_card()
        self.role_edit_select_var = tk.StringVar(value=current_card["name"])
        ttk.Label(tab, text="选择要编辑的角色卡").grid(row=0, column=0, sticky="w", pady=4)
        self.role_edit_combo = ttk.Combobox(
            tab,
            textvariable=self.role_edit_select_var,
            values=[card["name"] for card in self.role_cards],
            state="readonly",
            width=36,
        )
        self.role_edit_combo.grid(row=0, column=1, sticky="ew", pady=4)
        self.role_edit_combo.bind("<<ComboboxSelected>>", lambda event: self.load_role_editor_card())

        ttk.Label(tab, text="角色名称").grid(row=1, column=0, sticky="w", pady=4)
        self.role_edit_name = tk.StringVar(value=current_card["name"])
        ttk.Entry(tab, textvariable=self.role_edit_name, width=40).grid(row=1, column=1, sticky="ew", pady=4)

        self.role_fields: dict[str, tk.Text] = {}
        labels = [
            ("persona", "人设"),
            ("tone", "语气"),
            ("boundaries", "安全边界"),
            ("tool_policy", "工具策略"),
            ("skill_pack", "专长知识包"),
            ("model_preset", "推理预设 JSON"),
            ("adapter_path", "QLoRA Adapter 路径"),
        ]
        for row, (key, label) in enumerate(labels, start=2):
            ttk.Label(tab, text=label).grid(row=row, column=0, sticky="nw", pady=4)
            text = tk.Text(tab, height=2 if key == "adapter_path" else (3 if key == "model_preset" else 4), wrap="word")
            text.grid(row=row, column=1, sticky="nsew", pady=4)
            text.insert("1.0", str(current_card.get(key, "")))
            self.role_fields[key] = text

        ttk.Button(tab, text="保存角色卡", command=self.save_role_card).grid(row=9, column=1, sticky="e", pady=10)
        tab.columnconfigure(1, weight=1)
        for row in range(2, 9):
            tab.rowconfigure(row, weight=1)

    def load_role_editor_card(self) -> None:
        if not hasattr(self, "role_edit_name"):
            return
        card = self.role_card_by_name(self.role_edit_select_var.get())
        self.role_edit_name.set(str(card.get("name", "")))
        for key, widget in self.role_fields.items():
            widget.delete("1.0", "end")
            widget.insert("1.0", str(card.get(key, "")))

    def save_role_card(self) -> None:
        card = {
            "name": self.role_edit_name.get(),
            "persona": self.role_fields["persona"].get("1.0", "end").strip(),
            "tone": self.role_fields["tone"].get("1.0", "end").strip(),
            "boundaries": self.role_fields["boundaries"].get("1.0", "end").strip(),
            "tool_policy": self.role_fields["tool_policy"].get("1.0", "end").strip(),
            "skill_pack": self.role_fields["skill_pack"].get("1.0", "end").strip(),
            "model_preset": self.role_fields["model_preset"].get("1.0", "end").strip(),
            "adapter_path": self.role_fields["adapter_path"].get("1.0", "end").strip(),
        }
        try:
            self.role_service.save_card(card)
        except ValueError as exc:
            messagebox.showerror("保存失败", str(exc))
            return
        self.refresh_role_cards()
        self.role_name_var.set(card["name"])
        if hasattr(self, "role_edit_combo"):
            self.role_edit_combo["values"] = [item["name"] for item in self.role_cards]
            self.role_edit_select_var.set(card["name"])
            self.load_role_editor_card()
        if hasattr(self, "role_combo"):
            self.role_combo["values"] = [item["name"] for item in self.role_cards]
        if hasattr(self, "crawler_role_combo_widget"):
            self.crawler_role_combo_widget["values"] = [item["name"] for item in self.role_cards]
        if hasattr(self, "training_role_var"):
            self.training_role_combo["values"] = [item["name"] for item in self.role_cards]
        self.db.log_event("INFO", "role", f"saved role card: {card['name']}")
        messagebox.showinfo("已保存", "角色卡已写入 SQLite。")

    def build_crawler_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=12)
        self.notebook.add(tab, text="资料采集")

        self.crawler_role_var = tk.StringVar(value=self.role_name_var.get() or self.role_cards[0]["name"])
        self.crawler_output_var = tk.StringVar()
        self.crawler_audit_var = tk.StringVar(value="rules")
        self.research_keyword_var = tk.StringVar()
        self.research_mode_var = tk.StringVar(value="选择现有角色卡")

        ttk.Label(tab, text="现有角色卡").grid(row=0, column=0, sticky="w", pady=5)
        self.crawler_role_combo_widget = ttk.Combobox(
            tab,
            textvariable=self.crawler_role_var,
            values=[card["name"] for card in self.role_cards],
            state="readonly",
            width=24,
        )
        self.crawler_role_combo_widget.grid(row=0, column=1, sticky="w", pady=5)
        self.crawler_role_combo_widget.bind("<<ComboboxSelected>>", lambda event: self.refresh_crawler_defaults())

        ttk.Label(tab, text="审核模式").grid(row=0, column=2, sticky="e", padx=(16, 6), pady=5)
        ttk.Combobox(
            tab,
            textvariable=self.crawler_audit_var,
            values=["rules", "hybrid"],
            state="readonly",
            width=10,
        ).grid(row=0, column=3, sticky="w", pady=5)

        ttk.Label(tab, text="角色途径").grid(row=1, column=0, sticky="w", pady=5)
        mode_combo = ttk.Combobox(
            tab,
            textvariable=self.research_mode_var,
            values=["选择现有角色卡", "新建角色卡"],
            state="readonly",
        )
        mode_combo.grid(row=1, column=1, columnspan=3, sticky="ew", pady=5)
        mode_combo.bind("<<ComboboxSelected>>", lambda event: self.update_crawler_mode_state())

        ttk.Label(tab, text="角色关键词 / 新角色名").grid(row=2, column=0, sticky="w", pady=5)
        keyword_entry = ttk.Entry(tab, textvariable=self.research_keyword_var)
        keyword_entry.grid(row=2, column=1, columnspan=3, sticky="ew", pady=5)
        self.research_keyword_var.trace_add("write", lambda *args: self.refresh_crawler_output_name())

        ttk.Label(tab, text="角色数据需求").grid(row=3, column=0, sticky="nw", pady=5)
        self.crawler_requirement_text = tk.Text(tab, height=4, wrap="word")
        self.crawler_requirement_text.grid(row=3, column=1, columnspan=3, sticky="nsew", pady=5)
        self.crawler_requirement_text.insert(
            "1.0",
            "围绕当前角色卡，抓取可用于 QLoRA 微调的事实资料和原创问答素材，去掉版权、目录、广告和重复内容。",
        )

        ttk.Label(tab, text="资料 URL（可选）").grid(row=4, column=0, sticky="nw", pady=5)
        self.crawler_url_text = tk.Text(tab, height=7, wrap="word")
        self.crawler_url_text.grid(row=4, column=1, columnspan=3, sticky="nsew", pady=5)

        ttk.Label(tab, text="最终训练 JSONL").grid(row=5, column=0, sticky="w", pady=5)
        ttk.Entry(tab, textvariable=self.crawler_output_var).grid(row=5, column=1, columnspan=3, sticky="ew", pady=5)

        buttons = ttk.Frame(tab)
        buttons.grid(row=6, column=1, columnspan=3, sticky="e", pady=8)
        ttk.Button(buttons, text="生成爬取计划", command=self.generate_crawler_plan).pack(side="left", padx=(0, 8))
        ttk.Button(buttons, text="自动寻找网站", command=self.start_auto_find_crawler_sites).pack(side="left", padx=(0, 8))
        ttk.Button(buttons, text="只爬取清洗资料", command=self.start_crawler_thread).pack(side="left")
        ttk.Button(buttons, text="生成角色卡/训练 JSONL", command=lambda: self.start_role_research_thread(False)).pack(side="left", padx=(8, 0))
        ttk.Button(buttons, text="生成并开始微调", command=lambda: self.start_role_research_thread(True)).pack(side="left", padx=(8, 0))

        self.crawler_log = tk.Text(tab, height=12, wrap="word")
        self.crawler_log.grid(row=7, column=0, columnspan=4, sticky="nsew", pady=(8, 0))

        tab.columnconfigure(1, weight=1)
        tab.columnconfigure(3, weight=1)
        tab.rowconfigure(4, weight=1)
        tab.rowconfigure(7, weight=1)
        self.refresh_crawler_defaults()
        self.update_crawler_mode_state()

    def refresh_crawler_defaults(self) -> None:
        role_name = self.crawler_role_var.get() if hasattr(self, "crawler_role_var") else ""
        if not role_name:
            return
        self.refresh_crawler_output_name()
        source_file = default_url_file_for_role(role_name)
        if source_file and hasattr(self, "crawler_url_text"):
            current = self.crawler_url_text.get("1.0", "end").strip()
            if not current:
                self.crawler_url_text.insert("1.0", "\n".join(load_urls_from_file(source_file)))

    def update_crawler_mode_state(self) -> None:
        if not hasattr(self, "crawler_role_combo_widget"):
            return
        new_role = self.research_mode_var.get().startswith("新建")
        self.crawler_role_combo_widget.configure(state="disabled" if new_role else "readonly")
        self.refresh_crawler_output_name()

    def crawler_target_role_name(self) -> str:
        keyword = self.research_keyword_var.get().strip()
        if self.research_mode_var.get().startswith("新建"):
            return keyword or "新角色"
        return self.crawler_role_var.get() or "角色"

    def crawler_dataset_output_path(self) -> Path:
        keyword = self.research_keyword_var.get().strip()
        role_name = self.crawler_target_role_name()
        if self.research_mode_var.get().startswith("新建"):
            return default_roleplay_dataset_path(role_name)
        if keyword:
            filename = f"{safe_role_filename(role_name)}_{safe_role_filename(keyword)}_roleplay_sft.jsonl"
            return Path("datasets") / "role_research" / filename
        return default_roleplay_dataset_path(role_name)

    def refresh_crawler_output_name(self) -> None:
        if hasattr(self, "crawler_output_var"):
            self.crawler_output_var.set(str(self.crawler_dataset_output_path()))

    def crawler_urls(self) -> list[str]:
        return [
            line.strip()
            for line in self.crawler_url_text.get("1.0", "end").splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]

    def build_crawler_plan(self):
        role_card = self.role_card_by_name(self.crawler_role_var.get())
        crawl_name = self.research_keyword_var.get().strip() or str(role_card["name"])
        output_path = default_output_path(crawl_name)
        requirement = self.crawler_requirement_text.get("1.0", "end").strip()
        return RoleCrawlerPlanner(role_card, requirement).build_plan(
            urls=self.crawler_urls(),
            output_path=output_path,
            audit_mode=self.crawler_audit_var.get(),
        )

    def append_crawler_log(self, text: str) -> None:
        self.crawler_log.insert("end", text.rstrip() + "\n\n")
        self.crawler_log.see("end")

    def generate_crawler_plan(self) -> None:
        plan = self.build_crawler_plan()
        self.crawler_log.delete("1.0", "end")
        if not plan.urls and self.research_keyword_var.get().strip():
            self.append_crawler_log("当前没有手动 URL；点击“开始爬取生成 JSONL”时会先按关键词自动寻找资料网站。")
        self.append_crawler_log(plan.to_markdown())

    def start_auto_find_crawler_sites(self) -> None:
        keyword = self.research_keyword_var.get().strip()
        if not keyword:
            messagebox.showwarning("缺少关键词", "请先输入角色关键词，例如：守岸人。")
            return
        self.crawler_log.delete("1.0", "end")
        self.append_crawler_log(f"开始根据关键词“{keyword}”自动寻找资料网站。")
        thread = threading.Thread(
            target=self.run_auto_find_crawler_sites,
            args=(keyword, self.crawler_requirement_text.get("1.0", "end").strip(), self.crawler_urls()),
            daemon=True,
        )
        thread.start()

    def run_auto_find_crawler_sites(self, keyword: str, requirement: str, seed_urls: list[str]) -> None:
        try:
            candidates = discover_crawl_candidates(
                keyword,
                requirement=requirement,
                seed_urls=seed_urls,
                max_sources=12,
                timeout=20,
                search_web=True,
            )
            self.after(0, lambda: self.on_auto_find_crawler_sites_done(candidates))
        except Exception as exc:
            message = "自动寻找网站失败：" + str(exc)
            self.db.log_event("ERROR", "crawler", message)
            self.after(0, lambda: self.append_crawler_log(message))

    def on_auto_find_crawler_sites_done(self, candidates) -> None:
        urls: list[str] = []
        seen: set[str] = set()
        for item in candidates:
            if item.url in seen:
                continue
            seen.add(item.url)
            urls.append(item.url)
        if urls:
            self.crawler_url_text.delete("1.0", "end")
            self.crawler_url_text.insert("1.0", "\n".join(urls))
        self.append_crawler_log(f"自动寻找完成：候选资料网站 {len(urls)} 个。")
        for item in candidates[:8]:
            title = item.title or item.url
            self.append_crawler_log(f"候选：{title} -> {item.url}")

    def start_crawler_thread(self) -> None:
        plan = self.build_crawler_plan()
        if not plan.urls:
            keyword = self.research_keyword_var.get().strip()
            if not keyword:
                messagebox.showwarning("缺少关键词或 URL", "请填写角色关键词，或至少提供一个可以公开访问的网页地址。")
                return
            self.crawler_log.delete("1.0", "end")
            self.append_crawler_log(f"没有填写 URL，开始根据关键词“{keyword}”自动寻找资料网站。")
            thread = threading.Thread(target=self.run_crawler, args=(plan, keyword), daemon=True)
            thread.start()
            return
        self.append_crawler_log("开始爬取、清洗、审核和去重，请稍等。")
        thread = threading.Thread(target=self.run_crawler, args=(plan, ""), daemon=True)
        thread.start()

    def run_crawler(self, plan, keyword: str = "") -> None:
        try:
            if not plan.urls and keyword:
                log_callback = lambda text: self.after(0, lambda value=text: self.append_crawler_log(value))
                candidates = discover_crawl_candidates(
                    keyword,
                    requirement=plan.requirement,
                    max_sources=min(12, max(1, plan.max_pages)),
                    timeout=plan.timeout,
                    search_web=True,
                )
                plan.urls = [item.url for item in candidates]
                log_callback(f"自动找到候选资料网站 {len(plan.urls)} 个。")
                for item in candidates[:6]:
                    title = item.title or item.url
                    log_callback(f"候选：{title} -> {item.url}")
                if not plan.urls:
                    raise ValueError("没有自动找到可用资料网站，请换一个关键词，或手动补充 URL。")
                log_callback("开始爬取、清洗、审核和去重。")
            report = crawl_clean_export(plan.to_config())
            message = (
                f"完成：读取 URL {report['urls']} 个，抽取片段 {report['raw_chunks']} 个，"
                f"去重后 {report['clean_chunks']} 个，写入 records {report['records']} 条。\n"
                f"输出文件：{report['output_path']}"
            )
            if report["errors"]:
                message += "\n部分页面失败：\n" + "\n".join(
                    f"- {item['url']}：{item['error']}" for item in report["errors"]
                )
            self.db.log_event("INFO", "crawler", message)
        except Exception as exc:
            message = "爬取失败：" + str(exc)
            self.db.log_event("ERROR", "crawler", message)
        self.after(0, lambda: self.append_crawler_log(message))

    def start_role_research_thread(self, auto_train: bool = False) -> None:
        keyword = self.research_keyword_var.get().strip()
        if not keyword:
            messagebox.showwarning("缺少关键词", "请先输入角色关键词。新建角色时它会作为角色名。")
            return
        requirement = self.crawler_requirement_text.get("1.0", "end").strip()
        seed_urls = self.crawler_urls()
        audit_mode = self.crawler_audit_var.get()
        mode_text = self.research_mode_var.get()
        save_as_new_role = mode_text.startswith("新建")
        base_role_card = self.role_card_by_name(self.crawler_role_var.get())
        target_role_name = self.crawler_target_role_name()
        dataset_output = self.crawler_dataset_output_path()
        self.crawler_output_var.set(str(dataset_output))
        self.crawler_log.delete("1.0", "end")
        self.append_crawler_log(f"开始关键词研究：{keyword}")
        self.append_crawler_log(f"角色途径：{mode_text}")
        self.append_crawler_log(f"训练集目标角色：{target_role_name}")
        self.append_crawler_log(f"最终训练 JSONL：{dataset_output}")
        if auto_train:
            self.append_crawler_log("生成完成后将继续启动 QLoRA 微调。")
        thread = threading.Thread(
            target=self.run_role_research,
            args=(keyword, requirement, seed_urls, audit_mode, str(dataset_output), save_as_new_role, base_role_card, auto_train),
            daemon=True,
        )
        thread.start()

    def run_role_research(
        self,
        keyword: str,
        requirement: str,
        seed_urls: list[str],
        audit_mode: str,
        dataset_output_text: str,
        save_as_new_role: bool,
        base_role_card: dict[str, Any],
        auto_train: bool,
    ) -> None:
        role_name = ""
        saved_card = False
        dataset_path = dataset_output_text
        trained_adapter_path = ""
        try:
            target_role_name = keyword if save_as_new_role else str(base_role_card.get("name", keyword))
            dataset_output = Path(dataset_output_text)
            log_callback = lambda text: self.after(0, lambda value=text: self.append_crawler_log(value))
            result = research_role(
                RoleResearchConfig(
                    keyword=keyword,
                    requirement=requirement,
                    seed_urls=seed_urls,
                    search_web=True,
                    audit_mode=audit_mode,
                    dataset_output_path=dataset_output,
                    base_role_card=None if save_as_new_role else base_role_card,
                    save_as_new_role=save_as_new_role,
                    log_callback=log_callback,
                )
            )
            role_name = result.role_card["name"]
            if save_as_new_role:
                card_id = self.role_service.save_card(result.role_card)
                saved_card = True
                mode_result = f"新角色卡已保存到 SQLite，id={card_id}"
                self.db.log_event("INFO", "crawler", f"role research saved new card: {keyword}")
            else:
                mode_result = f"已保留原角色卡“{target_role_name}”，只生成补充训练 JSONL"
                self.db.log_event("INFO", "crawler", f"role research supplemented dataset: {keyword} -> {target_role_name}")
            if auto_train:
                adapter_path = default_adapter_path_for_role(result.role_card["name"])
                cfg = FineTuneConfig(
                    base_model="models/qwen3-1.7b",
                    dataset_path=str(dataset_output),
                    output_dir=adapter_path,
                )
                log_callback(f"开始 QLoRA 微调：{cfg.dataset_path} -> {cfg.output_dir}")
                run_id = self.db.add_training_run(f"{result.role_card['name']} QLoRA", cfg.dataset_path, cfg.output_dir, cfg.base_model)
                try:
                    if not self.llm.reset_loaded_model():
                        raise RuntimeError("本地聊天模型正在加载或生成，请等它结束后再开始 QLoRA 训练。")
                    summary = train_qwen_lora(cfg)
                    self.db.finish_training_run(run_id, "finished", summary)
                    updated_card = dict(result.role_card if save_as_new_role else base_role_card)
                    updated_card["adapter_path"] = cfg.output_dir
                    self.role_service.save_card(updated_card)
                    trained_adapter_path = cfg.output_dir
                    saved_card = True
                    mode_result += f"\nQLoRA 微调完成，adapter 已绑定到角色卡：{cfg.output_dir}"
                    log_callback(f"QLoRA 微调完成，adapter 已绑定到角色卡：{cfg.output_dir}")
                except Exception as train_exc:
                    error = str(train_exc)
                    self.db.finish_training_run(run_id, "failed", {"error": error})
                    mode_result += "\nQLoRA 微调失败，但角色卡和最终训练 JSONL 已保留：" + error
                    log_callback("QLoRA 微调失败，但角色卡和最终训练 JSONL 已保留：" + error)
            message = result.to_markdown() + "\n\n" + mode_result
        except Exception as exc:
            message = "关键词角色研究失败：" + str(exc)
            self.db.log_event("ERROR", "crawler", message)
        self.after(0, lambda: self.on_role_research_done(message, role_name, saved_card, dataset_path, trained_adapter_path))

    def on_role_research_done(self, message: str, role_name: str, saved_card: bool, dataset_path: str = "", trained_adapter_path: str = "") -> None:
        if role_name and saved_card:
            self.refresh_role_cards()
            self.role_name_var.set(role_name)
            if hasattr(self, "role_combo"):
                self.role_combo["values"] = [card["name"] for card in self.role_cards]
            if hasattr(self, "crawler_role_combo_widget"):
                self.crawler_role_combo_widget["values"] = [card["name"] for card in self.role_cards]
                self.crawler_role_var.set(role_name)
            if hasattr(self, "role_edit_combo"):
                self.role_edit_combo["values"] = [card["name"] for card in self.role_cards]
                self.role_edit_select_var.set(role_name)
                self.load_role_editor_card()
            if hasattr(self, "training_role_combo"):
                self.training_role_combo["values"] = [card["name"] for card in self.role_cards]
                self.training_role_var.set(role_name)
        if dataset_path and hasattr(self, "dataset_var"):
            self.dataset_var.set(dataset_path)
        if trained_adapter_path:
            self.llm.reset_loaded_model()
            self.refresh_training_runs()
        self.append_crawler_log(message)

    def build_training_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=12)
        self.notebook.add(tab, text="微调训练")

        self.dataset_var = tk.StringVar(value="datasets/shorekeeper_sft.jsonl")
        self.training_role_var = tk.StringVar(value=self.role_name_var.get() or self.role_cards[0]["name"])
        self.output_var = tk.StringVar(value=default_adapter_path_for_role(self.training_role_var.get()))
        self.base_model_var = tk.StringVar(value="models/qwen3-1.7b")

        ttk.Label(tab, text="绑定角色").grid(row=0, column=0, sticky="w", pady=5)
        self.training_role_combo = ttk.Combobox(
            tab,
            textvariable=self.training_role_var,
            values=[card["name"] for card in self.role_cards],
            state="readonly",
            width=24,
        )
        self.training_role_combo.grid(row=0, column=1, sticky="ew", pady=5)
        self.training_role_combo.bind("<<ComboboxSelected>>", lambda event: self.update_training_adapter_default())

        for row, (label, var) in enumerate(
            [("基础模型", self.base_model_var), ("训练数据", self.dataset_var), ("输出目录", self.output_var)],
            start=1,
        ):
            ttk.Label(tab, text=label).grid(row=row, column=0, sticky="w", pady=5)
            ttk.Entry(tab, textvariable=var, width=70).grid(row=row, column=1, sticky="ew", pady=5)

        ttk.Button(tab, text="开始 QLoRA 训练", command=self.start_training_thread).grid(
            row=4, column=1, sticky="e", pady=8
        )
        self.training_text = tk.Text(tab, height=18, wrap="word")
        self.training_text.grid(row=5, column=0, columnspan=2, sticky="nsew", pady=(8, 0))
        tab.columnconfigure(1, weight=1)
        tab.rowconfigure(5, weight=1)
        self.refresh_training_runs()

    def update_training_adapter_default(self) -> None:
        self.output_var.set(default_adapter_path_for_role(self.training_role_var.get()))
        self.dataset_var.set(str(default_roleplay_dataset_path(self.training_role_var.get())))

    def refresh_training_runs(self) -> None:
        if not hasattr(self, "training_text"):
            return
        self.training_text.delete("1.0", "end")
        runs = self.db.list_training_runs(limit=20)
        if not runs:
            self.training_text.insert("end", "还没有训练记录。真实 QLoRA 前请先安装 CUDA 版 PyTorch。\n")
            return
        for run in runs:
            self.training_text.insert(
                "end",
                f"[{run['status']}] {run['name']} | {run['dataset_path']} -> {run['output_dir']}\n",
            )

    def start_training_thread(self) -> None:
        thread = threading.Thread(target=self.run_training, daemon=True)
        thread.start()

    def run_training(self) -> None:
        role_name = self.training_role_var.get()
        cfg = FineTuneConfig(
            base_model=self.base_model_var.get(),
            dataset_path=self.dataset_var.get(),
            output_dir=self.output_var.get(),
        )
        run_id = self.db.add_training_run("Qwen3-1.7B QLoRA", cfg.dataset_path, cfg.output_dir, cfg.base_model)
        self.after(0, self.refresh_training_runs)
        try:
            if not self.llm.reset_loaded_model():
                raise RuntimeError("本地聊天模型正在加载或生成，请等它结束后再开始 QLoRA 训练。")
            summary = train_qwen_lora(cfg)
            self.db.finish_training_run(run_id, "finished", summary)
            self.bind_adapter_to_role(role_name, cfg.output_dir)
            self.db.log_event("INFO", "training", "QLoRA training finished")
        except Exception as exc:
            self.db.finish_training_run(run_id, "failed", {"error": str(exc)})
            self.db.log_event("ERROR", "training", str(exc))
        self.after(0, self.refresh_training_runs)

    def bind_adapter_to_role(self, role_name: str, adapter_path: str) -> None:
        card = self.role_card_by_name(role_name)
        updated = dict(card)
        updated["adapter_path"] = adapter_path
        self.role_service.save_card(updated)
        self.refresh_role_cards()
        if hasattr(self, "role_edit_combo"):
            self.role_edit_combo["values"] = [item["name"] for item in self.role_cards]
            self.role_edit_select_var.set(role_name)
            self.load_role_editor_card()
        self.llm.reset_loaded_model()
        self.db.log_event("INFO", "training", f"bound adapter to role {role_name}: {adapter_path}")

    def build_admin_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=12)
        self.notebook.add(tab, text="管理员")
        ttk.Button(tab, text="刷新", command=self.refresh_admin_text).pack(anchor="w")
        self.admin_text = tk.Text(tab, wrap="word")
        self.admin_text.pack(fill="both", expand=True, pady=(8, 0))
        self.refresh_admin_text()

    def refresh_admin_text(self) -> None:
        self.admin_text.delete("1.0", "end")
        self.admin_text.insert("end", "用户列表\n")
        for user in self.db.list_users():
            self.admin_text.insert(
                "end",
                f"- {user['id']} | {user['username']} | {user['role']} | active={user['active']}\n",
            )
        self.admin_text.insert("end", "\n工具调用\n")
        for call in self.db.list_tool_calls(limit=20):
            self.admin_text.insert(
                "end",
                f"- {call['created_at']} | {call['tool_name']} | {call['status']} | {call['result']}\n",
            )
        self.admin_text.insert("end", "\n应用日志\n")
        for log in self.db.list_logs(limit=50):
            self.admin_text.insert(
                "end",
                f"- {log['created_at']} | {log['level']} | {log['category']} | {log['message']}\n",
            )

    def show_change_password(self) -> None:
        if not self.session:
            return
        dialog = tk.Toplevel(self)
        dialog.title("修改密码")
        dialog.geometry("320x180")
        old_var = tk.StringVar()
        new_var = tk.StringVar()
        ttk.Label(dialog, text="原密码").pack(anchor="w", padx=16, pady=(16, 4))
        ttk.Entry(dialog, textvariable=old_var, show="*").pack(fill="x", padx=16)
        ttk.Label(dialog, text="新密码").pack(anchor="w", padx=16, pady=(10, 4))
        ttk.Entry(dialog, textvariable=new_var, show="*").pack(fill="x", padx=16)

        def submit() -> None:
            try:
                self.auth.change_password(self.session, old_var.get(), new_var.get())
            except AuthError as exc:
                messagebox.showerror("修改失败", str(exc), parent=dialog)
                return
            messagebox.showinfo("已修改", "密码修改成功。", parent=dialog)
            dialog.destroy()

        ttk.Button(dialog, text="确认修改", command=submit).pack(pady=16)


def run_app() -> None:
    app = RoleBotApp()
    app.mainloop()
