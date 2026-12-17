#!/usr/bin/env python3
"""
OTP Panel Telegram Bot — Neon PostgreSQL & Premium UI Edition (v8.0)
Features:
- Neon Tech PostgreSQL Primary Storage (with automatic SQLite3 fallback & auto-table creation)
- Admin Panel: Set/Remove Welcome Image (Photo upload or URL), 2 Channel Buttons per Row, Stats & Top Referrers
- Unified Force-Join Button ("📢 JOIN CHANNEL") + Chat Join Request Support (auto-unlocks on request!)
- Public (@username) & Private (Channel ID -100...) Force-Join Channels
- User Panel: Live Device (Auto OTP + Last 5 SMS + Again Number), Refer to Access (+3h), Redeem, Buy Paid Access, Account, Contact Admin
- Admin Panel: Add/Manage Firebase, Create/Manage Redeems, Gift Access, Broadcast, Add/Manage Channels, Manage Admins
"""

import os
import sys
import subprocess
from typing import Any, Dict, List, Optional, Tuple, Set
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

def _start_health_server() -> None:
    port = int(os.getenv("PORT", "10000"))

    class HealthHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            body = b"OK - OTP Panel Bot Running"
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_HEAD(self) -> None:
            self.send_response(200)
            self.end_headers()

        def log_message(self, format: str, *args: Any) -> None:
            return

    def _serve() -> None:
        try:
            server = ThreadingHTTPServer(("0.0.0.0", port), HealthHandler)
            server.serve_forever()
        except Exception as err:
            logger.warning("Health server bind warning on port %s: %s", port, err)

    t = threading.Thread(target=_serve, name="render_health_server", daemon=True)
    t.start()

_start_health_server()

# ============================================================================
# Auto-Install Missing Dependencies (Cloud / Hosting Panel Friendly)
# ============================================================================
def _ensure_dependencies() -> None:
    required = [
        ("telegram", "python-telegram-bot>=21.6"),
        ("httpx", "httpx>=0.27.0"),
        ("psycopg", "psycopg[binary]>=3.1.0"),
    ]
    for module_name, pip_spec in required:
        try:
            __import__(module_name)
        except ImportError:
            print(f"[Bootstrap] Installing missing package: {pip_spec} ...", flush=True)
            try:
                subprocess.check_call(
                    [sys.executable, "-m", "pip", "install", "--no-cache-dir", "-q", pip_spec]
                )
            except Exception as err:
                print(f"[Bootstrap] Warning: Could not auto-install {pip_spec}: {err}", flush=True)

_ensure_dependencies()

import re
import json
import html
import time
import math
import random
import string
import sqlite3
import asyncio
import hashlib
import logging
import warnings
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from datetime import datetime
from dataclasses import dataclass, field

try:
    import httpx
    HAS_HTTPX = True
except ImportError:
    httpx = None
    HAS_HTTPX = False

try:
    import psycopg
    from psycopg.rows import dict_row
    HAS_PSYCOG = True
except ImportError:
    psycopg = None
    dict_row = None
    HAS_PSYCOG = False

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    ReplyKeyboardMarkup,
    KeyboardButton,
    BotCommand,
    BotCommandScopeDefault,
    BotCommandScopeChat,
    constants,
)
from telegram.ext import (
    Application,
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ChatJoinRequestHandler,
    ContextTypes,
    filters,
)
from telegram.error import BadRequest
from telegram.request import HTTPXRequest
from telegram.warnings import PTBUserWarning

warnings.filterwarnings("ignore", category=PTBUserWarning)

# ============================================================================
# Configuration & Premium Emoji IDs
# ============================================================================

PREMIUM_EMOJIS: Dict[str, Tuple[str, str]] = {
    "new":      ("5368324170671202286", "🆕"),
    "boom":     ("5312016608254762256", "💥"),
    "fire":     ("5368324170671202286", "🔥"),
    "bolt":     ("5312016608254762256", "⚡"),
    "crown":    ("5217822164362739968", "👑"),
    "gift":     ("5316727448644103237", "🎁"),
    "check":    ("5206607081334906820", "✅"),
    "cross":    ("5210952531676504517", "❌"),
    "phone":    ("5373001317042101552", "📱"),
    "sms":      ("5334882760735598374", "📩"),
    "key":      ("5372981976804366741", "🔑"),
    "globe":    ("5373251851074415873", "🌐"),
    "mega":     ("5372917041193828849", "📢"),
    "user":     ("5373012449597335010", "👤"),
    "chart":    ("5231200819986047254", "📊"),
    "clock":    ("5382194935057372936", "⏳"),
    "shield":   ("5370869711888194012", "🛡️"),
    "lock":     ("5370869711888194012", "🔒"),
    "diamond":  ("5215584915898243758", "💎"),
    "ticket":   ("5316727448644103237", "🎟️"),
    "image":    ("5373001317042101552", "🖼️"),
}


def pe(key: str) -> str:
    """Renders a Telegram Premium <tg-emoji> tag with standard emoji fallback."""
    pair = PREMIUM_EMOJIS.get(key)
    if not pair:
        return ""
    emoji_id, fallback = pair
    return f'<tg-emoji emoji-id="{emoji_id}">{fallback}</tg-emoji>'


def btn_inline(
    text: str,
    *,
    callback_data: Optional[str] = None,
    url: Optional[str] = None,
    style: str = "primary",
    emoji_key: Optional[str] = None,
) -> InlineKeyboardButton:
    """
    Creates a Colored InlineKeyboardButton with visible emoji text + optional Custom Emoji icon.
    style: 'primary' (Blue), 'success' (Green), 'danger' (Red)
    """
    extra: Dict[str, Any] = {}
    if style in ("primary", "success", "danger"):
        extra["style"] = style
    if emoji_key and emoji_key in PREMIUM_EMOJIS:
        extra["icon_custom_emoji_id"] = PREMIUM_EMOJIS[emoji_key][0]

    kwargs: Dict[str, Any] = {"text": text}
    if callback_data is not None:
        kwargs["callback_data"] = callback_data
    if url is not None:
        kwargs["url"] = url
    if extra:
        kwargs["api_kwargs"] = extra
    return InlineKeyboardButton(**kwargs)


def btn_reply(
    text: str,
    *,
    style: str = "primary",
    emoji_key: Optional[str] = None,
) -> KeyboardButton:
    """
    Creates a Colored Reply KeyboardButton with visible emoji text + optional Custom Emoji icon.
    style: 'primary' (Blue), 'success' (Green), 'danger' (Red)
    """
    extra: Dict[str, Any] = {}
    if style in ("primary", "success", "danger"):
        extra["style"] = style
    if emoji_key and emoji_key in PREMIUM_EMOJIS:
        extra["icon_custom_emoji_id"] = PREMIUM_EMOJIS[emoji_key][0]

    if extra:
        return KeyboardButton(text=text, api_kwargs=extra)
    return KeyboardButton(text=text)


def strip_emoji_icons_from_markup(markup: Any) -> Any:
    """Strips icon_custom_emoji_id while preserving button colors (style) & visible text emojis."""
    if isinstance(markup, InlineKeyboardMarkup):
        new_rows = []
        for row in markup.inline_keyboard:
            new_row = []
            for b in row:
                api_kw = dict(getattr(b, "api_kwargs", {}) or {})
                api_kw.pop("icon_custom_emoji_id", None)
                kw: Dict[str, Any] = {"text": b.text}
                if b.callback_data is not None:
                    kw["callback_data"] = b.callback_data
                if b.url is not None:
                    kw["url"] = b.url
                if api_kw:
                    kw["api_kwargs"] = api_kw
                new_row.append(InlineKeyboardButton(**kw))
            new_rows.append(new_row)
        return InlineKeyboardMarkup(new_rows)

    if isinstance(markup, ReplyKeyboardMarkup):
        new_rows = []
        for row in markup.keyboard:
            new_row = []
            for b in row:
                api_kw = dict(getattr(b, "api_kwargs", {}) or {})
                api_kw.pop("icon_custom_emoji_id", None)
                if api_kw:
                    new_row.append(KeyboardButton(text=b.text, api_kwargs=api_kw))
                else:
                    new_row.append(KeyboardButton(text=b.text))
            new_rows.append(new_row)
        return ReplyKeyboardMarkup(
            new_rows,
            resize_keyboard=markup.resize_keyboard,
            is_persistent=markup.is_persistent,
        )
    return markup


def _load_admin_ids() -> Tuple[int, ...]:
    raw = os.getenv("ADMIN_IDS") or os.getenv("OWNER_ID") or "8678341659"
    ids = [int(x.strip()) for x in raw.split(",") if x.strip().isdigit()]
    return tuple(ids) if ids else (8678341659,)


@dataclass(frozen=True)
class Config:
    BOT_TOKEN: str = os.getenv("BOT_TOKEN", "9211609832:AAEWJOvgeiygg0aEzupsSxPlIhF2YacPbeg")
    OWNER_ID: int = int(os.getenv("OWNER_ID", "8678341659"))
    ADMIN_IDS: Tuple[int, ...] = _load_admin_ids()
    ADMIN_USERNAME: str = os.getenv("ADMIN_USERNAME", "@CODER_LEGEND")
    BOT_USERNAME: str = os.getenv("BOT_USERNAME", "FreeOtpZone_Rebot")

    # Neon Tech PostgreSQL Connection String
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        "postgresql://neondb_owner:npg_AcvD1tE0uqyk@ep-divine-salad-beff5mko-pooler.c-9.us-east-2.aws.neon.tech/neondb?sslmode=require&channel_binding=require",
    )

    # Default Firebase URL
    DEFAULT_FIREBASE: str = os.getenv(
        "DEFAULT_FIREBASE",
        "https://king-2f27c-default-rtdb.firebaseio.com",
    )

    # Access & Bonus Settings (in seconds)
    WELCOME_BONUS_SECONDS: int = 30 * 60        # 30 Minutes free access
    REFERRAL_BONUS_SECONDS: int = 3 * 3600      # 3 Hours access per referral

    # Polling & UI Settings
    SQLITE_FALLBACK_PATH: str = "otp_panel_fallback.db"
    DEVICES_PER_PAGE: int = 8
    POLL_INTERVAL: float = 2.0                  # Live OTP check interval (seconds)
    MONITOR_TTL: int = 600                      # 10 Minutes auto-OTP session per device
    HTTP_TIMEOUT: float = 5.0
    CACHE_TTL: float = 10.0


USER_MENU_BUTTONS = {
    "⚡ LIVE DEVICE",
    "LIVE DEVICE",
    "Live Device",
    "🎁 REFER TO ACCESS",
    "REFER TO ACCESS",
    "Refer to Access",
    "🎟️ REDEEM",
    "REDEEM",
    "Redeem",
    "💎 BUY PAID ACCESS",
    "BUY PAID ACCESS",
    "Buy Paid Access",
    "👤 MY ACCOUNT",
    "MY ACCOUNT",
    "Account",
    "🛡️ CONTACT ADMIN",
    "CONTACT ADMIN",
    "Contact Admin",
    "👑 ADMIN PANEL",
    "ADMIN PANEL",
    "Admin Panel",
}

FIREBASE_URL_RE = re.compile(
    r"(?:https?://)?(?:[a-zA-Z0-9\-]+\.)+(?:firebaseio\.com|firebasedatabase\.app)",
    re.IGNORECASE,
)

# ============================================================================
# Logging
# ============================================================================

logging.basicConfig(
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
    level=logging.INFO,
    handlers=[logging.StreamHandler(sys.stdout)],
)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logger = logging.getLogger("OTPPanelBot")

# ============================================================================
# Fast Hybrid Database Manager (Neon PostgreSQL + Non-Blocking Thread & Cache)
# ============================================================================

