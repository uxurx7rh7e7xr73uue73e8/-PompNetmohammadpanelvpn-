# main.py
# ══════════════════════════════════════════════════════════════════════════════
# Panel POMP NET MOHAMMAD v1.0.0.0 stable
# پنل فوق‌حرفه‌ای و بهینه‌سازی‌شده ساخت و مدیریت کانفیگ VLESS / Trojan / XHTTP
# توسعه‌یافته توسط تیم POMP NET MOHAMMAD با مدیریت POMP NET MOHAMMAD
# ══════════════════════════════════════════════════════════════════════════════

import asyncio
import base64
import hashlib
import html
import hmac
import ipaddress
import json
import logging
import os
import secrets
import socket
import sys
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import quote, urlsplit
from zoneinfo import ZoneInfo

import httpx
import uvicorn
from fastapi import Depends, FastAPI, HTTPException, Request, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.websockets import WebSocketDisconnect

if __name__ == "__main__":
    sys.modules.setdefault("main", sys.modules[__name__])

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] [POMP NET MOHAMMAD] %(message)s")
APP_NAME = "POMP NET MOHAMMAD · SUPER JINX 2"
APP_VERSION = "1.0.0.0"
MAX_SUB_LINKS = 500  # Hard safety ceiling; normal groups can contain all selected configs.
logger = logging.getLogger("POMP NET MOHAMMAD")
IRAN_TZ = ZoneInfo("Asia/Tehran")

app = FastAPI(title=f"{APP_NAME} v{APP_VERSION} stable", docs_url=None, redoc_url=None)

# ── Persistence ───────────────────────────────────────────────────────────────
DATA_DIR = Path(os.environ.get("DATA_DIR", "/data"))
DATA_FILE = DATA_DIR / "pompnet_mohammad_state.json"
SECRET_FILE = DATA_DIR / "pompnet_mohammad_secret.key"
# One-time compatibility reads keep existing installations and credentials intact.
LEGACY_DATA_FILE = DATA_DIR / "technamooz_state.json"
LEGACY_SECRET_FILE = DATA_DIR / "technamooz_secret.key"
SUPPORT_CARD_FILE = DATA_DIR / "pompnet_support_card.txt"
TELEGRAM_TOKEN_FILE = DATA_DIR / "telegram_bot_token.txt"
SAVE_LOCK = asyncio.Lock()


def _load_or_create_secret() -> str:
    env_secret = os.environ.get("SECRET_KEY")
    if env_secret:
        return env_secret
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        for secret_path in (SECRET_FILE, LEGACY_SECRET_FILE):
            if secret_path.exists():
                existing = secret_path.read_text(encoding="utf-8").strip()
                if existing:
                    if secret_path != SECRET_FILE and not SECRET_FILE.exists():
                        temporary = SECRET_FILE.with_suffix(".tmp")
                        temporary.write_text(existing, encoding="utf-8")
                        os.chmod(temporary, 0o600)
                        temporary.replace(SECRET_FILE)
                    return existing
        new_secret = secrets.token_urlsafe(32)
        SECRET_FILE.write_text(new_secret, encoding="utf-8")
        return new_secret
    except Exception as e:
        logger.warning(f"Could not persist SECRET_KEY: {e}")
        return secrets.token_urlsafe(32)


def _read_runtime_port() -> int:
    """Honor the hosting platform's injected port; 8080 is the local/Compose default."""
    raw_port = os.environ.get("PORT", "8080").strip()
    try:
        port = int(raw_port, 10)
    except (TypeError, ValueError):
        logger.warning("Invalid PORT=%r; falling back to 8080", raw_port)
        return 8080
    if not 1 <= port <= 65535:
        logger.warning("PORT=%r is outside the valid TCP range; falling back to 8080", raw_port)
        return 8080
    return port


CONFIG = {
    "port": _read_runtime_port(),
    "secret": _load_or_create_secret(),
    "host": os.environ.get("RAILWAY_PUBLIC_DOMAIN", "localhost"),
}

TRUST_PROXY_HEADERS = os.environ.get("TRUST_PROXY_HEADERS", "false").lower() in {"1", "true", "yes"}
ALLOWED_PUBLIC_HOSTS = {x.strip().split(":", 1)[0].lower() for x in os.environ.get("ALLOWED_PUBLIC_HOSTS", "").split(",") if x.strip()}
_cors_origins = [x.strip() for x in os.environ.get("CORS_ORIGINS", "").split(",") if x.strip()] or ["*"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=_cors_origins != ["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


async def load_state():
    global LINKS, AUTH, SUBS, AUTH_STATE_LOADED, REPRESENTATIVES, NEWS, ADMIN_SETUP_COMPLETED
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        state_source = DATA_FILE if DATA_FILE.exists() else LEGACY_DATA_FILE
        if state_source.exists():
            with open(state_source, "r", encoding="utf-8") as f:
                raw = f.read()
            data = json.loads(raw)
            loaded_links = data.get("links", {})
            loaded_subs = data.get("subs", {})
            loaded_representatives = data.get("representatives", {})
            loaded_news = data.get("news", {})
            saved_telegram = data.get("telegram", {})
            if isinstance(saved_telegram, dict):
                BOT_SETTINGS.update({k: v for k, v in saved_telegram.items() if k != "token"})
            env_bot_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
            if env_bot_token:
                BOT_SETTINGS["token"] = env_bot_token
            else:
                try:
                    BOT_SETTINGS["token"] = TELEGRAM_TOKEN_FILE.read_text(encoding="utf-8").strip()
                except (OSError, UnicodeError):
                    BOT_SETTINGS["token"] = ""
            BOT_SETTINGS["enabled"] = bool(BOT_SETTINGS.get("token"))

            for item in loaded_links.values():
                if item.get("protocol") == "xhttp-stream-one":
                    item["protocol"] = "xhttp-stream-up"

            LINKS.update(loaded_links)
            SUBS.update(loaded_subs)
            if isinstance(loaded_representatives, dict):
                REPRESENTATIVES.update(loaded_representatives)
            if isinstance(loaded_news, dict):
                NEWS.update(loaded_news)
            if "password_hash" in data:
                AUTH["password_hash"] = data["password_hash"]
                AUTH_STATE_LOADED = True
            # Existing installations without this key are treated as already initialized.
            ADMIN_SETUP_COMPLETED = bool(data.get("admin_setup_completed", True))
            if data.get("username"):
                saved_username = str(data["username"]).strip()
                if saved_username in {"ADMIN_tanel9990", "Amirparsa"}:
                    # Migrate only known shipped defaults; preserve owner-customized usernames.
                    AUTH["username"] = "admin"
                    await save_state()
                    logger.info("Migrated the shipped administrator username to admin")
                else:
                    AUTH["username"] = saved_username
            logger.info(f"Loaded state: {len(LINKS)} links, {len(SUBS)} subs")
            if state_source != DATA_FILE:
                # Write the migrated state under the POMP NET filename; keep the
                # legacy file untouched as a rollback copy.
                await save_state()
                logger.info("Migrated legacy panel state to the POMP NET data filename")
    except Exception as e:
        logger.warning(f"Could not load state: {e}")


async def save_state():
    async with SAVE_LOCK:
        try:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            data = {
                "links": dict(LINKS),
                "subs": dict(SUBS),
                "representatives": dict(REPRESENTATIVES),
                "news": dict(NEWS),
                "password_hash": AUTH["password_hash"],
                "username": AUTH["username"],
                "admin_setup_completed": ADMIN_SETUP_COMPLETED,
                "telegram": {**dict(BOT_SETTINGS), "token": ""},
                "saved_at": datetime.now().isoformat(),
            }
            tmp = DATA_FILE.with_suffix(".tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(json.dumps(data, ensure_ascii=False, indent=2))
            tmp.replace(DATA_FILE)
        except Exception as e:
            logger.warning(f"Could not save state: {e}")


# ── In-memory state ───────────────────────────────────────────────────────────
connections: dict = {}
stats = {
    "total_bytes": 0,
    "total_requests": 0,
    "total_errors": 0,
    "start_time": time.time(),
}
error_logs: deque = deque(maxlen=60)
activity_logs: deque = deque(maxlen=250)
hourly_traffic: dict = defaultdict(int)
http_client: httpx.AsyncClient | None = None
XRAY_USAGE_TASK: asyncio.Task | None = None
SINGBOX_SYNC_TASK: asyncio.Task | None = None

LINKS: dict = {}
LINKS_LOCK = asyncio.Lock()
SUBS: dict = {}
SUBS_LOCK = asyncio.Lock()
REPRESENTATIVES: dict = {}
REPRESENTATIVES_LOCK = asyncio.Lock()
NEWS: dict = {}
NEWS_LOCK = asyncio.Lock()
REP_SESSIONS: dict[str, tuple[str, float]] = {}
REP_SESSIONS_LOCK = asyncio.Lock()
REP_SESSION_COOKIE = "pompnet_rep_session"
REP_PERMISSION_KEYS = ("profile", "configs", "subscriptions", "reports", "news", "support")

PROTOCOLS = ("vless-ws", "vmess-ws", "trojan-ws", "xhttp-packet-up", "xhttp-stream-up", "vless-grpc", "vless-reality", "hysteria2", "tuic")
DEFAULT_PROTOCOL = "vless-ws"
FINGERPRINTS = ("chrome", "firefox", "safari", "ios", "android", "edge", "360", "qq", "random", "randomized")
DEFAULT_FINGERPRINT = "chrome"

DEFAULT_ALPN_BY_PROTOCOL = {
    "vless-ws": "http/1.1",
    "vmess-ws": "http/1.1",
    "trojan-ws": "http/1.1",
    "xhttp-packet-up": "h2,http/1.1",
    "xhttp-stream-up": "h2,http/1.1",
    "vless-grpc": "h2",
    "vless-reality": "h2",
}
DEFAULT_PORT = 443
MIN_PORT, MAX_PORT = 1, 65535
DEFAULT_SPEED_LIMIT = 0


def log_activity(kind: str, message: str, level: str = "info"):
    activity_logs.append({
        "kind": kind,
        "level": level,
        "message": message,
        "time": datetime.now().isoformat(),
    })


# ── Auth & Credentials ────────────────────────────────────────────────────────
SESSION_COOKIE = "pompnet_session"
SESSION_TTL = 60 * 60 * 24 * 365


def hash_password(pw: str) -> str:
    iterations = 310_000
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), iterations)
    return f"pbkdf2_sha256${iterations}${salt}${digest.hex()}"


def verify_password(pw: str, stored: str) -> bool:
    if not stored:
        return False
    if stored.startswith("pbkdf2_sha256$"):
        try:
            _, iterations, salt, expected = stored.split("$", 3)
            digest = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), int(iterations))
            return hmac.compare_digest(digest.hex(), expected)
        except (ValueError, TypeError):
            return False
    legacy = hashlib.sha256(f"{pw}{CONFIG['secret']}".encode()).hexdigest()
    return hmac.compare_digest(legacy, stored)


ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "admin").strip()
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "").strip()
POMP_SETUP_PASSWORD = os.environ.get("POMP_SETUP_PASSWORD", "").strip()
if ADMIN_PASSWORD and len(ADMIN_PASSWORD) < 12:
    raise RuntimeError("ADMIN_PASSWORD must contain at least 12 characters.")
if POMP_SETUP_PASSWORD and len(POMP_SETUP_PASSWORD) < 12:
    raise RuntimeError("POMP_SETUP_PASSWORD must contain at least 12 characters.")
ADMIN_SETUP_COMPLETED = bool(ADMIN_PASSWORD)
AUTH_SETUP_LOCK = asyncio.Lock()

# ADMIN_PASSWORD skips first-run setup; POMP_SETUP_PASSWORD is a temporary
# one-time bootstrap secret that lets the owner create a different permanent password in the UI.
INITIAL_ADMIN_PASSWORD = ADMIN_PASSWORD or POMP_SETUP_PASSWORD or secrets.token_urlsafe(18)
INITIAL_CREDENTIALS_FILE = DATA_DIR / "INITIAL_ADMIN_CREDENTIALS.txt"
AUTH_STATE_LOADED = False

AUTH = {
    "username": ADMIN_USERNAME,
    "password_hash": hash_password(INITIAL_ADMIN_PASSWORD),
}

LOGIN_CAPTCHAS: dict[str, tuple[str, float]] = {}
BOT_SETTINGS = {
    "enabled": bool(os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()),
    "token": os.environ.get("TELEGRAM_BOT_TOKEN", "").strip(),
    "admin_ids": os.environ.get("TELEGRAM_ADMIN_IDS", "").strip(),
}

SESSIONS: dict = {}
SESSIONS_LOCK = asyncio.Lock()
LOGIN_FAILURES: dict[str, list[float]] = defaultdict(list)
LOGIN_LOCK = asyncio.Lock()
LOGIN_WINDOW = 300
LOGIN_MAX_FAILURES = 8


async def login_rate_limited(ip: str) -> bool:
    now = time.time()
    async with LOGIN_LOCK:
        attempts = [t for t in LOGIN_FAILURES.get(ip, []) if now - t < LOGIN_WINDOW]
        LOGIN_FAILURES[ip] = attempts
        return len(attempts) >= LOGIN_MAX_FAILURES


async def record_login_failure(ip: str):
    async with LOGIN_LOCK:
        LOGIN_FAILURES.setdefault(ip, []).append(time.time())


async def create_session() -> str:
    token = secrets.token_urlsafe(32)
    async with SESSIONS_LOCK:
        SESSIONS[token] = time.time() + SESSION_TTL
    return token


async def is_valid_session(token: str | None) -> bool:
    if not token:
        return False
    async with SESSIONS_LOCK:
        exp = SESSIONS.get(token)
        if exp is None:
            return False
        if exp < time.time():
            SESSIONS.pop(token, None)
            return False
        return True


async def destroy_session(token: str | None):
    if not token:
        return
    async with SESSIONS_LOCK:
        SESSIONS.pop(token, None)


async def require_auth(request: Request):
    token = request.cookies.get(SESSION_COOKIE)
    if not await is_valid_session(token):
        raise HTTPException(status_code=401, detail="Unauthorized")
    return token


async def require_rep_auth(request: Request):
    token = request.cookies.get(REP_SESSION_COOKIE)
    async with REP_SESSIONS_LOCK:
        session = REP_SESSIONS.get(token or "")
        if not session or session[1] < time.time():
            REP_SESSIONS.pop(token or "", None)
            raise HTTPException(status_code=401, detail="ورود نماینده معتبر نیست")
        rep_id = session[0]
    rep = REPRESENTATIVES.get(rep_id)
    if not rep or rep.get("status") != "active" or not rep.get("password_hash"):
        raise HTTPException(status_code=403, detail="دسترسی نمایندگی فعال نیست")
    return dict(rep)


def rep_has_permission(rep: dict, permission: str) -> bool:
    permissions = rep.get("permissions", ["profile", "news"])
    return permission == "profile" or permission in permissions


async def create_rep_session(rep_id: str) -> str:
    token = secrets.token_urlsafe(36)
    async with REP_SESSIONS_LOCK:
        REP_SESSIONS[token] = (rep_id, time.time() + SESSION_TTL)
    return token


# ── Startup & Shutdown ────────────────────────────────────────────────────────
async def _xray_xhttp_usage_accounting_loop():
    """Account native VMess, XHTTP, gRPC and REALITY traffic from Xray StatsService."""
    previous: dict[str, dict[str, int]] = {}
    blocked_applied: set[str] = set()
    while True:
        await asyncio.sleep(5)
        try:
            from xray_core import NATIVE_USAGE_PROTOCOLS, get_xray_status, read_xray_user_traffic, sync_xray
            if not get_xray_status().get("running"):
                continue
            async with LINKS_LOCK:
                xhttp_links = {
                    uid: dict(link) for uid, link in LINKS.items()
                    if isinstance(link, dict)
                    and link.get("protocol") in NATIVE_USAGE_PROTOCOLS
                }
            if not xhttp_links:
                previous.clear()
                blocked_applied.clear()
                continue

            counters = await asyncio.to_thread(read_xray_user_traffic)
            changed = False
            needs_sync = False
            async with LINKS_LOCK:
                for uid, link in xhttp_links.items():
                    live = LINKS.get(uid)
                    if not isinstance(live, dict):
                        continue
                    current = counters.get(uid, {"uplink": 0, "downlink": 0})
                    prior = previous.get(uid, {"uplink": 0, "downlink": 0})
                    delta = 0
                    for direction in ("uplink", "downlink"):
                        now_value = max(0, int(current.get(direction, 0)))
                        old_value = max(0, int(prior.get(direction, 0)))
                        delta += now_value - old_value if now_value >= old_value else now_value
                    previous[uid] = {
                        "uplink": max(0, int(current.get("uplink", 0))),
                        "downlink": max(0, int(current.get("downlink", 0))),
                    }
                    if delta:
                        live["used_bytes"] = max(0, int(live.get("used_bytes", 0))) + delta
                        changed = True
                    allowed = is_link_allowed(live)
                    if not allowed and uid not in blocked_applied:
                        needs_sync = True
                        blocked_applied.add(uid)
                    elif allowed:
                        blocked_applied.discard(uid)

                current_ids = set(xhttp_links)
                blocked_applied.intersection_update(current_ids)
                previous = {uid: value for uid, value in previous.items() if uid in current_ids}
                snapshot = {uid: dict(link) for uid, link in LINKS.items() if isinstance(link, dict)}

            if changed:
                await save_state()
            if needs_sync:
                await asyncio.to_thread(sync_xray, snapshot)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.debug("XHTTP traffic accounting will retry: %s", exc)


async def _ensure_xray_usage_task():
    global XRAY_USAGE_TASK
    if XRAY_USAGE_TASK is not None and not XRAY_USAGE_TASK.done():
        return
    try:
        from xray_core import get_xray_status
        if get_xray_status().get("running"):
            XRAY_USAGE_TASK = asyncio.create_task(_xray_xhttp_usage_accounting_loop())
    except Exception as exc:
        logger.debug("Could not start XHTTP traffic accounting: %s", exc)


