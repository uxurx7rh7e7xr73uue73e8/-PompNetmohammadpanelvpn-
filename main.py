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
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

if __name__ == "__main__":
    sys.modules.setdefault("main", sys.modules[__name__])

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] [POMP NET MOHAMMAD] %(message)s")
APP_NAME = "Panel POMP NET MOHAMMAD"
APP_VERSION = "1.0.0.0"
logger = logging.getLogger("POMP NET MOHAMMAD")
IRAN_TZ = ZoneInfo("Asia/Tehran")

app = FastAPI(title=f"{APP_NAME} v{APP_VERSION} stable", docs_url=None, redoc_url=None)

# ── Persistence ───────────────────────────────────────────────────────────────
DATA_DIR = Path(os.environ.get("DATA_DIR", "/data"))
DATA_FILE = DATA_DIR / "technamooz_state.json"
SECRET_FILE = DATA_DIR / "technamooz_secret.key"
SUPPORT_CARD_FILE = DATA_DIR / "pompnet_support_card.txt"
SAVE_LOCK = asyncio.Lock()


def _load_or_create_secret() -> str:
    env_secret = os.environ.get("SECRET_KEY")
    if env_secret:
        return env_secret
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        if SECRET_FILE.exists():
            existing = SECRET_FILE.read_text(encoding="utf-8").strip()
            if existing:
                return existing
        new_secret = secrets.token_urlsafe(32)
        SECRET_FILE.write_text(new_secret, encoding="utf-8")
        return new_secret
    except Exception as e:
        logger.warning(f"Could not persist SECRET_KEY: {e}")
        return secrets.token_urlsafe(32)