class Database:
    def __init__(self, database_url: str, sqlite_path: str, default_firebase: str, super_admins: Tuple[int, ...]):
        self.database_url = (database_url or "").strip()
        self.sqlite_path = sqlite_path
        self.super_admins = set(super_admins)
        self.backend = "sqlite"
        self._lock = threading.Lock()
        self._cache: Dict[str, Tuple[float, Any]] = {}
        self._init_storage(default_firebase)

    def _invalidate(self, *prefixes: str) -> None:
        with self._lock:
            if not prefixes:
                self._cache.clear()
                return
            keys_to_del = [
                k for k in self._cache
                if any(k.startswith(p) for p in prefixes)
            ]
            for k in keys_to_del:
                self._cache.pop(k, None)

    def _get_cached(self, key: str) -> Tuple[bool, Any]:
        now = time.time()
        with self._lock:
            entry = self._cache.get(key)
            if entry and entry[0] > now:
                return True, entry[1]
            if entry:
                self._cache.pop(key, None)
        return False, None

    def _set_cached(self, key: str, val: Any, ttl: float = 8.0) -> None:
        with self._lock:
            self._cache[key] = (time.time() + ttl, val)

    def _pg_connect(self):
        return psycopg.connect(
            self.database_url,
            row_factory=dict_row,
            connect_timeout=4,
            autocommit=True,
        )

    def _sqlite_connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.sqlite_path, check_same_thread=False, timeout=5.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_storage(self, default_firebase: str) -> None:
        if HAS_PSYCOG and self.database_url:
            try:
                with self._pg_connect() as conn:
                    conn.execute("""
                        CREATE TABLE IF NOT EXISTS users (
                            user_id BIGINT PRIMARY KEY,
                            first_name TEXT,
                            username TEXT,
                            valid_until BIGINT DEFAULT 0,
                            referred_by BIGINT,
                            referral_count INTEGER DEFAULT 0,
                            joined_at BIGINT
                        )
                    """)
                    conn.execute("""
                        CREATE TABLE IF NOT EXISTS firebase_urls (
                            id SERIAL PRIMARY KEY,
                            url TEXT UNIQUE NOT NULL,
                            added_at BIGINT
                        )
                    """)
                    conn.execute("""
                        CREATE TABLE IF NOT EXISTS force_channels (
                            id SERIAL PRIMARY KEY,
                            chat_id TEXT UNIQUE NOT NULL,
                            title TEXT DEFAULT '',
                            invite_url TEXT NOT NULL,
                            channel_type TEXT DEFAULT 'public',
                            added_at BIGINT
                        )
                    """)
                    conn.execute("""
                        CREATE TABLE IF NOT EXISTS extra_admins (
                            user_id BIGINT PRIMARY KEY,
                            added_at BIGINT
                        )
                    """)
                    conn.execute("""
                        CREATE TABLE IF NOT EXISTS join_requests (
                            chat_id TEXT NOT NULL,
                            user_id BIGINT NOT NULL,
                            requested_at BIGINT,
                            PRIMARY KEY (chat_id, user_id)
                        )
                    """)
                    conn.execute("""
                        CREATE TABLE IF NOT EXISTS redeem_codes (
                            code TEXT PRIMARY KEY,
                            duration_seconds BIGINT NOT NULL,
                            is_lifetime INTEGER DEFAULT 0,
                            duration_label TEXT NOT NULL,
                            max_uses INTEGER NOT NULL,
                            used_count INTEGER DEFAULT 0,
                            created_by BIGINT,
                            created_at BIGINT
                        )
                    """)
                    conn.execute("""
                        CREATE TABLE IF NOT EXISTS redeem_claims (
                            code TEXT NOT NULL,
                            user_id BIGINT NOT NULL,
                            claimed_at BIGINT,
                            PRIMARY KEY (code, user_id)
                        )
                    """)
                    conn.execute("""
                        CREATE TABLE IF NOT EXISTS bot_settings (
                            key TEXT PRIMARY KEY,
                            value TEXT NOT NULL
                        )
                    """)
                    cur = conn.execute("SELECT COUNT(*) AS cnt FROM firebase_urls").fetchone()
                    if (cur["cnt"] if cur else 0) == 0 and default_firebase:
                        clean = clean_firebase_url(default_firebase)
                        if clean:
                            conn.execute(
                                "INSERT INTO firebase_urls (url, added_at) VALUES (%s, %s) ON CONFLICT (url) DO NOTHING",
                                (clean, int(time.time())),
                            )
                self.backend = "postgres"
                logger.info("Connected to Neon Tech PostgreSQL database successfully!")
                return
            except Exception as err:
                logger.warning("Neon PostgreSQL connection failed (%s), falling back to SQLite.", err)

        with self._sqlite_connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    first_name TEXT,
                    username TEXT,
                    valid_until INTEGER DEFAULT 0,
                    referred_by INTEGER,
                    referral_count INTEGER DEFAULT 0,
                    joined_at INTEGER
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS firebase_urls (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    url TEXT UNIQUE NOT NULL,
                    added_at INTEGER
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS force_channels (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id TEXT UNIQUE NOT NULL,
                    title TEXT DEFAULT '',
                    invite_url TEXT NOT NULL,
                    channel_type TEXT DEFAULT 'public',
                    added_at INTEGER
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS extra_admins (
                    user_id INTEGER PRIMARY KEY,
                    added_at INTEGER
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS join_requests (
                    chat_id TEXT NOT NULL,
                    user_id INTEGER NOT NULL,
                    requested_at INTEGER,
                    PRIMARY KEY (chat_id, user_id)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS redeem_codes (
                    code TEXT PRIMARY KEY,
                    duration_seconds INTEGER NOT NULL,
                    is_lifetime INTEGER DEFAULT 0,
                    duration_label TEXT NOT NULL,
                    max_uses INTEGER NOT NULL,
                    used_count INTEGER DEFAULT 0,
                    created_by INTEGER,
                    created_at INTEGER
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS redeem_claims (
                    code TEXT NOT NULL,
                    user_id INTEGER NOT NULL,
                    claimed_at INTEGER,
                    PRIMARY KEY (code, user_id)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS bot_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
            """)
            cur = conn.execute("SELECT COUNT(*) FROM firebase_urls")
            if cur.fetchone()[0] == 0 and default_firebase:
                clean = clean_firebase_url(default_firebase)
                if clean:
                    conn.execute(
                        "INSERT OR IGNORE INTO firebase_urls (url, added_at) VALUES (?, ?)",
                        (clean, int(time.time())),
                    )
            conn.commit()
        self.backend = "sqlite"

    def _q(self, sql: str) -> str:
        return sql.replace("?", "%s") if self.backend == "postgres" else sql

    def _fetchall_sync(self, sql: str, params: Tuple[Any, ...] = ()) -> List[Dict[str, Any]]:
        q = self._q(sql)
        try:
            if self.backend == "postgres":
                with self._pg_connect() as conn:
                    rows = conn.execute(q, params).fetchall()
                    return [dict(r) for r in rows]
            with self._sqlite_connect() as conn:
                rows = conn.execute(q, params).fetchall()
                return [dict(r) for r in rows]
        except Exception as err:
            if self.backend == "postgres":
                logger.warning("PG read error (%s), using SQLite fallback.", err)
                self.backend = "sqlite"
                with self._sqlite_connect() as conn:
                    rows = conn.execute(sql, params).fetchall()
                    return [dict(r) for r in rows]
            raise

    def _fetchone_sync(self, sql: str, params: Tuple[Any, ...] = ()) -> Optional[Dict[str, Any]]:
        rows = self._fetchall_sync(sql, params)
        return rows[0] if rows else None

    def _execute_sync(self, sql: str, params: Tuple[Any, ...] = ()) -> int:
        q = self._q(sql)
        try:
            if self.backend == "postgres":
                with self._pg_connect() as conn:
                    cur = conn.execute(q, params)
                    return cur.rowcount
            with self._sqlite_connect() as conn:
                cur = conn.execute(q, params)
                conn.commit()
                return cur.rowcount
        except Exception as err:
            if self.backend == "postgres":
                logger.warning("PG write error (%s), using SQLite fallback.", err)
                self.backend = "sqlite"
                with self._sqlite_connect() as conn:
                    cur = conn.execute(sql, params)
                    conn.commit()
                    return cur.rowcount
            raise

    # ---- Async Non-Blocking Helpers ----

    async def afetchall(self, sql: str, params: Tuple[Any, ...] = ()) -> List[Dict[str, Any]]:
        return await asyncio.to_thread(self._fetchall_sync, sql, params)

    async def afetchone(self, sql: str, params: Tuple[Any, ...] = ()) -> Optional[Dict[str, Any]]:
        return await asyncio.to_thread(self._fetchone_sync, sql, params)

    async def aexecute(self, sql: str, params: Tuple[Any, ...] = ()) -> int:
        return await asyncio.to_thread(self._execute_sync, sql, params)

    # ---- Bot Settings (Welcome Image, etc.) ----

    def get_setting(self, key: str) -> Optional[str]:
        ck = f"setting:{key}"
        hit, val = self._get_cached(ck)
        if hit:
            return val
        row = self._fetchone_sync("SELECT value FROM bot_settings WHERE key = ?", (key,))
        res = str(row["value"]) if row else None
        self._set_cached(ck, res, ttl=15.0)
        return res

    async def aget_setting(self, key: str) -> Optional[str]:
        ck = f"setting:{key}"
        hit, val = self._get_cached(ck)
        if hit:
            return val
        row = await self.afetchone("SELECT value FROM bot_settings WHERE key = ?", (key,))
        res = str(row["value"]) if row else None
        self._set_cached(ck, res, ttl=15.0)
        return res

    def set_setting(self, key: str, value: str) -> None:
        if self.backend == "postgres":
            self._execute_sync(
                """
                INSERT INTO bot_settings (key, value) VALUES (?, ?)
                ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value
                """,
                (key, value),
            )
        else:
            self._execute_sync(
                "INSERT OR REPLACE INTO bot_settings (key, value) VALUES (?, ?)",
                (key, value),
            )
        self._invalidate(f"setting:{key}")

    def delete_setting(self, key: str) -> None:
        self._execute_sync("DELETE FROM bot_settings WHERE key = ?", (key,))
        self._invalidate(f"setting:{key}")

    # ---- Multi-Admin Operations ----

    def get_all_admin_ids(self) -> Set[int]:
        ck = "admin_ids"
        hit, val = self._get_cached(ck)
        if hit:
            return val
        admins = set(self.super_admins)
        rows = self._fetchall_sync("SELECT user_id FROM extra_admins")
        for r in rows:
            admins.add(int(r["user_id"]))
        self._set_cached(ck, admins, ttl=15.0)
        return admins

    async def ais_admin(self, user_id: int) -> bool:
        ck = "admin_ids"
        hit, val = self._get_cached(ck)
        if hit:
            return user_id in val
        admins = set(self.super_admins)
        rows = await self.afetchall("SELECT user_id FROM extra_admins")
        for r in rows:
            admins.add(int(r["user_id"]))
        self._set_cached(ck, admins, ttl=15.0)
        return user_id in admins

    def is_admin(self, user_id: int) -> bool:
        return user_id in self.get_all_admin_ids()

    def get_extra_admins(self) -> List[Dict[str, Any]]:
        return self._fetchall_sync("SELECT user_id, added_at FROM extra_admins ORDER BY added_at ASC")

    def add_extra_admin(self, user_id: int) -> bool:
        if user_id in self.super_admins:
            return False
        if self._fetchone_sync("SELECT user_id FROM extra_admins WHERE user_id = ?", (user_id,)):
            return False
        self._execute_sync("INSERT INTO extra_admins (user_id, added_at) VALUES (?, ?)", (user_id, int(time.time())))
        self._invalidate("admin_ids")
        return True

    def remove_extra_admin(self, user_id: int) -> bool:
        removed = self._execute_sync("DELETE FROM extra_admins WHERE user_id = ?", (user_id,)) > 0
        self._invalidate("admin_ids")
        return removed

    # ---- User Operations ----

    def get_user(self, user_id: int) -> Optional[Dict[str, Any]]:
        ck = f"user:{user_id}"
        hit, val = self._get_cached(ck)
        if hit:
            return val
        row = self._fetchone_sync("SELECT * FROM users WHERE user_id = ?", (user_id,))
        self._set_cached(ck, row, ttl=5.0)
        return row

    async def aget_user(self, user_id: int) -> Optional[Dict[str, Any]]:
        ck = f"user:{user_id}"
        hit, val = self._get_cached(ck)
        if hit:
            return val
        row = await self.afetchone("SELECT * FROM users WHERE user_id = ?", (user_id,))
        self._set_cached(ck, row, ttl=5.0)
        return row

    def register_user(
        self,
        user_id: int,
        first_name: str,
        username: str,
        welcome_seconds: int,
        referrer_id: Optional[int] = None,
    ) -> Tuple[Dict[str, Any], bool]:
        existing = self._fetchone_sync("SELECT * FROM users WHERE user_id = ?", (user_id,))
        now = int(time.time())
        if existing:
            self._execute_sync(
                "UPDATE users SET first_name = ?, username = ? WHERE user_id = ?",
                (first_name, username, user_id),
            )
            self._invalidate(f"user:{user_id}", "all_users")
            updated = self._fetchone_sync("SELECT * FROM users WHERE user_id = ?", (user_id,)) or existing
            return updated, False

        valid_until = now + welcome_seconds
        valid_ref = (
            referrer_id
            if (referrer_id and referrer_id != user_id and self._fetchone_sync("SELECT user_id FROM users WHERE user_id = ?", (referrer_id,)))
            else None
        )
        self._execute_sync(
            """
            INSERT INTO users (user_id, first_name, username, valid_until, referred_by, referral_count, joined_at)
            VALUES (?, ?, ?, ?, ?, 0, ?)
            """,
            (user_id, first_name, username, valid_until, valid_ref, now),
        )
        self._invalidate(f"user:{user_id}", "all_users")
        created = self._fetchone_sync("SELECT * FROM users WHERE user_id = ?", (user_id,)) or {}
        return created, True

    def add_access_time(self, user_id: int, seconds: int, is_lifetime: bool = False) -> bool:
        user = self._fetchone_sync("SELECT * FROM users WHERE user_id = ?", (user_id,))
        if not user:
            return False
        now = int(time.time())
        if is_lifetime:
            new_valid = 9999999999
        elif seconds == 0:
            new_valid = now
        else:
            new_valid = max(int(user["valid_until"]), now) + seconds

        self._execute_sync("UPDATE users SET valid_until = ? WHERE user_id = ?", (new_valid, user_id))
        self._invalidate(f"user:{user_id}", "all_users")
        return True

    def grant_referral_bonus(self, referrer_id: int, bonus_seconds: int) -> bool:
        user = self._fetchone_sync("SELECT * FROM users WHERE user_id = ?", (referrer_id,))
        if not user:
            return False
        now = int(time.time())
        new_valid = max(int(user["valid_until"]), now) + bonus_seconds
        self._execute_sync(
            "UPDATE users SET valid_until = ?, referral_count = referral_count + 1 WHERE user_id = ?",
            (new_valid, referrer_id),
        )
        self._invalidate(f"user:{referrer_id}", "all_users")
        return True

    def get_all_users(self) -> List[Dict[str, Any]]:
        ck = "all_users"
        hit, val = self._get_cached(ck)
        if hit:
            return val
        rows = self._fetchall_sync("SELECT * FROM users ORDER BY joined_at DESC")
        self._set_cached(ck, rows, ttl=6.0)
        return rows

    async def aget_all_users(self) -> List[Dict[str, Any]]:
        ck = "all_users"
        hit, val = self._get_cached(ck)
        if hit:
            return val
        rows = await self.afetchall("SELECT * FROM users ORDER BY joined_at DESC")
        self._set_cached(ck, rows, ttl=6.0)
        return rows

    def has_valid_access(self, user_id: int) -> bool:
        if self.is_admin(user_id):
            return True
        user = self.get_user(user_id)
        if not user:
            return False
        return int(user["valid_until"]) > int(time.time())

    async def ahas_valid_access(self, user_id: int) -> bool:
        if await self.ais_admin(user_id):
            return True
        user = await self.aget_user(user_id)
        if not user:
            return False
        return int(user["valid_until"]) > int(time.time())

    # ---- Firebase Operations ----

    def get_firebase_urls(self) -> List[Dict[str, Any]]:
        ck = "fb_urls"
        hit, val = self._get_cached(ck)
        if hit:
            return val
        rows = self._fetchall_sync("SELECT id, url, added_at FROM firebase_urls ORDER BY id ASC")
        self._set_cached(ck, rows, ttl=10.0)
        return rows

    async def aget_firebase_urls(self) -> List[Dict[str, Any]]:
        ck = "fb_urls"
        hit, val = self._get_cached(ck)
        if hit:
            return val
        rows = await self.afetchall("SELECT id, url, added_at FROM firebase_urls ORDER BY id ASC")
        self._set_cached(ck, rows, ttl=10.0)
        return rows

    def add_firebase_url(self, url: str) -> bool:
        clean = clean_firebase_url(url)
        if not clean:
            return False
        if self._fetchone_sync("SELECT id FROM firebase_urls WHERE url = ?", (clean,)):
            return False
        self._execute_sync("INSERT INTO firebase_urls (url, added_at) VALUES (?, ?)", (clean, int(time.time())))
        self._invalidate("fb_urls")
        return True

    def remove_firebase_url(self, fb_id: int) -> Optional[str]:
        row = self._fetchone_sync("SELECT url FROM firebase_urls WHERE id = ?", (fb_id,))
        if not row:
            return None
        self._execute_sync("DELETE FROM firebase_urls WHERE id = ?", (fb_id,))
        self._invalidate("fb_urls")
        return row["url"]

    # ---- Force-Join Channel & Join Request Operations ----

    def get_force_channels(self) -> List[Dict[str, Any]]:
        ck = "force_channels"
        hit, val = self._get_cached(ck)
        if hit:
            return val
        rows = self._fetchall_sync(
            "SELECT id, chat_id, title, invite_url, channel_type, added_at FROM force_channels ORDER BY id ASC"
        )
        self._set_cached(ck, rows, ttl=10.0)
        return rows

    async def aget_force_channels(self) -> List[Dict[str, Any]]:
        ck = "force_channels"
        hit, val = self._get_cached(ck)
        if hit:
            return val
        rows = await self.afetchall(
            "SELECT id, chat_id, title, invite_url, channel_type, added_at FROM force_channels ORDER BY id ASC"
        )
        self._set_cached(ck, rows, ttl=10.0)
        return rows

    def add_force_channel(
        self,
        chat_id: str,
        title: str,
        invite_url: str,
        channel_type: str = "public",
    ) -> bool:
        try:
            if self.backend == "postgres":
                self._execute_sync(
                    """
                    INSERT INTO force_channels (chat_id, title, invite_url, channel_type, added_at)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT (chat_id) DO UPDATE SET
                        title = EXCLUDED.title,
                        invite_url = EXCLUDED.invite_url,
                        channel_type = EXCLUDED.channel_type
                    """,
                    (str(chat_id), title, invite_url, channel_type, int(time.time())),
                )
            else:
                self._execute_sync(
                    """
                    INSERT OR REPLACE INTO force_channels (chat_id, title, invite_url, channel_type, added_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (str(chat_id), title, invite_url, channel_type, int(time.time())),
                )
            self._invalidate("force_channels")
            return True
        except Exception as e:
            logger.error("Failed to save force channel: %s", e)
            return False

    def remove_force_channel(self, ch_db_id: int) -> Optional[Dict[str, Any]]:
        row = self._fetchone_sync("SELECT * FROM force_channels WHERE id = ?", (ch_db_id,))
        if not row:
            return None
        self._execute_sync("DELETE FROM force_channels WHERE id = ?", (ch_db_id,))
        self._execute_sync("DELETE FROM join_requests WHERE chat_id = ?", (str(row["chat_id"]),))
        self._invalidate("force_channels", "join_req:")
        return dict(row)

    def record_join_request(self, chat_id: str, user_id: int) -> None:
        if self.backend == "postgres":
            self._execute_sync(
                """
                INSERT INTO join_requests (chat_id, user_id, requested_at) VALUES (?, ?, ?)
                ON CONFLICT (chat_id, user_id) DO UPDATE SET requested_at = EXCLUDED.requested_at
                """,
                (str(chat_id), int(user_id), int(time.time())),
            )
        else:
            self._execute_sync(
                "INSERT OR REPLACE INTO join_requests (chat_id, user_id, requested_at) VALUES (?, ?, ?)",
                (str(chat_id), int(user_id), int(time.time())),
            )
        self._invalidate(f"join_req:{chat_id}:{user_id}")

    def has_join_request(self, chat_id: str, user_id: int) -> bool:
        ck = f"join_req:{chat_id}:{user_id}"
        hit, val = self._get_cached(ck)
        if hit:
            return bool(val)
        row = self._fetchone_sync(
            "SELECT 1 FROM join_requests WHERE chat_id = ? AND user_id = ?",
            (str(chat_id), int(user_id)),
        )
        res = row is not None
        self._set_cached(ck, res, ttl=10.0)
        return res

    async def ahas_join_request(self, chat_id: str, user_id: int) -> bool:
        ck = f"join_req:{chat_id}:{user_id}"
        hit, val = self._get_cached(ck)
        if hit:
            return bool(val)
        row = await self.afetchone(
            "SELECT 1 FROM join_requests WHERE chat_id = ? AND user_id = ?",
            (str(chat_id), int(user_id)),
        )
        res = row is not None
        self._set_cached(ck, res, ttl=10.0)
        return res

    # ---- Redeem Code Operations ----

    def create_redeem_code(
        self,
        code: str,
        duration_seconds: int,
        is_lifetime: bool,
        duration_label: str,
        max_uses: int,
        created_by: int,
    ) -> bool:
        clean_code = code.strip().upper()
        if not clean_code:
            return False
        if self._fetchone_sync("SELECT code FROM redeem_codes WHERE code = ?", (clean_code,)):
            return False
        self._execute_sync(
            """
            INSERT INTO redeem_codes
            (code, duration_seconds, is_lifetime, duration_label, max_uses, used_count, created_by, created_at)
            VALUES (?, ?, ?, ?, ?, 0, ?, ?)
            """,
            (
                clean_code,
                int(duration_seconds),
                1 if is_lifetime else 0,
                duration_label,
                int(max_uses),
                int(created_by),
                int(time.time()),
            ),
        )
        self._invalidate("redeem_codes")
        return True

    def get_all_redeem_codes(self) -> List[Dict[str, Any]]:
        ck = "redeem_codes"
        hit, val = self._get_cached(ck)
        if hit:
            return val
        rows = self._fetchall_sync("SELECT * FROM redeem_codes ORDER BY created_at DESC")
        self._set_cached(ck, rows, ttl=8.0)
        return rows

    def delete_redeem_code(self, code: str) -> bool:
        clean_code = code.strip().upper()
        self._execute_sync("DELETE FROM redeem_claims WHERE code = ?", (clean_code,))
        deleted = self._execute_sync("DELETE FROM redeem_codes WHERE code = ?", (clean_code,)) > 0
        self._invalidate("redeem_codes")
        return deleted

    def redeem_code_for_user(self, code: str, user_id: int) -> Tuple[bool, str]:
        clean_code = code.strip().upper()
        row = self._fetchone_sync("SELECT * FROM redeem_codes WHERE code = ?", (clean_code,))
        if not row:
            return False, "❌ <b>ɪɴᴠᴀʟɪᴅ ʀᴇᴅᴇᴇᴍ ᴄᴏᴅᴇ!</b>\nYe code galat hai ya delete ho chuka hai."

        if int(row["used_count"]) >= int(row["max_uses"]):
            return False, "❌ <b>ᴄᴏᴅᴇ ʟɪᴍɪᴛ ʀᴇᴀᴄʜᴇᴅ!</b>\nIs redeem code ki maximum user limit poori ho chuki hai."

        already = self._fetchone_sync(
            "SELECT 1 FROM redeem_claims WHERE code = ? AND user_id = ?",
            (clean_code, int(user_id)),
        )
        if already:
            return False, "⚠️ <b>ᴀʟʀᴇᴀᴅʏ ʀᴇᴅᴇᴇᴍᴇᴅ!</b>\nAap ye code pehle hi claim kar chuke hain."

        self._execute_sync(
            "UPDATE redeem_codes SET used_count = used_count + 1 WHERE code = ?",
            (clean_code,),
        )
        self._execute_sync(
            "INSERT INTO redeem_claims (code, user_id, claimed_at) VALUES (?, ?, ?)",
            (clean_code, int(user_id), int(time.time())),
        )
        self._invalidate("redeem_codes")

        self.add_access_time(
            user_id=user_id,
            seconds=int(row["duration_seconds"]),
            is_lifetime=bool(row["is_lifetime"]),
        )
        return True, str(row["duration_label"])


# ============================================================================
# Helper & Formatting Utilities
# ============================================================================

def esc(val: Any) -> str:
    return html.escape(str(val)) if val is not None else ""


def clean_firebase_url(raw: str) -> Optional[str]:
    if not isinstance(raw, str):
        return None
    match = FIREBASE_URL_RE.search(raw.strip())
    if not match:
        return None
    url = match.group(0).rstrip("/")
    if not url.lower().startswith(("http://", "https://")):
        url = "https://" + url
    elif url.lower().startswith("http://"):
        url = "https://" + url[7:]
    if url.endswith(".json"):
        url = url[:-5]
    return url.rstrip("/")


def normalize_public_channel(raw: str) -> Optional[str]:
    ch = raw.strip()
    if not ch:
        return None
    if "t.me/" in ch:
        part = ch.split("t.me/")[-1].strip("/").split("/")[0]
        if part.startswith("+") or part == "joinchat":
            return None
        ch = "@" + part.lstrip("@")
    elif not ch.startswith("@"):
        ch = "@" + ch
    if len(ch) < 4:
        return None
    return ch


def normalize_private_channel_id(raw: str) -> Optional[str]:
    s = raw.strip()
    if not s:
        return None
    if s.startswith("-100") and s[4:].isdigit() and len(s) >= 10:
        return s
    if s.startswith("-") and s[1:].isdigit():
        return s
    if s.isdigit() and len(s) >= 7:
        return f"-100{s}"
    return None


def generate_random_redeem_code() -> str:
    chars = string.ascii_uppercase + string.digits
    p1 = "".join(random.choices(chars, k=4))
    p2 = "".join(random.choices(chars, k=4))
    return f"OTP-{p1}-{p2}"


def format_remaining_time(valid_until: int, is_admin: bool = False) -> str:
    if is_admin or valid_until >= 9999999990:
        return "♾️ ᴜɴʟɪᴍɪᴛᴇᴅ (ᴀᴅᴍɪɴ)"
    rem = valid_until - int(time.time())
    if rem <= 0:
        return "❌ ᴇxᴘɪʀᴇᴅ"
    days = rem // 86400
    hours = (rem % 86400) // 3600
    mins = (rem % 3600) // 60
    secs = rem % 60
    parts = []
    if days > 0:
        parts.append(f"{days}d")
    if hours > 0:
        parts.append(f"{hours}h")
    if mins > 0:
        parts.append(f"{mins}m")
    if not parts:
        parts.append(f"{secs}s")
    return " ".join(parts)


def datetime_str(ts: int) -> str:
    return datetime.fromtimestamp(ts).strftime("%d %b %Y, %I:%M %p")


def parse_duration_string(text: str) -> Optional[Tuple[int, bool, str]]:
    arg = text.strip().lower()
    if arg in ("lifetime", "unlimited", "inf"):
        return 0, True, "♾️ Lifetime"
    if arg in ("0", "expire", "remove"):
        return 0, False, "❌ Expired (0s)"
    m = re.match(r"^(\d+)([mhdwy])$", arg)
    if not m:
        return None
    val = int(m.group(1))
    unit = m.group(2)
    mult = {"m": 60, "h": 3600, "d": 86400, "w": 604800, "y": 31536000}[unit]
    names = {"m": "Minute(s)", "h": "Hour(s)", "d": "Day(s)", "w": "Week(s)", "y": "Year(s)"}[unit]
    return val * mult, False, f"{val} {names}"


class OTPExtractor:
    PATTERNS = [
        re.compile(r"(?:OTP|otp|Otp)\s*[:#\-—]?\s*(\d{4,8})", re.IGNORECASE),
        re.compile(r"(?:code|Code|CODE)\s*[:#\-—]?\s*(\d{4,8})", re.IGNORECASE),
        re.compile(r"(?:verification|verify)\s*(?:code|number)?\s*[:#\-—]?\s*(\d{4,8})", re.IGNORECASE),
        re.compile(r"(\d{4,8})\s*(?:is your|is the)\s*(?:OTP|code|verification)", re.IGNORECASE),
        re.compile(r"\b(\d{4,8})\b"),
    ]
    EXCLUDE_PREFIXES = ("19", "20")

    @classmethod
    def extract(cls, text: str) -> Optional[str]:
        if not text:
            return None
        for pat in cls.PATTERNS:
            for match in pat.finditer(text):
                code = match.group(1)
                if cls._is_valid(code):
                    return code
        return None

    @classmethod
    def _is_valid(cls, code: str) -> bool:
        if len(code) not in (4, 5, 6, 7, 8):
            return False
        if code.startswith(cls.EXCLUDE_PREFIXES):
            return False
        if len(set(code)) == 1:
            return False
        if code in ("1234", "12345", "123456", "12345678"):
            return False
        return True


# ============================================================================
# Firebase Multi-Node Client (IPv4 httpx with built-in urllib fallback)
# ============================================================================

class FirebaseManager:
    def __init__(self, db: Database, timeout: float = 5.0, cache_ttl: float = 10.0):
        self.db = db
        self.timeout = timeout
        self.cache_ttl = cache_ttl
        self.client = (
            httpx.AsyncClient(
                timeout=httpx.Timeout(timeout, connect=3.5),
                limits=httpx.Limits(max_connections=15, max_keepalive_connections=8),
                transport=httpx.AsyncHTTPTransport(local_address="0.0.0.0", verify=False),
            )
            if HAS_HTTPX
            else None
        )
        self._devices_cache: Dict[str, Dict[str, Any]] = {}
        self._last_fetch: float = 0.0

    async def close(self) -> None:
        if self.client is not None:
            await self.client.aclose()

    async def _get_json(self, base_url: str, path: str, query: str = "") -> Tuple[Optional[Any], bool]:
        url = f"{base_url.rstrip('/')}/{path.strip('/')}.json"
        if query:
            url = f"{url}?{query}"

        if self.client is not None:
            try:
                resp = await self.client.get(url)
                if resp.status_code == 200:
                    return resp.json(), False
                return None, True
            except Exception:
                return None, True

        def _urllib_fetch() -> Tuple[Optional[Any], bool]:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                if resp.status == 200:
                    return json.loads(resp.read().decode("utf-8")), False
                return None, True

        try:
            return await asyncio.to_thread(_urllib_fetch)
        except Exception:
            return None, True

    @staticmethod
    def _is_online(info: Dict[str, Any]) -> bool:
        raw = info.get("status")
        if raw is None:
            raw = info.get("online") if "online" in info else info.get("isOnline")
        if raw is None:
            raw = info.get("state")
        if isinstance(raw, bool):
            return raw
        if isinstance(raw, (int, float)):
            return raw == 1
        if isinstance(raw, str):
            return raw.strip().lower() in ("true", "1", "online", "connected", "active")
        return False

    @staticmethod
    def _extract_phone(info: Dict[str, Any], did: str) -> Optional[str]:
        fields = (
            "mobNo", "mobileNo", "mobilenumber", "mobile_number",
            "phoneNumber", "phoneNo", "phone_number", "phonenumber",
            "phone", "number", "simNumber", "sim1", "sim2", "contact",
        )
        for f in fields:
            val = info.get(f)
            if not val:
                continue
            s = str(val).strip()
            if s in ("None", "null", ""):
                continue
            cleaned = re.sub(r"[\s\-\(\)]", "", s).replace("+91", "")
            if cleaned.isdigit() and len(cleaned) >= 10:
                return cleaned[-10:]
            if s.startswith("+") and len(s) >= 11:
                return s
        digits = re.sub(r"[^\d]", "", str(did))
        if len(digits) >= 10:
            return digits[-10:]
        return None

    async def probe_firebase(self, url: str) -> Tuple[bool, int, int]:
        data, is_err = await self._get_json(url, "clients")
        if is_err:
            return False, 0, 0
        if not isinstance(data, dict):
            return True, 0, 0
        total, online = 0, 0
        for did, info in data.items():
            if isinstance(info, dict) and self._extract_phone(info, did):
                total += 1
                if self._is_online(info):
                    online += 1
        return True, total, online

    async def get_live_devices(self, force_refresh: bool = False) -> Dict[str, Dict[str, Any]]:
        now = time.time()
        if not force_refresh and self._devices_cache and (now - self._last_fetch < self.cache_ttl):
            return self._devices_cache

        fb_rows = self.db.get_firebase_urls()
        urls = [row["url"] for row in fb_rows]

        async def fetch_node(url: str) -> Tuple[str, Optional[Dict[str, Any]]]:
            data, is_err = await self._get_json(url, "clients")
            if not is_err and isinstance(data, dict):
                return url, data
            return url, None

        results = await asyncio.gather(*[fetch_node(u) for u in urls], return_exceptions=True)
        devices: Dict[str, Dict[str, Any]] = {}

        for res in results:
            if isinstance(res, Exception):
                continue
            url, clients = res
            if not clients:
                continue
            for did, info in clients.items():
                if not isinstance(info, dict):
                    continue
                phone = self._extract_phone(info, did)
                if not phone or not self._is_online(info):
                    continue

                short_key = hashlib.md5(f"{url}|{did}".encode()).hexdigest()[:10]
                ts_raw = info.get("lastSeen") or info.get("timestamp") or info.get("time") or 0
                try:
                    ts_val = int(ts_raw)
                except (ValueError, TypeError):
                    ts_val = 0

                devices[short_key] = {
                    "key": short_key,
                    "url": url,
                    "did": did,
                    "phone": phone,
                    "battery": info.get("battery", "?"),
                    "online": True,
                    "timestamp": ts_val,
                }

        sorted_items = sorted(devices.items(), key=lambda x: x[1]["timestamp"], reverse=True)
        self._devices_cache = dict(sorted_items)
        self._last_fetch = time.time()
        return self._devices_cache

    async def get_recent_messages(self, url: str, did: str, limit: int = 10) -> List[Dict[str, Any]]:
        msgs, is_err = await self._get_json(url, f"messages/{did}", query=f'orderBy="$key"&limitToLast={limit}')
        if is_err or not isinstance(msgs, dict):
            msgs, is_err = await self._get_json(url, f"sms/{did}", query=f'orderBy="$key"&limitToLast={limit}')
        if is_err or not isinstance(msgs, dict):
            return []

        parsed: List[Dict[str, Any]] = []
        for k, item in msgs.items():
            if not isinstance(item, dict):
                continue
            body = str(item.get("message") or item.get("text") or item.get("msg") or item.get("body") or "").strip()
            if not body:
                continue
            sender = str(item.get("sender") or item.get("from") or item.get("address") or "Unknown").strip()
            dt_str = str(item.get("dateTime") or item.get("time") or item.get("date") or "").replace("\\", "/")
            raw_id = item.get("id") or item.get("timestamp") or k
            digits = re.sub(r"[^\d]", "", str(raw_id))
            num_id = int(digits) if digits else 0

            parsed.append({
                "key": str(k),
                "num_id": num_id,
                "sender": sender,
                "body": body,
                "date_time": dt_str,
            })

        parsed.sort(key=lambda x: (x["num_id"], x["key"]))
        return parsed


# ============================================================================
# User Session & Live Auto-OTP Monitor
# ============================================================================

@dataclass
class ActiveMonitor:
    user_id: int
    device_key: str
    url: str
    did: str
    phone: str
    seen_keys: set = field(default_factory=set)
    last_num_id: int = 0
    started_at: float = field(default_factory=time.time)
    task: Optional[asyncio.Task] = None


class OTPMonitorService:
    def __init__(self, config: Config, fb: FirebaseManager, db: Database):
        self.config = config
        self.fb = fb
        self.db = db
        self.monitors: Dict[int, ActiveMonitor] = {}

    async def start_monitoring(
        self,
        context: ContextTypes.DEFAULT_TYPE,
        user_id: int,
        device: Dict[str, Any],
    ) -> None:
        await self.stop_monitoring(user_id)

        url = device["url"]
        did = device["did"]
        phone = device["phone"]

        existing = await self.fb.get_recent_messages(url, did, limit=10)
        seen_keys = {m["key"] for m in existing}
        last_num_id = max((m["num_id"] for m in existing), default=0)

        monitor = ActiveMonitor(
            user_id=user_id,
            device_key=device["key"],
            url=url,
            did=did,
            phone=phone,
            seen_keys=seen_keys,
            last_num_id=last_num_id,
        )
        monitor.task = asyncio.create_task(self._poll_worker(context, monitor))
        self.monitors[user_id] = monitor

    async def stop_monitoring(self, user_id: int) -> None:
        mon = self.monitors.pop(user_id, None)
        if mon and mon.task and not mon.task.done():
            mon.task.cancel()

    async def stop_all(self) -> None:
        for uid in list(self.monitors.keys()):
            await self.stop_monitoring(uid)

    async def _poll_worker(self, context: ContextTypes.DEFAULT_TYPE, mon: ActiveMonitor) -> None:
        try:
            while mon.user_id in self.monitors and self.monitors[mon.user_id] is mon:
                if not self.db.has_valid_access(mon.user_id):
                    await safe_send(
                        context,
                        mon.user_id,
                        f"{pe('clock')} <b>ʏᴏᴜʀ ᴀᴄᴄᴇss ʜᴀs ᴇxᴘɪʀᴇᴅ!</b>\n"
                        f"{pe('gift')} <i>Use <b>🎁 REFER TO ACCESS</b>, <b>🎟️ REDEEM</b>, or <b>💎 BUY PAID ACCESS</b>.</i>",
                    )
                    break

                if time.time() - mon.started_at > self.config.MONITOR_TTL:
                    await safe_send(
                        context,
                        mon.user_id,
                        f"{pe('clock')} <b>ʟɪᴠᴇ sᴇssɪᴏɴ ᴇɴᴅᴇᴅ (10 ᴍɪɴs)</b>\n"
                        f"<i>Select the number again from <b>⚡ LIVE DEVICE</b> to continue.</i>",
                    )
                    break

                msgs = await self.fb.get_recent_messages(mon.url, mon.did, limit=8)
                new_msgs = [
                    m for m in msgs
                    if m["key"] not in mon.seen_keys and (m["num_id"] > mon.last_num_id or m["num_id"] == 0)
                ]

                if new_msgs:
                    for m in new_msgs:
                        mon.seen_keys.add(m["key"])
                        if m["num_id"] > mon.last_num_id:
                            mon.last_num_id = m["num_id"]

                        otp = OTPExtractor.extract(m["body"])
                        otp_line = f"\n\n{pe('key')} <b>ᴏᴛᴘ ᴄᴏᴅᴇ:</b> <code>{esc(otp)}</code>\n<i>(Tap code text to copy)</i>" if otp else ""
                        text = (
                            f"{pe('sms')} <b>ɴᴇᴡ ᴏᴛᴘ / sᴍs ʀᴇᴄᴇɪᴠᴇᴅ!</b> {pe('boom')}\n"
                            f"━━━━━━━━━━━━━━━━━━━━━\n"
                            f"{pe('phone')} <b>ɴᴜᴍʙᴇʀ:</b> <code>{esc(mon.phone)}</code>\n"
                            f"{pe('user')} <b>sᴇɴᴅᴇʀ:</b> <code>{esc(m['sender'])}</code>\n"
                            f"💬 <b>ᴍᴇssᴀɢᴇ:</b>\n{esc(m['body'])}"
                            f"{otp_line}"
                        )
                        await safe_send(context, mon.user_id, text)

                await asyncio.sleep(self.config.POLL_INTERVAL)
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.error("Monitor worker error for user %s: %s", mon.user_id, e)
        finally:
            if self.monitors.get(mon.user_id) is mon:
                self.monitors.pop(mon.user_id, None)


# ============================================================================
# Telegram Safe Send/Edit Helpers (Auto-Fallback for Premium Emoji Icons)
# ============================================================================

async def safe_send(
    context: ContextTypes.DEFAULT_TYPE,
    chat_id: int,
    text: str,
    reply_markup: Optional[Any] = None,
) -> Optional[Any]:
    try:
        return await context.bot.send_message(
            chat_id=chat_id,
            text=text,
            parse_mode=constants.ParseMode.HTML,
            reply_markup=reply_markup,
            disable_web_page_preview=True,
        )
    except BadRequest as e:
        err = str(e).lower()
        if any(w in err for w in ("emoji", "document_invalid", "icon", "style")):
            clean_markup = strip_emoji_icons_from_markup(reply_markup)
            try:
                return await context.bot.send_message(
                    chat_id=chat_id,
                    text=text,
                    parse_mode=constants.ParseMode.HTML,
                    reply_markup=clean_markup,
                    disable_web_page_preview=True,
                )
            except Exception:
                pass
        if "can't parse entities" in err:
            plain = re.sub(r"<[^>]+>", "", text)
            return await context.bot.send_message(
                chat_id=chat_id,
                text=plain,
                reply_markup=strip_emoji_icons_from_markup(reply_markup),
            )
        return None
    except Exception as e:
        logger.warning("safe_send error: %s", e)
        return None


async def safe_send_welcome(
    context: ContextTypes.DEFAULT_TYPE,
    chat_id: int,
    text: str,
    welcome_image: Optional[str] = None,
    reply_markup: Optional[Any] = None,
) -> Optional[Any]:
    """Sends welcome photo + caption if welcome_image is configured, else sends text message."""
    if welcome_image:
        try:
            return await context.bot.send_photo(
                chat_id=chat_id,
                photo=welcome_image,
                caption=text[:1024],
                parse_mode=constants.ParseMode.HTML,
                reply_markup=reply_markup,
            )
        except BadRequest as e:
            err = str(e).lower()
            if any(w in err for w in ("emoji", "document_invalid", "icon", "style")):
                try:
                    return await context.bot.send_photo(
                        chat_id=chat_id,
                        photo=welcome_image,
                        caption=text[:1024],
                        parse_mode=constants.ParseMode.HTML,
                        reply_markup=strip_emoji_icons_from_markup(reply_markup),
                    )
                except Exception:
                    pass
            logger.warning("Welcome photo failed (%s), falling back to text.", e)
        except Exception as e:
            logger.warning("Welcome photo exception (%s), falling back to text.", e)

    return await safe_send(context, chat_id, text, reply_markup=reply_markup)


async def safe_edit(
    context: ContextTypes.DEFAULT_TYPE,
    chat_id: int,
    message_id: int,
    text: str,
    reply_markup: Optional[InlineKeyboardMarkup] = None,
) -> bool:
    try:
        await context.bot.edit_message_text(
            chat_id=chat_id,
            message_id=message_id,
            text=text,
            parse_mode=constants.ParseMode.HTML,
            reply_markup=reply_markup,
            disable_web_page_preview=True,
        )
        return True
    except BadRequest as e:
        err = str(e).lower()
        if "message is not modified" in err:
            return True
        if any(w in err for w in ("emoji", "document_invalid", "icon", "style")):
            clean_markup = strip_emoji_icons_from_markup(reply_markup)
            try:
                await context.bot.edit_message_text(
                    chat_id=chat_id,
                    message_id=message_id,
                    text=text,
                    parse_mode=constants.ParseMode.HTML,
                    reply_markup=clean_markup,
                    disable_web_page_preview=True,
                )
                return True
            except Exception:
                pass
        return False
    except Exception:
        return False


# ============================================================================
# ALL-COLORED & RICH EMOJI KEYBOARDS (2 Channel Buttons Per Row)
# ============================================================================

class Keyboards:
    @staticmethod
    def main_reply_keyboard(is_admin: bool = False) -> ReplyKeyboardMarkup:
        rows = [
            [
                btn_reply("⚡ LIVE DEVICE", style="success", emoji_key="bolt"),
                btn_reply("🎁 REFER TO ACCESS", style="primary", emoji_key="gift"),
            ],
            [
                btn_reply("🎟️ REDEEM", style="success", emoji_key="ticket"),
                btn_reply("💎 BUY PAID ACCESS", style="primary", emoji_key="diamond"),
            ],
            [
                btn_reply("👤 MY ACCOUNT", style="primary", emoji_key="user"),
                btn_reply("🛡️ CONTACT ADMIN", style="success", emoji_key="shield"),
            ],
        ]
        if is_admin:
            rows.append([btn_reply("👑 ADMIN PANEL", style="danger", emoji_key="crown")])
        return ReplyKeyboardMarkup(rows, resize_keyboard=True, is_persistent=True)

    @staticmethod
    def force_join_keyboard(channels: List[Dict[str, Any]]) -> InlineKeyboardMarkup:
        """Places 2 '📢 JOIN CHANNEL' buttons per row."""
        buttons: List[List[InlineKeyboardButton]] = []
        current_row: List[InlineKeyboardButton] = []

        for row in channels:
            ch_type = row.get("channel_type", "public")
            b = btn_inline(
                "📢 JOIN CHANNEL",
                url=row["invite_url"],
                style="primary",
                emoji_key="lock" if ch_type == "private" else "mega",
            )
            current_row.append(b)
            if len(current_row) == 2:
                buttons.append(current_row)
                current_row = []

        if current_row:
            buttons.append(current_row)

        buttons.append([
            btn_inline(
                "✅ I HAVE JOINED (VERIFY)",
                callback_data="verify_join",
                style="success",
                emoji_key="check",
            )
        ])
        return InlineKeyboardMarkup(buttons)

    @staticmethod
    def live_devices_keyboard(devices: List[Dict[str, Any]], page: int, total_pages: int, per_page: int) -> InlineKeyboardMarkup:
        keyboard = []
        start = page * per_page
        end = min(start + per_page, len(devices))

        for i in range(start, end):
            dev = devices[i]
            phone = dev["phone"]
            batt = dev.get("battery", "?")
            keyboard.append([
                btn_inline(
                    f"📱 {phone}  |  🔋 {batt}%",
                    callback_data=f"dev_{dev['key']}",
                    style="success",
                    emoji_key="phone",
                )
            ])

        nav = []
        if page > 0:
            nav.append(btn_inline("◀️ PREV", callback_data=f"devpage_{page - 1}", style="primary"))
        nav.append(btn_inline(f"📄 {page + 1}/{total_pages}", callback_data="noop", style="primary", emoji_key="chart"))
        if page < total_pages - 1:
            nav.append(btn_inline("NEXT ▶️", callback_data=f"devpage_{page + 1}", style="primary"))
        if nav:
            keyboard.append(nav)

        keyboard.append([
            btn_inline("🔄 REFRESH LIVE DEVICES", callback_data="refresh_devices", style="success", emoji_key="bolt")
        ])
        return InlineKeyboardMarkup(keyboard)

    @staticmethod
    def device_control_keyboard(device_key: str) -> InlineKeyboardMarkup:
        return InlineKeyboardMarkup([
            [btn_inline("📩 LAST 5 SMS", callback_data=f"last5_{device_key}", style="primary", emoji_key="sms")],
            [btn_inline("🔄 AGAIN NUMBER", callback_data=f"again_{device_key}", style="success", emoji_key="bolt")],
            [btn_inline("🔙 BACK TO LIVE DEVICES", callback_data="back_devices", style="danger", emoji_key="cross")],
        ])

    @staticmethod
    def admin_panel_keyboard(has_welcome_img: bool = False) -> InlineKeyboardMarkup:
        img_label = "🖼️ CHANGE WELCOME IMG" if has_welcome_img else "🖼️ ADD WELCOME IMG"
        return InlineKeyboardMarkup([
            [
                btn_inline("➕ ADD FIREBASE", callback_data="adm_add_fb", style="success", emoji_key="globe"),
                btn_inline("🌐 MANAGE FIREBASE", callback_data="adm_manage_fb", style="primary", emoji_key="globe"),
            ],
            [
                btn_inline("🎟️ CREATE REDEEM", callback_data="adm_create_redeem", style="success", emoji_key="ticket"),
                btn_inline("📋 MANAGE REDEEMS", callback_data="adm_manage_redeems", style="primary", emoji_key="ticket"),
            ],
            [
                btn_inline("🎁 GIFT ACCESS", callback_data="adm_gift", style="success", emoji_key="gift"),
                btn_inline("📢 BROADCAST", callback_data="adm_broadcast", style="primary", emoji_key="mega"),
            ],
            [
                btn_inline("➕ ADD FORCE CHANNEL", callback_data="adm_add_ch", style="success", emoji_key="mega"),
                btn_inline("📋 MANAGE JOIN CHANNELS", callback_data="adm_manage_ch", style="primary", emoji_key="mega"),
            ],
            [
                btn_inline(img_label, callback_data="adm_welcome_img", style="success", emoji_key="image"),
                btn_inline("📊 STATS & REFERRALS", callback_data="adm_stats", style="primary", emoji_key="chart"),
            ],
            [
                btn_inline("👑 MANAGE ADMINS", callback_data="adm_manage_admins", style="danger", emoji_key="crown"),
            ],
        ])

    @staticmethod
    def welcome_image_keyboard(has_image: bool) -> InlineKeyboardMarkup:
        rows = [
            [btn_inline("📤 SEND PHOTO OR IMAGE URL", callback_data="adm_set_welcome_img", style="success", emoji_key="image")]
        ]
        if has_image:
            rows.append([btn_inline("🗑️ REMOVE WELCOME IMAGE", callback_data="adm_del_welcome_img", style="danger", emoji_key="cross")])
        rows.append([btn_inline("🔙 BACK TO ADMIN PANEL", callback_data="adm_home", style="primary", emoji_key="crown")])
        return InlineKeyboardMarkup(rows)

    @staticmethod
    def choose_channel_type_keyboard() -> InlineKeyboardMarkup:
        return InlineKeyboardMarkup([
            [btn_inline("🌐 PUBLIC CHANNEL (@USERNAME)", callback_data="adm_add_ch_public", style="primary", emoji_key="globe")],
            [btn_inline("🔒 PRIVATE CHANNEL (CHANNEL ID)", callback_data="adm_add_ch_private", style="success", emoji_key="lock")],
            [btn_inline("🔙 BACK TO CHANNELS", callback_data="adm_manage_ch", style="danger", emoji_key="cross")],
        ])

    @staticmethod
    def manage_firebase_keyboard(fb_list: List[Dict[str, Any]]) -> InlineKeyboardMarkup:
        keyboard = []
        for idx, item in enumerate(fb_list, start=1):
            short_name = item["url"].replace("https://", "").split(".")[0].upper()
            keyboard.append([
                btn_inline(f"🌐 {idx}. {short_name}", callback_data="noop", style="primary", emoji_key="globe"),
                btn_inline("🗑️ REMOVE", callback_data=f"adm_delfb_{item['id']}", style="danger", emoji_key="cross"),
            ])
        keyboard.append([
            btn_inline("➕ ADD FIREBASE", callback_data="adm_add_fb", style="success", emoji_key="globe"),
            btn_inline("⚡ CHECK HEALTH", callback_data="adm_check_fb", style="primary", emoji_key="bolt"),
        ])
        keyboard.append([btn_inline("🔙 BACK TO ADMIN PANEL", callback_data="adm_home", style="danger", emoji_key="cross")])
        return InlineKeyboardMarkup(keyboard)

    @staticmethod
    def manage_channels_keyboard(channels: List[Dict[str, Any]]) -> InlineKeyboardMarkup:
        keyboard = []
        for idx, item in enumerate(channels, start=1):
            ch_type = item.get("channel_type", "public")
            icon = "🔒" if ch_type == "private" else "🌐"
            title = item.get("title") or item["chat_id"]
            keyboard.append([
                btn_inline(
                    f"{icon} {idx}. {title}",
                    url=item["invite_url"],
                    style="primary",
                    emoji_key="lock" if ch_type == "private" else "mega",
                ),
                btn_inline("🗑️ REMOVE", callback_data=f"adm_delch_{item['id']}", style="danger", emoji_key="cross"),
            ])
        keyboard.append([btn_inline("➕ ADD FORCE CHANNEL", callback_data="adm_add_ch", style="success", emoji_key="mega")])
        keyboard.append([btn_inline("🔙 BACK TO ADMIN PANEL", callback_data="adm_home", style="danger", emoji_key="cross")])
        return InlineKeyboardMarkup(keyboard)

    @staticmethod
    def manage_redeems_keyboard(codes: List[Dict[str, Any]]) -> InlineKeyboardMarkup:
        keyboard = []
        for item in codes[:15]:
            c = item["code"]
            used = item["used_count"]
            max_u = item["max_uses"]
            lbl = item["duration_label"]
            keyboard.append([
                btn_inline(f"🎟️ {c} ({lbl} | {used}/{max_u})", callback_data="noop", style="primary", emoji_key="ticket"),
                btn_inline("🗑️ DELETE", callback_data=f"adm_delredeem_{c}", style="danger", emoji_key="cross"),
            ])
        keyboard.append([btn_inline("➕ CREATE REDEEM", callback_data="adm_create_redeem", style="success", emoji_key="ticket")])
        keyboard.append([btn_inline("🔙 BACK TO ADMIN PANEL", callback_data="adm_home", style="danger", emoji_key="cross")])
        return InlineKeyboardMarkup(keyboard)

    @staticmethod
    def manage_admins_keyboard(super_admins: Set[int], extra_admins: List[Dict[str, Any]]) -> InlineKeyboardMarkup:
        keyboard = []
        for sid in sorted(super_admins):
            keyboard.append([
                btn_inline(f"👑 {sid} (SUPER ADMIN)", callback_data="noop", style="primary", emoji_key="crown")
            ])
        for item in extra_admins:
            aid = item["user_id"]
            keyboard.append([
                btn_inline(f"🛡️ {aid}", callback_data="noop", style="primary", emoji_key="shield"),
                btn_inline("🗑️ REMOVE", callback_data=f"adm_deladmin_{aid}", style="danger", emoji_key="cross"),
            ])
        keyboard.append([btn_inline("➕ ADD NEW ADMIN", callback_data="adm_add_admin", style="success", emoji_key="crown")])
        keyboard.append([btn_inline("🔙 BACK TO ADMIN PANEL", callback_data="adm_home", style="danger", emoji_key="cross")])
        return InlineKeyboardMarkup(keyboard)

    @staticmethod
    def gift_options_keyboard() -> InlineKeyboardMarkup:
        return InlineKeyboardMarkup([
            [btn_inline("👤 GIFT TO SPECIFIC USER ID", callback_data="adm_gift_one", style="primary", emoji_key="user")],
            [btn_inline("🎁 GIFT TO ALL USERS", callback_data="adm_gift_all", style="success", emoji_key="gift")],
            [btn_inline("🔙 BACK TO ADMIN PANEL", callback_data="adm_home", style="danger", emoji_key="cross")],
        ])


# ============================================================================
# Bot Handlers
# ============================================================================

class BotHandlers:
    def __init__(self, config: Config, db: Database, fb: FirebaseManager, monitor: OTPMonitorService):
        self.config = config
        self.db = db
        self.fb = fb
        self.monitor = monitor
        self._device_cache_by_key: Dict[str, Dict[str, Any]] = {}

    def _clear_states(self, context: ContextTypes.DEFAULT_TYPE) -> None:
        for k in (
            "awaiting_fb_url",
            "awaiting_public_channel",
            "awaiting_private_channel_id",
            "awaiting_private_channel_link",
            "pending_private_ch",
            "awaiting_broadcast",
            "awaiting_gift_target",
            "awaiting_gift_duration",
            "awaiting_new_admin",
            "awaiting_user_redeem",
            "awaiting_redeem_duration",
            "awaiting_redeem_max_users",
            "awaiting_redeem_custom_code",
            "awaiting_welcome_image",
            "pending_redeem",
            "gift_mode",
            "gift_target_uid",
        ):
            context.user_data.pop(k, None)

    async def _is_user_joined_or_requested(self, bot: Any, row: Dict[str, Any], uid: int) -> bool:
        raw_cid = str(row["chat_id"]).strip()
        if await self.db.ahas_join_request(raw_cid, uid):
            return True

        m_key = f"mem:{raw_cid}:{uid}"
        hit, cached_ok = self.db._get_cached(m_key)
        if hit:
            return bool(cached_ok)

        target_chat: Any = int(raw_cid) if raw_cid.lstrip("-").isdigit() else raw_cid
        try:
            member = await bot.get_chat_member(target_chat, uid)
            ok = member.status not in ("left", "kicked", "banned")
            self.db._set_cached(m_key, ok, ttl=12.0)
            return ok
        except Exception as e:
            logger.warning("Could not verify membership for %s: %s", raw_cid, e)
            self.db._set_cached(m_key, True, ttl=8.0)
            return True

    async def _check_force_join(self, update: Update, context: ContextTypes.DEFAULT_TYPE, uid: int) -> bool:
        if self.db.is_admin(uid):
            return True
        channels = self.db.get_force_channels()
        if not channels:
            return True

        missing = []
        for row in channels:
            if not await self._is_user_joined_or_requested(context.bot, row, uid):
                missing.append(row)

        if missing:
            ch_lines = []
            for r in missing:
                badge = "🔒 ᴘʀɪᴠᴀᴛᴇ" if r.get("channel_type") == "private" else "🌐 ᴘᴜʙʟɪᴄ"
                title = r.get("title") or r["chat_id"]
                ch_lines.append(f"• <b>{esc(title)}</b> ({badge})")

            gate_text = (
                f"{pe('shield')} <b>ᴄʜᴀɴɴᴇʟ ᴊᴏɪɴ ʀᴇǫᴜɪʀᴇᴅ!</b>\n\n"
                f"Bot use karne ke liye pehle niche diye gaye channel(s) join karein:\n"
                f"{chr(10).join(ch_lines)}\n\n"
                f"<i>Request wali link par sirf Join Request bhejne se bhi bot menu open ho jayega!</i>"
            )
            welcome_img = self.db.get_setting("welcome_image")
            await safe_send_welcome(
                context,
                update.effective_chat.id,
                gate_text,
                welcome_image=welcome_img,
                reply_markup=Keyboards.force_join_keyboard(missing),
            )
            return False
        return True

    async def _check_access(self, update: Update, context: ContextTypes.DEFAULT_TYPE, uid: int) -> bool:
        if not await self._check_force_join(update, context, uid):
            return False
        if self.db.has_valid_access(uid):
            return True

        ref_link = f"https://t.me/{self.config.BOT_USERNAME}?start=ref_{uid}"
        await safe_send(
            context,
            update.effective_chat.id,
            f"{pe('clock')} <b>ʏᴏᴜʀ ᴀᴄᴄᴇss ʜᴀs ᴇxᴘɪʀᴇᴅ!</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"{pe('gift')} <b>Refer & Earn:</b> Har friend ko refer karne par <b>+3 Hours</b> free access!\n"
            f"{pe('ticket')} <b>Redeem Code:</b> Code hai toh <b>🎟️ REDEEM</b> dabayein.\n"
            f"{pe('diamond')} <b>Paid Access:</b> Owner ko DM karke instant access lein: <b>{esc(self.config.ADMIN_USERNAME)}</b>\n\n"
            f"{pe('key')} <b>ʏᴏᴜʀ ʀᴇғᴇʀʀᴀʟ ʟɪɴᴋ:</b>\n<code>{ref_link}</code>",
            reply_markup=InlineKeyboardMarkup([
                [btn_inline("💎 BUY PAID ACCESS (DM OWNER)", url=f"https://t.me/{self.config.ADMIN_USERNAME.lstrip('@')}", style="primary", emoji_key="diamond")],
                [btn_inline("📤 SHARE REFERRAL LINK", url=f"https://t.me/share/url?url={ref_link}", style="success", emoji_key="gift")],
            ]),
        )
        return False

    async def handle_chat_join_request(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        req = update.chat_join_request
        if not req:
            return
        chat_id_str = str(req.chat.id)
        uid = req.from_user.id
        name = f"{req.from_user.first_name or ''} {req.from_user.last_name or ''}".strip() or "User"
        username = req.from_user.username or ""

        self.db.record_join_request(chat_id_str, uid)
        logger.info("Recorded join request from user %s for chat %s", uid, chat_id_str)

        channels = self.db.get_force_channels()
        if not channels:
            return

        for row in channels:
            if not await self._is_user_joined_or_requested(context.bot, row, uid):
                return

        existed_before_req = self.db.get_user(uid) is not None
        user_row, is_new = self.db.register_user(
            user_id=uid,
            first_name=name,
            username=username,
            welcome_seconds=self.config.WELCOME_BONUS_SECONDS,
        )
        if not existed_before_req and is_new and user_row.get("referred_by"):
            ref_uid = int(user_row["referred_by"])
            if self.db.grant_referral_bonus(ref_uid, self.config.REFERRAL_BONUS_SECONDS):
                await safe_send(
                    context,
                    ref_uid,
                    f"{pe('gift')} <b>ɴᴇᴡ ʀᴇғᴇʀʀᴀʟ ᴊᴏɪɴᴇᴅ!</b> {pe('boom')}\n\n"
                    f"{pe('user')} <b>{esc(name)}</b> ne aapke link se bot join kiya!\n"
                    f"{pe('bolt')} Aapko <b>+3 Hours</b> ka bonus access mil gaya hai!",
                )
        is_adm = self.db.is_admin(uid)
        rem_text = format_remaining_time(int(user_row.get("valid_until", 0)), is_admin=is_adm)
        bonus_line = (
            f"\n{pe('gift')} <b>ᴡᴇʟᴄᴏᴍᴇ ʙᴏɴᴜs:</b> <b>30 Minutes</b> Free Access Activated!\n"
            if is_new and not is_adm
            else ""
        )

        welcome_msg = (
            f"{pe('check')} <b>ᴊᴏɪɴ ʀᴇǫᴜᴇsᴛ ᴠᴇʀɪғɪᴇᴅ!</b> {pe('boom')}\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"{pe('new')} ʜᴇʟʟᴏ ( <b>{esc(name)}</b> )!\n"
            f"ᴡᴇʟᴄᴏᴍᴇ ᴛᴏ <b><i>𝙊𝙏𝙋 𝙋𝘼𝙉𝙀𝙇 𝘽𝙊𝙏</i></b>\n"
            f"{bonus_line}"
            f"{pe('key')} <b>ᴜsᴇʀ ɪᴅ:</b> <code>{uid}</code>\n"
            f"{pe('clock')} <b>ᴠᴀʟɪᴅɪᴛʏ:</b> {rem_text}\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"👇 <i>Bot Menu open ho gaya hai, niche buttons use karein:</i>"
        )
        welcome_img = self.db.get_setting("welcome_image")
        await safe_send_welcome(
            context,
            uid,
            welcome_msg,
            welcome_image=welcome_img,
            reply_markup=Keyboards.main_reply_keyboard(is_admin=is_adm),
        )

    async def cmd_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        self._clear_states(context)
        user = update.effective_user
        uid = user.id
        name = f"{user.first_name or ''} {user.last_name or ''}".strip() or "User"
        username = user.username or ""

        if context.args and context.args[0].startswith("ref_"):
            try:
                ref_id = int(context.args[0][4:])
                if ref_id != uid:
                    context.user_data["pending_referrer"] = ref_id
                    # Ensure referrer row exists in DB if possible
                    if not self.db.get_user(ref_id):
                        try:
                            ref_chat = await context.bot.get_chat(ref_id)
                            r_name = f"{ref_chat.first_name or ''} {ref_chat.last_name or ''}".strip() or "User"
                            self.db.register_user(
                                ref_id, r_name, ref_chat.username or "", self.config.WELCOME_BONUS_SECONDS
                            )
                        except Exception:
                            pass
            except ValueError:
                pass

        pending_ref = context.user_data.get("pending_referrer")
        existing_before = self.db.get_user(uid)

        # If user is genuinely brand new and came with a valid referrer, credit referral & register cleanly
        if not existing_before and pending_ref and pending_ref != uid:
            await asyncio.to_thread(
                self.db.register_user,
                uid,
                name,
                username,
                self.config.WELCOME_BONUS_SECONDS,
                pending_ref,
            )
            context.user_data.pop("pending_referrer", None)
            granted = await asyncio.to_thread(
                self.db.grant_referral_bonus,
                int(pending_ref),
                self.config.REFERRAL_BONUS_SECONDS,
            )
            if granted:
                await safe_send(
                    context,
                    int(pending_ref),
                    f"{pe('gift')} <b>ɴᴇᴡ ʀᴇғᴇʀʀᴀʟ ᴊᴏɪɴᴇᴅ!</b> {pe('boom')}\n\n"
                    f"{pe('user')} <b>{esc(name)}</b> ne aapke link se bot join kiya!\n"
                    f"{pe('bolt')} Aapko <b>+3 Hours</b> ka bonus access mil gaya hai!",
                )

        if not await self._check_force_join(update, context, uid):
            return

        pending_ref = context.user_data.pop("pending_referrer", None)
        user_row, is_new = await asyncio.to_thread(
            self.db.register_user,
            uid,
            name,
            username,
            self.config.WELCOME_BONUS_SECONDS,
            pending_ref,
        )

        is_adm = self.db.is_admin(uid)
        has_acc = self.db.has_valid_access(uid)
        status_label = "ᴀᴄᴛɪᴠᴇ (ʀᴇᴀᴅʏ)" if has_acc else "ᴇxᴘɪʀᴇᴅ"
        rem_text = format_remaining_time(int(user_row.get("valid_until", 0)), is_admin=is_adm)

        bonus_section = (
            f"\n{pe('gift')} <b>ʏᴏᴜʀ 30-ᴍɪɴᴜᴛᴇ ғʀᴇᴇ ᴡᴇʟᴄᴏᴍᴇ ᴀᴄᴄᴇss:</b>\n"
            f"{pe('key')} <code>{uid}</code>\n"
            f"<i>(Tap User ID text to copy)</i>\n"
            if is_new and not is_adm
            else f"\n{pe('key')} <b>ʏᴏᴜʀ ᴜsᴇʀ ɪᴅ:</b> <code>{uid}</code>\n<i>(Tap ID text to copy)</i>\n"
        )

        welcome_msg = (
            f"{pe('new')} ʜᴇʟʟᴏ ( <b>{esc(name)}</b> )!\n"
            f"ᴡᴇʟᴄᴏᴍᴇ ᴛᴏ <b><i>𝙊𝙏𝙋 𝙋𝘼𝙉𝙀𝙇 𝘽𝙊𝙏</i></b> {pe('boom')}\n"
            f"{bonus_section}\n"
            f"{pe('bolt')} <b>sᴛᴀᴛᴜs:</b>  {status_label}\n"
            f"{pe('clock')} <b>ᴠᴀʟɪᴅɪᴛʏ:</b> {rem_text}\n\n"
            f"{pe('gift')} <i>Har refer par payein <b>+3 Hours Free Access!</b></i>"
        )
        welcome_img = self.db.get_setting("welcome_image")
        await safe_send_welcome(
            context,
            update.effective_chat.id,
            welcome_msg,
            welcome_image=welcome_img,
            reply_markup=Keyboards.main_reply_keyboard(is_admin=is_adm),
        )

    async def show_live_devices(
        self,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE,
        page: int = 0,
        edit: bool = False,
        force_refresh: bool = False,
    ) -> None:
        uid = update.effective_user.id
        if not await self._check_access(update, context, uid):
            return

        devices_map = await self.fb.get_live_devices(force_refresh=force_refresh)
        self._device_cache_by_key.update(devices_map)
        devices_list = list(devices_map.values())

        if not devices_list:
            text = (
                f"{pe('phone')} <b>ɴᴏ ʟɪᴠᴇ ᴅᴇᴠɪᴄᴇs ᴏɴʟɪɴᴇ ʀɪɢʜᴛ ɴᴏᴡ</b>\n\n"
                "Abhi Firebase par koi online device nahi mila.\n"
                "<i>Thodi der baad <b>🔄 REFRESH</b> karke check karein.</i>"
            )
            kb = InlineKeyboardMarkup([
                [btn_inline("🔄 REFRESH LIVE DEVICES", callback_data="refresh_devices", style="success", emoji_key="bolt")]
            ])
            if edit and update.callback_query:
                await safe_edit(context, update.callback_query.message.chat_id, update.callback_query.message.message_id, text, kb)
            else:
                await safe_send(context, update.effective_chat.id, text, kb)
            return

        total_pages = max(1, math.ceil(len(devices_list) / self.config.DEVICES_PER_PAGE))
        page = max(0, min(page, total_pages - 1))

        text = (
            f"{pe('bolt')} <b>ʟɪᴠᴇ ᴏɴʟɪɴᴇ ᴅᴇᴠɪᴄᴇs ({len(devices_list)})</b> {pe('boom')}\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"Kisi bhi green number button par click karein — us par aane wala <b>OTP automatic chat mein aa jayega</b>:"
        )
        kb = Keyboards.live_devices_keyboard(devices_list, page, total_pages, self.config.DEVICES_PER_PAGE)

        if edit and update.callback_query:
            await safe_edit(context, update.callback_query.message.chat_id, update.callback_query.message.message_id, text, kb)
        else:
            await safe_send(context, update.effective_chat.id, text, kb)

    async def select_device(
        self,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE,
        device_key: str,
        edit: bool = True,
    ) -> None:
        uid = update.effective_user.id
        if not await self._check_access(update, context, uid):
            return

        device = self._device_cache_by_key.get(device_key)
        if not device:
            all_devs = await self.fb.get_live_devices(force_refresh=True)
            self._device_cache_by_key.update(all_devs)
            device = all_devs.get(device_key)

        if not device:
            msg = f"{pe('cross')} Ye device ab offline ho chuka hai ya uplabdh nahi hai."
            if edit and update.callback_query:
                await safe_edit(
                    context,
                    update.callback_query.message.chat_id,
                    update.callback_query.message.message_id,
                    msg,
                    InlineKeyboardMarkup([[btn_inline("🔙 BACK TO LIVE DEVICES", callback_data="back_devices", style="danger", emoji_key="cross")]]),
                )
            else:
                await safe_send(context, update.effective_chat.id, msg)
            return

        recent: List[str] = context.user_data.setdefault("recent_dev_keys", [])
        if device_key not in recent:
            recent.append(device_key)
        if len(recent) > 15:
            recent.pop(0)

        await self.monitor.start_monitoring(context, uid, device)

        text = (
            f"{pe('phone')} <b>ᴅᴇᴠɪᴄᴇ ᴄᴏɴɴᴇᴄᴛᴇᴅ — ᴀᴜᴛᴏ ᴏᴛᴘ ᴏɴ</b> {pe('boom')}\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"{pe('key')} <b>ɴᴜᴍʙᴇʀ:</b> <code>{esc(device['phone'])}</code>\n"
            f"🟢 <b>sᴛᴀᴛᴜs:</b> Online\n"
            f"🔋 <b>ʙᴀᴛᴛᴇʀʏ:</b> <code>{esc(device.get('battery', '?'))}%</code>\n"
            f"{pe('bolt')} <b>ʟɪᴠᴇ ᴏᴛᴘ:</b> Active (10 min session)\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"{pe('check')} Ab is number par jo bhi naya OTP/SMS aayega, wo <b>automatic isi chat mein</b> aa jayega!\n"
            f"{pe('sms')} Purane messages dekhne ke liye <b>📩 LAST 5 SMS</b> dabayein.\n"
            f"🔄 Naya number chahiye toh <b>🔄 AGAIN NUMBER</b> dabayein."
        )
        kb = Keyboards.device_control_keyboard(device_key)

        if edit and update.callback_query:
            await safe_edit(context, update.callback_query.message.chat_id, update.callback_query.message.message_id, text, kb)
        else:
            await safe_send(context, update.effective_chat.id, text, kb)

    async def select_again_number(
        self,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE,
        current_key: str,
    ) -> None:
        uid = update.effective_user.id
        if not await self._check_access(update, context, uid):
            return

        await self.monitor.stop_monitoring(uid)

        devices_map = await self.fb.get_live_devices(force_refresh=False)
        if len(devices_map) <= 1:
            devices_map = await self.fb.get_live_devices(force_refresh=True)
        self._device_cache_by_key.update(devices_map)

        if not devices_map:
            await self.show_live_devices(update, context, page=0, edit=True, force_refresh=True)
            return

        recent: List[str] = context.user_data.setdefault("recent_dev_keys", [])
        if current_key and current_key not in recent:
            recent.append(current_key)

        candidates = [k for k in devices_map.keys() if k not in recent]
        if not candidates:
            recent.clear()
            candidates = [k for k in devices_map.keys() if k != current_key]
        if not candidates:
            candidates = list(devices_map.keys())

        new_key = random.choice(candidates)
        await self.select_device(update, context, new_key, edit=True)

    async def show_last_5_sms(
        self,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE,
        device_key: str,
    ) -> None:
        uid = update.effective_user.id
        if not await self._check_access(update, context, uid):
            return

        query = update.callback_query
        device = self._device_cache_by_key.get(device_key)
        if not device:
            await safe_edit(
                context,
                query.message.chat_id,
                query.message.message_id,
                f"{pe('cross')} Device session expire ho gaya hai. Dubara number select karein.",
                InlineKeyboardMarkup([[btn_inline("🔙 BACK TO LIVE DEVICES", callback_data="back_devices", style="danger", emoji_key="cross")]]),
            )
            return

        msgs = await self.fb.get_recent_messages(device["url"], device["did"], limit=5)
        last_5 = list(reversed(msgs[-5:]))

        if not last_5:
            text = (
                f"{pe('sms')} <b>ʟᴀsᴛ 5 sᴍs — {esc(device['phone'])}</b>\n"
                f"━━━━━━━━━━━━━━━━━━━━━\n"
                f"Is number par abhi tak koi SMS record nahi mila."
            )
        else:
            lines = [
                f"{pe('sms')} <b>ʟᴀsᴛ {len(last_5)} sᴍs — <code>{esc(device['phone'])}</code></b>",
                "━━━━━━━━━━━━━━━━━━━━━",
            ]
            for idx, m in enumerate(last_5, start=1):
                otp = OTPExtractor.extract(m["body"])
                otp_tag = f" | {pe('key')} <code>{esc(otp)}</code>" if otp else ""
                time_tag = f" ({esc(m['date_time'])})" if m["date_time"] else ""
                lines.append(
                    f"<b>{idx}. From:</b> <code>{esc(m['sender'])}</code>{time_tag}{otp_tag}\n"
                    f"💬 {esc(m['body'])}\n"
                )
            text = "\n".join(lines)[:3950]

        kb = InlineKeyboardMarkup([
            [btn_inline("🔄 REFRESH LAST 5 SMS", callback_data=f"last5_{device_key}", style="success", emoji_key="bolt")],
            [btn_inline("🔙 BACK TO DEVICE", callback_data=f"dev_{device_key}", style="danger", emoji_key="cross")],
        ])
        await safe_edit(context, query.message.chat_id, query.message.message_id, text, kb)

    async def show_redeem_prompt(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        uid = update.effective_user.id
        if not await self._check_force_join(update, context, uid):
            return

        if not self.db.get_user(uid):
            user = update.effective_user
            name = f"{user.first_name or ''} {user.last_name or ''}".strip() or "User"
            self.db.register_user(uid, name, user.username or "", self.config.WELCOME_BONUS_SECONDS)

        self._clear_states(context)
        context.user_data["awaiting_user_redeem"] = True
        text = (
            f"{pe('ticket')} <b>ʀᴇᴅᴇᴇᴍ ᴀᴄᴄᴇss ᴄᴏᴅᴇ</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"Apna <b>Redeem Code</b> niche type karke send karein:\n"
            f"<i>Example: <code>OTP-AB12-CD34</code></i>"
        )
        kb = InlineKeyboardMarkup([
            [btn_inline("❌ CANCEL", callback_data="cancel_user_input", style="danger", emoji_key="cross")]
        ])
        await safe_send(context, update.effective_chat.id, text, kb)

    async def show_buy_paid_access(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        uid = update.effective_user.id
        if not await self._check_force_join(update, context, uid):
            return

        owner_user = self.config.ADMIN_USERNAME
        text = (
            f"{pe('diamond')} <b>ʙᴜʏ ᴘᴀɪᴅ ᴀᴄᴄᴇss — ᴘʀᴇᴍɪᴜᴍ ᴘʟᴀɴs</b> {pe('boom')}\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"{pe('bolt')} <b>Unlimited Fast OTP Access</b> lene ke liye direct Owner ko DM karein!\n\n"
            f"{pe('key')} <b>ʏᴏᴜʀ ᴜsᴇʀ ɪᴅ:</b> <code>{uid}</code>\n"
            f"<i>(Tap User ID to copy & send to Owner)</i>\n\n"
            f"{pe('crown')} <b>ᴏᴡɴᴇʀ:</b> <b>{esc(owner_user)}</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"👇 <i>Niche button par click karke Owner ko direct DM karein:</i>"
        )
        kb = InlineKeyboardMarkup([
            [btn_inline(f"👑 DM OWNER TO BUY ({owner_user})", url=f"https://t.me/{owner_user.lstrip('@')}", style="success", emoji_key="diamond")],
            [btn_inline("🎟️ HAVE A REDEEM CODE?", callback_data="open_redeem", style="primary", emoji_key="ticket")],
        ])
        await safe_send(context, update.effective_chat.id, text, kb)

    async def show_refer_panel(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        uid = update.effective_user.id
        if not await self._check_force_join(update, context, uid):
            return

        user = self.db.get_user(uid) or {}
        ref_count = int(user.get("referral_count", 0))
        ref_link = f"https://t.me/{self.config.BOT_USERNAME}?start=ref_{uid}"
        rem_text = format_remaining_time(int(user.get("valid_until", 0)), is_admin=self.db.is_admin(uid))

        text = (
            f"{pe('gift')} <b>ʀᴇғᴇʀ & ᴇᴀʀɴ ᴘʀᴏɢʀᴀᴍ</b> {pe('boom')}\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"{pe('bolt')} Har 1 friend ko invite karne par aapko milega:\n"
            f"<b>+3 Hours Free Panel Access!</b>\n\n"
            f"{pe('chart')} <b>ᴛᴏᴛᴀʟ ʀᴇғᴇʀʀᴀʟs:</b> <code>{ref_count}</code>\n"
            f"{pe('clock')} <b>ᴄᴜʀʀᴇɴᴛ ᴀᴄᴄᴇss:</b> {rem_text}\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"{pe('key')} <b>ʏᴏᴜʀ ʀᴇғᴇʀʀᴀʟ ʟɪɴᴋ:</b>\n"
            f"<code>{ref_link}</code>\n"
            f"<i>(Tap link text to copy)</i>"
        )
        kb = InlineKeyboardMarkup([
            [btn_inline("📤 SHARE LINK ON TELEGRAM", url=f"https://t.me/share/url?url={ref_link}", style="success", emoji_key="gift")],
        ])
        await safe_send(context, update.effective_chat.id, text, kb)

    async def show_account_panel(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        uid = update.effective_user.id
        if not await self._check_force_join(update, context, uid):
            return

        user = self.db.get_user(uid)
        if not user:
            user, _ = self.db.register_user(
                uid, update.effective_user.first_name or "User", update.effective_user.username or "", self.config.WELCOME_BONUS_SECONDS
            )

        is_adm = self.db.is_admin(uid)
        has_access = self.db.has_valid_access(uid)
        status_str = "🟢 ᴀᴄᴛɪᴠᴇ" if has_access else "🔴 ᴇxᴘɪʀᴇᴅ"
        rem_text = format_remaining_time(int(user.get("valid_until", 0)), is_admin=is_adm)
        joined_date = datetime_str(int(user.get("joined_at", int(time.time()))))

        text = (
            f"{pe('user')} <b>ᴍʏ ᴀᴄᴄᴏᴜɴᴛ ᴅᴇᴛᴀɪʟs</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"{pe('user')} <b>ɴᴀᴍᴇ:</b> {esc(user.get('first_name', 'User'))}\n"
            f"{pe('key')} <b>ᴜsᴇʀ ɪᴅ:</b> <code>{uid}</code>\n"
            f"{pe('bolt')} <b>sᴛᴀᴛᴜs:</b> {status_str}\n"
            f"{pe('clock')} <b>ᴠᴀʟɪᴅɪᴛʏ:</b> {rem_text}\n"
            f"{pe('gift')} <b>ᴛᴏᴛᴀʟ ʀᴇғᴇʀʀᴀʟs:</b> <code>{int(user.get('referral_count', 0))}</code>\n"
            f"{pe('chart')} <b>ᴊᴏɪɴᴇᴅ ᴏɴ:</b> <code>{joined_date}</code>\n"
            f"━━━━━━━━━━━━━━━━━━━━━"
        )
        kb = InlineKeyboardMarkup([
            [btn_inline("💎 BUY PAID ACCESS", url=f"https://t.me/{self.config.ADMIN_USERNAME.lstrip('@')}", style="primary", emoji_key="diamond")],
            [btn_inline("🎁 REFER & GET +3 HOURS", callback_data="open_refer", style="success", emoji_key="gift")],
        ])
        await safe_send(context, update.effective_chat.id, text, kb)

    async def show_contact_admin(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        admin_user = self.config.ADMIN_USERNAME
        text = (
            f"{pe('shield')} <b>ᴄᴏɴᴛᴀᴄᴛ ᴀᴅᴍɪɴ & sᴜᴘᴘᴏʀᴛ</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"Kisi bhi help, paid access plan, ya support ke liye Admin ko direct message karein:\n\n"
            f"{pe('crown')} <b>ᴀᴅᴍɪɴ:</b> <b>{esc(admin_user)}</b>"
        )
        kb = InlineKeyboardMarkup([
            [btn_inline("👑 MESSAGE ADMIN", url=f"https://t.me/{admin_user.lstrip('@')}", style="primary", emoji_key="crown")],
        ])
        await safe_send(context, update.effective_chat.id, text, kb)

    # ---- Admin Panel Handlers ----

    async def cmd_admin(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not self.db.is_admin(update.effective_user.id):
            return
        self._clear_states(context)
        await self.show_admin_panel(update, context, edit=False)

    async def show_admin_panel(self, update: Update, context: ContextTypes.DEFAULT_TYPE, edit: bool = False) -> None:
        fb_count = len(self.db.get_firebase_urls())
        ch_count = len(self.db.get_force_channels())
        users = self.db.get_all_users()
        users_count = len(users)
        total_refs = sum(int(u.get("referral_count", 0)) for u in users)
        redeem_count = len(self.db.get_all_redeem_codes())
        has_img = bool(self.db.get_setting("welcome_image"))
        db_badge = "Neon PG" if self.db.backend == "postgres" else "SQLite"

        text = (
            f"{pe('crown')} <b>ᴀᴅᴍɪɴ ᴄᴏɴᴛʀᴏʟ ᴘᴀɴᴇʟ</b> {pe('boom')}\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"🗄️ <b>ᴅᴀᴛᴀʙᴀsᴇ:</b> <code>{db_badge}</code>\n"
            f"{pe('user')} <b>ᴛᴏᴛᴀʟ ᴜsᴇʀs:</b> <code>{users_count}</code>\n"
            f"{pe('gift')} <b>ᴛᴏᴛᴀʟ ʀᴇғᴇʀʀᴀʟs:</b> <code>{total_refs}</code>\n"
            f"{pe('globe')} <b>ғɪʀᴇʙᴀsᴇ ᴅᴀᴛᴀʙᴀsᴇs:</b> <code>{fb_count}</code>\n"
            f"{pe('mega')} <b>ғᴏʀᴄᴇ-ᴊᴏɪɴ ᴄʜᴀɴɴᴇʟs:</b> <code>{ch_count}</code>\n"
            f"{pe('ticket')} <b>ᴀᴄᴛɪᴠᴇ ʀᴇᴅᴇᴇᴍs:</b> <code>{redeem_count}</code>\n"
            f"{pe('image')} <b>ᴡᴇʟᴄᴏᴍᴇ ɪᴍᴀɢᴇ:</b> {'✅ Set' if has_img else '❌ Not Set'}\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"<i>Niche diye gaye colored buttons se panel manage karein:</i>"
        )
        kb = Keyboards.admin_panel_keyboard(has_welcome_img=has_img)
        if edit and update.callback_query:
            await safe_edit(context, update.callback_query.message.chat_id, update.callback_query.message.message_id, text, kb)
        else:
            await safe_send(context, update.effective_chat.id, text, kb)

    async def show_stats_and_referrals(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        query = update.callback_query
        users = self.db.get_all_users()
        now = int(time.time())
        active_users = sum(1 for u in users if int(u.get("valid_until", 0)) > now)
        total_refs = sum(int(u.get("referral_count", 0)) for u in users)

        top_referrers = sorted(users, key=lambda x: int(x.get("referral_count", 0)), reverse=True)[:10]
        top_lines = []
        for idx, u in enumerate(top_referrers, start=1):
            rc = int(u.get("referral_count", 0))
            uname = f"@{u['username']}" if u.get("username") else u.get("first_name", "User")
            top_lines.append(f"<b>{idx}.</b> {esc(uname)} (<code>{u['user_id']}</code>) — <b>{rc}</b> refers")

        top_block = "\n".join(top_lines) if top_lines else "<i>Koi referral data nahi mila.</i>"
        text = (
            f"{pe('chart')} <b>ᴜsᴇʀs & ʀᴇғᴇʀʀᴀʟ sᴛᴀᴛs</b> {pe('boom')}\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"{pe('user')} <b>ᴛᴏᴛᴀʟ ᴜsᴇʀs:</b> <code>{len(users)}</code>\n"
            f"{pe('check')} <b>ᴀᴄᴛɪᴠᴇ ᴜsᴇʀs:</b> <code>{active_users}</code>\n"
            f"{pe('gift')} <b>ᴛᴏᴛᴀʟ ʀᴇғᴇʀʀᴀʟs:</b> <code>{total_refs}</code>\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"🏆 <b>ᴛᴏᴘ ʀᴇғᴇʀʀᴇʀs:</b>\n{top_block}"
        )
        await safe_edit(
            context,
            query.message.chat_id,
            query.message.message_id,
            text,
            InlineKeyboardMarkup([[btn_inline("🔙 BACK TO ADMIN PANEL", callback_data="adm_home", style="primary", emoji_key="crown")]]),
        )

    async def show_welcome_image_menu(self, update: Update, context: ContextTypes.DEFAULT_TYPE, edit: bool = True) -> None:
        img = self.db.get_setting("welcome_image")
        status_line = f"{pe('check')} <b>Current Status:</b> Set (<code>{esc(img[:36] + '...' if img and len(img) > 36 else img)}</code>)" if img else f"{pe('cross')} <b>Current Status:</b> Not Set"
        text = (
            f"{pe('image')} <b>ᴡᴇʟᴄᴏᴍᴇ ɪᴍᴀɢᴇ sᴇᴛᴛɪɴɢs</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"{status_line}\n\n"
            f"Jab koi user <code>/start</code> karega ya join request bhejega, toh ye image welcome message ke saath dikhegi."
        )
        kb = Keyboards.welcome_image_keyboard(has_image=bool(img))
        if edit and update.callback_query:
            await safe_edit(context, update.callback_query.message.chat_id, update.callback_query.message.message_id, text, kb)
        else:
            await safe_send(context, update.effective_chat.id, text, kb)

    async def show_manage_firebase(self, update: Update, context: ContextTypes.DEFAULT_TYPE, edit: bool = True) -> None:
        fb_list = self.db.get_firebase_urls()
        if not fb_list:
            text = f"{pe('globe')} <b>ᴍᴀɴᴀɢᴇ ғɪʀᴇʙᴀsᴇ</b>\n\nAbhi koi Firebase URL add nahi hai."
        else:
            lines = [f"{pe('globe')} <b>ᴍᴀɴᴀɢᴇ ғɪʀᴇʙᴀsᴇ ᴅᴀᴛᴀʙᴀsᴇs</b>", "━━━━━━━━━━━━━━━━━━━━━"]
            for i, item in enumerate(fb_list, start=1):
                lines.append(f"<b>{i}.</b> <code>{esc(item['url'])}</code>")
            lines.append("\n<i>Kisi bhi Firebase ko hatane ke liye red <b>🗑️ REMOVE</b> button dabayein:</i>")
            text = "\n".join(lines)

        kb = Keyboards.manage_firebase_keyboard(fb_list)
        if edit and update.callback_query:
            await safe_edit(context, update.callback_query.message.chat_id, update.callback_query.message.message_id, text, kb)
        else:
            await safe_send(context, update.effective_chat.id, text, kb)

    async def show_manage_channels(self, update: Update, context: ContextTypes.DEFAULT_TYPE, edit: bool = True) -> None:
        channels = self.db.get_force_channels()
        if not channels:
            text = (
                f"{pe('mega')} <b>ᴍᴀɴᴀɢᴇ ᴊᴏɪɴ ᴄʜᴀɴɴᴇʟs</b>\n"
                "━━━━━━━━━━━━━━━━━━━━━\n"
                "Abhi koi Force-Join channel set nahi hai.\n"
                "<i>Public (@username) ya Private (Channel ID) add karne ke liye niche button dabayein:</i>"
            )
        else:
            lines = [f"{pe('mega')} <b>ᴍᴀɴᴀɢᴇ ᴊᴏɪɴ ᴄʜᴀɴɴᴇʟs</b>", "━━━━━━━━━━━━━━━━━━━━━"]
            for i, item in enumerate(channels, start=1):
                ctype = "🔒 Private" if item.get("channel_type") == "private" else "🌐 Public"
                title = item.get("title") or item["chat_id"]
                lines.append(f"<b>{i}. {esc(title)}</b> ({ctype})\n    └ ID: <code>{esc(item['chat_id'])}</code>")
            lines.append("\n<i>Note: Bot ko har Public & Private channel mein Admin zaroor banayein.</i>")
            text = "\n".join(lines)

        kb = Keyboards.manage_channels_keyboard(channels)
        if edit and update.callback_query:
            await safe_edit(context, update.callback_query.message.chat_id, update.callback_query.message.message_id, text, kb)
        else:
            await safe_send(context, update.effective_chat.id, text, kb)

    async def show_manage_redeems(self, update: Update, context: ContextTypes.DEFAULT_TYPE, edit: bool = True) -> None:
        codes = self.db.get_all_redeem_codes()
        if not codes:
            text = (
                f"{pe('ticket')} <b>ᴍᴀɴᴀɢᴇ ʀᴇᴅᴇᴇᴍ ᴄᴏᴅᴇs</b>\n"
                "━━━━━━━━━━━━━━━━━━━━━\n"
                "Abhi koi Redeem Code banaya nahi gaya hai.\n"
                "<i>Naya code banane ke liye <b>➕ CREATE REDEEM</b> dabayein:</i>"
            )
        else:
            lines = [f"{pe('ticket')} <b>ᴀᴄᴛɪᴠᴇ ʀᴇᴅᴇᴇᴍ ᴄᴏᴅᴇs ({len(codes)})</b>", "━━━━━━━━━━━━━━━━━━━━━"]
            for i, item in enumerate(codes[:15], start=1):
                lines.append(
                    f"<b>{i}.</b> <code>{esc(item['code'])}</code> — <b>{esc(item['duration_label'])}</b> "
                    f"({item['used_count']}/{item['max_uses']} users)"
                )
            text = "\n".join(lines)

        kb = Keyboards.manage_redeems_keyboard(codes)
        if edit and update.callback_query:
            await safe_edit(context, update.callback_query.message.chat_id, update.callback_query.message.message_id, text, kb)
        else:
            await safe_send(context, update.effective_chat.id, text, kb)

    async def show_manage_admins(self, update: Update, context: ContextTypes.DEFAULT_TYPE, edit: bool = True) -> None:
        extra_admins = self.db.get_extra_admins()
        text = (
            f"{pe('crown')} <b>ᴍᴀɴᴀɢᴇ ʙᴏᴛ ᴀᴅᴍɪɴs</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"Super Admins config se protected hain. Extra Admins ko yahan se add ya remove kar sakte hain:"
        )
        kb = Keyboards.manage_admins_keyboard(self.db.super_admins, extra_admins)
        if edit and update.callback_query:
            await safe_edit(context, update.callback_query.message.chat_id, update.callback_query.message.message_id, text, kb)
        else:
            await safe_send(context, update.effective_chat.id, text, kb)

    def _finalize_redeem_creation(self, uid: int, pending: Dict[str, Any], code_str: str) -> Tuple[bool, str]:
        clean_code = re.sub(r"[^A-Za-z0-9\-_]", "", code_str.strip().upper())
        if not clean_code or len(clean_code) < 3:
            return False, f"{pe('cross')} Code kam se kam 3 characters ka hona chahiye (A-Z, 0-9)."

        ok = self.db.create_redeem_code(
            code=clean_code,
            duration_seconds=pending["seconds"],
            is_lifetime=pending["is_lifetime"],
            duration_label=pending["label"],
            max_uses=pending["max_uses"],
            created_by=uid,
        )
        if not ok:
            return False, f"⚠️ Code <code>{esc(clean_code)}</code> pehle se exist karta hai!"

        msg = (
            f"{pe('check')} <b>ʀᴇᴅᴇᴇᴍ ᴄᴏᴅᴇ ᴄʀᴇᴀᴛᴇᴅ!</b> {pe('boom')}\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"{pe('ticket')} <b>ᴄᴏᴅᴇ:</b> <code>{esc(clean_code)}</code>\n"
            f"{pe('clock')} <b>ᴠᴀʟɪᴅɪᴛʏ:</b> <b>{esc(pending['label'])}</b>\n"
            f"{pe('user')} <b>ᴍᴀx ᴜsᴇʀs:</b> <code>{pending['max_uses']}</code>\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"<i>(Tap code text to copy & share with users)</i>"
        )
        return True, msg

    async def handle_text(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not update.message:
            return
        text = (update.message.text or "").strip()
        uid = update.effective_user.id

        if text in USER_MENU_BUTTONS:
            self._clear_states(context)

        if text in ("⚡ LIVE DEVICE", "LIVE DEVICE", "Live Device"):
            await self.show_live_devices(update, context, page=0, edit=False)
            return
        if text in ("🎁 REFER TO ACCESS", "REFER TO ACCESS", "Refer to Access"):
            await self.show_refer_panel(update, context)
            return
        if text in ("🎟️ REDEEM", "REDEEM", "Redeem"):
            await self.show_redeem_prompt(update, context)
            return
        if text in ("💎 BUY PAID ACCESS", "BUY PAID ACCESS", "Buy Paid Access"):
            await self.show_buy_paid_access(update, context)
            return
        if text in ("👤 MY ACCOUNT", "MY ACCOUNT", "Account"):
            await self.show_account_panel(update, context)
            return
        if text in ("🛡️ CONTACT ADMIN", "CONTACT ADMIN", "Contact Admin"):
            await self.show_contact_admin(update, context)
            return
        if text in ("👑 ADMIN PANEL", "ADMIN PANEL", "Admin Panel") and self.db.is_admin(uid):
            await self.show_admin_panel(update, context, edit=False)
            return

        if context.user_data.get("awaiting_user_redeem"):
            context.user_data.pop("awaiting_user_redeem", None)
            if not await self._check_force_join(update, context, uid):
                return

            ok, result_msg = self.db.redeem_code_for_user(text, uid)
            if ok:
                user_row = self.db.get_user(uid) or {}
                rem_text = format_remaining_time(int(user_row.get("valid_until", 0)), is_admin=self.db.is_admin(uid))
                await safe_send(
                    context,
                    update.effective_chat.id,
                    f"{pe('check')} <b>ʀᴇᴅᴇᴇᴍ sᴜᴄᴄᴇssғᴜʟ!</b> {pe('boom')}\n"
                    f"━━━━━━━━━━━━━━━━━━━━━\n"
                    f"{pe('gift')} <b>ᴀᴅᴅᴇᴅ ᴛɪᴍᴇ:</b> <b>{esc(result_msg)}</b>\n"
                    f"{pe('clock')} <b>ᴛᴏᴛᴀʟ ᴠᴀʟɪᴅɪᴛʏ:</b> {rem_text}\n"
                    f"━━━━━━━━━━━━━━━━━━━━━\n"
                    f"<i>Ab aap <b>⚡ LIVE DEVICE</b> use kar sakte hain!</i>",
                    reply_markup=Keyboards.main_reply_keyboard(is_admin=self.db.is_admin(uid)),
                )
            else:
                await safe_send(
                    context,
                    update.effective_chat.id,
                    result_msg,
                    reply_markup=Keyboards.main_reply_keyboard(is_admin=self.db.is_admin(uid)),
                )
            return

        if not self.db.is_admin(uid):
            return

        # Welcome Image Input (Photo or URL)
        if context.user_data.get("awaiting_welcome_image"):
            context.user_data.pop("awaiting_welcome_image", None)
            photo_val: Optional[str] = None
            if update.message.photo:
                photo_val = update.message.photo[-1].file_id
            elif text.startswith(("http://", "https://")):
                photo_val = text.split()[0].strip()

            if not photo_val:
                await safe_send(
                    context,
                    update.effective_chat.id,
                    f"{pe('cross')} Kripya ek <b>Photo</b> bhejein ya valid <code>https://...</code> image URL send karein.",
                )
                await self.show_welcome_image_menu(update, context, edit=False)
                return

            self.db.set_setting("welcome_image", photo_val)
            await safe_send(context, update.effective_chat.id, f"{pe('check')} <b>ᴡᴇʟᴄᴏᴍᴇ ɪᴍᴀɢᴇ sᴀᴠᴇᴅ!</b>")
            await self.show_welcome_image_menu(update, context, edit=False)
            return

        if context.user_data.get("awaiting_redeem_duration"):
            context.user_data.pop("awaiting_redeem_duration", None)
            parsed = parse_duration_string(text)
            if not parsed:
                await safe_send(
                    context,
                    update.effective_chat.id,
                    f"{pe('cross')} Invalid duration format!\nUse: <code>30m</code>, <code>5h</code>, <code>1d</code>, <code>7d</code>, <code>lifetime</code>",
                )
                return
            seconds, is_lifetime, label = parsed
            context.user_data["pending_redeem"] = {
                "seconds": seconds,
                "is_lifetime": is_lifetime,
                "label": label,
            }
            context.user_data["awaiting_redeem_max_users"] = True
            await safe_send(
                context,
                update.effective_chat.id,
                f"{pe('clock')} <b>Duration Set:</b> <b>{esc(label)}</b>\n\n"
                f"{pe('user')} Ab batayein ye code <b>kitne users</b> ke liye banana hai?\n"
                f"<i>Example: <code>1</code>, <code>5</code>, <code>20</code>, <code>100</code></i>",
                reply_markup=InlineKeyboardMarkup([
                    [btn_inline("❌ CANCEL", callback_data="adm_home", style="danger", emoji_key="cross")]
                ]),
            )
            return

        if context.user_data.get("awaiting_redeem_max_users"):
            context.user_data.pop("awaiting_redeem_max_users", None)
            if not text.isdigit() or int(text) <= 0:
                await safe_send(
                    context,
                    update.effective_chat.id,
                    f"{pe('cross')} Valid number bhejein (jaise <code>1</code>, <code>10</code>, <code>50</code>).",
                )
                return
            pending = context.user_data.get("pending_redeem")
            if not pending:
                await self.show_admin_panel(update, context, edit=False)
                return

            pending["max_uses"] = int(text)
            context.user_data["awaiting_redeem_custom_code"] = True
            await safe_send(
                context,
                update.effective_chat.id,
                f"{pe('ticket')} <b>Redeem Code Setup</b>\n"
                f"━━━━━━━━━━━━━━━━━━━━━\n"
                f"{pe('clock')} <b>Time:</b> <b>{esc(pending['label'])}</b>\n"
                f"{pe('user')} <b>Max Users:</b> <code>{pending['max_uses']}</code>\n"
                f"━━━━━━━━━━━━━━━━━━━━━\n"
                f"Apna custom code name bhejein (e.g. <code>DARK50</code>) ya niche <b>🎲 AUTO GENERATE CODE</b> button dabayein:",
                reply_markup=InlineKeyboardMarkup([
                    [btn_inline("🎲 AUTO GENERATE CODE", callback_data="adm_redeem_autogen", style="success", emoji_key="bolt")],
                    [btn_inline("❌ CANCEL", callback_data="adm_home", style="danger", emoji_key="cross")],
                ]),
            )
            return

        if context.user_data.get("awaiting_redeem_custom_code"):
            context.user_data.pop("awaiting_redeem_custom_code", None)
            pending = context.user_data.pop("pending_redeem", None)
            if not pending:
                await self.show_admin_panel(update, context, edit=False)
                return
            _, msg = self._finalize_redeem_creation(uid, pending, text)
            await safe_send(context, update.effective_chat.id, msg)
            await self.show_manage_redeems(update, context, edit=False)
            return

        if context.user_data.get("awaiting_fb_url"):
            context.user_data.pop("awaiting_fb_url", None)
            tokens = re.split(r"[\s,\n\r]+", text)
            added, skipped = [], []
            for tok in tokens:
                clean = clean_firebase_url(tok)
                if not clean:
                    continue
                if self.db.add_firebase_url(clean):
                    ok, total, online = await self.fb.probe_firebase(clean)
                    status_note = f"({online} online / {total} total)" if ok else "(unreachable/check rules)"
                    added.append(f"{pe('check')} <code>{esc(clean)}</code> {status_note}")
                else:
                    skipped.append(f"⚠️ Already exists: <code>{esc(clean)}</code>")

            if not added and not skipped:
                await safe_send(
                    context,
                    update.effective_chat.id,
                    f"{pe('cross')} Valid Firebase URL nahi mila!\nExample: <code>https://king-2f27c-default-rtdb.firebaseio.com</code>",
                )
            else:
                self.fb._last_fetch = 0.0
                await safe_send(context, update.effective_chat.id, "\n".join(added + skipped))
            await self.show_manage_firebase(update, context, edit=False)
            return

        if context.user_data.get("awaiting_public_channel"):
            context.user_data.pop("awaiting_public_channel", None)
            ch = normalize_public_channel(text.split()[0] if text else "")
            if not ch:
                await safe_send(
                    context,
                    update.effective_chat.id,
                    f"{pe('cross')} Invalid Public Channel username!\nExample: <code>@mychannel</code>",
                )
                await self.show_manage_channels(update, context, edit=False)
                return

            title = ch
            bot_is_admin_note = ""
            try:
                chat_obj = await context.bot.get_chat(ch)
                title = chat_obj.title or ch
            except Exception:
                bot_is_admin_note = "\n<i>⚠️ Bot ko channel mein Admin zaroor banayein.</i>"

            invite_url = f"https://t.me/{ch.lstrip('@')}"
            self.db.add_force_channel(chat_id=ch, title=title, invite_url=invite_url, channel_type="public")
            await safe_send(
                context,
                update.effective_chat.id,
                f"{pe('check')} <b>ᴘᴜʙʟɪᴄ ᴄʜᴀɴɴᴇʟ ᴀᴅᴅᴇᴅ!</b>\n"
                f"🌐 <b>Name:</b> {esc(title)}\n"
                f"🆔 <b>Username:</b> <code>{esc(ch)}</code>"
                f"{bot_is_admin_note}",
            )
            await self.show_manage_channels(update, context, edit=False)
            return

        if context.user_data.get("awaiting_private_channel_id"):
            context.user_data.pop("awaiting_private_channel_id", None)

            raw_id_part = text
            manual_invite_link: Optional[str] = None

            if "|" in text:
                parts = [p.strip() for p in text.split("|", 1)]
                raw_id_part = parts[0]
                if len(parts) > 1 and parts[1].startswith("http"):
                    manual_invite_link = parts[1]

            fwd_origin = getattr(update.message, "forward_origin", None)
            fwd_chat = getattr(fwd_origin, "chat", None) if fwd_origin else getattr(update.message, "forward_from_chat", None)

            if fwd_chat is not None:
                norm_cid = str(fwd_chat.id)
                detected_title = fwd_chat.title or f"Private ({norm_cid})"
            else:
                norm_cid = normalize_private_channel_id(raw_id_part)
                detected_title = f"Private ({norm_cid})" if norm_cid else ""

            if not norm_cid:
                await safe_send(
                    context,
                    update.effective_chat.id,
                    f"{pe('cross')} Invalid Private Channel ID!\n"
                    f"Example: <code>-1001234567890</code> (ya channel ki koi post forward karein).",
                )
                await self.show_manage_channels(update, context, edit=False)
                return

            auto_invite_link = manual_invite_link
            try:
                chat_obj = await context.bot.get_chat(int(norm_cid))
                detected_title = chat_obj.title or detected_title
                if not auto_invite_link:
                    auto_invite_link = chat_obj.invite_link
                if not auto_invite_link:
                    try:
                        req_link = await context.bot.create_chat_invite_link(
                            int(norm_cid),
                            creates_join_request=True,
                        )
                        auto_invite_link = req_link.invite_link
                    except Exception:
                        try:
                            auto_invite_link = await context.bot.export_chat_invite_link(int(norm_cid))
                        except Exception:
                            pass
            except Exception as e:
                logger.warning("Private channel get_chat check for %s: %s", norm_cid, e)

            if auto_invite_link:
                self.db.add_force_channel(
                    chat_id=norm_cid,
                    title=detected_title,
                    invite_url=auto_invite_link,
                    channel_type="private",
                )
                await safe_send(
                    context,
                    update.effective_chat.id,
                    f"{pe('check')} <b>ᴘʀɪᴠᴀᴛᴇ ᴄʜᴀɴɴᴇʟ ᴀᴅᴅᴇᴅ!</b>\n"
                    f"🔒 <b>Title:</b> {esc(detected_title)}\n"
                    f"🆔 <b>Channel ID:</b> <code>{esc(norm_cid)}</code>\n"
                    f"🔗 <b>Invite / Request Link:</b> <code>{esc(auto_invite_link)}</code>",
                )
                await self.show_manage_channels(update, context, edit=False)
            else:
                context.user_data["pending_private_ch"] = {
                    "chat_id": norm_cid,
                    "title": detected_title,
                }
                context.user_data["awaiting_private_channel_link"] = True
                await safe_send(
                    context,
                    update.effective_chat.id,
                    f"{pe('lock')} <b>Channel ID Verified:</b> <code>{esc(norm_cid)}</code> ({esc(detected_title)})\n\n"
                    f"Ab is Private Channel ka <b>Invite / Request Link</b> bhejein taaki users button dabakar join/request kar sakein:\n"
                    f"Example: <code>https://t.me/+AbCdEfGhIjKlMnOp</code>",
                    reply_markup=InlineKeyboardMarkup([
                        [btn_inline("❌ CANCEL", callback_data="adm_manage_ch", style="danger", emoji_key="cross")]
                    ]),
                )
            return

        if context.user_data.get("awaiting_private_channel_link"):
            context.user_data.pop("awaiting_private_channel_link", None)
            pending = context.user_data.pop("pending_private_ch", None)
            if not pending:
                await self.show_manage_channels(update, context, edit=False)
                return

            link = text.split()[0].strip() if text else ""
            if not link.startswith(("http://", "https://", "t.me/")):
                await safe_send(
                    context,
                    update.effective_chat.id,
                    f"{pe('cross')} Invalid Invite Link! Link <code>https://t.me/+...</code> se shuru hona chahiye.",
                )
                await self.show_manage_channels(update, context, edit=False)
                return
            if link.startswith("t.me/"):
                link = "https://" + link

            self.db.add_force_channel(
                chat_id=pending["chat_id"],
                title=pending["title"],
                invite_url=link,
                channel_type="private",
            )
            await safe_send(
                context,
                update.effective_chat.id,
                f"{pe('check')} <b>ᴘʀɪᴠᴀᴛᴇ ᴄʜᴀɴɴᴇʟ ᴀᴅᴅᴇᴅ!</b>\n"
                f"🔒 <b>Title:</b> {esc(pending['title'])}\n"
                f"🆔 <b>Channel ID:</b> <code>{esc(pending['chat_id'])}</code>\n"
                f"🔗 <b>Invite / Request Link:</b> <code>{esc(link)}</code>\n\n"
                f"<i>Note: Bot ko channel mein Admin zaroor rakhein.</i>",
            )
            await self.show_manage_channels(update, context, edit=False)
            return

        if context.user_data.get("awaiting_new_admin"):
            context.user_data.pop("awaiting_new_admin", None)
            if not text.isdigit():
                await safe_send(context, update.effective_chat.id, f"{pe('cross')} Valid numeric Telegram User ID bhejein.")
                return
            new_adm_id = int(text)
            if self.db.add_extra_admin(new_adm_id):
                await safe_send(context, update.effective_chat.id, f"{pe('check')} User ID <code>{new_adm_id}</code> ko Admin bana diya gaya!")
                await safe_send(
                    context,
                    new_adm_id,
                    f"{pe('crown')} <b>ᴄᴏɴɢʀᴀᴛᴜʟᴀᴛɪᴏɴs!</b>\nAapko OTP Panel Bot ka <b>Admin</b> bana diya gaya hai. /start dabayein.",
                )
            else:
                await safe_send(context, update.effective_chat.id, f"⚠️ <code>{new_adm_id}</code> pehle se Admin hai.")
            await self.show_manage_admins(update, context, edit=False)
            return

        if context.user_data.get("awaiting_gift_target"):
            context.user_data.pop("awaiting_gift_target", None)
            if not text.isdigit():
                await safe_send(context, update.effective_chat.id, f"{pe('cross')} Valid numeric User ID bhejein.")
                return
            target_uid = int(text)
            if not self.db.get_user(target_uid):
                await safe_send(context, update.effective_chat.id, f"{pe('cross')} User ID <code>{target_uid}</code> database mein nahi mila.")
                return
            context.user_data["gift_target_uid"] = target_uid
            context.user_data["awaiting_gift_duration"] = True
            await safe_send(
                context,
                update.effective_chat.id,
                f"{pe('user')} Target User: <code>{target_uid}</code>\n\n"
                f"Ab duration bhejein (jaise <code>30m</code>, <code>5h</code>, <code>1d</code>, <code>7d</code>, <code>lifetime</code>, ya <code>0</code> expire karne ke liye):",
            )
            return

        if context.user_data.get("awaiting_gift_duration"):
            context.user_data.pop("awaiting_gift_duration", None)
            mode = context.user_data.pop("gift_mode", "one")
            target_uid = context.user_data.pop("gift_target_uid", None)

            parsed = parse_duration_string(text)
            if not parsed:
                await safe_send(context, update.effective_chat.id, f"{pe('cross')} Invalid format! Use: <code>30m</code>, <code>5h</code>, <code>1d</code>, <code>7d</code>, <code>lifetime</code>")
                return

            seconds, is_lifetime, label = parsed
            if mode == "one" and target_uid:
                self.db.add_access_time(target_uid, seconds, is_lifetime=is_lifetime)
                await safe_send(context, update.effective_chat.id, f"{pe('check')} User <code>{target_uid}</code> ko <b>{label}</b> access de diya gaya!")
                await safe_send(context, target_uid, f"{pe('gift')} <b>ᴀᴅᴍɪɴ ɢɪғᴛ ʀᴇᴄᴇɪᴠᴇᴅ!</b>\nAapko <b>{label}</b> ka panel access mila hai!")
            elif mode == "all":
                all_users = self.db.get_all_users()
                admin_set = self.db.get_all_admin_ids()
                count = 0
                for u in all_users:
                    u_id = int(u["user_id"])
                    if u_id in admin_set:
                        continue
                    if self.db.add_access_time(u_id, seconds, is_lifetime=is_lifetime):
                        count += 1
                        await safe_send(context, u_id, f"{pe('gift')} <b>sᴘᴇᴄɪᴀʟ ᴀᴅᴍɪɴ ɢɪғᴛ!</b>\nSabhi users ko <b>{label}</b> ka free access mila hai!")
                        await asyncio.sleep(0.03)
                await safe_send(context, update.effective_chat.id, f"{pe('check')} Total <b>{count}</b> users ko <b>{label}</b> access gift kar diya gaya!")
            return

        if context.user_data.get("awaiting_broadcast"):
            context.user_data.pop("awaiting_broadcast", None)
            users = self.db.get_all_users()
            if not users:
                await safe_send(context, update.effective_chat.id, f"{pe('cross')} Koi registered user nahi hai.")
                return

            status_msg = await safe_send(
                context,
                update.effective_chat.id,
                f"{pe('mega')} <b>Broadcasting to {len(users)} users...</b>",
            )
            sent, failed = 0, 0
            for idx, u in enumerate(users, start=1):
                res = await safe_send(context, int(u["user_id"]), text)
                if res:
                    sent += 1
                else:
                    failed += 1
                if status_msg and idx % 15 == 0:
                    await safe_edit(
                        context,
                        status_msg.chat_id,
                        status_msg.message_id,
                        f"{pe('mega')} <b>Broadcasting...</b> ({idx}/{len(users)})\n✅ Sent: {sent} | ❌ Failed: {failed}",
                    )
                await asyncio.sleep(0.04)

            final_report = (
                f"{pe('check')} <b>ʙʀᴏᴀᴅᴄᴀsᴛ ᴄᴏᴍᴘʟᴇᴛᴇ!</b>\n"
                f"━━━━━━━━━━━━━━━━━━━━━\n"
                f"{pe('chart')} <b>Total Users:</b> {len(users)}\n"
                f"✅ <b>Delivered:</b> {sent}\n"
                f"❌ <b>Failed/Blocked:</b> {failed}"
            )
            if status_msg:
                await safe_edit(context, status_msg.chat_id, status_msg.message_id, final_report)
            else:
                await safe_send(context, update.effective_chat.id, final_report)

    async def handle_callback(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        query = update.callback_query
        try:
            await query.answer()
        except Exception:
            pass

        uid = query.from_user.id
        data = query.data

        if data == "noop":
            return

        if data == "cancel_user_input":
            self._clear_states(context)
            await safe_edit(context, query.message.chat_id, query.message.message_id, f"{pe('cross')} Cancelled.")
            return

        if data == "verify_join":
            if await self._check_force_join(update, context, uid):
                await safe_edit(context, query.message.chat_id, query.message.message_id, f"{pe('check')} <b>Verified!</b> Welcome to OTP Panel.")
                await self.cmd_start(update, context)
            return

        if data == "refresh_devices":
            await self.show_live_devices(update, context, page=0, edit=True, force_refresh=True)
            return
        if data == "back_devices":
            await self.monitor.stop_monitoring(uid)
            await self.show_live_devices(update, context, page=0, edit=True, force_refresh=False)
            return
        if data.startswith("devpage_"):
            page = int(data.split("_")[1])
            await self.show_live_devices(update, context, page=page, edit=True, force_refresh=False)
            return
        if data.startswith("dev_"):
            dev_key = data[4:]
            await self.select_device(update, context, dev_key, edit=True)
            return
        if data.startswith("again_"):
            old_key = data[6:]
            await self.select_again_number(update, context, old_key)
            return
        if data.startswith("last5_"):
            dev_key = data[6:]
            await self.show_last_5_sms(update, context, dev_key)
            return
        if data == "open_refer":
            await self.show_refer_panel(update, context)
            return
        if data == "open_redeem":
            await self.show_redeem_prompt(update, context)
            return

        if not self.db.is_admin(uid):
            return

        if data == "adm_home":
            self._clear_states(context)
            await self.show_admin_panel(update, context, edit=True)
            return

        if data == "adm_stats":
            self._clear_states(context)
            await self.show_stats_and_referrals(update, context)
            return

        # ---- Welcome Image Admin Callbacks ----
        if data == "adm_welcome_img":
            self._clear_states(context)
            await self.show_welcome_image_menu(update, context, edit=True)
            return

        if data == "adm_set_welcome_img":
            self._clear_states(context)
            context.user_data["awaiting_welcome_image"] = True
            await safe_edit(
                context,
                query.message.chat_id,
                query.message.message_id,
                f"{pe('image')} <b>sᴇᴛ ᴡᴇʟᴄᴏᴍᴇ ɪᴍᴀɢᴇ</b>\n"
                f"━━━━━━━━━━━━━━━━━━━━━\n"
                f"Apni pasand ki <b>Photo</b> yahan send karein ya direct <b>Image URL</b> (<code>https://...</code>) bhejein:",
                InlineKeyboardMarkup([[btn_inline("❌ CANCEL", callback_data="adm_welcome_img", style="danger", emoji_key="cross")]]),
            )
            return

        if data == "adm_del_welcome_img":
            self.db.delete_setting("welcome_image")
            await self.show_welcome_image_menu(update, context, edit=True)
            return

        # ---- Redeem Code Admin Callbacks ----
        if data == "adm_create_redeem":
            self._clear_states(context)
            context.user_data["awaiting_redeem_duration"] = True
            await safe_edit(
                context,
                query.message.chat_id,
                query.message.message_id,
                f"{pe('ticket')} <b>ᴄʀᴇᴀᴛᴇ ʀᴇᴅᴇᴇᴍ ᴄᴏᴅᴇ (sᴛᴇᴘ 1/3)</b>\n"
                f"━━━━━━━━━━━━━━━━━━━━━\n"
                f"Kitne time ka access code banana hai?\n"
                f"Duration bhejein (jaise <code>30m</code>, <code>5h</code>, <code>1d</code>, <code>7d</code>, <code>lifetime</code>):",
                InlineKeyboardMarkup([[btn_inline("❌ CANCEL", callback_data="adm_home", style="danger", emoji_key="cross")]]),
            )
            return

        if data == "adm_redeem_autogen":
            pending = context.user_data.pop("pending_redeem", None)
            context.user_data.pop("awaiting_redeem_custom_code", None)
            if not pending:
                await self.show_admin_panel(update, context, edit=True)
                return
            auto_code = generate_random_redeem_code()
            _, msg = self._finalize_redeem_creation(uid, pending, auto_code)
            await safe_edit(context, query.message.chat_id, query.message.message_id, msg)
            await self.show_manage_redeems(update, context, edit=False)
            return

        if data == "adm_manage_redeems":
            self._clear_states(context)
            await self.show_manage_redeems(update, context, edit=True)
            return

        if data.startswith("adm_delredeem_"):
            code_to_del = data[14:]
            self.db.delete_redeem_code(code_to_del)
            await self.show_manage_redeems(update, context, edit=True)
            return

        # ---- Firebase Admin Callbacks ----
        if data == "adm_add_fb":
            self._clear_states(context)
            context.user_data["awaiting_fb_url"] = True
            await safe_edit(
                context,
                query.message.chat_id,
                query.message.message_id,
                f"{pe('globe')} <b>ᴀᴅᴅ ғɪʀᴇʙᴀsᴇ ᴜʀʟ</b>\n\n"
                "Apna Firebase Realtime Database URL bhejein:\n"
                "Example: <code>https://king-2f27c-default-rtdb.firebaseio.com</code>\n\n"
                "<i>(Ek saath multiple URLs bhi bhej sakte hain)</i>",
                InlineKeyboardMarkup([[btn_inline("❌ CANCEL", callback_data="adm_manage_fb", style="danger", emoji_key="cross")]]),
            )
            return

        if data == "adm_manage_fb":
            self._clear_states(context)
            await self.show_manage_firebase(update, context, edit=True)
            return

        if data.startswith("adm_delfb_"):
            fb_id = int(data.split("_")[2])
            removed_url = self.db.remove_firebase_url(fb_id)
            if removed_url:
                self.fb._last_fetch = 0.0
            await self.show_manage_firebase(update, context, edit=True)
            return

        if data == "adm_check_fb":
            fb_list = self.db.get_firebase_urls()
            if not fb_list:
                await self.show_manage_firebase(update, context, edit=True)
                return
            lines = [f"{pe('bolt')} <b>ғɪʀᴇʙᴀsᴇ ʜᴇᴀʟᴛʜ ʀᴇᴘᴏʀᴛ</b>", "━━━━━━━━━━━━━━━━━━━━━"]
            for idx, item in enumerate(fb_list, start=1):
                ok, total, online = await self.fb.probe_firebase(item["url"])
                st = f"🟢 Online ({online}/{total} devices)" if ok else "🔴 Offline / Error"
                lines.append(f"<b>{idx}.</b> <code>{esc(item['url'])}</code>\n    └ Status: {st}")
            await safe_edit(
                context,
                query.message.chat_id,
                query.message.message_id,
                "\n".join(lines),
                InlineKeyboardMarkup([[btn_inline("🔙 BACK TO MANAGE FIREBASE", callback_data="adm_manage_fb", style="danger", emoji_key="cross")]]),
            )
            return

        if data == "adm_gift":
            self._clear_states(context)
            await safe_edit(
                context,
                query.message.chat_id,
                query.message.message_id,
                f"{pe('gift')} <b>ɢɪғᴛ ᴀᴄᴄᴇss ᴘᴀɴᴇʟ</b>\n\nKise access gift karna chahte hain?",
                Keyboards.gift_options_keyboard(),
            )
            return

        if data == "adm_gift_one":
            self._clear_states(context)
            context.user_data["gift_mode"] = "one"
            context.user_data["awaiting_gift_target"] = True
            await safe_edit(
                context,
                query.message.chat_id,
                query.message.message_id,
                f"{pe('user')} <b>ɢɪғᴛ ᴀᴄᴄᴇss ᴛᴏ ᴜsᴇʀ</b>\n\nJis user ko access dena hai uska <b>User ID</b> bhejein:",
                InlineKeyboardMarkup([[btn_inline("❌ CANCEL", callback_data="adm_gift", style="danger", emoji_key="cross")]]),
            )
            return

        if data == "adm_gift_all":
            self._clear_states(context)
            context.user_data["gift_mode"] = "all"
            context.user_data["awaiting_gift_duration"] = True
            await safe_edit(
                context,
                query.message.chat_id,
                query.message.message_id,
                f"{pe('gift')} <b>ɢɪғᴛ ᴀᴄᴄᴇss ᴛᴏ ᴀʟʟ ᴜsᴇʀs</b>\n\n"
                "Kitna time add karna hai? Duration bhejein:\n"
                "Examples: <code>30m</code>, <code>5h</code>, <code>1d</code>, <code>7d</code>",
                InlineKeyboardMarkup([[btn_inline("❌ CANCEL", callback_data="adm_gift", style="danger", emoji_key="cross")]]),
            )
            return

        if data == "adm_broadcast":
            self._clear_states(context)
            context.user_data["awaiting_broadcast"] = True
            await safe_edit(
                context,
                query.message.chat_id,
                query.message.message_id,
                f"{pe('mega')} <b>ʙʀᴏᴀᴅᴄᴀsᴛ ᴍᴇssᴀɢᴇ</b>\n\n"
                "Jo message sabhi users ko bhejna hai wo type karke send karein:",
                InlineKeyboardMarkup([[btn_inline("❌ CANCEL", callback_data="adm_home", style="danger", emoji_key="cross")]]),
            )
            return

        if data == "adm_add_ch":
            self._clear_states(context)
            await safe_edit(
                context,
                query.message.chat_id,
                query.message.message_id,
                f"{pe('mega')} <b>ᴀᴅᴅ ғᴏʀᴄᴇ-ᴊᴏɪɴ ᴄʜᴀɴɴᴇʟ</b>\n"
                f"━━━━━━━━━━━━━━━━━━━━━\n"
                f"Channel ka type select karein:\n\n"
                f"🌐 <b>Public Channel:</b> <code>@username</code> se add karein\n"
                f"🔒 <b>Private Channel:</b> <code>Channel ID (-100...)</code> ya post forward karke add karein",
                Keyboards.choose_channel_type_keyboard(),
            )
            return

        if data == "adm_add_ch_public":
            self._clear_states(context)
            context.user_data["awaiting_public_channel"] = True
            await safe_edit(
                context,
                query.message.chat_id,
                query.message.message_id,
                f"{pe('globe')} <b>ᴀᴅᴅ ᴘᴜʙʟɪᴄ ᴄʜᴀɴɴᴇʟ</b>\n\n"
                "Public channel ka username bhejein:\n"
                "Example: <code>@mychannel</code>\n\n"
                "<i>(Bot ko channel mein Admin zaroor banayein)</i>",
                InlineKeyboardMarkup([[btn_inline("❌ CANCEL", callback_data="adm_add_ch", style="danger", emoji_key="cross")]]),
            )
            return

        if data == "adm_add_ch_private":
            self._clear_states(context)
            context.user_data["awaiting_private_channel_id"] = True
            await safe_edit(
                context,
                query.message.chat_id,
                query.message.message_id,
                f"{pe('lock')} <b>ᴀᴅᴅ ᴘʀɪᴠᴀᴛᴇ ᴄʜᴀɴɴᴇʟ (ʙʏ ɪᴅ)</b>\n"
                f"━━━━━━━━━━━━━━━━━━━━━\n"
                f"Private Channel ka <b>Channel ID</b> bhejein (ya us channel ki koi post yahan forward karein):\n\n"
                f"📌 <b>Example ID:</b> <code>-1001234567890</code>\n"
                f"📌 <b>ID + Request Link ek saath:</b> <code>-1001234567890 | https://t.me/+RequestLink</code>\n\n"
                f"<i>(Bot ko Private Channel mein Admin zaroor banayein)</i>",
                InlineKeyboardMarkup([[btn_inline("❌ CANCEL", callback_data="adm_add_ch", style="danger", emoji_key="cross")]]),
            )
            return

        if data == "adm_manage_ch":
            self._clear_states(context)
            await self.show_manage_channels(update, context, edit=True)
            return

        if data.startswith("adm_delch_"):
            ch_id = int(data.split("_")[2])
            self.db.remove_force_channel(ch_id)
            await self.show_manage_channels(update, context, edit=True)
            return

        if data == "adm_manage_admins":
            self._clear_states(context)
            await self.show_manage_admins(update, context, edit=True)
            return

        if data == "adm_add_admin":
            self._clear_states(context)
            context.user_data["awaiting_new_admin"] = True
            await safe_edit(
                context,
                query.message.chat_id,
                query.message.message_id,
                f"{pe('crown')} <b>ᴀᴅᴅ ɴᴇᴡ ᴀᴅᴍɪɴ</b>\n\n"
                "Naye Admin ka <b>Telegram User ID</b> bhejein:",
                InlineKeyboardMarkup([[btn_inline("❌ CANCEL", callback_data="adm_manage_admins", style="danger", emoji_key="cross")]]),
            )
            return

        if data.startswith("adm_deladmin_"):
            target_adm = int(data.split("_")[2])
            self.db.remove_extra_admin(target_adm)
            await self.show_manage_admins(update, context, edit=True)
            return



# ============================================================================
# Application Setup & Entrypoint
# ============================================================================

def _build_ipv4_request() -> HTTPXRequest:
    """Builds an HTTPXRequest bound to IPv4 (0.0.0.0) with generous timeouts for cloud/Docker hosts."""
    if HAS_HTTPX and httpx is not None:
        return HTTPXRequest(
            httpx_kwargs={
                "transport": httpx.AsyncHTTPTransport(local_address="0.0.0.0"),
                "timeout": httpx.Timeout(20.0, connect=15.0),
                "limits": httpx.Limits(max_connections=32, max_keepalive_connections=16),
            }
        )
    return HTTPXRequest(connect_timeout=15.0, read_timeout=20.0, write_timeout=20.0, pool_timeout=15.0)


def main() -> None:
    _start_health_server()
    config = Config()
    if not config.BOT_TOKEN or config.BOT_TOKEN == "YOUR_BOT_TOKEN_HERE":
        logger.error("ERROR: Please set your BOT_TOKEN in Config or environment variables!")
        sys.exit(1)

    db = Database(config.DATABASE_URL, config.SQLITE_FALLBACK_PATH, config.DEFAULT_FIREBASE, config.ADMIN_IDS)
    fb = FirebaseManager(db, timeout=config.HTTP_TIMEOUT, cache_ttl=config.CACHE_TTL)
    monitor = OTPMonitorService(config, fb, db)
    handlers = BotHandlers(config, db, fb, monitor)

    async def post_init(app: Application) -> None:
        await app.bot.set_my_commands(
            [BotCommand("start", "Open OTP Panel")],
            scope=BotCommandScopeDefault(),
        )
        for admin_id in db.get_all_admin_ids():
            try:
                await app.bot.set_my_commands(
                    [
                        BotCommand("start", "Open OTP Panel"),
                        BotCommand("admin", "Open Admin Control Panel"),
                    ],
                    scope=BotCommandScopeChat(chat_id=admin_id),
                )
            except Exception:
                pass
        logger.info("OTP Panel Bot (Neon PG + Premium UI v8.0) started successfully!")

    async def post_shutdown(app: Application) -> None:
        await monitor.stop_all()
        await fb.close()
        logger.info("Bot shutdown complete.")

    api_request = _build_ipv4_request()
    updates_request = _build_ipv4_request()

    app = (
        ApplicationBuilder()
        .token(config.BOT_TOKEN)
        .request(api_request)
        .get_updates_request(updates_request)
        .post_init(post_init)
        .post_shutdown(post_shutdown)
        .build()
    )

    app.add_handler(CommandHandler("start", handlers.cmd_start))
    app.add_handler(CommandHandler("admin", handlers.cmd_admin))
    app.add_handler(ChatJoinRequestHandler(handlers.handle_chat_join_request))
    app.add_handler(
        MessageHandler(
            (filters.TEXT | filters.FORWARDED | filters.PHOTO) & ~filters.COMMAND,
            handlers.handle_text,
        )
    )
    app.add_handler(CallbackQueryHandler(handlers.handle_callback))

    app.run_polling(drop_pending_updates=True, bootstrap_retries=-1, allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