@app.on_event("startup")
async def startup():
    global http_client, SINGBOX_SYNC_TASK
    http_client = httpx.AsyncClient(timeout=10.0)
    await load_state()
    # Never overwrite an existing data file that cannot supply its saved admin hash.
    if (DATA_FILE.exists() or LEGACY_DATA_FILE.exists()) and not AUTH_STATE_LOADED:
        raise RuntimeError("Persistent panel state exists but has no readable admin credential hash; refusing unsafe reinitialization.")

    if not AUTH_STATE_LOADED:
        if not ADMIN_PASSWORD and not POMP_SETUP_PASSWORD:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            credential_text = (
                "POMP NET MOHAMMAD — FIRST DEPLOY ADMIN CREDENTIALS\n"
                f"Username: {ADMIN_USERNAME}\n"
                f"Password: {INITIAL_ADMIN_PASSWORD}\n"
                "Change this password after your first login.\n"
                "Keep this file private; do not share or commit it.\n"
            )
            fd = os.open(str(INITIAL_CREDENTIALS_FILE), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as credential_file:
                credential_file.write(credential_text)
            logger.warning("A unique first-deploy admin password was generated. Read it from %s; the password is not printed to logs.", INITIAL_CREDENTIALS_FILE)
        await save_state()

    # Migrate the old contradictory launch note: news can and should be managed by the owner in-panel.
    legacy_news_note = NEWS.get("pompnet-news-free-not-for-sale")
    if legacy_news_note and "در پنل امکان ثبت یا ویرایش خبر وجود ندارد" in str(legacy_news_note.get("content", "")):
        legacy_news_note["content"] = "نسخه اصلی POMP NET MOHAMMAD برای استفاده آزاد و رایگان منتشر می‌شود و برای فروش عرضه نمی‌شود. هزینه‌های احتمالی زیرساخت، دامنه یا سرورِ شخصی هر نصب مستقل از نرم‌افزار است. مدیر اصلی می‌تواند اخبار رسمی را از بخش «اخبار رسمی» داخل پنل ثبت، ویرایش، پیش‌نویس، منتشر یا حذف کند."
        legacy_news_note["updated_at"] = datetime.now().isoformat()
        await save_state()

    # Add the three official launch posts once. Existing news and admin-created posts are preserved.
    official_posts = [
        {
            "id": "pompnet-news-identity",
            "title": "POMP NET MOHAMMAD؛ به‌روزرسانی پنل",
            "category": "هویت و تجربه کاربری",
            "content": "هویت بصری مشکی و بنفش نئونی، حرکت‌های ظریف و طراحی واکنش‌گرا برای تجربه‌ای یکپارچه در ورود، داشبورد و صفحات اشتراک توسعه داده شده‌اند.",
        },
        {
            "id": "pompnet-news-install-security",
            "title": "امنیت هر نصب، مستقل از نصب دیگر",
            "category": "امنیت و استقرار",
            "content": "در راه‌اندازی خودکار، هر استقرار می‌تواند رمز اولیه منحصربه‌فرد داشته باشد. برای حفظ اطلاعات، Volume پایدار و تنظیم امن متغیرهای محرمانه ضروری است.",
        },
        {
            "id": "pompnet-news-verifiable-features",
            "title": "واقعی بودن یعنی قابل‌آزمایش بودن",
            "category": "شفافیت فنی",
            "content": "سبز شدن تست‌های نرم‌افزاری به‌تنهایی اثبات‌کننده فعال بودن VPN، پورت عمومی ۴۴۳ یا اتصال v2rayNG نیست. این موارد باید روی سرور و کلاینت واقعی جداگانه آزمایش شوند.",
        },
        {
            "id": "pompnet-news-free-not-for-sale",
            "title": "POMP NET MOHAMMAD رایگان است؛ نه برای فروش",
            "category": "تعهد رسمی مالک پروژه",
            "content": "نسخه اصلی POMP NET MOHAMMAD برای استفاده آزاد و رایگان منتشر می‌شود و برای فروش عرضه نمی‌شود. هزینه‌های احتمالی زیرساخت، دامنه یا سرورِ شخصی هر نصب مستقل از نرم‌افزار است. مدیر اصلی می‌تواند اخبار رسمی را از بخش «اخبار رسمی» داخل پنل ثبت، ویرایش، پیش‌نویس، منتشر یا حذف کند.",
        },
    ]
    news_changed = False
    for post in official_posts:
        if post["id"] not in NEWS:
            now = datetime.now().isoformat()
            NEWS[post["id"]] = {
                **post,
                "published": True,
                "created_at": now,
                "published_at": now,
            }
            news_changed = True

    seed_id = "pompnet-official-launch-note"
    if seed_id not in NEWS:
        now = datetime.now().isoformat()
        NEWS[seed_id] = {
            "id": seed_id,
            "title": "تعهد POMP NET MOHAMMAD؛ توسعه با شفافیت، نه وعده",
            "category": "بیانیه رسمی تیم",
            "content": "در POMP NET MOHAMMAD هر قابلیت باید قابل بررسی باشد. تغییرات پنل، اخبار رسمی و دسترسی همکاران از مسیرهای مشخص مدیریت می‌شوند. موفقیت تست‌های کد به‌تنهایی به معنی تأیید استقرار آنلاین یا اتصال واقعی VPN نیست؛ هرکدام جداگانه آزمایش و اعلام خواهند شد. از همراهی شما برای ساخت تجربه‌ای پایدارتر و مسئولانه سپاسگزاریم.",
            "published": True,
            "created_at": now,
            "published_at": now,
        }
        news_changed = True

    if news_changed:
        await save_state()

    await ensure_default_link()
    global XRAY_USAGE_TASK
    try:
        from xray_core import sync_xray, get_xray_status
        await asyncio.to_thread(sync_xray, LINKS)
        await _ensure_xray_usage_task()
    except Exception as exc:
        logger.exception("Xray Core startup sync failed: %s", exc)

    async def _singbox_sync_loop():
        while True:
            try:
                from singbox_core import sync_singbox
                async with LINKS_LOCK:
                    snapshot = {uid: dict(item) for uid, item in LINKS.items() if isinstance(item, dict)}
                await asyncio.to_thread(sync_singbox, snapshot)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.exception("sing-box sync failed: %s", exc)
            await asyncio.sleep(5)

    SINGBOX_SYNC_TASK = asyncio.create_task(_singbox_sync_loop())

    from xhttp_siz10 import ensure_reaper
    ensure_reaper()

    if BOT_SETTINGS.get("token"):
        try:
            from telegram_bot import start_bot
            asyncio.create_task(start_bot())
        except Exception as e:
            logger.warning(f"Could not start Telegram Bot: {e}")


@app.on_event("shutdown")
async def shutdown():
    global http_client, XRAY_USAGE_TASK, SINGBOX_SYNC_TASK
    if XRAY_USAGE_TASK:
        XRAY_USAGE_TASK.cancel()
        try:
            await XRAY_USAGE_TASK
        except asyncio.CancelledError:
            pass
        XRAY_USAGE_TASK = None
    if SINGBOX_SYNC_TASK:
        SINGBOX_SYNC_TASK.cancel()
        try:
            await SINGBOX_SYNC_TASK
        except asyncio.CancelledError:
            pass
        SINGBOX_SYNC_TASK = None
    if http_client:
        await http_client.aclose()
    try:
        from xray_core import stop_xray
        await asyncio.to_thread(stop_xray)
    except Exception:
        pass
    try:
        from singbox_core import stop_singbox
        await asyncio.to_thread(stop_singbox)
    except Exception:
        pass
    try:
        from telegram_bot import stop_bot
        await stop_bot()
    except Exception:
        pass


# ── Helpers ───────────────────────────────────────────────────────────────────
def _normalize_public_host(value: str) -> str:
    """Return a hostname only; accept either a bare domain or an https:// URL."""
    raw = (value or "").strip().split(",", 1)[0].strip()
    if not raw:
        return ""
    try:
        parsed = urlsplit(raw if "://" in raw else "//" + raw)
        host = (parsed.hostname or "").lower().rstrip(".")
    except ValueError:
        return ""
    if not host or len(host) > 253:
        return ""
    labels = host.split(".")
    if any(
        not label or len(label) > 63 or label[0] == "-" or label[-1] == "-"
        or any(not (ch.isalnum() or ch == "-") for ch in label)
        for label in labels
    ):
        return ""
    return host


def get_host(request: Request | None = None) -> str:
    # Configured public domain is authoritative. Never let an arbitrary Host
    # header poison generated VLESS/subscription URLs or mutate global state.
    configured = (
        _normalize_public_host(os.environ.get("PANEL_DOMAIN", ""))
        or _normalize_public_host(os.environ.get("RAILWAY_PUBLIC_DOMAIN", ""))
    )
    if not configured:
        runtime_host = _normalize_public_host(str(CONFIG.get("host") or ""))
        if runtime_host and runtime_host != "localhost":
            configured = runtime_host

    allowed = set(ALLOWED_PUBLIC_HOSTS)
    if configured:
        allowed.add(configured)

    if request is not None and not configured:
        header_name = "x-forwarded-host" if TRUST_PROXY_HEADERS else "host"
        raw = request.headers.get(header_name, "").split(",", 1)[0].strip()
        candidate = _normalize_public_host(raw)
        if candidate and (not allowed or candidate in allowed):
            return candidate

    return configured or "localhost"


CONFIG_NAME_STEMS = (
    "OBSIDIAN", "NOCTIS", "ECLIPSE", "AETHER", "ONYX",
    "VORTEX", "PHANTOM", "SPECTRA", "ZENITH", "UMBRA",
)


def generate_config_label() -> str:
    """Create a distinctive, collision-checked POMP NET label for new configs."""
    used = {str(item.get("label", "")).casefold() for item in LINKS.values()}
    sequence = max(1, len(LINKS) + 1)
    while sequence < 1_000_000:
        stem = CONFIG_NAME_STEMS[(sequence - 1) % len(CONFIG_NAME_STEMS)]
        candidate = f"👑 POMP NET MOHAMMAD • {stem}-{sequence:03d}"
        if candidate.casefold() not in used:
            return candidate
        sequence += 1
    return f"👑 POMP NET MOHAMMAD • NODE-{secrets.token_hex(4).upper()}"

def generate_uuid() -> str:
    h = secrets.token_hex(16)
    return f"{h[:8]}-{h[8:12]}-{h[12:16]}-{h[16:20]}-{h[20:32]}"


def now_ir() -> datetime:
    return datetime.now(IRAN_TZ)


def generate_config_link(
    uuid: str,
    host: str,
    remark: str = "POMP NET MOHAMMAD",
    protocol: str = DEFAULT_PROTOCOL,
    fingerprint: str | None = None,
    alpn: str | None = None,
    port: int | None = None,
    clean_ip: str | None = None,
) -> str:
    fp = (fingerprint or DEFAULT_FINGERPRINT).strip() or DEFAULT_FINGERPRINT
    if fp not in FINGERPRINTS:
        fp = DEFAULT_FINGERPRINT
    alpn_val = (alpn or "").strip() or DEFAULT_ALPN_BY_PROTOCOL.get(protocol, "http/1.1")
    port_val = port or DEFAULT_PORT
    if not (MIN_PORT <= port_val <= MAX_PORT):
        port_val = DEFAULT_PORT

    server_host = (clean_ip or "").strip() or host

    if protocol in {"hysteria2", "tuic"}:
        server_port = int(os.environ.get("HYSTERIA2_PUBLIC_PORT" if protocol == "hysteria2" else "TUIC_PUBLIC_PORT", "443" if protocol == "hysteria2" else "8445"))
        if protocol == "hysteria2":
            return f"hysteria2://{uuid}@{server_host}:{server_port}/?sni={quote(host)}&alpn=h3#{quote(remark)}"
        return f"tuic://{uuid}:{uuid}@{server_host}:{server_port}?congestion_control=bbr&udp_relay_mode=native&alpn=h3&sni={quote(host)}#{quote(remark)}"

    if protocol == "vless-reality":
        public_key = os.environ.get("REALITY_PUBLIC_KEY", "").strip()
        short_id = os.environ.get("REALITY_SHORT_ID", "").strip()
        server_name = os.environ.get("REALITY_SERVER_NAME", "").strip()
        if not (public_key and short_id and server_name):
            return ""
        reality_port = int(os.environ.get("REALITY_PUBLIC_PORT", "8443"))
        params = {
            "encryption": "none", "security": "reality", "sni": server_name,
            "fp": fp, "pbk": public_key, "sid": short_id, "type": "tcp",
            "flow": "xtls-rprx-vision",
        }
        query = "&".join(f"{k}={quote(str(v))}" for k, v in params.items())
        return f"vless://{uuid}@{server_host}:{reality_port}?{query}#{quote(remark)}"

    if protocol == "vless-grpc":
        service_name = os.environ.get("GRPC_SERVICE_NAME", "pompnet-grpc").strip() or "pompnet-grpc"
        params = {
            "encryption": "none", "security": "tls", "type": "grpc",
            "serviceName": service_name, "sni": host, "fp": fp, "alpn": "h2",
        }
        query = "&".join(f"{k}={quote(str(v))}" for k, v in params.items())
        return f"vless://{uuid}@{server_host}:{port_val}?{query}#{quote(remark)}"

    if protocol == "vmess-ws":
        vmess = {"v": "2", "ps": remark, "add": server_host, "port": str(port_val), "id": uuid, "aid": "0", "scy": "auto", "net": "ws", "type": "none", "host": host, "path": f"/xray/vmess", "tls": "tls", "sni": host, "alpn": alpn_val}
        return "vmess://" + base64.b64encode(json.dumps(vmess, ensure_ascii=False, separators=(",", ":")).encode()).decode()

    if protocol == "trojan-ws":
        path = f"/xray/trojan/{uuid}"
        params = {
            "security": "tls",
            "type": "ws",
            "host": host,
            "path": path,
            "sni": host,
            "fp": fp,
            "alpn": alpn_val,
        }
        query = "&".join(f"{k}={quote(str(v))}" for k, v in params.items())
        return f"trojan://{uuid}@{server_host}:{port_val}?{query}#{quote(remark)}"

    elif protocol == "vless-ws":
        path = f"/xray/vless/{uuid}"
        params = {
            "encryption": "none",
            "security": "tls",
            "type": "ws",
            "host": host,
            "path": path,
            "sni": host,
            "fp": fp,
            "alpn": alpn_val,
        }
        query = "&".join(f"{k}={quote(str(v))}" for k, v in params.items())
        return f"vless://{uuid}@{server_host}:{port_val}?{query}#{quote(remark)}"

    else:
        # XHTTP
        mode = protocol.replace("xhttp-", "")
        path = f"/xhttp-{mode}"
        params = {
            "encryption": "none",
            "security": "tls",
            "type": "xhttp",
            "mode": mode,
            "host": host,
            "path": path,
            "sni": host,
            "fp": fp,
            "alpn": alpn_val,
        }
        query = "&".join(f"{k}={quote(str(v))}" for k, v in params.items())
        return f"vless://{uuid}@{server_host}:{port_val}?{query}#{quote(remark)}"


def vless_link_for_link(link: dict, uid: str, host: str) -> str:
    proto = link.get("protocol", DEFAULT_PROTOCOL)
    return generate_config_link(
        uid,
        host,
        remark=f"POMP NET MOHAMMAD • {link.get('label', '')}",
        protocol=proto,
        fingerprint=link.get("fingerprint"),
        alpn=link.get("alpn"),
        port=link.get("port"),
        clean_ip=link.get("clean_ip"),
    )


def uptime() -> str:
    secs = int(time.time() - stats["start_time"])
    h, m, s = secs // 3600, (secs % 3600) // 60, secs % 60
    return f"{h:02d}:{m:02d}:{s:02d}"


def parse_size_to_bytes(value: float, unit: str) -> int:
    unit = unit.upper()
    if unit == "GB":
        return int(value * 1024 ** 3)
    if unit == "MB":
        return int(value * 1024 ** 2)
    return int(value)


def parse_speed_to_bytes(value: float, unit: str) -> int:
    unit = unit.upper()
    if unit in ("MBPS", "MBIT", "MB/S"):
        return int(value * 1024 * 1024 / 8)
    if unit in ("KBPS", "KBIT", "KB/S"):
        return int(value * 1024 / 8)
    return int(value)


def is_link_expired(link: dict) -> bool:
    exp = link.get("expires_at")
    if not exp:
        return False
    try:
        dt = datetime.fromisoformat(exp)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=IRAN_TZ)
        return now_ir() > dt
    except Exception:
        # Fail closed: malformed expiry metadata must never grant indefinite access.
        return True


def is_link_allowed(link: dict | None) -> bool:
    if link is None or not link.get("active", True):
        return False
    if is_link_expired(link):
        return False
    lim = link.get("limit_bytes", 0)
    if lim > 0 and link.get("used_bytes", 0) >= lim:
        return False
    return True


def fmt_bytes(b: int) -> str:
    if b < 1024:
        return f"{b} B"
    if b < 1024 ** 2:
        return f"{b/1024:.1f} KB"
    if b < 1024 ** 3:
        return f"{b/1024**2:.2f} MB"
    return f"{b/1024**3:.2f} GB"


def unique_ips_for_uuid(uuid: str) -> set:
    from speed_limit import get_active_ips_for_uuid
    conn_ips = {c.get("ip") for c in connections.values() if c.get("uuid") == uuid and c.get("ip")}
    return conn_ips.union(get_active_ips_for_uuid(uuid))


def is_ip_allowed(link: dict | None, uuid: str, ip: str) -> bool:
    from speed_limit import is_ip_within_limit
    return is_ip_within_limit(link, uuid, ip)


def client_ip(request: Request) -> str:
    # Forwarded headers are attacker-controlled unless the reverse proxy is trusted.
    if TRUST_PROXY_HEADERS:
        for header in ("cf-connecting-ip", "x-forwarded-for", "x-real-ip"):
            value = request.headers.get(header, "").split(",", 1)[0].strip()
            if value:
                try:
                    return str(ipaddress.ip_address(value))
                except ValueError:
                    continue
    return request.client.host if request.client else "نامشخص"