CONFIG = {
    "port": int(os.environ.get("PORT", 8080)),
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
        if DATA_FILE.exists():
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                raw = f.read()
            data = json.loads(raw)
            loaded_links = data.get("links", {})
            loaded_subs = data.get("subs", {})
            loaded_representatives = data.get("representatives", {})
            loaded_news = data.get("news", {})
            BOT_SETTINGS.update(data.get("telegram", {}))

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
                AUTH["username"] = str(data["username"]).strip()
            logger.info(f"Loaded state: {len(LINKS)} links, {len(SUBS)} subs")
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

PROTOCOLS = ("vless-ws", "trojan-ws", "xhttp-packet-up", "xhttp-stream-up")
DEFAULT_PROTOCOL = "vless-ws"
FINGERPRINTS = ("chrome", "firefox", "safari", "ios", "android", "edge", "360", "qq", "random", "randomized")
DEFAULT_FINGERPRINT = "chrome"

DEFAULT_ALPN_BY_PROTOCOL = {
    "vless-ws": "http/1.1",
    "trojan-ws": "http/1.1",
    "xhttp-packet-up": "h2,http/1.1",
    "xhttp-stream-up": "h2,http/1.1",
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
SESSION_COOKIE = "technamooz_session"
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


ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "ADMIN_tanel9990").strip()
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


async def create_rep_session(rep_id: str) -> str:
    token = secrets.token_urlsafe(36)
    async with REP_SESSIONS_LOCK:
        REP_SESSIONS[token] = (rep_id, time.time() + SESSION_TTL)
    return token


# ── Startup & Shutdown ────────────────────────────────────────────────────────
@app.on_event("startup")
async def startup():
    global http_client
    http_client = httpx.AsyncClient(timeout=10.0)
    await load_state()
    # Never overwrite an existing data file that cannot supply its saved admin hash.
    if DATA_FILE.exists() and not AUTH_STATE_LOADED:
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

    # Add the three official launch posts once. Existing news and admin-created posts are preserved.
    official_posts = [
        {
            "id": "pompnet-news-super-jinx-identity",
            "title": "SUPER JINX؛ امضای تازه POMP NET",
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
            "content": "این پنل با هدف دسترسی آزاد و یادگیری ساخته شده است؛ استفاده از نسخه اصلی POMP NET MOHAMMAD رایگان است و برای فروش عرضه نمی‌شود. هیچ‌کس مجاز نیست با نام مالک پروژه، دسترسی یا نسخه‌ای را به‌عنوان فروش رسمی جا بزند. هزینه‌های احتمالی زیرساخت، دامنه یا سرورِ شخصیِ هر نصب مستقل از خود نرم‌افزار است. اخبار رسمی فقط از طریق تغییرات تأییدشده مخزن GitHub مالک پروژه به‌روزرسانی می‌شوند و در پنل امکان ثبت یا ویرایش خبر وجود ندارد.",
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
    global http_client
    if http_client:
        await http_client.aclose()
    try:
        from telegram_bot import stop_bot
        await stop_bot()
    except Exception:
        pass


# ── Helpers ───────────────────────────────────────────────────────────────────
def get_host(request: Request | None = None) -> str:
    configured = os.environ.get("RAILWAY_PUBLIC_DOMAIN") or CONFIG["host"]
    if request is not None:
        header_name = "x-forwarded-host" if TRUST_PROXY_HEADERS else "host"
        candidate = request.headers.get(header_name, "").split(",", 1)[0].strip().split(":", 1)[0].lower()
        if candidate:
            CONFIG["host"] = candidate
            return candidate
    return configured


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
        candidate = f"👑 POMP NET • {stem}-{sequence:03d}"
        if candidate.casefold() not in used:
            return candidate
        sequence += 1
    return f"👑 POMP NET • NODE-{secrets.token_hex(4).upper()}"

def generate_uuid() -> str:
    h = secrets.token_hex(16)
    return f"{h[:8]}-{h[8:12]}-{h[12:16]}-{h[16:20]}-{h[20:32]}"


def now_ir() -> datetime:
    return datetime.now(IRAN_TZ)


def generate_config_link(
    uuid: str,
    host: str,
    remark: str = "MOHAMMAD | POMP NET",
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

    if protocol == "trojan-ws":
        path = f"/ws/{uuid}"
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
        path = f"/ws/{uuid}"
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
        path = f"/xhttp-siz10/{mode}/{uuid}"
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
        remark=f"POMP NET MOHAMMAD-{link.get('label', '')}",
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
    cf_ip = request.headers.get("cf-connecting-ip")
    if cf_ip:
        return cf_ip.strip()
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    real_ip = request.headers.get("x-real-ip")
    if real_ip:
        return real_ip.strip()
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
    log_activity("delete", f"کانفیگ «{label}» حذف شد", "warn")
    return label


async def create_sub_group(name: str, desc: str = "", password: str = "") -> tuple[str, dict]:
    sub_id = generate_uuid()
    uuid_key = secrets.token_urlsafe(16)
    sub = {
        "name": (name or "گروه جدید POMP NET MOHAMMAD").strip()[:60],
        "desc": (desc or "").strip()[:200],
        "password_hash": hash_password(password) if password else None,
        "uuid_key": uuid_key,
        "link_ids": [],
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

        if proto == "trojan-ws":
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
      path: "/ws/{uid}"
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
      path: "/ws/{uid}"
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
    client-fingerprint: {fp}
    network: h2
    h2-opts:
      host:
        - {host}
      path: "/xhttp-siz10/{mode}/{uid}"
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
        tag = f"POMP NET MOHAMMAD - {link.get('label', 'Node')} ({proto})"
        tags.append(tag)
        server = (link.get("clean_ip") or "").strip() or host
        port = link.get("port") or 443
        fp = link.get("fingerprint") or "chrome"

        if proto == "trojan-ws":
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
                    "path": f"/ws/{uid}",
                    "headers": {"Host": host},
                },
            })
        else:
            if proto == "vless-ws":
                transport = {
                    "type": "ws",
                    "path": f"/ws/{uid}",
                    "headers": {"Host": host},
                }
            else:
                mode = proto.replace("xhttp-", "")
                transport = {
                    "type": "http",
                    "host": [host],
                    "path": f"/xhttp-siz10/{mode}/{uid}",
                    "method": "POST",
                }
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
        tags = ["direct"]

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
@app.get("/")
async def root():
    return RedirectResponse(url="/dashboard")


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "app": APP_NAME,
        "version": APP_VERSION,
        "team": "POMP NET MOHAMMAD",
        "manager": "POMP NET MOHAMMAD",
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
async def support_info(_=Depends(require_auth)):
    # Admin-only endpoint. The card is stored in the persistent data volume, never in Git.
    card_number = _get_support_card_number()
    return {
        "cardholder": "آقای محمدی",
        "card_number": card_number,
        "configured": len(card_number) == 16,
    }


@app.post("/api/admin/support-card")
async def save_support_card(request: Request, _=Depends(require_auth)):
    body = await request.json()
    card_number = "".join(ch for ch in str(body.get("card_number", "")) if ch.isdigit())
    if len(card_number) != 16:
        raise HTTPException(status_code=400, detail="شماره کارت باید دقیقاً ۱۶ رقم باشد")
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    temporary = SUPPORT_CARD_FILE.with_suffix(".tmp")
    temporary.write_text(card_number, encoding="utf-8")
    os.chmod(temporary, 0o600)
    temporary.replace(SUPPORT_CARD_FILE)
    return {"ok": True, "configured": True, "cardholder": "آقای محمدی"}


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
async def create_news_disabled(_=Depends(require_auth)):
    raise HTTPException(status_code=403, detail="انتشار خبر جدید در این نسخه غیرفعال است؛ اخبار رسمی فقط توسط مالک پروژه و از نسخه تأییدشده منتشر می‌شوند.")


@app.patch("/api/admin/news/{news_id}")
async def update_news_disabled(news_id: str, _=Depends(require_auth)):
    raise HTTPException(status_code=403, detail="ویرایش و تغییر وضعیت اخبار از داخل پنل غیرفعال است.")


@app.delete("/api/admin/news/{news_id}")
async def delete_news_disabled(news_id: str, _=Depends(require_auth)):
    raise HTTPException(status_code=403, detail="حذف اخبار رسمی از داخل پنل غیرفعال است.")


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

@app.get("/api/representative/news")
async def representative_news(rep=Depends(require_rep_auth)):
    if "news" not in rep.get("permissions", ["profile", "news"]):
        raise HTTPException(status_code=403, detail="دسترسی اخبار برای این نماینده فعال نیست")
    return await public_news()

@app.get("/api/representative/sections")
async def representative_sections(rep=Depends(require_rep_auth)):
    permissions = rep.get("permissions", ["profile", "news"])
    return {"sections": [x for x in ("profile", "news", "support") if x in permissions]}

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
            allowed = {"profile", "news", "support"}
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
    async with LINKS_LOCK, SUBS_LOCK:
        data = {
            "version": APP_VERSION,
            "exported_at": datetime.now().isoformat(),
            "links": dict(LINKS),
            "subs": dict(SUBS),
            "telegram": dict(BOT_SETTINGS),
            "author": "POMP NET MOHAMMAD (POMP NET MOHAMMAD)",
        }
    content = json.dumps(data, ensure_ascii=False, indent=2)
    filename = f"pompnetmohammad_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    return Response(
        content=content,
        media_type="application/json",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@app.post("/api/restore")
async def restore_backup(request: Request, _=Depends(require_auth)):
    body = await request.json()
    new_links = body.get("links", {})
    new_subs = body.get("subs", {})
    if not isinstance(new_links, dict):
        raise HTTPException(status_code=400, detail="فرمت فایل بکاپ نامعتبر است")

    async with LINKS_LOCK, SUBS_LOCK:
        LINKS.clear()
        LINKS.update(new_links)
        SUBS.clear()
        SUBS.update(new_subs)
        if "telegram" in body and isinstance(body["telegram"], dict):
            imported_telegram = dict(body["telegram"])
            imported_telegram.pop("token", None)
            BOT_SETTINGS.update(imported_telegram)

    await save_state()
    log_activity("restore", f"بکاپ بازیابی شد: {len(LINKS)} کانفیگ و {len(SUBS)} گروه", "ok")
    return {"ok": True, "links_restored": len(LINKS), "subs_restored": len(SUBS)}


# ── Subscriptions ─────────────────────────────────────────────────────────────

@app.get("/portal/{uuid}", response_class=HTMLResponse)
async def subscription_portal(uuid: str, request: Request):
    async with LINKS_LOCK:
        link = LINKS.get(uuid)
    if not link:
        raise HTTPException(status_code=404, detail="Subscription not found")

    label = html.escape(str(link.get("label") or "POMP NET MOHAMMAD"))
    used = int(link.get("used_bytes", 0) or 0)
    total = int(link.get("limit_bytes", 0) or 0)
    remaining = max(total - used, 0) if total else 0
    percent = min(int(used * 100 / total), 100) if total else 0
    expires = str(link.get("expires_at") or "")
    state = "فعال" if is_link_allowed(link) else "غیرفعال یا منقضی"
    state_class = "good" if is_link_allowed(link) else "bad"
    usage = f"{fmt_bytes(used)} / {fmt_bytes(total)}" if total else f"{fmt_bytes(used)} / نامحدود"
    remaining_text = fmt_bytes(remaining) if total else "نامحدود"
    expiry = html.escape(expires.replace("T", " ") if expires else "بدون تاریخ انقضا")
    sub_url = html.escape(str(request.base_url).rstrip("/") + f"/sub/{quote(uuid)}", quote=True)
    document = """<!doctype html><html lang="fa" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="theme-color" content="#090511">
<title>اشتراک POMP NET MOHAMMAD</title><style>
*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;padding:20px;background:radial-gradient(ellipse at 10% 5%,#6d28d966,transparent 38%),radial-gradient(ellipse at 90% 90%,#4c1d9566,transparent 35%),#050309;color:#f8f5ff;font-family:Tahoma,Arial,sans-serif}
.card{width:min(700px,100%);padding:26px;border-radius:28px;border:1px solid #b66cff66;background:linear-gradient(145deg,#1b0b2fee,#100b1dee 58%,#090711ee);box-shadow:0 25px 90px #6d28d944,inset 0 1px #ffffff20;backdrop-filter:blur(20px)}
.brand{display:flex;align-items:center;gap:14px}.crown{width:58px;height:58px;display:grid;place-items:center;border-radius:18px;font-size:30px;background:linear-gradient(135deg,#a855f7,#6d28d9 55%,#3b0764);box-shadow:0 0 30px #9333ea66}
h1{font-size:clamp(20px,4vw,28px);margin:0}.tag{font-size:11px;color:#d8b4fe;letter-spacing:2px;margin-top:8px}.status{display:inline-block;margin-top:22px;padding:8px 14px;border:1px solid #ffffff25;border-radius:99px;background:#ffffff0c;font-size:12px}.good{color:#86efac}.bad{color:#fda4af}
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin-top:18px}.tile{padding:17px;border-radius:18px;border:1px solid #ffffff20;background:linear-gradient(145deg,#ffffff12,#ffffff05)}.k{font-size:11px;color:#c4b5fd}.v{font-size:16px;font-weight:800;margin-top:9px;overflow-wrap:anywhere}
.track{height:9px;background:#ffffff18;border-radius:99px;margin-top:12px;overflow:hidden}.bar{height:100%;width:__PERCENT__%;background:linear-gradient(90deg,#6d28d9,#a855f7,#c084fc);border-radius:99px}
.link{margin-top:16px;padding:16px;border-radius:18px;background:#080610aa;border:1px solid #8b5cf655}.url{direction:ltr;text-align:left;overflow-wrap:anywhere;font-size:12px;color:#ddd6fe;line-height:1.8}
button{width:100%;margin-top:12px;border:0;border-radius:13px;padding:14px;color:#fff;font-weight:800;background:linear-gradient(100deg,#6d28d9,#8b5cf6,#a855f7);cursor:pointer}
footer{text-align:center;color:#9b8bb4;font-size:11px;margin-top:18px}@media(max-width:480px){.grid{grid-template-columns:1fr}.card{padding:19px}}
</style></head><body><main class="card"><div class="brand"><div class="crown">♛</div><div><h1>POMP NET MOHAMMAD</h1><div class="tag">SMART SUBSCRIPTION · SECURE ACCESS</div></div></div>
<div class="status __STATE_CLASS__">● __STATE__</div><section class="grid">
<div class="tile"><div class="k">نام اشتراک</div><div class="v">__LABEL__</div></div>
<div class="tile"><div class="k">حجم مصرف‌شده</div><div class="v">__USAGE__</div><div class="track"><div class="bar"></div></div></div>
<div class="tile"><div class="k">حجم باقی‌مانده</div><div class="v">__REMAINING__</div></div>
<div class="tile"><div class="k">تاریخ انقضا</div><div class="v">__EXPIRY__</div></div></section>
<div class="link"><div class="k">لینک اختصاصی سازگار با کلاینت‌ها</div><div class="url" id="suburl">__SUBURL__</div><button onclick="navigator.clipboard.writeText(document.getElementById('suburl').textContent).then(()=>alert('لینک کپی شد'))">کپی لینک اشتراک</button></div>
<footer>© POMP NET MOHAMMAD · Subscription Portal</footer></main></body></html>"""
    replacements = {
        "__PERCENT__": str(percent), "__STATE_CLASS__": state_class,
        "__STATE__": state, "__LABEL__": label, "__USAGE__": html.escape(usage),
        "__REMAINING__": html.escape(remaining_text), "__EXPIRY__": expiry,
        "__SUBURL__": sub_url,
    }
    for marker, value in replacements.items():
        document = document.replace(marker, value)
    return HTMLResponse(document)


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
        "profile-web-page-url": f"https://{host}/portal/{quote(uuid)}",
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

    # Browser visitors should reach the branded subscription portal first.
    # The portal's JSON endpoint enforces the subscription password and reveals
    # no configurations until the correct password is supplied.
    if "text/html" in request.headers.get("accept", "").lower() and not request.url.path.endswith(("/clash", "/singbox")):
        return RedirectResponse(url=f"/p/{quote(uuid_key)}", status_code=307)

    if sub.get("password_hash"):
        pw = request.query_params.get("pw", "")
        if not verify_password(pw, sub["password_hash"]):
            raise HTTPException(status_code=403, detail="Password required or incorrect")

    host = get_host(request)
    link_ids = list(sub.get("link_ids", []))[:10]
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
        "profile-web-page-url": f"https://{host}/p/{quote(uuid_key)}",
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
@app.get("/api/captcha")
async def get_captcha():
    alphabet = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
    cid = secrets.token_urlsafe(16)
    code = "".join(secrets.choice(alphabet) for _ in range(5))
    LOGIN_CAPTCHAS[cid] = (code, time.time() + 300)

    # Clean old captchas
    now = time.time()
    for k in list(LOGIN_CAPTCHAS.keys()):
        if LOGIN_CAPTCHAS[k][1] < now:
            LOGIN_CAPTCHAS.pop(k, None)

    return {"captcha_id": cid, "captcha_code": code}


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
    return {
        "authenticated": await is_valid_session(request.cookies.get(SESSION_COOKIE)),
        "username": AUTH["username"],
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
        return get_bot_status()
    except Exception:
        return {"configured": False, "running": False}


@app.post("/api/telegram/settings")
async def telegram_settings(request: Request, _=Depends(require_auth)):
    body = await request.json()
    token = str(body.get("token", "")).strip()
    admin_ids = str(body.get("admin_ids", "")).strip()
    BOT_SETTINGS["token"] = token
    BOT_SETTINGS["admin_ids"] = admin_ids
    BOT_SETTINGS["enabled"] = bool(token)
    await save_state()

    try:
        from telegram_bot import configure_bot
        await configure_bot(token, admin_ids)
    except Exception as e:
        logger.warning(f"Could not configure Telegram bot: {e}")

    log_activity("telegram", "تنظیمات ربات تلگرام به‌روزرسانی شد", "ok")
    return {"ok": True}


# ── Stats, Activity, Connections ──────────────────────────────────────────────
@app.get("/stats")
async def get_stats(_=Depends(require_auth)):
    async with LINKS_LOCK:
        total_links = len(LINKS)
        active_links = sum(1 for l in LINKS.values() if l.get("active", True) and not is_link_expired(l))
        total_traffic = sum(l.get("used_bytes", 0) for l in LINKS.values())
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

    proto = protocol if protocol in PROTOCOLS else DEFAULT_PROTOCOL
    fp = (fingerprint or DEFAULT_FINGERPRINT).strip()
    if fp not in FINGERPRINTS:
        fp = DEFAULT_FINGERPRINT

    link_data = {
        "label": (label or generate_config_label()).strip(),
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
        "port": port or DEFAULT_PORT,
        "ip_limit": max(0, int(ip_limit or 0)),
        "speed_limit_bytes": final_speed_bytes,
        "clean_ip": (clean_ip or "").strip(),
    }

    # Keep group membership and each link's sub_id in sync. Lock order is
    # SUBS -> LINKS everywhere to avoid deadlocks with group editing endpoints.
    if sub_id:
        async with SUBS_LOCK:
            sub = SUBS.get(sub_id)
            if sub is None:
                raise HTTPException(status_code=400, detail="گروه اشتراک انتخاب‌شده وجود ندارد")
            async with LINKS_LOCK:
                LINKS[uid] = link_data
                if uid not in sub.setdefault("link_ids", []):
                    sub["link_ids"].append(uid)
    else:
        async with LINKS_LOCK:
            LINKS[uid] = link_data

    await save_state()
    log_activity("create", f"کانفیگ «{link_data['label']}» ({proto}) ساخته شد", "ok")
    return uid, link_data


async def reset_link_usage_helper(uid: str):
    async with LINKS_LOCK:
        link = LINKS.get(uid)
        if not link:
            return None
        link["used_bytes"] = 0
    await save_state()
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
    log_activity("renew", f"کانفیگ «{link.get('label', uid[:8])}» برای {int(days)} روز تمدید شد", "ok")
    return link


@app.post("/api/links")
async def create_link(request: Request, _=Depends(require_auth)):
    body = await request.json()
    uid, link_data = await make_link(
        label=str(body.get("label", "کانفیگ جدید")).strip(),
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
            proto = body["protocol"]
            if proto in PROTOCOLS:
                link["protocol"] = proto
        if "fingerprint" in body:
            fp = str(body["fingerprint"]).strip()
            if fp in FINGERPRINTS:
                link["fingerprint"] = fp
        if "alpn" in body:
            link["alpn"] = str(body["alpn"]).strip()
        if "port" in body:
            link["port"] = int(body["port"] or DEFAULT_PORT)
        if "ip_limit" in body:
            link["ip_limit"] = max(0, int(body["ip_limit"] or 0))
        if "speed_limit_value" in body:
            sval = float(body["speed_limit_value"] or 0)
            sunit = body.get("speed_limit_unit", "Mbps")
            link["speed_limit_bytes"] = parse_speed_to_bytes(sval, sunit) if sval > 0 else 0
            from speed_limit import reset_bucket
            reset_bucket(uid)

    await save_state()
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
            link_ids = list(sub.get("link_ids", []))[:10]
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
            if len(requested) > 10:
                raise HTTPException(status_code=400, detail="هر گروه حداکثر می‌تواند ۱۰ کانفیگ داشته باشد")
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
                if link_id not in lids and len(lids) >= 10:
                    raise HTTPException(status_code=400, detail="ظرفیت گروه تکمیل است؛ حداکثر ۱۰ کانفیگ مجاز است")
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
        sub = next((s for s in SUBS.values() if s.get("uuid_key") == uuid_key), None)
    if not sub:
        raise HTTPException(status_code=404, detail="اشتراک یافت نشد")

    if sub.get("password_hash"):
        if not pw or not verify_password(pw, sub["password_hash"]):
            return {"locked": True, "name": sub.get("name")}

    host = get_host(request)
    links_out = []
    tot_used = 0
    tot_limit = 0

    async with LINKS_LOCK:
        for lid in list(sub.get("link_ids", []))[:10]:
            lk = LINKS.get(lid)
            if not lk:
                continue
            tot_used += lk.get("used_bytes", 0)
            tot_limit += lk.get("limit_bytes", 0)
            used = int(lk.get("used_bytes", 0) or 0)
            limit = int(lk.get("limit_bytes", 0) or 0)
            links_out.append({
                "label": lk.get("label"),
                "protocol": lk.get("protocol"),
                "vless_link": vless_link_for_link(lk, lid, host),
                "sub_url": f"https://{host}/sub/{lid}",
                "active": lk.get("active", True),
                "expired": is_link_expired(lk),
                "used_bytes": used,
                "limit_bytes": limit,
                "used_fmt": fmt_bytes(used),
                "connections": sum(1 for c in connections.values() if c.get("uuid") == lid),
            })

    return {
        "locked": False,
        "name": sub.get("name"),
        "desc": sub.get("desc"),
        "links": links_out,
        "total_used": tot_used,
        "total_limit": tot_limit,
        "total_used_fmt": fmt_bytes(tot_used),
        "active_connections": sum(1 for c in connections.values() if c.get("uuid") in set(sub.get("link_ids", []))),
        "sub_url": f"https://{host}/sub-group/{uuid_key}",
        "clash_url": f"https://{host}/sub-group/{uuid_key}/clash",
        "singbox_url": f"https://{host}/sub-group/{uuid_key}/singbox",
    }


# ── Independent representative web portal ───────────────────────────────────
@app.get("/representative/login", response_class=HTMLResponse)
async def representative_login_page(request: Request):
    token = request.cookies.get(REP_SESSION_COOKIE)
    async with REP_SESSIONS_LOCK:
        session = REP_SESSIONS.get(token or "")
        if session and session[1] >= time.time(): return RedirectResponse("/representative")
    page = """<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>ورود نمایندگان POMP NET</title><style>*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;background:#050509;color:#fff;font-family:Tahoma,Arial;padding:20px}.card{width:min(440px,100%);padding:30px;border:1px solid #7134bd;border-radius:24px;background:linear-gradient(145deg,#171021,#09070d);box-shadow:0 20px 70px #000}h1{color:#bd8cff}p{color:#c6b7d8;line-height:2}input,button{width:100%;padding:15px;margin-top:12px;border-radius:12px;border:1px solid #55406d;background:#100b19;color:white}button{background:#7628d8;font-weight:bold;cursor:pointer}#err{color:#ff7777}</style><main class="card"><small>POMP NET MOHAMMAD · SUPER JINX</small><h1>ورود اختصاصی نمایندگان</h1><p>دسترسی امن همکاران تأییدشده شبکه POMP NET.</p><form id="f"><input id="u" autocomplete="username" placeholder="نام کاربری" required><input id="p" type="password" autocomplete="current-password" placeholder="رمز عبور" required><button>ورود به پنل نمایندگی</button></form><div id="err"></div></main><script>document.getElementById("f").onsubmit=async e=>{e.preventDefault();const r=await fetch("/api/representative/login",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({username:document.getElementById("u").value,password:document.getElementById("p").value})});const d=await r.json();if(r.ok)location.href="/representative";else document.getElementById("err").textContent=d.detail||"ورود ناموفق بود"};</script></html>"""
    return HTMLResponse(page)

@app.get("/representative", response_class=HTMLResponse)
async def representative_portal(request: Request):
    token = request.cookies.get(REP_SESSION_COOKIE)
    async with REP_SESSIONS_LOCK:
        session = REP_SESSIONS.get(token or "")
        valid = bool(session and session[1] >= time.time())
    if not valid: return RedirectResponse("/representative/login")
    page = """<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>پنل نمایندگی POMP NET</title><style>*{box-sizing:border-box}body{margin:0;background:#050509;color:#fff;font-family:Tahoma,Arial;padding:22px}.wrap{max-width:900px;margin:auto}.card{padding:22px;margin:16px 0;border:1px solid #7134bd;border-radius:20px;background:#110b1b}h1,h2{color:#bd8cff}p{line-height:2;color:#d2c5e1}button{padding:12px 18px;border:0;border-radius:12px;background:#7628d8;color:white}</style><main class="wrap"><small>POMP NET MOHAMMAD · SUPER JINX</small><h1>پنل اختصاصی نماینده</h1><section class="card" id="profile">در حال دریافت اطلاعات...</section><section class="card" id="news-section"><h2>اخبار و اطلاعیه‌ها</h2><div id="news">در حال دریافت اخبار...</div></section><section class="card" id="support-section" hidden><h2>پشتیبانی همکاران</h2><p>برای هماهنگی و راهنمایی، از مسیر پشتیبانی رسمی POMP NET MOHAMMAD استفاده کنید.</p><a href="https://t.me/PompNett" target="_blank" rel="noopener">ارتباط با پشتیبانی</a></section><button id="logout">خروج امن</button></main><script>function esc(v){return String(v??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",[String.fromCharCode(34)]:"&quot;"}[c]))}Promise.all([fetch("/api/representative/me"),fetch("/api/representative/sections")]).then(async([a,b])=>{if(!a.ok){location.href="/representative/login";return}const d=await a.json(),p=await b.json(),x=d.representative,sections=p.sections||[];document.getElementById("profile").innerHTML="<h2>"+esc(x.name)+"</h2><p>شناسه: "+esc(x.id)+"<br>شهر: "+esc(x.city||"—")+"<br>وضعیت: فعال<br>درصد همکاری: "+esc(x.commission)+"٪</p>";document.getElementById("news-section").hidden=!sections.includes("news");document.getElementById("support-section").hidden=!sections.includes("support");if(sections.includes("news")){const r=await fetch("/api/representative/news");if(r.ok){const n=await r.json();document.getElementById("news").innerHTML=(n.news||[]).map(v=>"<article><h3>"+esc(v.title)+"</h3><p>"+esc(v.content)+"</p><small>"+esc(v.category||"اطلاعیه")+"</small></article>").join("")||"اطلاعیه‌ای منتشر نشده است"}}});document.getElementById("logout").onclick=()=>fetch("/api/representative/logout",{method:"POST"}).then(()=>location.href="/representative/login");</script></html>"""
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

    html = LOGIN_HTML.replace("__CAPTCHA_ID__", cid).replace("__CAPTCHA_CODE__", code)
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

from xhttp_siz10 import router as xhttp_router
app.include_router(xhttp_router)