async def ensure_default_link():
    if not LINKS:
        uid = generate_uuid()
        LINKS[uid] = {
            "label": generate_config_label(),
            "active": True,
            "created_at": datetime.now().isoformat(),
            "used_bytes": 0,
            "limit_bytes": 0,
            "expires_at": None,
            "note": "POMP NET MOHAMMAD",
            "sub_id": None,
            "protocol": "vless-ws",
            "fingerprint": "chrome",
            "alpn": "http/1.1",
            "port": 443,
            "ip_limit": 0,
            "speed_limit_bytes": 0,
            "clean_ip": "",
        }
        await save_state()


async def remove_link(uid: str) -> str | None:
    async with LINKS_LOCK:
        link = LINKS.pop(uid, None)
        if not link:
            return None
        label = link.get("label", uid[:8])
    from speed_limit import reset_bucket
    reset_bucket(uid)
    async with SUBS_LOCK:
        for sub in SUBS.values():
            if uid in sub.get("link_ids", []):
                sub["link_ids"].remove(uid)
    await save_state()
    try:
        from xray_core import sync_xray
        await asyncio.to_thread(sync_xray, LINKS)
        await _ensure_xray_usage_task()
    except Exception as exc:
        logger.exception("Xray Core sync after delete failed: %s", exc)
    log_activity("delete", f"کانفیگ «{label}» حذف شد", "warn")
    return label


async def create_sub_group(name: str, desc: str = "", password: str = "", owner_rep_id: str | None = None) -> tuple[str, dict]:
    sub_id = generate_uuid()
    uuid_key = secrets.token_urlsafe(16)
    sub = {
        "name": (name or "گروه جدید POMP NET MOHAMMAD").strip()[:60],
        "desc": (desc or "").strip()[:200],
        "password_hash": hash_password(password) if password else None,
        "uuid_key": uuid_key,
        "link_ids": [],
        "owner_rep_id": owner_rep_id,
        "created_at": datetime.now().isoformat(),
    }
    async with SUBS_LOCK:
        SUBS[sub_id] = sub
    await save_state()
    log_activity("sub", f"گروه اشتراک «{sub['name']}» ساخته شد", "ok")
    return sub_id, sub


async def remove_sub_group(sub_id: str) -> str | None:
    async with SUBS_LOCK:
        sub = SUBS.pop(sub_id, None)
        if not sub:
            return None
    async with LINKS_LOCK:
        for link in LINKS.values():
            if link.get("sub_id") == sub_id:
                link["sub_id"] = None
    name = sub.get("name", sub_id[:8])
    await save_state()
    log_activity("sub", f"گروه اشتراک «{name}» حذف شد", "warn")
    return name


async def set_link_sub(uid: str, sub_id: str | None) -> bool:
    # Always acquire locks in the project-wide order: SUBS before LINKS.
    if sub_id is not None:
        async with SUBS_LOCK:
            if sub_id not in SUBS:
                return False
    async with LINKS_LOCK:
        link = LINKS.get(uid)
        if link is None:
            return False
        link["sub_id"] = sub_id
    async with SUBS_LOCK:
        for sid, s in SUBS.items():
            lids = s.setdefault("link_ids", [])
            if sid == sub_id:
                if uid not in lids:
                    lids.append(uid)
            elif uid in lids:
                lids.remove(uid)
    await save_state()
    return True


async def set_link_active(uid: str, active: bool) -> dict | None:
    async with LINKS_LOCK:
        link = LINKS.get(uid)
        if not link:
            return None
        link["active"] = bool(active)
        result = dict(link)
    await save_state()
    try:
        from xray_core import sync_xray
        await asyncio.to_thread(sync_xray, LINKS)
        await _ensure_xray_usage_task()
    except Exception as exc:
        logger.exception("Xray Core sync after status change failed: %s", exc)
    log_activity("link", f"وضعیت کانفیگ «{uid[:8]}» به {'فعال' if active else 'غیرفعال'} تغییر یافت", "ok")
    return result


# ── Subscription Formats Generators (Clash & Sing-box) ─────────────────────────
def generate_clash_meta_yaml(links_list: list[tuple[str, dict]], host: str, profile_name: str = "POMP NET MOHAMMAD") -> str:
    proxies_yaml = []
    proxy_names = []

    for uid, link in links_list:
        proto = link.get("protocol", "vless-ws")
        name = f"POMP NET MOHAMMAD - {link.get('label', 'Node')} ({proto})"
        proxy_names.append(name)
        server = (link.get("clean_ip") or "").strip() or host
        port = link.get("port") or 443
        fp = link.get("fingerprint") or "chrome"

        if proto == "vless-reality":
            pub = os.environ.get("REALITY_PUBLIC_KEY", "").strip()
            sid = os.environ.get("REALITY_SHORT_ID", "").strip()
            sni = os.environ.get("REALITY_SERVER_NAME", "").strip()
            if not (pub and sid and sni):
                continue
            proxies_yaml.append(f"""  - name: "{name}"
    type: vless
    server: {server}
    port: {int(os.environ.get("REALITY_PUBLIC_PORT", "8443"))}
    uuid: "{uid}"
    flow: xtls-rprx-vision
    network: tcp
    tls: true
    servername: {sni}
    client-fingerprint: {fp}
    reality-opts:
      public-key: {pub}
      short-id: {sid}""")
        elif proto == "hysteria2":
            proxies_yaml.append(f"""  - name: "{name}"
    type: hysteria2
    server: {server}
    port: {int(os.environ.get("HYSTERIA2_PUBLIC_PORT", "443"))}
    password: "{uid}"
    sni: {host}
    alpn: [h3]
    skip-cert-verify: false""")
        elif proto == "tuic":
            proxies_yaml.append(f"""  - name: "{name}"
    type: tuic
    server: {server}
    port: {int(os.environ.get("TUIC_PUBLIC_PORT", "8445"))}
    uuid: "{uid}"
    password: "{uid}"
    congestion-controller: bbr
    udp-relay-mode: native
    sni: {host}
    alpn: [h3]
    skip-cert-verify: false""")
        elif proto == "vless-grpc":
            service = os.environ.get("GRPC_SERVICE_NAME", "pompnet-grpc").strip() or "pompnet-grpc"
            proxies_yaml.append(f"""  - name: "{name}"
    type: vless
    server: {server}
    port: {port}
    uuid: "{uid}"
    tls: true
    servername: {host}
    client-fingerprint: {fp}
    network: grpc
    grpc-opts:
      grpc-service-name: {service}""")
        elif proto == "vmess-ws":
            proxies_yaml.append(f"""  - name: "{name}"
    type: vmess
    server: {server}
    port: {port}
    uuid: "{uid}"
    alterId: 0
    cipher: auto
    udp: true
    tls: true
    servername: {host}
    network: ws
    ws-opts:
      path: "/xray/vmess"
      headers:
        Host: {host}""")
        elif proto == "trojan-ws":
            proxies_yaml.append(f"""  - name: "{name}"
    type: trojan
    server: {server}
    port: {port}
    password: "{uid}"
    udp: true
    sni: {host}
    client-fingerprint: {fp}
    network: ws
    ws-opts:
      path: "/xray/trojan/{uid}"
      headers:
        Host: {host}""")
        elif proto == "vless-ws":
            proxies_yaml.append(f"""  - name: "{name}"
    type: vless
    server: {server}
    port: {port}
    uuid: "{uid}"
    udp: true
    tls: true
    sni: {host}
    client-fingerprint: {fp}
    network: ws
    ws-opts:
      path: "/xray/vless/{uid}"
      headers:
        Host: {host}""")
        else:
            # XHTTP
            mode = proto.replace("xhttp-", "")
            proxies_yaml.append(f"""  - name: "{name}"
    type: vless
    server: {server}
    port: {port}
    uuid: "{uid}"
    udp: true
    tls: true
    sni: {host}
    alpn: [h2]
    client-fingerprint: {fp}
    network: xhttp
    xhttp-opts:
      host: {host}
      path: "/xhttp-{mode}"
      mode: {mode}
""")

    proxies_str = "\n".join(proxies_yaml) if proxies_yaml else "  []"
    quoted_names = "\n".join(f"      - \"{n}\"" for n in proxy_names)

    return f"""# Generated by Panel POMP NET MOHAMMAD v1.0.0.0 stable
# Community: https://t.me/NovaTunneli | Website: https://pompnetmohammad.ir
port: 7890
socks-port: 7891
allow-lan: true
mode: rule
log-level: info
ipv6: false

proxies:
{proxies_str}

proxy-groups:
  - name: PROXIES
    type: select
    proxies:
      - AUTO-SELECT
      - FALLBACK
{quoted_names}

  - name: AUTO-SELECT
    type: url-test
    url: http://www.gstatic.com/generate_204
    interval: 300
    tolerance: 50
    proxies:
{quoted_names}

  - name: FALLBACK
    type: fallback
    url: http://www.gstatic.com/generate_204
    interval: 300
    proxies:
{quoted_names}

rules:
  - GEOIP,IR,DIRECT
  - DOMAIN-SUFFIX,ir,DIRECT
  - MATCH,PROXIES
"""


def generate_singbox_json(links_list: list[tuple[str, dict]], host: str) -> dict:
    outbounds = []
    tags = []

    for uid, link in links_list:
        proto = link.get("protocol", "vless-ws")
        # Upstream sing-box does not implement Xray XHTTP in its standard build.
        # Never emit a fake HTTP transport as if it were XHTTP.
        if proto in {"xhttp-packet-up", "xhttp-stream-up"}:
            continue
        if proto not in {"vless-ws", "vmess-ws", "trojan-ws", "vless-grpc", "vless-reality", "hysteria2", "tuic"}:
            continue
        tag = f"POMP NET MOHAMMAD - {link.get('label', 'Node')} ({proto})"
        tags.append(tag)
        server = (link.get("clean_ip") or "").strip() or host
        port = link.get("port") or 443
        fp = link.get("fingerprint") or "chrome"

        if proto == "hysteria2":
            outbounds.append({
                "type": "hysteria2", "tag": tag, "server": server,
                "server_port": int(os.environ.get("HYSTERIA2_PUBLIC_PORT", "443")),
                "password": uid, "tls": {"enabled": True, "server_name": host, "alpn": ["h3"]},
            })
        elif proto == "tuic":
            outbounds.append({
                "type": "tuic", "tag": tag, "server": server,
                "server_port": int(os.environ.get("TUIC_PUBLIC_PORT", "8445")),
                "uuid": uid, "password": uid, "congestion_control": "bbr",
                "udp_relay_mode": "native", "tls": {"enabled": True, "server_name": host, "alpn": ["h3"]},
            })
        elif proto == "vless-reality":
            public_key = os.environ.get("REALITY_PUBLIC_KEY", "").strip()
            short_id = os.environ.get("REALITY_SHORT_ID", "").strip()
            server_name = os.environ.get("REALITY_SERVER_NAME", "").strip()
            if not (public_key and short_id and server_name):
                tags.pop()
                continue
            outbounds.append({
                "type": "vless", "tag": tag, "server": server,
                "server_port": int(os.environ.get("REALITY_PUBLIC_PORT", "8443")),
                "uuid": uid, "flow": "xtls-rprx-vision",
                "tls": {
                    "enabled": True, "server_name": server_name,
                    "utls": {"enabled": True, "fingerprint": fp},
                    "reality": {"enabled": True, "public_key": public_key, "short_id": short_id},
                },
            })
        elif proto == "vless-grpc":
            service_name = os.environ.get("GRPC_SERVICE_NAME", "pompnet-grpc").strip() or "pompnet-grpc"
            outbounds.append({
                "type": "vless", "tag": tag, "server": server, "server_port": port,
                "uuid": uid,
                "tls": {"enabled": True, "server_name": host, "utls": {"enabled": True, "fingerprint": fp}},
                "transport": {"type": "grpc", "service_name": service_name},
            })
        elif proto == "vmess-ws":
            outbounds.append({"type": "vmess", "tag": tag, "server": server, "server_port": port, "uuid": uid, "security": "auto", "alter_id": 0, "tls": {"enabled": True, "server_name": host, "utls": {"enabled": True, "fingerprint": fp}}, "transport": {"type": "ws", "path": f"/xray/vmess", "headers": {"Host": host}}})
        elif proto == "trojan-ws":
            outbounds.append({
                "type": "trojan",
                "tag": tag,
                "server": server,
                "server_port": port,
                "password": uid,
                "tls": {
                    "enabled": True,
                    "server_name": host,
                    "utls": {"enabled": True, "fingerprint": fp},
                },
                "transport": {
                    "type": "ws",
                    "path": f"/xray/trojan/{uid}",
                    "headers": {"Host": host},
                },
            })
        else:
            if proto == "vless-ws":
                transport = {
                    "type": "ws",
                    "path": f"/xray/vless/{uid}",
                    "headers": {"Host": host},
                }
            else:
                continue
            outbounds.append({
                "type": "vless",
                "tag": tag,
                "server": server,
                "server_port": port,
                "uuid": uid,
                "tls": {
                    "enabled": True,
                    "server_name": host,
                    "utls": {"enabled": True, "fingerprint": fp},
                },
                "transport": transport,
            })

    if not tags:
        raise HTTPException(
            status_code=409,
            detail="این اشتراک فقط transportهای پشتیبانی‌نشده دارد؛ برای XHTTP از لینک اختصاصی Xray استفاده کنید.",
        )

    return {
        "version": 1,
        "outbounds": [
            {
                "type": "selector",
                "tag": "select",
                "outbounds": ["auto"] + tags,
            },
            {
                "type": "urltest",
                "tag": "auto",
                "outbounds": tags,
                "url": "https://www.gstatic.com/generate_204",
                "interval": "3m",
            },
        ] + outbounds + [{"type": "direct", "tag": "direct"}],
        "route": {
            "rules": [
                {"geoip": ["ir"], "outbound": "direct"},
                {"geosite": ["ir"], "outbound": "direct"},
            ]
        },
    }



@app.get("/assets/pompnet-login.svg")
async def pompnet_login_art():
    asset = Path(__file__).resolve().parent / "assets" / "pompnet-login.svg"
    if not asset.is_file():
        raise HTTPException(status_code=404, detail="Login artwork not found")
    return Response(content=asset.read_text(encoding="utf-8"), media_type="image/svg+xml",
                    headers={"Cache-Control": "public, max-age=86400"})

# ── Basic Endpoints ───────────────────────────────────────────────────────────
@app.get("/", include_in_schema=False)
async def root():
    """Open the panel login directly when a visitor enters the service domain."""
    return RedirectResponse(url="/login", status_code=307)


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "app": APP_NAME,
        "version": APP_VERSION,
        "team": "POMP NET MOHAMMAD",
        "manager": "POMP NET MOHAMMAD",
    }


@app.get("/api/runtime/capabilities")
async def runtime_capabilities(_=Depends(require_auth)):
    registered_paths = {route.path for route in app.routes}
    from xray_core import build_inbound_inventory, get_xray_status
    from singbox_core import get_singbox_status
    async with LINKS_LOCK:
        snapshot = {uid: dict(link) for uid, link in LINKS.items() if isinstance(link, dict)}
    inventory = build_inbound_inventory(snapshot)
    inbound_tags = {item["tag"] for item in inventory["inbounds"]}
    core = get_xray_status()
    singbox = get_singbox_status()
    singbox_tags = set(singbox.get("inbound_tags", []))
    singbox_running = bool(singbox.get("running"))
    hysteria2_running = singbox_running and "pompnet-hysteria2" in singbox_tags
    tuic_running = singbox_running and "pompnet-tuic" in singbox_tags
    hysteria2_public_port = int(os.environ.get("HYSTERIA2_PUBLIC_PORT", "443"))
    tuic_public_port = int(os.environ.get("TUIC_PUBLIC_PORT", "8445"))
    udp_protocol_running = hysteria2_running or tuic_running
    return {
        "web_app": "running",
        "handlers": {
            "vless-ws": "/xray/vless/{uid}" in registered_paths,
            "vmess-ws": True,
            "trojan-ws": "/xray/trojan/{uid}" in registered_paths,
            "xhttp": True,
            "xhttp-packet-up": True,
            "xhttp-stream-up": True,
            "vless-grpc": "pompnet-vless-grpc" in inbound_tags,
            "vless-reality": "pompnet-vless-reality" in inbound_tags,
        },
        "protocols": {
            "vless-ws": "/xray/vless/{uid}" in registered_paths,
            "trojan-ws": "/xray/trojan/{uid}" in registered_paths,
            "xhttp-packet-up": True,
            "xhttp-stream-up": True,
            "vmess": True,
            "vless-grpc": "pompnet-vless-grpc" in inbound_tags,
            "vless-reality": "pompnet-vless-reality" in inbound_tags,
            "hysteria2": hysteria2_running,
            "tuic": tuic_running,
        },
        "inbound_tags": sorted(inbound_tags),
        "xray_core": bool(core["running"]),
        "xray_core_installed": bool(core["installed"]),
        "xray_managed_users": int(core["managed_users"]),
        "singbox": singbox,
        "extended_protocols": udp_protocol_running,
        "udp_443": bool(hysteria2_running and hysteria2_public_port == 443),
        "udp_hysteria2_tuic": udp_protocol_running,
        "udp_engine_installed": bool(singbox.get("installed")),
        "hysteria2_public_port": hysteria2_public_port,
        "tuic_public_port": tuic_public_port,
        "reality_public_port": int(os.environ.get("REALITY_PUBLIC_PORT", "8443")),
        "grpc_service_name": os.environ.get("GRPC_SERVICE_NAME", "pompnet-grpc"),
        "external_connectivity_verified": False,
        "note": "وضعیت Hysteria2/TUIC فقط وقتی running گزارش می‌شود که پردازش sing-box فعال و inbound متناظر بارگذاری شده باشد. UDP/443 فقط برای Hysteria2 با پورت عمومی 443 گزارش می‌شود. بازبودن پورت در فایروال و اتصال عمومی کلاینت همچنان باید جداگانه آزمایش شود؛ حسابداری سهمیه مصرف sing-box هنوز به سهمیه پنل متصل نیست.",
    }


@app.get("/api/system")
async def system_info(_=Depends(require_auth)):
    try:
        import psutil
        cpu = psutil.cpu_percent()
        ram = psutil.virtual_memory().percent
    except Exception:
        cpu = 0.0
        ram = 0.0

    return {
        "app_name": APP_NAME,
        "app_version": APP_VERSION,
        "status": "stable",
        "team": "POMP NET MOHAMMAD",
        "manager": "POMP NET MOHAMMAD",
        "uptime": uptime(),
        "total_traffic": fmt_bytes(stats["total_bytes"]),
        "total_requests": stats["total_requests"],
        "active_connections": len(connections),
        "total_links": len(LINKS),
        "total_subs": len(SUBS),
        "cpu": cpu,
        "ram": ram,
    }


# ── POMP NET MOHAMMAD Support & Representative Management ────────────────────
def _get_support_card_number() -> str:
    env_value = "".join(ch for ch in os.environ.get("POMP_SUPPORT_CARD_NUMBER", "") if ch.isdigit())
    if len(env_value) == 16:
        return env_value
    try:
        stored = "".join(ch for ch in SUPPORT_CARD_FILE.read_text(encoding="utf-8") if ch.isdigit())
        return stored if len(stored) == 16 else ""
    except (OSError, UnicodeError):
        return ""


@app.get("/api/support-info")
async def support_info():
    # Public read-only endpoint: reveal only the card explicitly configured by the owner.
    # Never place the card number in source control; persist it on the private DATA_DIR volume.
    card_number = _get_support_card_number()
    return {
        "cardholder": "آقای محمدی",
        "card_number": card_number,
        "card_number_formatted": "-".join(card_number[i:i + 4] for i in range(0, 16, 4)) if len(card_number) == 16 else "",
        "configured": len(card_number) == 16,
    }


@app.post("/api/admin/support-card")
async def save_support_card(_=Depends(require_auth)):
    raise HTTPException(status_code=403, detail="شماره کارت قفل است و امکان تغییر آن وجود ندارد")


@app.get("/api/news")
async def public_news():
    async with NEWS_LOCK:
        items = [dict(item) for item in NEWS.values() if item.get("published", True)]
    items.sort(key=lambda item: item.get("published_at", item.get("created_at", "")), reverse=True)
    return {"news": items}

@app.get("/api/admin/news")
async def list_admin_news(_=Depends(require_auth)):
    async with NEWS_LOCK:
        items = [dict(item) for item in NEWS.values()]
    items.sort(key=lambda item: item.get("created_at", ""), reverse=True)
    return {"news": items, "count": len(items), "read_only": True}


@app.post("/api/admin/news")
async def create_admin_news(_=Depends(require_auth)):
    raise HTTPException(status_code=403, detail="بخش اخبار قفل است و امکان ثبت خبر جدید وجود ندارد")


@app.patch("/api/admin/news/{news_id}")
async def update_admin_news(news_id: str, _=Depends(require_auth)):
    raise HTTPException(status_code=403, detail="بخش اخبار قفل است و امکان ویرایش خبر وجود ندارد")


@app.delete("/api/admin/news/{news_id}")
async def delete_admin_news(news_id: str, _=Depends(require_auth)):
    raise HTTPException(status_code=403, detail="بخش اخبار قفل است و امکان حذف خبر وجود ندارد")


@app.post("/api/representatives/{rep_id}/credentials")
async def provision_representative_credentials(rep_id: str, request: Request, _=Depends(require_auth)):
    body = await request.json()
    username = str(body.get("username", "")).strip().lower() or ("rep_" + secrets.token_hex(4))
    if len(username) < 4 or len(username) > 40 or not username.replace("_", "").replace("-", "").isalnum():
        raise HTTPException(status_code=400, detail="نام کاربری باید ۴ تا ۴۰ نویسه و شامل حروف، عدد، خط تیره یا زیرخط باشد")
    async with REPRESENTATIVES_LOCK:
        for other_id, other in REPRESENTATIVES.items():
            if other_id != rep_id and str(other.get("username", "")).casefold() == username.casefold():
                raise HTTPException(status_code=409, detail="این نام کاربری قبلاً استفاده شده است")
        item = REPRESENTATIVES.get(rep_id)
        if not item: raise HTTPException(status_code=404, detail="نماینده پیدا نشد")
        if item.get("status") != "active": raise HTTPException(status_code=409, detail="ابتدا وضعیت نماینده را فعال کنید")
        password = secrets.token_urlsafe(12)
        item["username"] = username
        item["password_hash"] = hash_password(password)
        item["credentials_created_at"] = datetime.now().isoformat()
        safe_item = {k: v for k, v in item.items() if k != "password_hash"}
    await save_state()
    return {"ok": True, "representative": safe_item, "username": username, "temporary_password": password}

@app.post("/api/representative/login")
async def representative_login(request: Request):
    body = await request.json()
    ip = client_ip(request)
    if await login_rate_limited(ip): raise HTTPException(status_code=429, detail="تعداد تلاش‌های ناموفق بیش از حد مجاز است")
    username = str(body.get("username", "")).strip()
    password = str(body.get("password", ""))
    match = next(((rid, rep) for rid, rep in REPRESENTATIVES.items() if str(rep.get("username", "")).casefold() == username.casefold()), None)
    if not match or match[1].get("status") != "active" or not verify_password(password, match[1].get("password_hash", "")):
        await record_login_failure(ip)
        raise HTTPException(status_code=401, detail="نام کاربری یا رمز عبور نمایندگی نادرست است")
    token = secrets.token_urlsafe(36)
    async with REP_SESSIONS_LOCK: REP_SESSIONS[token] = (match[0], time.time() + SESSION_TTL)
    response = JSONResponse({"ok": True})
    response.set_cookie(REP_SESSION_COOKIE, token, max_age=SESSION_TTL, httponly=True, secure=request.url.scheme == "https", samesite="lax", path="/")
    return response

@app.post("/api/representative/logout")
async def representative_logout(request: Request):
    token = request.cookies.get(REP_SESSION_COOKIE)
    async with REP_SESSIONS_LOCK: REP_SESSIONS.pop(token or "", None)
    response = JSONResponse({"ok": True})
    response.delete_cookie(REP_SESSION_COOKIE, path="/")
    return response

@app.get("/api/representative/me")
async def representative_me(rep=Depends(require_rep_auth)):
    return {"representative": {k: v for k, v in rep.items() if k != "password_hash"}}


@app.post("/api/representative/change-password")
async def representative_change_password(request: Request, rep=Depends(require_rep_auth)):
    body = await request.json()
    current_password = str(body.get("current_password", ""))
    new_password = str(body.get("new_password", ""))
    if not verify_password(current_password, rep.get("password_hash", "")):
        raise HTTPException(status_code=400, detail="رمز فعلی نماینده نادرست است")
    if len(new_password) < 12:
        raise HTTPException(status_code=400, detail="رمز جدید باید حداقل ۱۲ نویسه باشد")
    rep_id = str(rep.get("id", ""))
    async with REPRESENTATIVES_LOCK:
        stored = REPRESENTATIVES.get(rep_id)
        if not stored or stored.get("status") != "active":
            raise HTTPException(status_code=403, detail="حساب نمایندگی فعال نیست")
        stored["password_hash"] = hash_password(new_password)
        stored["password_changed_at"] = datetime.now().isoformat()
    current_token = request.cookies.get(REP_SESSION_COOKIE, "")
    async with REP_SESSIONS_LOCK:
        for token, session in list(REP_SESSIONS.items()):
            if session[0] == rep_id and token != current_token:
                REP_SESSIONS.pop(token, None)
    await save_state()
    return {"ok": True}


@app.get("/api/representative/news")
async def representative_news(rep=Depends(require_rep_auth)):
    if "news" not in rep.get("permissions", ["profile", "news"]):
        raise HTTPException(status_code=403, detail="دسترسی اخبار برای این نماینده فعال نیست")
    return await public_news()

@app.get("/api/representative/sections")

async def representative_sections(rep=Depends(require_rep_auth)):
    permissions = set(rep.get("permissions", ["profile", "news"])) | {"profile"}
    return {"sections": [x for x in REP_PERMISSION_KEYS if x in permissions]}


def _require_rep_permission(rep: dict, permission: str):
    if not rep_has_permission(rep, permission):
        raise HTTPException(status_code=403, detail=f"دسترسی بخش {permission} برای این نماینده فعال نیست")


@app.get("/api/representative/links")
async def representative_list_links(request: Request, rep=Depends(require_rep_auth)):
    _require_rep_permission(rep, "configs")
    host = get_host(request)
    result = []
    async with LINKS_LOCK:
        for uid, link in LINKS.items():
            if link.get("owner_rep_id") != rep.get("id"):
                continue
            item = dict(link)
            item["uuid"] = uid
            item["expired"] = is_link_expired(link)
            item["vless_link"] = vless_link_for_link(link, uid, host) if is_link_allowed(link) else ""
            item["sub_url"] = f"https://{host}/sub/{uid}"
            result.append(item)
    return {"links": result, "count": len(result)}


@app.post("/api/representative/links")
async def representative_create_link(request: Request, rep=Depends(require_rep_auth)):
    _require_rep_permission(rep, "configs")
    body = await request.json()
    sub_id = str(body.get("sub_id") or "").strip() or None
    if sub_id:
        async with SUBS_LOCK:
            sub = SUBS.get(sub_id)
            if not sub or sub.get("owner_rep_id") != rep.get("id"):
                raise HTTPException(status_code=403, detail="گروه اشتراک متعلق به این نماینده نیست")
    uid, link_data = await make_link(
        label=str(body.get("label", "")).strip() or generate_config_label(),
        limit_value=float(body.get("limit_value", 0) or 0),
        limit_unit=str(body.get("limit_unit", "GB")),
        expires_days=float(body.get("expires_days", 0) or 0),
        note=str(body.get("note", "")).strip(),
        sub_id=sub_id,
        protocol=str(body.get("protocol", DEFAULT_PROTOCOL)),
        fingerprint=body.get("fingerprint"),
        alpn=body.get("alpn"),
        port=int(body.get("port", DEFAULT_PORT) or DEFAULT_PORT),
        ip_limit=int(body.get("ip_limit", 0) or 0),
        speed_limit_value=float(body.get("speed_limit_value", 0) or 0),
        speed_limit_unit=str(body.get("speed_limit_unit", "Mbps")),
        clean_ip=str(body.get("clean_ip", "")).strip(),
        owner_rep_id=rep.get("id"),
    )
    host = get_host(request)
    return {"ok": True, "uuid": uid, "link": link_data, "vless_link": vless_link_for_link(link_data, uid, host), "sub_url": f"https://{host}/sub/{uid}"}


@app.patch("/api/representative/links/{uid}")
async def representative_update_link(uid: str, request: Request, rep=Depends(require_rep_auth)):
    _require_rep_permission(rep, "configs")
    async with LINKS_LOCK:
        link = LINKS.get(uid)
        if not link or link.get("owner_rep_id") != rep.get("id"):
            raise HTTPException(status_code=404, detail="کانفیگ متعلق به این نماینده نیست")
    return await update_link(uid, request, None)


@app.post("/api/representative/links/{uid}/renew")
async def representative_renew_link(uid: str, request: Request, rep=Depends(require_rep_auth)):
    _require_rep_permission(rep, "configs")
    async with LINKS_LOCK:
        link = LINKS.get(uid)
        if not link or link.get("owner_rep_id") != rep.get("id"):
            raise HTTPException(status_code=404, detail="کانفیگ متعلق به این نماینده نیست")
    return await renew_link(uid, request, None)


@app.post("/api/representative/links/{uid}/reset")
async def representative_reset_link(uid: str, rep=Depends(require_rep_auth)):
    _require_rep_permission(rep, "configs")
    async with LINKS_LOCK:
        link = LINKS.get(uid)
        if not link or link.get("owner_rep_id") != rep.get("id"):
            raise HTTPException(status_code=404, detail="کانفیگ متعلق به این نماینده نیست")
    return await reset_link_usage(uid, None)


@app.delete("/api/representative/links/{uid}")
async def representative_delete_link(uid: str, rep=Depends(require_rep_auth)):
    _require_rep_permission(rep, "configs")
    async with LINKS_LOCK:
        link = LINKS.get(uid)
        if not link or link.get("owner_rep_id") != rep.get("id"):
            raise HTTPException(status_code=404, detail="کانفیگ متعلق به این نماینده نیست")
    return await delete_link(uid, None)


@app.get("/api/representative/subs")
async def representative_list_subs(request: Request, rep=Depends(require_rep_auth)):
    _require_rep_permission(rep, "subscriptions")
    host = get_host(request)
    result = []
    async with SUBS_LOCK:
        for sid, sub in SUBS.items():
            if sub.get("owner_rep_id") != rep.get("id"):
                continue
            item = {k: v for k, v in sub.items() if k != "password_hash"}
            item["sub_id"] = sid
            item["has_password"] = bool(sub.get("password_hash"))
            item["public_url"] = f"https://{host}/p/{sub.get('uuid_key')}"
            item["sub_url"] = f"https://{host}/sub-group/{sub.get('uuid_key')}"
            item["link_count"] = len(sub.get("link_ids", []))
            result.append(item)
    return {"subs": result, "count": len(result)}


@app.post("/api/representative/subs")
async def representative_create_sub(request: Request, rep=Depends(require_rep_auth)):
    _require_rep_permission(rep, "subscriptions")
    body = await request.json()
    name = str(body.get("name", "")).strip()
    if len(name) < 2:
        raise HTTPException(status_code=400, detail="نام گروه باید حداقل دو نویسه باشد")
    sub_id, sub = await create_sub_group(name, str(body.get("desc", "")), str(body.get("password", "")), owner_rep_id=rep.get("id"))
    return {"ok": True, "sub_id": sub_id, "uuid_key": sub["uuid_key"]}


@app.patch("/api/representative/subs/{sub_id}")
async def representative_update_sub(sub_id: str, request: Request, rep=Depends(require_rep_auth)):
    _require_rep_permission(rep, "subscriptions")
    body = await request.json()
    async with SUBS_LOCK:
        sub = SUBS.get(sub_id)
        if not sub or sub.get("owner_rep_id") != rep.get("id"):
            raise HTTPException(status_code=404, detail="گروه متعلق به این نماینده نیست")
        if "name" in body:
            name = str(body["name"]).strip()[:60]
            if len(name) < 2:
                raise HTTPException(status_code=400, detail="نام گروه کوتاه است")
            sub["name"] = name
        if "desc" in body:
            sub["desc"] = str(body["desc"]).strip()[:200]
        if "password" in body:
            password = str(body["password"] or "").strip()
            sub["password_hash"] = hash_password(password) if password else None
        if "link_ids" in body:
            requested = list(dict.fromkeys(str(x) for x in body["link_ids"])) if isinstance(body["link_ids"], list) else None
            if requested is None or len(requested) > MAX_SUB_LINKS:
                raise HTTPException(status_code=400, detail="فهرست کانفیگ‌ها نامعتبر است؛ حداکثر ۵۰۰ مورد")
            async with LINKS_LOCK:
                if any(lid not in LINKS or LINKS[lid].get("owner_rep_id") != rep.get("id") for lid in requested):
                    raise HTTPException(status_code=403, detail="فقط کانفیگ‌های متعلق به خودتان را می‌توانید به گروه اضافه کنید")
                old_ids = set(sub.get("link_ids", []))
                new_ids = set(requested)
                for lid in old_ids - new_ids:
                    if lid in LINKS and LINKS[lid].get("sub_id") == sub_id:
                        LINKS[lid]["sub_id"] = None
                for lid in new_ids:
                    previous_sub = LINKS[lid].get("sub_id")
                    if previous_sub and previous_sub != sub_id and previous_sub in SUBS:
                        SUBS[previous_sub]["link_ids"] = [x for x in SUBS[previous_sub].get("link_ids", []) if x != lid]
                    LINKS[lid]["sub_id"] = sub_id
                sub["link_ids"] = requested
        sub["updated_at"] = datetime.now().isoformat()
        result = {k: v for k, v in sub.items() if k != "password_hash"}
    await save_state()
    return {"ok": True, "sub": result}


@app.post("/api/representative/subs/{sub_id}/links")
async def representative_assign_link(sub_id: str, request: Request, rep=Depends(require_rep_auth)):
    _require_rep_permission(rep, "subscriptions")
    body = await request.json()
    link_id = str(body.get("link_id", ""))
    action = body.get("action", "add")
    if action not in {"add", "remove"}:
        raise HTTPException(status_code=400, detail="عملیات نامعتبر است")
    async with SUBS_LOCK:
        sub = SUBS.get(sub_id)
        if not sub or sub.get("owner_rep_id") != rep.get("id"):
            raise HTTPException(status_code=404, detail="گروه متعلق به این نماینده نیست")
        async with LINKS_LOCK:
            link = LINKS.get(link_id)
            if not link or link.get("owner_rep_id") != rep.get("id"):
                raise HTTPException(status_code=403, detail="کانفیگ متعلق به این نماینده نیست")
            ids = sub.setdefault("link_ids", [])
            if action == "add":
                if link_id not in ids and len(ids) >= MAX_SUB_LINKS:
                    raise HTTPException(status_code=400, detail="هر گروه حداکثر ۵۰۰ کانفیگ دارد")
                previous_sub = link.get("sub_id")
                if previous_sub and previous_sub != sub_id and previous_sub in SUBS:
                    SUBS[previous_sub]["link_ids"] = [x for x in SUBS[previous_sub].get("link_ids", []) if x != link_id]
                if link_id not in ids:
                    ids.append(link_id)
                link["sub_id"] = sub_id
            else:
                if link_id in ids:
                    ids.remove(link_id)
                if link.get("sub_id") == sub_id:
                    link["sub_id"] = None
    await save_state()
    return {"ok": True}


@app.delete("/api/representative/subs/{sub_id}")
async def representative_delete_sub(sub_id: str, rep=Depends(require_rep_auth)):
    _require_rep_permission(rep, "subscriptions")
    async with SUBS_LOCK:
        sub = SUBS.get(sub_id)
        if not sub or sub.get("owner_rep_id") != rep.get("id"):
            raise HTTPException(status_code=404, detail="گروه متعلق به این نماینده نیست")
    name = await remove_sub_group(sub_id)
    return {"ok": True, "name": name}


@app.get("/api/representative/reports")
async def representative_reports(rep=Depends(require_rep_auth)):
    _require_rep_permission(rep, "reports")
    async with LINKS_LOCK:
        own_ids = {uid for uid, link in LINKS.items() if link.get("owner_rep_id") == rep.get("id")}
        own_links = [link for uid, link in LINKS.items() if uid in own_ids]
        total_used = sum(int(link.get("used_bytes", 0) or 0) for link in own_links)
        active_links = sum(1 for link in own_links if is_link_allowed(link))
    active_connections = [c for c in connections.values() if c.get("uuid") in own_ids]
    async with SUBS_LOCK:
        own_subs = sum(1 for sub in SUBS.values() if sub.get("owner_rep_id") == rep.get("id"))
    return {
        "configs": len(own_links),
        "active_configs": active_links,
        "subscriptions": own_subs,
        "active_connections": len(active_connections),
        "used_bytes": total_used,
        "used_fmt": fmt_bytes(total_used),
    }


@app.get("/api/representatives")
async def list_representatives(_=Depends(require_auth)):
    async with REPRESENTATIVES_LOCK:
        items = [{k: v for k, v in item.items() if k != "password_hash"} for item in REPRESENTATIVES.values()]
    items.sort(key=lambda item: item.get("created_at", ""), reverse=True)
    return {"representatives": items, "count": len(items)}


@app.post("/api/representatives")
async def create_representative(request: Request, _=Depends(require_auth)):
    body = await request.json()
    name = str(body.get("name", "")).strip()[:80]
    if len(name) < 2:
        raise HTTPException(status_code=400, detail="نام نماینده باید حداقل دو حرف باشد")
    phone = str(body.get("phone", "")).strip()[:40]
    city = str(body.get("city", "")).strip()[:80]
    note = str(body.get("note", "")).strip()[:300]
    try:
        commission = float(body.get("commission", 0) or 0)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="درصد همکاری نامعتبر است")
    if not 0 <= commission <= 100:
        raise HTTPException(status_code=400, detail="درصد همکاری باید بین صفر تا صد باشد")
    rep_id = secrets.token_urlsafe(9)
    item = {
        "id": rep_id,
        "name": name,
        "phone": phone,
        "city": city,
        "note": note,
        "commission": commission,
        "status": "pending",
        "permissions": ["profile", "news"],
        "created_at": datetime.now().isoformat(),
        "updated_at": datetime.now().isoformat(),
    }
    async with REPRESENTATIVES_LOCK:
        REPRESENTATIVES[rep_id] = item
    await save_state()
    log_activity("representative", f"درخواست نمایندگی برای {name} ثبت شد", "ok")
    return {"ok": True, "representative": item}


@app.patch("/api/representatives/{rep_id}")
async def update_representative(rep_id: str, request: Request, _=Depends(require_auth)):
    body = await request.json()
    async with REPRESENTATIVES_LOCK:
        item = REPRESENTATIVES.get(rep_id)
        if not item:
            raise HTTPException(status_code=404, detail="نماینده پیدا نشد")
        if "status" in body:
            status = str(body["status"]).strip()
            if status not in {"pending", "active", "suspended", "rejected"}:
                raise HTTPException(status_code=400, detail="وضعیت نمایندگی نامعتبر است")
            item["status"] = status
        if "commission" in body:
            try:
                commission = float(body["commission"])
            except (TypeError, ValueError):
                raise HTTPException(status_code=400, detail="درصد همکاری نامعتبر است")
            if not 0 <= commission <= 100:
                raise HTTPException(status_code=400, detail="درصد همکاری باید بین صفر تا صد باشد")
            item["commission"] = commission
        if "note" in body:
            item["note"] = str(body["note"]).strip()[:300]
        if "permissions" in body:
            allowed = set(REP_PERMISSION_KEYS)
            requested = body["permissions"]
            if not isinstance(requested, list) or any(x not in allowed for x in requested):
                raise HTTPException(status_code=400, detail="فهرست دسترسی نماینده نامعتبر است")
            item["permissions"] = sorted(set(requested) | {"profile"})
        item["updated_at"] = datetime.now().isoformat()
        result = dict(item)
    await save_state()
    log_activity("representative", f"وضعیت نمایندگی {result['name']} به‌روزرسانی شد", "info")
    return {"ok": True, "representative": result}


@app.delete("/api/representatives/{rep_id}")
async def delete_representative(rep_id: str, _=Depends(require_auth)):
    async with REPRESENTATIVES_LOCK:
        item = REPRESENTATIVES.pop(rep_id, None)
    if not item:
        raise HTTPException(status_code=404, detail="نماینده پیدا نشد")
    await save_state()
    log_activity("representative", f"پرونده نمایندگی {item['name']} حذف شد", "info")
    return {"ok": True}


# ── Backup / Restore ──────────────────────────────────────────────────────────
@app.get("/api/backup")
async def download_backup(_=Depends(require_auth)):
    async with SUBS_LOCK, LINKS_LOCK, REPRESENTATIVES_LOCK, NEWS_LOCK:
        data = {
            "backup_schema": 2,
            "version": APP_VERSION,
            "exported_at": datetime.now().isoformat(),
            "links": dict(LINKS),
            "subs": dict(SUBS),
            "representatives": dict(REPRESENTATIVES),
            "news": dict(NEWS),
            "telegram": {k: v for k, v in BOT_SETTINGS.items() if k != "token"},
            "author": "POMP NET MOHAMMAD",
        }
    content = json.dumps(data, ensure_ascii=False, indent=2)
    filename = f"pompnetmohammad_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    return Response(
        content=content,
        media_type="application/json",
        headers={
            "Content-Disposition": f"attachment; filename={filename}",
            "Cache-Control": "no-store, private",
            "Pragma": "no-cache",
        },
    )


@app.post("/api/restore")
async def restore_backup(request: Request, _=Depends(require_auth)):
    body = await request.json()
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="ساختار فایل بکاپ نامعتبر است")

    fields = {
        "links": LINKS,
        "subs": SUBS,
        "representatives": REPRESENTATIVES,
    }
    incoming = {}
    for key in fields:
        if key in body:
            if not isinstance(body[key], dict):
                raise HTTPException(status_code=400, detail=f"بخش {key} در بکاپ نامعتبر است")
            if any(not isinstance(value, dict) for value in body[key].values()):
                raise HTTPException(status_code=400, detail=f"داده‌های بخش {key} نامعتبر هستند")
            incoming[key] = body[key]

    if not incoming:
        raise HTTPException(status_code=400, detail="هیچ بخش قابل‌بازیابی در فایل بکاپ وجود ندارد")
    if "telegram" in body and not isinstance(body["telegram"], dict):
        raise HTTPException(status_code=400, detail="تنظیمات تلگرام در بکاپ نامعتبر است")

    # News and support-card settings are intentionally immutable and ignored during restore.
    async with SUBS_LOCK, LINKS_LOCK, REPRESENTATIVES_LOCK:
        for key, values in incoming.items():
            target = fields[key]
            target.clear()
            target.update(values)
        if "telegram" in body:
            imported_telegram = dict(body["telegram"])
            imported_telegram.pop("token", None)
            for key in ("admin_ids", "enabled"):
                if key in imported_telegram:
                    BOT_SETTINGS[key] = imported_telegram[key]

    await save_state()
    counts = {key: len(values) for key, values in incoming.items()}
    log_activity("restore", "بکاپ با حفظ بخش‌های خارج از فایل بازیابی شد", "ok")
    return {"ok": True, "restored": counts, "news_restored": False, "support_card_restored": False}


# ── Subscriptions ─────────────────────────────────────────────────────────────

@app.get("/portal/{uuid}", response_class=HTMLResponse)
async def subscription_portal(uuid: str, request: Request):
    async with LINKS_LOCK:
        if uuid not in LINKS:
            raise HTTPException(status_code=404, detail="اشتراک یافت نشد")
    # Reuse the same live POMP NET page for an individual config.
    from pages import get_public_page_html
    return HTMLResponse(content=get_public_page_html(uuid))


@app.get("/demo")
async def demo_preview():
    """Entry point for the full application in a separately deployed demo instance.

    Set POMP_DEMO_MODE=1 and DATA_DIR to a dedicated persistent volume on the
    demo Railway service. The same real login, dashboard, APIs and protocol
    handlers are then used, while state remains isolated from production.
    """
    if os.environ.get("POMP_DEMO_MODE", "0").lower() not in {"1", "true", "yes"}:
        raise HTTPException(status_code=404, detail="Demo mode is disabled on this instance")
    return RedirectResponse(url="/login", status_code=307)


@app.get("/sub/{uuid}")
@app.get("/sub/{uuid}/clash")
@app.get("/sub/{uuid}/singbox")
async def subscription_single(uuid: str, request: Request):
    async with LINKS_LOCK:
        link = LINKS.get(uuid)
    if not link or not is_link_allowed(link):
        raise HTTPException(status_code=404, detail="Config not found or inactive")

    # Browsers opening a subscription URL see the branded portal; VPN clients
    # continue receiving the machine-readable Base64 profile.
    accept = request.headers.get("accept", "").lower()
    if "text/html" in accept and not request.url.path.endswith(("/clash", "/singbox")):
        return RedirectResponse(url=f"/portal/{quote(uuid)}", status_code=307)

    host = get_host(request)
    sub_origin = f"https://{host}:443"
    fmt = request.query_params.get("format", "").lower()
    if request.url.path.endswith("/clash") or fmt == "clash":
        yaml_content = generate_clash_meta_yaml([(uuid, link)], host, link.get("label", "POMP NET MOHAMMAD"))
        return Response(content=yaml_content, media_type="text/yaml")
    elif request.url.path.endswith("/singbox") or fmt == "singbox":
        sb_json = generate_singbox_json([(uuid, link)], host)
        return Response(content=json.dumps(sb_json, indent=2), media_type="application/json")

    # Standard Base64
    vless_uri = vless_link_for_link(link, uuid, host)
    b64 = base64.b64encode(vless_uri.encode()).decode()

    used = link.get("used_bytes", 0)
    total = link.get("limit_bytes", 0)
    exp_ts = 0
    if link.get("expires_at"):
        try:
            exp_ts = int(datetime.fromisoformat(link["expires_at"]).timestamp())
        except Exception:
            exp_ts = 0

    headers = {
        "profile-title": quote(link.get("label", "POMP NET MOHAMMAD")),
        "profile-web-page-url": f"{sub_origin}/portal/{quote(uuid)}",
        "support-url": "https://t.me/NovaTunneli",
        "profile-update-interval": "12",
        "Subscription-UserInfo": f"upload={used}; download=0; total={total}; expire={exp_ts}",
        "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
        "Pragma": "no-cache",
    }
    return Response(content=b64, media_type="text/plain", headers=headers)


@app.get("/sub-group/{uuid_key}")
@app.get("/sub-group/{uuid_key}/clash")
@app.get("/sub-group/{uuid_key}/singbox")
async def sub_group_subscription(uuid_key: str, request: Request):
    async with SUBS_LOCK:
        sub = next((s for s in SUBS.values() if s.get("uuid_key") == uuid_key), None)
    if not sub:
        raise HTTPException(status_code=404, detail="Group not found")

    # Browser visitors should reach the POMP NET subscription portal first.
    # The portal's JSON endpoint enforces the subscription password and reveals
    # no configurations until the correct password is supplied.
    if "text/html" in request.headers.get("accept", "").lower() and not request.url.path.endswith(("/clash", "/singbox")):
        return RedirectResponse(url=f"/p/{quote(uuid_key)}", status_code=307)

    if sub.get("password_hash"):
        pw = request.query_params.get("pw", "")
        if not verify_password(pw, sub["password_hash"]):
            raise HTTPException(status_code=403, detail="Password required or incorrect")

    host = get_host(request)
    sub_origin = f"https://{host}:443"
    link_ids = list(sub.get("link_ids", []))[:MAX_SUB_LINKS]
    valid_links = []

    async with LINKS_LOCK:
        for lid in link_ids:
            lk = LINKS.get(lid)
            if lk and is_link_allowed(lk):
                valid_links.append((lid, lk))

    fmt = request.query_params.get("format", "").lower()
    if request.url.path.endswith("/clash") or fmt == "clash":
        yaml_content = generate_clash_meta_yaml(valid_links, host, sub.get("name", "POMP NET MOHAMMAD Group"))
        return Response(content=yaml_content, media_type="text/yaml")
    elif request.url.path.endswith("/singbox") or fmt == "singbox":
        sb_json = generate_singbox_json(valid_links, host)
        return Response(content=json.dumps(sb_json, indent=2), media_type="application/json")

    # Standard Base64
    uris = [vless_link_for_link(lk, lid, host) for lid, lk in valid_links]
    content = base64.b64encode("\n".join(uris).encode()).decode()

    headers = {
        "profile-title": quote(sub.get("name", "POMP NET MOHAMMAD Group")),
        "profile-web-page-url": f"{sub_origin}/p/{quote(uuid_key)}",
        "support-url": "https://t.me/NovaTunneli",
        "profile-update-interval": "12",
        "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
        "Pragma": "no-cache",
    }
    return Response(content=content, media_type="text/plain", headers=headers)


@app.get("/sub-all")
async def subscription_all(request: Request, _=Depends(require_auth)):
    host = get_host(request)
    async with LINKS_LOCK:
        valid_links = [(uid, lk) for uid, lk in LINKS.items() if is_link_allowed(lk)]

    fmt = request.query_params.get("format", "").lower()
    if fmt == "clash":
        return Response(content=generate_clash_meta_yaml(valid_links, host, "POMP NET MOHAMMAD All"), media_type="text/yaml")
    elif fmt == "singbox":
        return Response(content=json.dumps(generate_singbox_json(valid_links, host), indent=2), media_type="application/json")

    lines = [vless_link_for_link(lk, uid, host) for uid, lk in valid_links]
    return Response(content=base64.b64encode("\n".join(lines).encode()).decode(), media_type="text/plain")


# ── Captcha & Auth Endpoints ──────────────────────────────────────────────────
def captcha_image_data_uri(code: str) -> str:
    safe = "".join(ch for ch in code.upper() if ch in "23456789ABCDEFGHJKLMNPQRSTUVWXYZ")[:5]
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="220" height="64" viewBox="0 0 220 64">'
        '<rect width="220" height="64" rx="12" fill="#100B1A"/>'
        '<path d="M8 48L52 9M65 58L112 8M130 58L180 8M170 58L214 16" stroke="#8B35FF" stroke-width="2" opacity=".4"/>'
        '<path d="M8 18Q55 50 110 20T212 42" fill="none" stroke="#B78AFF" stroke-width="2" opacity=".45"/>'
        f'<text x="110" y="43" text-anchor="middle" font-family="monospace" font-size="30" font-weight="800" letter-spacing="8" fill="#FFFFFF">{safe}</text>'
        '</svg>'
    )
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode("ascii")


@app.get("/api/captcha")
async def get_captcha():
    alphabet = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
    cid = secrets.token_urlsafe(16)
    code = "".join(secrets.choice(alphabet) for _ in range(5))
    LOGIN_CAPTCHAS[cid] = (code, time.time() + 300)

    now = time.time()
    for k in list(LOGIN_CAPTCHAS.keys()):
        if LOGIN_CAPTCHAS[k][1] < now:
            LOGIN_CAPTCHAS.pop(k, None)

    return {"captcha_id": cid, "captcha_image": captcha_image_data_uri(code)}


@app.get("/api/auth/status")
async def admin_auth_status():
    return JSONResponse(
        {"setup_required": not ADMIN_SETUP_COMPLETED},
        headers={"Cache-Control": "no-store"},
    )


@app.post("/api/auth/initialize")
async def initialize_admin_credentials(request: Request):
    global ADMIN_SETUP_COMPLETED
    body = await request.json()
    ip = client_ip(request)
    if await login_rate_limited(ip):
        raise HTTPException(status_code=429, detail="تلاش‌های زیاد؛ چند دقیقه دیگر دوباره امتحان کنید")

    async with AUTH_SETUP_LOCK:
        if ADMIN_SETUP_COMPLETED:
            raise HTTPException(status_code=409, detail="راه‌اندازی اولیه قبلاً انجام شده است")
        bootstrap_password = str(body.get("bootstrap_password", ""))
        username = str(body.get("username", "")).strip()
        new_password = str(body.get("new_password", ""))
        if not verify_password(bootstrap_password, AUTH["password_hash"]):
            await record_login_failure(ip)
            raise HTTPException(status_code=401, detail="رمز اولیه نصب نادرست است")
        if len(username) < 3 or len(username) > 64:
            raise HTTPException(status_code=400, detail="نام کاربری باید بین ۳ تا ۶۴ نویسه باشد")
        if len(new_password) < 12:
            raise HTTPException(status_code=400, detail="رمز جدید باید حداقل ۱۲ نویسه باشد")

        previous_username = AUTH["username"]
        previous_password_hash = AUTH["password_hash"]
        AUTH["username"] = username
        AUTH["password_hash"] = hash_password(new_password)
        ADMIN_SETUP_COMPLETED = True
        await save_state()
        try:
            persisted = json.loads(DATA_FILE.read_text(encoding="utf-8"))
            if persisted.get("admin_setup_completed") is not True or persisted.get("username") != username:
                raise RuntimeError("credential state was not persisted")
        except Exception as exc:
            AUTH["username"] = previous_username
            AUTH["password_hash"] = previous_password_hash
            ADMIN_SETUP_COMPLETED = False
            raise HTTPException(status_code=500, detail="ذخیره امن اطلاعات ورود ناموفق بود؛ فضای ذخیره‌سازی پایدار را بررسی کنید") from exc

        try:
            INITIAL_CREDENTIALS_FILE.unlink(missing_ok=True)
        except OSError:
            logger.warning("Could not remove the one-time bootstrap credential file after setup.")
        LOGIN_FAILURES.pop(ip, None)
        log_activity("auth", "رمز دائمی مدیر در راه‌اندازی اولیه ثبت شد", "ok")
        return {"ok": True, "username": username}


@app.post("/api/login")
async def api_login(request: Request):
    if not ADMIN_SETUP_COMPLETED:
        raise HTTPException(status_code=403, detail="ابتدا راه‌اندازی اولیه و ساخت رمز دائمی را انجام دهید")
    body = await request.json()
    ip = client_ip(request)

    captcha_id = str(body.get("captcha_id", "")).strip()
    captcha_code = str(body.get("captcha_code", "")).strip().upper()
    challenge = LOGIN_CAPTCHAS.pop(captcha_id, None)

    if not challenge or challenge[1] < time.time() or not hmac.compare_digest(captcha_code, challenge[0]):
        raise HTTPException(status_code=401, detail="کد امنیتی اشتباه یا منقضی شده است / Invalid or expired captcha")

    if await login_rate_limited(ip):
        raise HTTPException(status_code=429, detail="تعداد تلاش‌های ناموفق بیش از حد مجاز است / Too many attempts")

    username = str(body.get("username", "")).strip()
    username_ok = hmac.compare_digest(username, AUTH["username"]) if username else False

    if not username_ok or not verify_password(str(body.get("password", "")), AUTH["password_hash"]):
        await record_login_failure(ip)
        log_activity("auth", f"تلاش ورود ناموفق از {ip}", "err")
        raise HTTPException(status_code=401, detail="نام کاربری یا رمز عبور اشتباه است / Invalid credentials")

    token = await create_session()
    log_activity("auth", f"ورود موفق مدیر به پنل از {ip}", "ok")
    resp = JSONResponse({"ok": True})
    resp.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=SESSION_TTL,
        httponly=True,
        secure=request.url.scheme == "https",
        samesite="lax",
        path="/",
    )
    return resp


@app.post("/api/logout")
async def api_logout(request: Request):
    await destroy_session(request.cookies.get(SESSION_COOKIE))
    resp = JSONResponse({"ok": True})
    resp.delete_cookie(SESSION_COOKIE, path="/")
    return resp


@app.get("/api/me")
async def api_me(request: Request):
    authenticated = await is_valid_session(request.cookies.get(SESSION_COOKIE))
    return {
        "authenticated": authenticated,
        "username": AUTH["username"] if authenticated else None,
        "app_name": APP_NAME,
        "version": APP_VERSION,
    }


@app.post("/api/change-credentials")
async def change_credentials(request: Request, token=Depends(require_auth)):
    body = await request.json()
    if not verify_password(str(body.get("current_password", "")), AUTH["password_hash"]):
        raise HTTPException(status_code=400, detail="رمز عبور فعلی نادرست است")

    username = str(body.get("username", "")).strip()
    new_password = str(body.get("new_password", ""))

    if len(username) < 3 or len(username) > 64:
        raise HTTPException(status_code=400, detail="نام کاربری باید بین ۳ تا ۶۴ کاراکتر باشد")
    if new_password and len(new_password) < 12:
        raise HTTPException(status_code=400, detail="رمز جدید باید حداقل ۱۲ کاراکتر باشد")

    AUTH["username"] = username
    if new_password:
        AUTH["password_hash"] = hash_password(new_password)

    async with SESSIONS_LOCK:
        SESSIONS.clear()
        SESSIONS[token] = time.time() + SESSION_TTL

    await save_state()
    log_activity("auth", "مشخصات ورود مدیر با موفقیت تغییر یافت", "ok")
    return {"ok": True, "username": username}


# ── Telegram Settings Endpoints ───────────────────────────────────────────────
@app.get("/api/telegram/status")
async def telegram_status(_=Depends(require_auth)):
    try:
        from telegram_bot import get_bot_status
        runtime = get_bot_status()
    except Exception:
        runtime = {"running": False, "polling": False, "admins_count": 0}
    return {
        **runtime,
        "configured": bool(BOT_SETTINGS.get("token")),
        "enabled": bool(BOT_SETTINGS.get("token")),
        "admin_ids": BOT_SETTINGS.get("admin_ids", ""),
    }


@app.post("/api/telegram/settings")
async def telegram_settings(request: Request, _=Depends(require_auth)):
    body = await request.json()
    token_input = str(body.get("token", "")).strip()
    requested_enabled = bool(body.get("enabled", True))
    token = (token_input or str(BOT_SETTINGS.get("token", "")).strip()) if requested_enabled else ""
    admin_ids = str(body.get("admin_ids", "")).strip()
    if requested_enabled and not token:
        raise HTTPException(status_code=400, detail="برای فعال‌کردن ربات، ابتدا توکن آن را وارد کنید")
    if len(admin_ids) > 1000 or any(not part.isdigit() for part in admin_ids.replace(" ", "").split(",") if part):
        raise HTTPException(status_code=400, detail="شناسه مدیران تلگرام باید فقط شامل عدد و جداشده با ویرگول باشد")

    if token:
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(8.0, connect=4.0)) as client:
                response = await client.get(f"https://api.telegram.org/bot{token}/getMe")
                payload = response.json()
            if not response.is_success or not payload.get("ok"):
                raise HTTPException(status_code=400, detail="توکن ربات تلگرام توسط API تلگرام تأیید نشد")
        except HTTPException:
            raise
        except Exception as exc:
            logger.warning("Telegram token validation could not reach Telegram API: %s", type(exc).__name__)
            raise HTTPException(status_code=502, detail="ارتباط با API تلگرام برقرار نشد؛ توکن ذخیره نشد")

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if token:
        tmp_token = TELEGRAM_TOKEN_FILE.with_suffix(".tmp")
        tmp_token.write_text(token, encoding="utf-8")
        os.chmod(tmp_token, 0o600)
        tmp_token.replace(TELEGRAM_TOKEN_FILE)
    else:
        TELEGRAM_TOKEN_FILE.unlink(missing_ok=True)

    BOT_SETTINGS["token"] = token
    BOT_SETTINGS["admin_ids"] = admin_ids
    BOT_SETTINGS["enabled"] = bool(token)
    await save_state()

    try:
        from telegram_bot import configure_bot
        await configure_bot(token, admin_ids)
    except Exception as exc:
        logger.warning("Telegram bot runtime configuration failed: %s", type(exc).__name__)
        raise HTTPException(status_code=502, detail="تنظیمات ذخیره شد اما اجرای ربات موفق نبود؛ وضعیت ربات را بررسی کنید")

    log_activity("telegram", "تنظیمات ربات تلگرام به‌روزرسانی شد", "ok")
    return {"ok": True, "configured": bool(token)}


# ── Stats, Activity, Connections ──────────────────────────────────────────────
@app.get("/stats")
async def get_stats(_=Depends(require_auth)):
    async with LINKS_LOCK:
        total_links = len(LINKS)
        active_links = sum(1 for l in LINKS.values() if l.get("active", True) and not is_link_expired(l))
        total_traffic = sum(l.get("used_bytes", 0) for l in LINKS.values())
        protocol_counts = {}
        for link in LINKS.values():
            protocol = str(link.get("protocol", DEFAULT_PROTOCOL))
            protocol_counts[protocol] = protocol_counts.get(protocol, 0) + 1
    async with SUBS_LOCK:
        subs_count = len(SUBS)

    server_total_bytes = max(stats["total_bytes"], total_traffic)
    total_traffic_mb = round(server_total_bytes / (1024 * 1024), 2)

    return {
        "uptime": uptime(),
        "total_bytes": server_total_bytes,
        "total_traffic_mb": total_traffic_mb,
        "total_requests": stats["total_requests"],
        "total_errors": stats["total_errors"],
        "active_connections": len(connections),
        "total_links": total_links,
        "links_count": total_links,
        "active_links": active_links,
        "protocol_counts": protocol_counts,
        "subs_count": subs_count,
        "hourly": dict(hourly_traffic),
        "hourly_traffic": dict(hourly_traffic),
        "recent_errors": list(error_logs)[-10:],
    }


@app.get("/api/activity")
async def get_activity(_=Depends(require_auth)):
    return {"logs": list(reversed(activity_logs))}


@app.get("/api/connections")
async def get_connections(_=Depends(require_auth)):
    items = []
    async with LINKS_LOCK:
        for cid, c in connections.items():
            link = LINKS.get(c.get("uuid", ""))
            bytes_val = c.get("bytes", 0)
            items.append({
                "conn_id": cid,
                "uuid": c.get("uuid"),
                "label": link.get("label", "Unknown") if link else "Unknown",
                "ip": c.get("ip", "127.0.0.1"),
                "transport": c.get("transport", "vless-ws"),
                "connected_at": c.get("connected_at", datetime.now().isoformat()),
                "bytes": bytes_val,
                "bytes_fmt": fmt_bytes(bytes_val),
            })
    return {
        "count": len(items),
        "connections": items,
    }


# ── Links Management Endpoints ────────────────────────────────────────────────
async def make_link(
    label: str,
    limit_value: float = 0,
    limit_unit: str = "GB",
    expires_days: float = 0,
    note: str = "",
    sub_id: str | None = None,
    protocol: str = DEFAULT_PROTOCOL,
    fingerprint: str | None = None,
    alpn: str | None = None,
    port: int | None = None,
    ip_limit: int = 0,
    speed_limit_value: float = 0,
    speed_limit_unit: str = "Mbps",
    clean_ip: str = "",
    limit_bytes: int | None = None,
    expires_at: str | None = None,
    speed_limit_bytes: int | None = None,
    owner_rep_id: str | None = None,
) -> tuple[str, dict]:
    uid = generate_uuid()
    if limit_bytes is not None:
        final_limit_bytes = max(0, int(limit_bytes))
    else:
        final_limit_bytes = parse_size_to_bytes(limit_value, limit_unit) if limit_value > 0 else 0

    if expires_at is not None:
        final_expires_at = expires_at
    else:
        final_expires_at = (now_ir() + timedelta(days=expires_days)).isoformat() if expires_days > 0 else None

    if speed_limit_bytes is not None:
        final_speed_bytes = max(0, int(speed_limit_bytes))
    else:
        final_speed_bytes = parse_speed_to_bytes(speed_limit_value, speed_limit_unit) if speed_limit_value > 0 else 0

    proto = str(protocol or DEFAULT_PROTOCOL).strip().lower()
    if proto not in PROTOCOLS:
        raise HTTPException(status_code=400, detail="پروتکل انتخاب‌شده در این نسخه پیاده‌سازی نشده است")
    if proto in {"hysteria2", "tuic"}:
        if final_limit_bytes > 0:
            raise HTTPException(status_code=400, detail="محدودیت حجمی برای Hysteria2/TUIC تا اتصال آمار sing-box به سهمیه پنل پشتیبانی نمی‌شود؛ فعلاً پلن نامحدود انتخاب کنید.")
        cert = Path(os.environ.get("SINGBOX_CERT_FILE", str(DATA_DIR / "tls" / "fullchain.pem")))
        key = Path(os.environ.get("SINGBOX_KEY_FILE", str(DATA_DIR / "tls" / "privkey.pem")))
        if not (cert.is_file() and key.is_file()):
            raise HTTPException(status_code=503, detail=f"{proto} نیازمند گواهی TLS واقعی است؛ فایل‌های SINGBOX_CERT_FILE و SINGBOX_KEY_FILE را روی Volume سرور نصب کنید.")
    if proto == "vless-reality" and not all(os.environ.get(k, "").strip() for k in ("REALITY_PRIVATE_KEY", "REALITY_PUBLIC_KEY", "REALITY_SERVER_NAME", "REALITY_SHORT_ID")):
        raise HTTPException(status_code=503, detail="VLESS REALITY هنوز آماده نیست؛ کلید خصوصی/عمومی، Server Name و Short ID باید در Environment تنظیم شوند.")
    final_port = int(port or DEFAULT_PORT)
    if proto == "vless-reality" and (port is None or final_port == DEFAULT_PORT):
        final_port = int(os.environ.get("REALITY_PUBLIC_PORT", "8443"))
    if not 1 <= final_port <= 65535:
        raise HTTPException(status_code=400, detail="پورت باید بین ۱ تا ۶۵۵۳۵ باشد")
    fp = (fingerprint or DEFAULT_FINGERPRINT).strip()
    if fp not in FINGERPRINTS:
        fp = DEFAULT_FINGERPRINT

    link_data = {
        "label": (lambda value: value if value.casefold().startswith("pomp net mohammad") else f"👑 POMP NET MOHAMMAD • {value}")((label or generate_config_label()).strip()),
        "active": True,
        "created_at": datetime.now().isoformat(),
        "used_bytes": 0,
        "limit_bytes": final_limit_bytes,
        "expires_at": final_expires_at,
        "note": note,
        "sub_id": sub_id,
        "protocol": proto,
        "fingerprint": fp,
        "alpn": (alpn or "").strip(),
        "port": final_port,
        "ip_limit": max(0, int(ip_limit or 0)),
        "speed_limit_bytes": final_speed_bytes,
        "clean_ip": (clean_ip or "").strip(),
        "owner_rep_id": owner_rep_id,
    }

    # Keep group membership and each link's sub_id in sync. Lock order is
    # SUBS -> LINKS everywhere to avoid deadlocks with group editing endpoints.
    if sub_id:
        async with SUBS_LOCK:
            sub = SUBS.get(sub_id)
            if sub is None:
                raise HTTPException(status_code=400, detail="گروه اشتراک انتخاب‌شده وجود ندارد")
            if owner_rep_id and sub.get("owner_rep_id") != owner_rep_id:
                raise HTTPException(status_code=403, detail="گروه اشتراک متعلق به نماینده دیگری است")
            if owner_rep_id is None and sub.get("owner_rep_id"):
                owner_rep_id = sub.get("owner_rep_id")
                link_data["owner_rep_id"] = owner_rep_id
            async with LINKS_LOCK:
                group_link_ids = sub.setdefault("link_ids", [])
                if uid not in group_link_ids and len(group_link_ids) >= MAX_SUB_LINKS:
                    raise HTTPException(status_code=400, detail="هر گروه اشتراک حداکثر ۵۰۰ کانفیگ می‌پذیرد")
                LINKS[uid] = link_data
                if uid not in group_link_ids:
                    group_link_ids.append(uid)
    else:
        async with LINKS_LOCK:
            LINKS[uid] = link_data

    await save_state()
    try:
        from xray_core import sync_xray
        await asyncio.to_thread(sync_xray, LINKS)
        await _ensure_xray_usage_task()
    except Exception as exc:
        logger.exception("Xray Core sync after create failed: %s", exc)
    log_activity("create", f"کانفیگ «{link_data['label']}» ({proto}) ساخته شد", "ok")
    return uid, link_data


async def reset_link_usage_helper(uid: str):
    async with LINKS_LOCK:
        link = LINKS.get(uid)
        if not link:
            return None
        link["used_bytes"] = 0
    await save_state()
    try:
        from xray_core import sync_xray
        await asyncio.to_thread(sync_xray, LINKS)
        await _ensure_xray_usage_task()
    except Exception as exc:
        logger.exception("Xray Core sync after usage reset failed: %s", exc)
    log_activity("reset", f"مصرف کانفیگ «{link.get('label', uid[:8])}» صفر شد", "info")
    return link


async def renew_link_helper(uid: str, days: float = 30, reset_usage: bool = False):
    async with LINKS_LOCK:
        link = LINKS.get(uid)
        if not link:
            return None
        link["active"] = True
        cur_exp = link.get("expires_at")
        base_dt = now_ir()
        if cur_exp:
            try:
                dt = datetime.fromisoformat(cur_exp)
                if dt > base_dt:
                    base_dt = dt
            except Exception:
                pass
        link["expires_at"] = (base_dt + timedelta(days=days)).isoformat()
        if reset_usage:
            link["used_bytes"] = 0
    await save_state()
    try:
        from xray_core import sync_xray
        await asyncio.to_thread(sync_xray, LINKS)
        await _ensure_xray_usage_task()
    except Exception as exc:
        logger.exception("Xray Core sync after renewal failed: %s", exc)
    log_activity("renew", f"کانفیگ «{link.get('label', uid[:8])}» برای {int(days)} روز تمدید شد", "ok")
    return link


@app.post("/api/links")
async def create_link(request: Request, _=Depends(require_auth)):
    body = await request.json()
    uid, link_data = await make_link(
        label=str(body.get("label", "")).strip() or generate_config_label(),
        limit_value=float(body.get("limit_value", 0) or 0),
        limit_unit=str(body.get("limit_unit", "GB")),
        expires_days=float(body.get("expires_days", 0) or 0),
        note=str(body.get("note", "")).strip(),
        sub_id=body.get("sub_id") or None,
        protocol=str(body.get("protocol", DEFAULT_PROTOCOL)),
        fingerprint=body.get("fingerprint"),
        alpn=body.get("alpn"),
        port=int(body.get("port", DEFAULT_PORT) or DEFAULT_PORT),
        ip_limit=int(body.get("ip_limit", 0) or 0),
        speed_limit_value=float(body.get("speed_limit_value", 0) or 0),
        speed_limit_unit=str(body.get("speed_limit_unit", "Mbps")),
        clean_ip=str(body.get("clean_ip", "")).strip(),
    )
    host = get_host(request)
    return {
        "uuid": uid,
        "link": link_data,
        "vless_link": vless_link_for_link(link_data, uid, host),
        "sub_url": f"https://{host}/sub/{uid}",
        "clash_url": f"https://{host}/sub/{uid}/clash",
        "singbox_url": f"https://{host}/sub/{uid}/singbox",
    }


@app.get("/api/links")
async def list_links(request: Request, _=Depends(require_auth)):
    host = get_host(request)
    result = []
    async with LINKS_LOCK:
        for uid, lk in LINKS.items():
            item = dict(lk)
            item["uuid"] = uid
            item["expired"] = is_link_expired(lk)
            item["connected_ips"] = len(unique_ips_for_uuid(uid))
            item["vless_link"] = vless_link_for_link(lk, uid, host)
            item["sub_url"] = f"https://{host}/sub/{uid}"
            item["clash_url"] = f"https://{host}/sub/{uid}/clash"
            item["singbox_url"] = f"https://{host}/sub/{uid}/singbox"
            result.append(item)
    return {"links": result}


@app.patch("/api/links/{uid}")
async def update_link(uid: str, request: Request, _=Depends(require_auth)):
    body = await request.json()
    async with LINKS_LOCK:
        link = LINKS.get(uid)
        if not link:
            raise HTTPException(status_code=404, detail="کانفیگ یافت نشد")

        if "label" in body:
            link["label"] = str(body["label"]).strip()
        if "active" in body:
            link["active"] = bool(body["active"])
        if "note" in body:
            link["note"] = str(body["note"]).strip()
        if "clean_ip" in body:
            link["clean_ip"] = str(body["clean_ip"]).strip()
        if "reset_usage" in body and body["reset_usage"]:
            link["used_bytes"] = 0
        if "limit_value" in body:
            val = float(body["limit_value"] or 0)
            unit = body.get("limit_unit", "GB")
            link["limit_bytes"] = parse_size_to_bytes(val, unit) if val > 0 else 0
        if "expires_days" in body:
            days = float(body["expires_days"] or 0)
            link["expires_at"] = (now_ir() + timedelta(days=days)).isoformat() if days > 0 else None
        if "protocol" in body:
            proto = str(body["protocol"]).strip().lower()
            if proto not in PROTOCOLS:
                raise HTTPException(status_code=400, detail="پروتکل انتخاب‌شده در این نسخه پیاده‌سازی نشده است")
            if proto == "vless-reality" and not all(os.environ.get(k, "").strip() for k in ("REALITY_PRIVATE_KEY", "REALITY_PUBLIC_KEY", "REALITY_SERVER_NAME", "REALITY_SHORT_ID")):
                raise HTTPException(status_code=503, detail="VLESS REALITY هنوز پیکربندی نشده است.")
            link["protocol"] = proto
            if proto == "vless-reality" and link.get("port", DEFAULT_PORT) == DEFAULT_PORT:
                link["port"] = int(os.environ.get("REALITY_PUBLIC_PORT", "8443"))
        if "fingerprint" in body:
            fp = str(body["fingerprint"]).strip()
            if fp in FINGERPRINTS:
                link["fingerprint"] = fp
        if "alpn" in body:
            link["alpn"] = str(body["alpn"]).strip()
        if "port" in body:
            new_port = int(body["port"] or DEFAULT_PORT)
            if not 1 <= new_port <= 65535:
                raise HTTPException(status_code=400, detail="پورت باید بین ۱ تا ۶۵۵۳۵ باشد")
            link["port"] = new_port
        if "ip_limit" in body:
            link["ip_limit"] = max(0, int(body["ip_limit"] or 0))
        if "speed_limit_value" in body:
            sval = float(body["speed_limit_value"] or 0)
            sunit = body.get("speed_limit_unit", "Mbps")
            link["speed_limit_bytes"] = parse_speed_to_bytes(sval, sunit) if sval > 0 else 0
            from speed_limit import reset_bucket
            reset_bucket(uid)

    await save_state()
    try:
        from xray_core import sync_xray
        await asyncio.to_thread(sync_xray, LINKS)
        await _ensure_xray_usage_task()
    except Exception as exc:
        logger.exception("Xray Core sync after update failed: %s", exc)
    log_activity("update", f"کانفیگ «{link.get('label', uid[:8])}» ویرایش شد", "info")
    return {"ok": True, "link": link}


@app.post("/api/links/{uid}/renew")
async def renew_link(uid: str, request: Request, _=Depends(require_auth)):
    body = await request.json() if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() == "application/json" else {}
    add_days = float(body.get("days", 30) or 30)
    reset_usage = bool(body.get("reset_usage", True))
    link = await renew_link_helper(uid, days=add_days, reset_usage=reset_usage)
    if not link:
        raise HTTPException(status_code=404, detail="کانفیگ یافت نشد")
    return {"ok": True, "expires_at": link["expires_at"], "used_bytes": link["used_bytes"]}


@app.post("/api/links/{uid}/reset")
async def reset_link_usage(uid: str, _=Depends(require_auth)):
    link = await reset_link_usage_helper(uid)
    if not link:
        raise HTTPException(status_code=404, detail="کانفیگ یافت نشد")
    return {"ok": True}


@app.delete("/api/links/{uid}")
async def delete_link(uid: str, _=Depends(require_auth)):
    label = await remove_link(uid)
    if not label:
        raise HTTPException(status_code=404, detail="کانفیگ یافت نشد")
    return {"ok": True}


@app.get("/api/links/export")
async def export_links(request: Request, _=Depends(require_auth)):
    host = get_host(request)
    links_out = []
    async with LINKS_LOCK:
        for uid, lk in LINKS.items():
            if lk.get("active", True) and not is_link_expired(lk):
                links_out.append(vless_link_for_link(lk, uid, host))
    return {"count": len(links_out), "links": links_out}


# ── Sub-Groups Endpoints ──────────────────────────────────────────────────────
@app.post("/api/subs")
async def create_sub(request: Request, _=Depends(require_auth)):
    body = await request.json()
    name = (body.get("name") or "گروه جدید POMP NET MOHAMMAD").strip()[:60]
    desc = (body.get("desc") or "").strip()[:200]
    password = (body.get("password") or "").strip()
    sub_id, sub = await create_sub_group(name=name, desc=desc, password=password)
    return {"ok": True, "sub_id": sub_id, "uuid_key": sub["uuid_key"]}


@app.get("/api/subs")
async def list_subs(request: Request, _=Depends(require_auth)):
    host = get_host(request)
    result = []
    async with SUBS_LOCK:
        for sid, sub in SUBS.items():
            item = dict(sub)
            item["sub_id"] = sid
            item["has_password"] = bool(sub.get("password_hash"))
            item["public_url"] = f"https://{host}/p/{sub.get('uuid_key')}"
            item["sub_url"] = f"https://{host}/sub-group/{sub.get('uuid_key')}"
            item["clash_url"] = f"https://{host}/sub-group/{sub.get('uuid_key')}/clash"
            item["singbox_url"] = f"https://{host}/sub-group/{sub.get('uuid_key')}/singbox"
            link_ids = list(sub.get("link_ids", []))[:MAX_SUB_LINKS]
            async with LINKS_LOCK:
                group_links = [LINKS[lid] for lid in link_ids if lid in LINKS]
            item["links_count"] = len(group_links)
            item["active_count"] = sum(1 for lk in group_links if is_link_allowed(lk))
            item["total_used_fmt"] = fmt_bytes(sum(int(lk.get("used_bytes", 0) or 0) for lk in group_links))
            item.pop("password_hash", None)
            result.append(item)
    return {"subs": result}


@app.patch("/api/subs/{sub_id}")
async def patch_sub(sub_id: str, request: Request, _=Depends(require_auth)):
    body = await request.json()
    async with SUBS_LOCK:
        sub = SUBS.get(sub_id)
        if not sub:
            raise HTTPException(status_code=404, detail="گروه ساب یافت نشد")
        if "name" in body:
            sub["name"] = str(body["name"]).strip()[:60]
        if "desc" in body:
            sub["desc"] = str(body["desc"]).strip()[:200]
        if "link_ids" in body and isinstance(body["link_ids"], list):
            requested = list(dict.fromkeys(str(x) for x in body["link_ids"]))
            if len(requested) > MAX_SUB_LINKS:
                raise HTTPException(status_code=400, detail="هر گروه حداکثر می‌تواند ۵۰۰ کانفیگ داشته باشد")
            async with LINKS_LOCK:
                missing = [x for x in requested if x not in LINKS]
                if missing:
                    raise HTTPException(status_code=400, detail="یک یا چند کانفیگ یافت نشد")
                old_ids = set(sub.get("link_ids", []))
                new_ids = set(requested)
                for lid in old_ids - new_ids:
                    if lid in LINKS and LINKS[lid].get("sub_id") == sub_id:
                        LINKS[lid]["sub_id"] = None
                for lid in new_ids:
                    if LINKS[lid].get("sub_id") and LINKS[lid].get("sub_id") != sub_id:
                        old_sid = LINKS[lid]["sub_id"]
                        if old_sid in SUBS:
                            SUBS[old_sid]["link_ids"] = [x for x in SUBS[old_sid].get("link_ids", []) if x != lid]
                    LINKS[lid]["sub_id"] = sub_id
            sub["link_ids"] = requested
    await save_state()
    log_activity("sub", f"گروه اشتراک «{sub.get('name')}» ویرایش شد", "ok")
    safe_sub = dict(sub)
    safe_sub.pop("password_hash", None)
    return {"ok": True, "sub": safe_sub}


@app.delete("/api/subs/{sub_id}")
async def delete_sub(sub_id: str, _=Depends(require_auth)):
    ok = await remove_sub_group(sub_id)
    if not ok:
        raise HTTPException(status_code=404, detail="گروه یافت نشد")
    return {"ok": True}


@app.post("/api/subs/{sub_id}/links")
async def assign_link_to_sub(sub_id: str, request: Request, _=Depends(require_auth)):
    body = await request.json()
    link_id = body.get("link_id")
    action = body.get("action", "add")

    if action not in {"add", "remove"}:
        raise HTTPException(status_code=400, detail="عملیات باید add یا remove باشد")
    async with SUBS_LOCK:
        sub = SUBS.get(sub_id)
        if not sub:
            raise HTTPException(status_code=404, detail="گروه یافت نشد")
        if not isinstance(link_id, str):
            raise HTTPException(status_code=400, detail="شناسه کانفیگ نامعتبر است")
        async with LINKS_LOCK:
            link = LINKS.get(link_id)
            if link is None:
                raise HTTPException(status_code=404, detail="کانفیگ یافت نشد")
            lids = sub.setdefault("link_ids", [])
            if action == "add":
                if link_id not in lids and len(lids) >= MAX_SUB_LINKS:
                    raise HTTPException(status_code=400, detail="ظرفیت گروه تکمیل است؛ حداکثر ۵۰۰ کانفیگ مجاز است")
                old_sub_id = link.get("sub_id")
                if old_sub_id and old_sub_id != sub_id and old_sub_id in SUBS:
                    old_sub = SUBS[old_sub_id]
                    old_sub["link_ids"] = [x for x in old_sub.get("link_ids", []) if x != link_id]
                if link_id not in lids:
                    lids.append(link_id)
                link["sub_id"] = sub_id
            else:
                if link_id in lids:
                    lids.remove(link_id)
                if link.get("sub_id") == sub_id:
                    link["sub_id"] = None

    await save_state()
    return {"ok": True}


# ── Subscriber Public Page (/p/{uuid_key}) ────────────────────────────────────
@app.get("/p/{uuid_key}", response_class=HTMLResponse)
async def public_sub_page(uuid_key: str, request: Request):
    from pages import get_public_page_html
    return HTMLResponse(content=get_public_page_html(uuid_key))


@app.get("/api/public/sub/{uuid_key}")
async def public_sub_data(uuid_key: str, request: Request):
    pw = request.query_params.get("p", request.query_params.get("pw", ""))
    async with SUBS_LOCK:
        sub = next((item for item in SUBS.values() if item.get("uuid_key") == uuid_key), None)

    single_link = None
    if not sub:
        async with LINKS_LOCK:
            single_link = LINKS.get(uuid_key)
        if not single_link:
            raise HTTPException(status_code=404, detail="اشتراک یافت نشد")
    elif sub.get("password_hash"):
        if not pw or not verify_password(pw, sub["password_hash"]):
            return {"locked": True, "name": sub.get("name")}

    host = get_host(request)
    sub_origin = f"https://{host}:443"
    if sub:
        link_ids = list(sub.get("link_ids", []))[:MAX_SUB_LINKS]
        display_name = sub.get("name") or "POMP NET MOHAMMAD"
        description = sub.get("desc") or ""
        is_single = False
        sub_url = f"{sub_origin}/sub-group/{uuid_key}"
        clash_url = f"{sub_origin}/sub-group/{uuid_key}/clash"
        singbox_url = f"{sub_origin}/sub-group/{uuid_key}/singbox"
    else:
        link_ids = [uuid_key]
        display_name = single_link.get("label") or "POMP NET MOHAMMAD"
        description = "اشتراک اختصاصی POMP NET MOHAMMAD"
        is_single = True
        sub_url = f"{sub_origin}/sub/{quote(uuid_key)}"
        clash_url = f"{sub_origin}/sub/{quote(uuid_key)}/clash"
        singbox_url = f"{sub_origin}/sub/{quote(uuid_key)}/singbox"

    links_out = []
    tot_used = 0
    tot_limit = 0
    async with LINKS_LOCK:
        selected_links = [(lid, LINKS.get(lid)) for lid in link_ids]
        for lid, lk in selected_links:
            if not lk:
                continue
            used = int(lk.get("used_bytes", 0) or 0)
            limit = int(lk.get("limit_bytes", 0) or 0)
            allowed = is_link_allowed(lk)
            tot_used += used
            tot_limit += limit
            links_out.append({
                "label": lk.get("label") or "POMP NET CONFIG",
                "protocol": lk.get("protocol", "vless-ws"),
                "vless_link": vless_link_for_link(lk, lid, host) if allowed else "",
                "sub_url": f"{sub_origin}/sub/{quote(lid)}",
                "active": allowed,
                "expired": is_link_expired(lk),
                "used_bytes": used,
                "limit_bytes": limit,
                "used_fmt": fmt_bytes(used),
                "connections": sum(1 for c in connections.values() if c.get("uuid") == lid),
            })

    return {
        "locked": False,
        "is_single": is_single,
        "name": display_name,
        "desc": description,
        "links": links_out,
        "total_used": tot_used,
        "total_limit": tot_limit,
        "total_used_fmt": fmt_bytes(tot_used),
        "active_connections": sum(1 for c in connections.values() if c.get("uuid") in set(link_ids)),
        "sub_url": sub_url,
        "clash_url": clash_url,
        "singbox_url": singbox_url,
    }


# ── Independent representative web portal ───────────────────────────────────
@app.get("/representative/login", response_class=HTMLResponse)
async def representative_login_page(request: Request):
    token = request.cookies.get(REP_SESSION_COOKIE)
    async with REP_SESSIONS_LOCK:
        session = REP_SESSIONS.get(token or "")
        if session and session[1] >= time.time(): return RedirectResponse("/representative")
    page = """<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>ورود نمایندگان POMP NET</title><style>*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;background:#050509;color:#fff;font-family:Tahoma,Arial;padding:20px}.card{width:min(440px,100%);padding:30px;border:1px solid #7134bd;border-radius:24px;background:linear-gradient(145deg,#171021,#09070d);box-shadow:0 20px 70px #000}h1{color:#bd8cff}p{color:#c6b7d8;line-height:2}input,button{width:100%;padding:15px;margin-top:12px;border-radius:12px;border:1px solid #55406d;background:#100b19;color:white}button{background:#7628d8;font-weight:bold;cursor:pointer}#err{color:#ff7777}</style><main class="card"><small>POMP NET MOHAMMAD</small><h1>ورود اختصاصی نمایندگان</h1><p>دسترسی امن همکاران تأییدشده شبکه POMP NET.</p><form id="f"><input id="u" autocomplete="username" placeholder="نام کاربری" required><input id="p" type="password" autocomplete="current-password" placeholder="رمز عبور" required><button>ورود به پنل نمایندگی</button></form><div id="err"></div></main><script>document.getElementById("f").onsubmit=async e=>{e.preventDefault();const r=await fetch("/api/representative/login",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({username:document.getElementById("u").value,password:document.getElementById("p").value})});const d=await r.json();if(r.ok)location.href="/representative";else document.getElementById("err").textContent=d.detail||"ورود ناموفق بود"};</script></html>"""
    return HTMLResponse(page)

@app.get("/representative", response_class=HTMLResponse)
async def representative_portal(request: Request):
    token = request.cookies.get(REP_SESSION_COOKIE)
    async with REP_SESSIONS_LOCK:
        session = REP_SESSIONS.get(token or "")
        valid = bool(session and session[1] >= time.time())
    if not valid: return RedirectResponse("/representative/login")
    page = """<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>پنل نمایندگی POMP NET MOHAMMAD</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#050509;color:#fff;font-family:Vazirmatn,Tahoma,Arial;padding:18px;background-image:radial-gradient(ellipse at 15% 0%,rgba(139,53,255,.2),transparent 45%)}
.wrap{max-width:1000px;margin:auto}.brand{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:20px}
.brand b{color:#c6a4ff;letter-spacing:.4px}.card{padding:20px;margin:14px 0;border:1px solid rgba(139,53,255,.38);border-radius:20px;background:linear-gradient(145deg,rgba(24,16,36,.94),rgba(8,7,13,.96));box-shadow:0 18px 55px #0008}
h1,h2{color:#c6a4ff;margin:8px 0 14px}p{line-height:2;color:#d2c5e1}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px}
input,select,button{width:100%;padding:12px;margin-top:8px;border-radius:12px;border:1px solid #55406d;background:#100b19;color:white;font:inherit}
button{background:#7628d8;font-weight:700;cursor:pointer}button:disabled{opacity:.5;cursor:not-allowed}
.row{display:flex;gap:8px;align-items:center;flex-wrap:wrap}.row button{width:auto}.muted{color:#b7a9c8;font-size:13px}.item{padding:14px;margin:10px 0;border:1px solid #39264e;border-radius:14px;background:#0d0914}.item strong{color:#d8c4ff}.danger{background:#7f1d35}.ok{color:#86efac}.hidden,[hidden]{display:none!important}.metric{font-size:22px;font-weight:800;color:#d8c4ff}
@media(max-width:600px){body{padding:10px}.card{padding:14px;border-radius:16px}.row button{flex:1}}
</style>
<main class="wrap">
<header class="brand"><div><b>POMP NET MOHAMMAD</b><h1>پنل اختصاصی نمایندگی</h1><div class="muted">هر نماینده فقط به داده‌ها و کانفیگ‌های متعلق به حساب خودش دسترسی دارد.</div></div><button id="logout" style="max-width:130px">خروج امن</button></header>
<section class="card" id="profile">در حال دریافت اطلاعات حساب...</section>
<section class="card"><h2>امنیت حساب نمایندگی</h2><p class="muted">رمز اختصاصی خود را تغییر دهید؛ حداقل ۱۲ نویسه لازم است.</p><form id="rep-password-form" class="grid"><label>رمز فعلی<input id="rep-current-password" type="password" autocomplete="current-password" required></label><label>رمز جدید<input id="rep-new-password" type="password" autocomplete="new-password" minlength="12" required></label><label>تکرار رمز جدید<input id="rep-confirm-password" type="password" autocomplete="new-password" minlength="12" required></label><button type="submit">تغییر رمز عبور</button></form></section>
<section class="card" id="rep-configs" hidden><h2>مدیریت کانفیگ‌های اختصاصی</h2><form id="rep-config-form" class="grid">
<label>نام کانفیگ<input id="rep-link-label" maxlength="80" placeholder="نام کانفیگ"></label>
<label>پروتکل<select id="rep-link-protocol"><option value="vless-ws">VLESS · WebSocket</option><option value="trojan-ws">Trojan · WebSocket</option><option value="xhttp-packet-up">VLESS · XHTTP packet-up</option><option value="xhttp-stream-up">VLESS · XHTTP stream-up</option></select></label>
<label>حجم (GB؛ صفر = نامحدود)<input id="rep-link-volume" type="number" min="0" step="0.1" value="0"></label>
<label>اعتبار (روز؛ صفر = بدون انقضا)<input id="rep-link-days" type="number" min="0" step="1" value="30"></label>
<label>گروه اشتراک<select id="rep-link-sub"><option value="">بدون گروه</option></select></label>
<button type="submit">ساخت کانفیگ واقعی</button></form><div id="rep-links" class="muted">در حال دریافت کانفیگ‌ها...</div></section>
<section class="card" id="rep-subscriptions" hidden><h2>گروه‌های اشتراک</h2><form id="rep-sub-form" class="grid"><label>نام گروه<input id="rep-sub-name" required maxlength="60" placeholder="نام گروه"></label><label>توضیحات<input id="rep-sub-desc" maxlength="200" placeholder="توضیحات اختیاری"></label><label>رمز اشتراک (اختیاری)<input id="rep-sub-password" type="password" maxlength="100" placeholder="رمز اختصاصی"></label><button type="submit">ساخت گروه اشتراک</button></form><div id="rep-subs" class="muted">در حال دریافت گروه‌ها...</div></section>
<section class="card" id="rep-reports" hidden><h2>گزارش عملکرد نماینده</h2><div id="rep-report-grid" class="grid">در حال دریافت گزارش...</div><p class="muted">مصرف و اتصال‌ها فقط از کانفیگ‌های همین حساب محاسبه می‌شوند.</p></section>
<section class="card" id="news-section" hidden><h2>اخبار و اطلاعیه‌ها</h2><div id="news">در حال دریافت اخبار...</div></section>
<section class="card" id="support-section" hidden><h2>پشتیبانی همکاران</h2><p>برای هماهنگی و راهنمایی، از مسیر پشتیبانی رسمی POMP NET MOHAMMAD استفاده کنید.</p><a href="https://t.me/NovaTunneli" target="_blank" rel="noopener noreferrer" style="color:#c6a4ff">@NovaTunneli</a></section>
</main>
<script>
const $=id=>document.getElementById(id);
const esc=v=>String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
async function api(url,options={}){const r=await fetch(url,{credentials:"same-origin",...options});let d={};try{d=await r.json()}catch{}if(!r.ok)throw new Error(d.detail||"درخواست ناموفق بود");return d}
let repLinks=[],repSubs=[];
async function loadRepSubs(){
 const d=await api("/api/representative/subs");repSubs=d.subs||[];
 $("rep-subs").innerHTML=repSubs.map(x=>'<div class="item"><strong>'+esc(x.name)+'</strong><p>'+esc(x.desc||"بدون توضیحات")+'<br>تعداد کانفیگ: '+esc(x.link_count)+'<br><a target="_blank" rel="noopener" href="'+esc(x.public_url)+'" style="color:#c6a4ff">صفحه عمومی اشتراک</a></p><div class="row"><button data-sub-delete="'+esc(x.sub_id)+'" class="danger">حذف گروه</button><button data-sub-copy="'+esc(x.sub_url)+'">کپی لینک ساب</button></div></div>').join("")||'<div class="item">هنوز گروه اشتراکی نساخته‌اید.</div>';
 $("rep-link-sub").innerHTML='<option value="">بدون گروه</option>'+repSubs.map(x=>'<option value="'+esc(x.sub_id)+'">'+esc(x.name)+'</option>').join("");
}
async function loadRepLinks(){
 const d=await api("/api/representative/links");repLinks=d.links||[];
 $("rep-links").innerHTML=repLinks.map(x=>'<div class="item"><strong>'+esc(x.label)+'</strong><p>پروتکل: '+esc(x.protocol)+' · وضعیت: '+(x.active&&!x.expired?'<span class="ok">فعال</span>':'غیرفعال')+'<br>مصرف: '+esc(x.used_bytes)+' بایت</p><div class="row"><button data-link-copy="'+esc(x.sub_url)+'">کپی لینک اشتراک</button><button data-link-toggle="'+esc(x.uuid)+'" data-active="'+(x.active?'1':'0')+'">'+(x.active?'غیرفعال‌سازی':'فعال‌سازی')+'</button><button data-link-reset="'+esc(x.uuid)+'">صفرکردن مصرف</button><button data-link-delete="'+esc(x.uuid)+'" class="danger">حذف</button></div></div>').join("")||'<div class="item">هنوز کانفیگی نساخته‌اید.</div>';
}
async function loadRepReports(){
 const d=await api("/api/representative/reports");
 $("rep-report-grid").innerHTML=[["کانفیگ‌ها",d.configs],["کانفیگ فعال",d.active_configs],["گروه‌های ساب",d.subscriptions],["اتصال فعلی",d.active_connections],["مصرف ثبت‌شده",d.used_fmt]].map(x=>'<div class="item"><div class="muted">'+x[0]+'</div><div class="metric">'+esc(x[1])+'</div></div>').join("");
}
$("rep-config-form").addEventListener("submit",async e=>{e.preventDefault();const b=e.currentTarget.querySelector("button");b.disabled=true;try{await api("/api/representative/links",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({label:$("rep-link-label").value,protocol:$("rep-link-protocol").value,limit_value:Number($("rep-link-volume").value||0),limit_unit:"GB",expires_days:Number($("rep-link-days").value||0),sub_id:$("rep-link-sub").value||null})});$("rep-link-label").value="";await loadRepLinks();await loadRepReports();alert("کانفیگ ساخته شد.")}catch(e){alert(e.message)}finally{b.disabled=false}});
$("rep-sub-form").addEventListener("submit",async e=>{e.preventDefault();const b=e.currentTarget.querySelector("button");b.disabled=true;try{await api("/api/representative/subs",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({name:$("rep-sub-name").value,desc:$("rep-sub-desc").value,password:$("rep-sub-password").value})});e.currentTarget.reset();await loadRepSubs();await loadRepReports();alert("گروه اشتراک ساخته شد.")}catch(e){alert(e.message)}finally{b.disabled=false}});
$("rep-links").addEventListener("click",async e=>{const b=e.target.closest("button");if(!b)return;try{
 if(b.dataset.linkCopy){await navigator.clipboard.writeText(b.dataset.linkCopy);alert("لینک کپی شد.");}
 if(b.dataset.linkToggle){await api("/api/representative/links/"+encodeURIComponent(b.dataset.linkToggle),{method:"PATCH",headers:{"Content-Type":"application/json"},body:JSON.stringify({active:b.dataset.active!=="1"})});await loadRepLinks();}
 if(b.dataset.linkReset){if(confirm("مصرف این کانفیگ صفر شود؟")){await api("/api/representative/links/"+encodeURIComponent(b.dataset.linkReset)+"/reset",{method:"POST"});await loadRepLinks();}}
 if(b.dataset.linkDelete){if(confirm("این کانفیگ حذف شود؟")){await api("/api/representative/links/"+encodeURIComponent(b.dataset.linkDelete),{method:"DELETE"});await loadRepLinks();await loadRepSubs();await loadRepReports();}}
 }catch(e){alert(e.message)}});
$("rep-subs").addEventListener("click",async e=>{const b=e.target.closest("button");if(!b)return;try{if(b.dataset.subCopy){await navigator.clipboard.writeText(b.dataset.subCopy);alert("لینک کپی شد.")}if(b.dataset.subDelete&&confirm("گروه حذف شود؟ کانفیگ‌های آن حذف نمی‌شوند.")){await api("/api/representative/subs/"+encodeURIComponent(b.dataset.subDelete),{method:"DELETE"});await loadRepSubs();await loadRepLinks();await loadRepReports()}}catch(e){alert(e.message)}});
Promise.all([api("/api/representative/me"),api("/api/representative/sections")]).then(async([me,sec])=>{
 const x=me.representative,sections=sec.sections||[];
 $("profile").innerHTML="<h2>"+esc(x.name)+"</h2><p>شناسه: "+esc(x.id)+"<br>شهر: "+esc(x.city||"—")+"<br>وضعیت: فعال<br>درصد همکاری: "+esc(x.commission)+"٪</p>";
 $("rep-configs").hidden=!sections.includes("configs");$("rep-subscriptions").hidden=!sections.includes("subscriptions");$("rep-reports").hidden=!sections.includes("reports");$("news-section").hidden=!sections.includes("news");$("support-section").hidden=!sections.includes("support");
 const jobs=[];if(sections.includes("configs"))jobs.push(loadRepLinks());if(sections.includes("subscriptions"))jobs.push(loadRepSubs());if(sections.includes("reports"))jobs.push(loadRepReports());
 if(sections.includes("news")){jobs.push(api("/api/representative/news").then(n=>{$("news").innerHTML=(n.news||[]).map(v=>'<article class="item"><h3>'+esc(v.title)+'</h3><p>'+esc(v.content)+'</p><small>'+esc(v.category||"اطلاعیه")+'</small></article>').join("")||"اطلاعیه‌ای منتشر نشده است"}))}
 await Promise.all(jobs);
}).catch(()=>location.href="/representative/login");
$("rep-password-form").addEventListener("submit",async e=>{e.preventDefault();const current=$("rep-current-password").value,next=$("rep-new-password").value,confirmValue=$("rep-confirm-password").value;if(next.length<12){alert("رمز جدید باید حداقل ۱۲ نویسه باشد.");return}if(next!==confirmValue){alert("تکرار رمز جدید یکسان نیست.");return}const b=e.currentTarget.querySelector("button");b.disabled=true;try{await api("/api/representative/change-password",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({current_password:current,new_password:next})});e.currentTarget.reset();alert("رمز نمایندگی تغییر کرد. نشست‌های دیگر بسته شدند.")}catch(err){alert(err.message)}finally{b.disabled=false}});
$("logout").onclick=()=>api("/api/representative/logout",{method:"POST"}).then(()=>location.href="/representative/login");
</script></html>"""
    return HTMLResponse(page)
# ── HTML Views ────────────────────────────────────────────────────────────────
@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    if await is_valid_session(request.cookies.get(SESSION_COOKIE)):
        return RedirectResponse(url="/dashboard")

    from pages import LOGIN_HTML
    alphabet = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
    cid = secrets.token_urlsafe(16)
    code = "".join(secrets.choice(alphabet) for _ in range(5))
    LOGIN_CAPTCHAS[cid] = (code, time.time() + 300)

    html = LOGIN_HTML.replace("__CAPTCHA_IMAGE__", captcha_image_data_uri(code)).replace("__CAPTCHA_ID__", cid)
    # First install: show the branded welcome gate and one-time setup form.
    # After initialization: go straight to the familiar username/password form.
    if ADMIN_SETUP_COMPLETED:
        html = html.replace(
            '<section class="pomp-welcome" id="welcome-screen">',
            '<section class="pomp-welcome" id="welcome-screen" hidden>',
        )
        html = html.replace(
            '<div class="hint-box" id="login-hint" hidden>',
            '<div class="hint-box" id="login-hint">',
        )
        html = html.replace(
            '<form id="login-form" hidden>',
            '<form id="login-form">',
        )
    return HTMLResponse(content=html)


@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request):
    if not await is_valid_session(request.cookies.get(SESSION_COOKIE)):
        return RedirectResponse(url="/login")
    from pages import DASHBOARD_HTML
    return HTMLResponse(content=DASHBOARD_HTML)


# ── WebSocket & XHTTP Route Mounting ──────────────────────────────────────────
from relay_vless import websocket_tunnel
app.add_api_websocket_route("/ws/{uuid}", websocket_tunnel)
app.add_api_websocket_route("/trojan/{uuid}", websocket_tunnel)

async def _xray_websocket_bridge(websocket: WebSocket, uid: str, inbound: str):
    import websockets
    await websocket.accept()
    expected_protocol = "vless-ws" if inbound == "vless" else "trojan-ws"
    async with LINKS_LOCK:
        initial_link = LINKS.get(uid)
        allowed = bool(
            initial_link
            and initial_link.get("protocol") == expected_protocol
            and is_link_allowed(initial_link)
        )
    if not allowed:
        logger.warning(
            "Xray %s bridge rejected uid=%s found=%s protocol=%s active=%s",
            inbound, uid[:8], bool(initial_link),
            initial_link.get("protocol") if initial_link else None,
            initial_link.get("active") if initial_link else None,
        )
        await websocket.close(code=1008, reason="unknown, disabled, expired or quota reached")
        return
    target = "ws://127.0.0.1:10000/vless" if inbound == "vless" else "ws://127.0.0.1:10001/trojan"
    upstream = None
    transferred = 0
    try:
        upstream = await websockets.connect(target, max_size=None, ping_interval=20, close_timeout=3, compression=None)
        logger.info("Xray bridge connected uid=%s inbound=%s", uid[:8], inbound)
        async def account_and_check(data):
            nonlocal transferred
            size = len(data.encode() if isinstance(data, str) else data)
            async with LINKS_LOCK:
                current = LINKS.get(uid)
                if not is_link_allowed(current):
                    raise PermissionError("configuration disabled, expired or quota reached")
                limit = int(current.get("limit_bytes", 0) or 0)
                used = int(current.get("used_bytes", 0) or 0)
                if limit and used + size > limit:
                    raise PermissionError("quota reached")
                current["used_bytes"] = used + size
            transferred += size
        async def client_to_core():
            while True:
                event = await websocket.receive()
                if event["type"] == "websocket.disconnect":
                    return
                data = event.get("bytes")
                if data is None:
                    data = event.get("text") or ""
                if data:
                    await account_and_check(data)
                    logger.info("Xray bridge client->core uid=%s bytes=%d", uid[:8], len(data))
                    await upstream.send(data)
        async def core_to_client():
            async for data in upstream:
                logger.info("Xray bridge core->client uid=%s bytes=%d", uid[:8], len(data))
                await account_and_check(data)
                if isinstance(data, str):
                    await websocket.send_text(data)
                else:
                    await websocket.send_bytes(data)
        tasks = {asyncio.create_task(client_to_core()), asyncio.create_task(core_to_client())}
        done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in pending:
            task.cancel()
        for task in done:
            error = task.exception() if not task.cancelled() else None
            logger.info("Xray bridge task completed uid=%s inbound=%s cancelled=%s error=%r", uid[:8], inbound, task.cancelled(), error)
            if error and not isinstance(error, (WebSocketDisconnect, PermissionError)):
                raise error
            if isinstance(error, PermissionError):
                try:
                    await websocket.close(code=1008, reason="quota or account limit reached")
                except Exception:
                    pass
    except (WebSocketDisconnect, websockets.exceptions.ConnectionClosed):
        pass
    except Exception as exc:
        logger.warning("Xray bridge error for %s: %s", uid[:8], exc)
        try:
            await websocket.close(code=1011, reason="Xray Core unavailable")
        except Exception:
            pass
    finally:
        if upstream is not None:
            await upstream.close()
        if transferred:
            await save_state()

@app.websocket("/xray/vless/{uid}")
async def xray_vless_websocket(websocket: WebSocket, uid: str):
    await _xray_websocket_bridge(websocket, uid, "vless")

@app.websocket("/xray/trojan/{uid}")
async def xray_trojan_websocket(websocket: WebSocket, uid: str):
    await _xray_websocket_bridge(websocket, uid, "trojan")

@app.get("/api/xray/status")
async def xray_status(_=Depends(require_auth)):
    from xray_core import get_xray_status
    return get_xray_status()

@app.get("/api/inbounds")
async def api_inbounds(_=Depends(require_auth)):
    """Return actual generated Xray listeners plus clearly separated app-level XHTTP transports."""
    from xray_core import build_inbound_inventory, get_xray_status
    async with LINKS_LOCK:
        snapshot = {uid: dict(link) for uid, link in LINKS.items() if isinstance(link, dict)}
    inventory = build_inbound_inventory(snapshot)
    return {
        **inventory,
        "xray": get_xray_status(),
        "external_https_port": 443,
        "external_listener_verified": False,
        "note": "این فهرست از کاربران واقعی ذخیره‌شده ساخته می‌شود: VLESS/Trojan روی loopback و پشت WebSocket bridge هستند؛ XHTTP روی پورت‌های داخلی 10002/10003 در شبکه Docker قرار دارد و Caddy آن را به TCP/443 منتشر می‌کند. دسترسی عمومی هنوز جداگانه باید آزمایش شود.",
    }


@app.post("/api/inbounds/sync")
async def api_inbounds_sync(_=Depends(require_auth)):
    """Rebuild and validate the managed Xray configuration from persisted active users."""
    from xray_core import build_inbound_inventory, sync_xray
    async with LINKS_LOCK:
        snapshot = {uid: dict(link) for uid, link in LINKS.items() if isinstance(link, dict)}
    status = await asyncio.to_thread(sync_xray, snapshot)
    await _ensure_xray_usage_task()
    return {
        **build_inbound_inventory(snapshot),
        "xray": status,
        "ok": bool(status.get("running")) or not any(
            item["enabled"] for item in build_inbound_inventory(snapshot)["inbounds"]
        ),
        "external_listener_verified": False,
    }

from xhttp_siz10 import router as xhttp_router
app.include_router(xhttp_router)
