# main.py
# ══════════════════════════════════════════════════════════════════════════════
# POMP NET MOHAMMAD v1.0.0.0 stable
# پنل فوق‌حرفه‌ای و بهینه‌سازی‌شده ساخت و مدیریت کانفیگ VLESS / Trojan / XHTTP
# توسعه‌یافته و سفارشی‌سازی‌شده توسط تیم POMP NET MOHAMMAD
# ══════════════════════════════════════════════════════════════════════════════

import asyncio
import base64
import hashlib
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

if __name__ == "__main__":
    sys.modules.setdefault("main", sys.modules[__name__])

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] [POMP NET MOHAMMAD] %(message)s")
APP_NAME = "POMP NET MOHAMMAD"
APP_VERSION = "1.0.0.0"
logger = logging.getLogger("POMP NET MOHAMMAD")
IRAN_TZ = ZoneInfo("Asia/Tehran")

app = FastAPI(title=f"{APP_NAME} v{APP_VERSION} stable", docs_url=None, redoc_url=None)

# ── Persistence ───────────────────────────────────────────────────────────────
DATA_DIR = Path(os.environ.get("DATA_DIR", "/data"))
DATA_FILE = DATA_DIR / "pompnet_mohammad_state.json"
INITIAL_CREDENTIALS_FILE = DATA_DIR / "INITIAL_ADMIN_CREDENTIALS.txt"
SECRET_FILE = DATA_DIR / "pompnet_mohammad_secret.key"
LEGACY_DATA_FILE = DATA_DIR / "technamooz_state.json"
LEGACY_SECRET_FILE = DATA_DIR / "technamooz_secret.key"
INITIAL_CREDENTIALS_FILE = DATA_DIR / "INITIAL_ADMIN_CREDENTIALS.txt"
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
                    return existing
        new_secret = secrets.token_urlsafe(32)
        SECRET_FILE.write_text(new_secret, encoding="utf-8")
        return new_secret
    except Exception as e:
        logger.warning(f"Could not persist SECRET_KEY: {e}")
        return secrets.token_urlsafe(32)


def _env_int(name: str, default: int, minimum: int = 1, maximum: int = 65535) -> int:
    """Parse numeric environment settings without crashing on host placeholders."""
    try:
        value = int(str(os.environ.get(name, default)).strip())
        return value if minimum <= value <= maximum else default
    except (TypeError, ValueError):
        logger.warning("Invalid %s value; using %s", name, default)
        return default


CONFIG = {
    "port": _env_int("PORT", 8080),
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
    global LINKS, AUTH, SUBS, ADMIN_SETUP_COMPLETED
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        state_path = DATA_FILE if DATA_FILE.exists() else LEGACY_DATA_FILE
        if state_path.exists():
            with open(state_path, "r", encoding="utf-8") as f:
                raw = f.read()
            data = json.loads(raw)
            loaded_links = data.get("links", {})
            loaded_subs = data.get("subs", {})
            BOT_SETTINGS.update(data.get("telegram", {}))
            REPRESENTATIVES.update(data.get("representatives", {}))
            NEWS.update(data.get("news", {}))
            if isinstance(data.get("support_info"), dict):
                SUPPORT_INFO.update(data["support_info"])
            REPRESENTATIVES.update(data.get("representatives", {}))
            NEWS.update(data.get("news", {}))
            SUPPORT_INFO.update(data.get("support_info", {}))
            ADMIN_SETUP_COMPLETED = bool(data.get("admin_setup_completed", ADMIN_SETUP_COMPLETED))

            for item in loaded_links.values():
                if item.get("protocol") == "xhttp-stream-one":
                    item["protocol"] = "xhttp-stream-up"

            LINKS.update(loaded_links)
            SUBS.update(loaded_subs)
            if "password_hash" in data:
                AUTH["password_hash"] = data["password_hash"]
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
                "password_hash": AUTH["password_hash"],
                "username": AUTH["username"],
                "admin_setup_completed": ADMIN_SETUP_COMPLETED,
                "representatives": dict(REPRESENTATIVES),
                "news": dict(NEWS),
                "support_info": {"cardholder": SUPPORT_INFO.get("cardholder", "آقای محمدی"), "card_number": ""},
                "telegram": {k: v for k, v in BOT_SETTINGS.items() if k != "token"},
                "representatives": dict(REPRESENTATIVES),
                "news": dict(NEWS),
                "support_info": {**dict(SUPPORT_INFO), "card_number": ""},
                "admin_setup_completed": bool(ADMIN_SETUP_COMPLETED),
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
_NATIVE_XRAY_PROTOCOLS = {"vmess-ws", "xhttp-packet-up", "xhttp-stream-up", "vless-grpc", "vless-reality"}
_XRAY_TRAFFIC_BASELINE: dict[str, int] = {}
_NATIVE_XRAY_ACTIVE_USERS: set[str] = set()
_XRAY_STATS_TASK = None
error_logs: deque = deque(maxlen=60)
activity_logs: deque = deque(maxlen=250)
hourly_traffic: dict = defaultdict(int)
http_client: httpx.AsyncClient | None = None

LINKS: dict = {}
LINKS_LOCK = asyncio.Lock()
SUBS: dict = {}
SUBS_LOCK = asyncio.Lock()

PROTOCOLS = ("vless-ws", "vmess-ws", "trojan-ws", "xhttp-packet-up", "xhttp-stream-up", "vless-grpc", "vless-reality", "hysteria2", "tuic")
# VMess is implemented by the managed Xray listener; runtime availability is reported separately.
PROTOCOL_HANDLER_IMPLEMENTATIONS = {"vmess": True}
DEFAULT_PROTOCOL = "vless-ws"
FINGERPRINTS = ("chrome", "firefox", "safari", "ios", "android", "edge", "360", "qq", "random", "randomized")
DEFAULT_FINGERPRINT = "chrome"

DEFAULT_ALPN_BY_PROTOCOL = {
    "vless-ws": "http/1.1",
    "trojan-ws": "http/1.1",
    "xhttp-packet-up": "h2,http/1.1",
    "xhttp-stream-up": "h2,http/1.1",
    "vmess-ws": "http/1.1", "vless-grpc": "h2", "vless-reality": "h2",
    "hysteria2": "h3", "tuic": "h3",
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


ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "").strip()
POMP_SETUP_PASSWORD = os.environ.get("POMP_SETUP_PASSWORD", "").strip()


def _initial_admin_password() -> str:
    configured = ADMIN_PASSWORD or POMP_SETUP_PASSWORD
    if configured:
        return configured
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    password_file = INITIAL_CREDENTIALS_FILE
    if password_file.exists():
        existing = password_file.read_text(encoding="utf-8").strip()
        if existing:
            return existing
    generated = ADMIN_PASSWORD or POMP_SETUP_PASSWORD or secrets.token_urlsafe(18)
    if not ADMIN_PASSWORD and not POMP_SETUP_PASSWORD:
        pass
    fd = os.open(password_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(generated)
    logger.warning("No ADMIN_PASSWORD/POMP_SETUP_PASSWORD configured; one-time password saved with mode 0600.")
    return generated


INITIAL_ADMIN_PASSWORD = ADMIN_PASSWORD or POMP_SETUP_PASSWORD or _initial_admin_password()
ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "ADMIN_tanel9990").strip() or "ADMIN_tanel9990"
ADMIN_SETUP_COMPLETED = bool(ADMIN_PASSWORD or POMP_SETUP_PASSWORD)
AUTH = {
    "username": ADMIN_USERNAME,
    "password_hash": hash_password(INITIAL_ADMIN_PASSWORD),
}
MAX_SUB_LINKS = 500
NEWS = {
    "pompnet-news-free-not-for-sale": {
        "id": "pompnet-news-free-not-for-sale",
        "title": "POMP NET MOHAMMAD رایگان است؛ نه برای فروش",
        "category": "اطلاعیه رسمی",
        "content": "به پنل اختصاصی POMP NET MOHAMMAD خوش آمدید.\n\nاین پنل برای مدیریت کانفیگ‌ها و اشتراک‌های واقعی طراحی شده است. وضعیت سرویس‌ها، مصرف منابع و اتصال‌ها از API پنل خوانده می‌شود و ممکن است با توجه به وضعیت سرور تغییر کند.\n\nاشتراک‌های عمومی از مسیرهای اختصاصی خودشان ارائه می‌شوند؛ لینک اشتراک را فقط با افراد مورد اعتماد به اشتراک بگذارید. برای بروزرسانی، لینک اصلی اشتراک را در کلاینت خود نگه دارید.\n\nپروتکل‌های اعلام‌شده در این نسخه: VLESS WebSocket، Trojan WebSocket و XHTTP در حالت‌های packet-up و stream-up؛ فعال بودن هر listener به وضعیت واقعی هسته و تنظیمات سرور وابسته است.\n\nبخش اخبار فقط‌خواندنی است و امکان افزودن، ویرایش یا حذف اطلاعیه از پنل وجود ندارد. شماره کارت نیز عمداً در سامانه ذخیره یا نمایش داده نمی‌شود؛ برای حمایت فقط از درگاه پرداخت امن و رسمی استفاده کنید.\n\nپشتیبانی رسمی: @NovaTunneli",
        "created_at": "2026-12-03T00:00:00",
        "read_only": True,
    }
}
SUPPORT_INFO = {"cardholder": "آقای محمدی", "card_number": "", "read_only": True}
REPRESENTATIVES: dict[str, dict] = {}
REP_SESSIONS: dict[str, tuple[str, float]] = {}
REP_SESSION_COOKIE = "pompnet_rep_session"
TELEGRAM_TOKEN_FILE = DATA_DIR / "telegram_bot_token.txt"

def _get_support_card_number() -> str:
    # Card details are deliberately never exposed or exported by this build.
    return ""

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


# ── Startup & Shutdown ────────────────────────────────────────────────────────
def sync_native_engines() -> dict:
    """Apply the current user state to the installed native VPN engines."""
    results = {}
    try:
        import xray_core
        results["xray"] = xray_core.sync_xray(LINKS)
        global _NATIVE_XRAY_ACTIVE_USERS
        _NATIVE_XRAY_ACTIVE_USERS = _xray_user_ids_from_config(xray_core.build_xray_config(LINKS)) if results["xray"].get("running") else set()
        if not results["xray"].get("running") and results["xray"].get("error"):
            logger.warning("Xray engine is not active: %s", results["xray"]["error"])
    except Exception as exc:
        results["xray"] = {"running": False, "error": str(exc)}
        logger.exception("Could not synchronize Xray configuration")
    try:
        import singbox_core
        results["singbox"] = singbox_core.sync_singbox(LINKS)
        if not results["singbox"].get("running") and results["singbox"].get("error"):
            logger.info("sing-box is waiting for runtime prerequisites: %s", results["singbox"]["error"])
    except Exception as exc:
        results["singbox"] = {"running": False, "error": str(exc)}
        logger.exception("Could not synchronize sing-box configuration")
    return results


def _xray_user_ids_from_config(config: dict) -> set[str]:
    users = set()
    for inbound in config.get("inbounds", []):
        for client in inbound.get("settings", {}).get("clients", []):
            email = str(client.get("email", ""))
            if email.startswith("pompnet-"):
                users.add(email[len("pompnet-"):])
    return users


async def sync_xray_traffic_counters() -> int:
    """Apply Xray's cumulative counters to native-protocol users only.

    VLESS/Trojan WS are accounted by relay_vless.py, so they are excluded here
    to prevent double counting.
    """
    import xray_core
    try:
        totals = xray_core.read_xray_user_traffic()
    except Exception as exc:
        logger.debug("Xray traffic counters not available: %s", exc)
        return 0
    changed = 0
    current_hour = now_ir().strftime("%H:00")
    async with LINKS_LOCK:
        for uid, row in totals.items():
            link = LINKS.get(uid)
            if not link or link.get("protocol") not in _NATIVE_XRAY_PROTOCOLS:
                continue
            current = max(0, int(row.get("uplink", 0) or 0)) + max(0, int(row.get("downlink", 0) or 0))
            previous = _XRAY_TRAFFIC_BASELINE.get(uid)
            delta = current if previous is None or current < previous else current - previous
            _XRAY_TRAFFIC_BASELINE[uid] = current
            if delta <= 0:
                continue
            link["used_bytes"] = max(0, int(link.get("used_bytes", 0) or 0)) + delta
            stats["total_bytes"] += delta
            hourly_traffic[current_hour] += delta
            changed += delta
    if changed:
        await save_state()
    return changed


async def _xray_maintenance_loop():
    """Poll native Xray usage and enforce expiry/quota by reconciling listeners."""
    while True:
        await asyncio.sleep(10)
        try:
            import xray_core
            async with LINKS_LOCK:
                desired_config = xray_core.build_xray_config(LINKS)
                desired_users = _xray_user_ids_from_config(desired_config)
                has_native_users = any(
                    uid in desired_users and link.get("protocol") in _NATIVE_XRAY_PROTOCOLS
                    for uid, link in LINKS.items()
                )
            status = xray_core.get_xray_status()
            if desired_users != _NATIVE_XRAY_ACTIVE_USERS or (
                desired_users and status.get("enabled") and status.get("installed") and not status.get("running")
            ):
                sync_native_engines()
                status = xray_core.get_xray_status()
            if has_native_users and status.get("running"):
                await sync_xray_traffic_counters()
                async with LINKS_LOCK:
                    after_config = xray_core.build_xray_config(LINKS)
                    after_users = _xray_user_ids_from_config(after_config)
                if after_users != _NATIVE_XRAY_ACTIVE_USERS:
                    sync_native_engines()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Xray usage/expiry maintenance failed")


async def _singbox_tls_retry_loop():
    """Retry sing-box after Caddy has obtained the first TLS certificate."""
    while True:
        await asyncio.sleep(20)
        try:
            async with LINKS_LOCK:
                needs_udp = any(
                    link.get("protocol") in {"hysteria2", "tuic"} and is_link_allowed(link)
                    for link in LINKS.values()
                )
            if not needs_udp:
                continue
            import singbox_core
            status = singbox_core.get_singbox_status()
            if (
                not status.get("running")
                and status.get("tls_ready")
                and str(status.get("error", "")).startswith("TLS certificate/key missing")
            ):
                refreshed = singbox_core.sync_singbox(LINKS)
                if refreshed.get("running"):
                    logger.info("sing-box UDP listeners started after TLS certificate became available")
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("sing-box TLS readiness retry failed")


_SINGBOX_RETRY_TASK = None


@app.on_event("startup")
async def startup():
    global http_client, _SINGBOX_RETRY_TASK, _XRAY_STATS_TASK, _XRAY_STATS_TASK
    http_client = httpx.AsyncClient(timeout=10.0)
    await load_state()

    # Do not seed a fabricated/default client configuration on first deployment.
    # The panel starts empty and only provisions real accounts created by its owner.
    # Start the real native engines from persisted users before serving traffic.
    engine_status = sync_native_engines()
    logger.info("Native startup: Xray running=%s; sing-box running=%s",
                engine_status.get("xray", {}).get("running"),
                engine_status.get("singbox", {}).get("running"))
    _SINGBOX_RETRY_TASK = asyncio.create_task(_singbox_tls_retry_loop())
    _XRAY_STATS_TASK = asyncio.create_task(_xray_maintenance_loop())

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
    global http_client, _SINGBOX_RETRY_TASK, _XRAY_STATS_TASK
    if _SINGBOX_RETRY_TASK:
        _SINGBOX_RETRY_TASK.cancel()
        try:
            await _SINGBOX_RETRY_TASK
        except asyncio.CancelledError:
            pass
        _SINGBOX_RETRY_TASK = None
    if _XRAY_STATS_TASK:
        _XRAY_STATS_TASK.cancel()
        try:
            await _XRAY_STATS_TASK
        except asyncio.CancelledError:
            pass
        _XRAY_STATS_TASK = None
    try:
        import xray_core
        import singbox_core
        xray_core.stop_xray()
        singbox_core.stop_singbox()
    except Exception:
        logger.exception("Could not stop native engines cleanly")
    if http_client:
        await http_client.aclose()
    try:
        from telegram_bot import stop_bot
        await stop_bot()
    except Exception:
        pass


# ── Helpers ───────────────────────────────────────────────────────────────────
def _normalize_public_host(value: str) -> str:
    raw = str(value or "").strip()
    if not raw or any(ch.isspace() for ch in raw):
        return ""
    candidate = raw if "://" in raw else "//" + raw
    try:
        parsed = urlsplit(candidate)
        host = (parsed.hostname or "").strip(".").lower()
        if not host or len(host) > 253:
            return ""
        import re
        if any(not part or len(part) > 63 or not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?", part) for part in host.split(".")):
            return ""
        return host
    except Exception:
        return ""


def get_host(request: Request | None = None) -> str:
    """
    Resolve the public hostname from the active request first.

    The hostname that actually received the request (Railway domain or
    connected custom domain) is used for generated subscription links.
    PANEL_DOMAIN remains an explicit fallback for background jobs.
    """
    if request is not None:
        header_name = "x-forwarded-host" if TRUST_PROXY_HEADERS else "host"
        raw_host = request.headers.get(header_name, "").split(",", 1)[0].strip()
        candidate = _normalize_public_host(raw_host)
        if candidate and (not ALLOWED_PUBLIC_HOSTS or candidate in ALLOWED_PUBLIC_HOSTS):
            return candidate

    configured = (
        os.environ.get("PANEL_DOMAIN", "").strip()
        or os.environ.get("RAILWAY_PUBLIC_DOMAIN", "").strip()
    )
    normalized = _normalize_public_host(configured)
    if normalized:
        return normalized

    return _normalize_public_host(CONFIG.get("host", "")) or "localhost"

def generate_config_label() -> str:
    """Create a premium, unique client remark that remains readable in VPN clients."""
    crests = ("👑", "🪐", "⚡", "💎", "🛡️", "🔮", "🌌", "🛰️", "🦅", "♛")
    signatures = ("VIOLET PHANTOM", "ROYAL ORBIT", "NOVA PRIME", "PURPLE SOVEREIGN",
                  "COSMIC ELITE", "AMETHYST CORE", "NIGHT EMPEROR", "QUANTUM CROWN")
    existing = {str(item.get("label", "")) for item in LINKS.values() if isinstance(item, dict)}
    for _ in range(64):
        crest = secrets.choice(crests)
        signature = secrets.choice(signatures)
        serial = secrets.token_hex(3).upper()
        candidate = f"{crest} MOHAMMAD POMP NET • {signature} • {serial}"
        if candidate not in existing:
            return candidate
    return f"👑 MOHAMMAD POMP NET • VIOLET PHANTOM • {secrets.token_hex(6).upper()}"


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
    if protocol not in PROTOCOLS:
        raise ValueError(f"Unsupported protocol: {protocol}")
    fp = (fingerprint or DEFAULT_FINGERPRINT).strip() or DEFAULT_FINGERPRINT
    if fp not in FINGERPRINTS:
        fp = DEFAULT_FINGERPRINT
    server_host = (clean_ip or "").strip() or host
    if protocol == "hysteria2":
        p = _env_int("HYSTERIA2_PUBLIC_PORT", 443)
        return f"hysteria2://{quote(uuid)}@{server_host}:{p}?sni={quote(host)}#{quote(remark)}"
    if protocol == "tuic":
        p = _env_int("TUIC_PUBLIC_PORT", 8445)
        return f"tuic://{quote(uuid)}:{quote(uuid)}@{server_host}:{p}?sni={quote(host)}&congestion_control=bbr&udp_relay_mode=native#{quote(remark)}"
    if protocol == "vmess-ws":
        payload = {
            "v": "2", "ps": remark, "add": server_host, "port": str(port or DEFAULT_PORT),
            "id": uuid, "aid": "0", "scy": "auto", "net": "ws", "type": "none",
            "host": host, "path": "/xray/vmess", "tls": "tls", "sni": host, "fp": fp,
        }
        return "vmess://" + base64.b64encode(json.dumps(payload, separators=(",", ":")).encode()).decode()
    port_val = int(port or (_env_int("REALITY_PUBLIC_PORT", 8443) if protocol == "vless-reality" else DEFAULT_PORT))
    if not (MIN_PORT <= port_val <= MAX_PORT):
        raise ValueError("Invalid port")
    if protocol == "vless-ws":
        path, scheme, transport = f"/xray/vless/{uuid}", "vless", "ws"
    elif protocol == "trojan-ws":
        path, scheme, transport = f"/xray/trojan/{uuid}", "trojan", "ws"
    elif protocol == "xhttp-packet-up":
        path, scheme, transport = "/xhttp-packet-up", "vless", "xhttp"
    elif protocol == "xhttp-stream-up":
        path, scheme, transport = "/xhttp-stream-up", "vless", "xhttp"
    elif protocol == "vless-grpc":
        path, scheme, transport = "/xray/grpc", "vless", "grpc"
    else:
        path, scheme, transport = "/", "vless", "tcp"
    params = {"security": "reality" if protocol == "vless-reality" else "tls",
              "type": transport, "host": host, "path": path, "sni": host, "fp": fp}
    if protocol == "vless-grpc":
        params["serviceName"] = os.environ.get("GRPC_SERVICE_NAME", "pompnet-grpc")
    if protocol == "vless-reality":
        params.update({"pbk": os.environ.get("REALITY_PUBLIC_KEY", ""),
                       "sid": os.environ.get("REALITY_SHORT_ID", ""),
                       "sni": os.environ.get("REALITY_SERVER_NAME", host)})
    if alpn:
        params["alpn"] = alpn
    query = "&".join(f"{k}={quote(str(v))}" for k, v in params.items())
    return f"{scheme}://{quote(uuid)}@{server_host}:{port_val}?{query}#{quote(remark)}"


def vless_link_for_link(link: dict, uid: str, host: str) -> str:
    proto = link.get("protocol", DEFAULT_PROTOCOL)
    return generate_config_link(
        uid,
        host,
        remark=f"MOHAMMAD POMP NET ✦ {link.get('label', '')}",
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
        return False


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
            "label": "MOHAMMAD POMP NET ✦ SIGNATURE NODE",
            "active": True,
            "created_at": datetime.now().isoformat(),
            "used_bytes": 0,
            "limit_bytes": 0,
            "expires_at": None,
            "note": "MOHAMMAD POMP NET ✦ Official default configuration",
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
    sync_native_engines()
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
            group_link_ids = SUBS[sub_id].setdefault("link_ids", [])
            if uid not in group_link_ids and len(group_link_ids) >= MAX_SUB_LINKS:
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
    sync_native_engines()
    log_activity("link", f"وضعیت کانفیگ «{uid[:8]}» به {'فعال' if active else 'غیرفعال'} تغییر یافت", "ok")
    return result


# ── Subscription Formats Generators (Clash & Sing-box) ─────────────────────────
def generate_clash_meta_yaml(links_list: list[tuple[str, dict]], host: str, profile_name: str = "POMP NET MOHAMMAD") -> str:
    proxies_yaml, proxy_names = [], []
    for uid, link in links_list:
        proto = link.get("protocol", "vless-ws")
        name = f"MOHAMMAD POMP NET ✦ {link.get('label', 'Node')} · {proto.upper()}"
        proxy_names.append(name)
        server = (link.get("clean_ip") or "").strip() or host
        fp = link.get("fingerprint") or "chrome"
        if proto == "hysteria2":
            port = _env_int("HYSTERIA2_PUBLIC_PORT", 443)
            proxies_yaml.append(f'''  - name: "{name}"
    type: hysteria2
    server: {server}
    port: {port}
    password: "{uid}"
    sni: {host}
    alpn: [h3]
    skip-cert-verify: false''')
        elif proto == "tuic":
            port = _env_int("TUIC_PUBLIC_PORT", 8445)
            proxies_yaml.append(f'''  - name: "{name}"
    type: tuic
    server: {server}
    port: {port}
    uuid: "{uid}"
    password: "{uid}"
    congestion-controller: bbr
    udp-relay-mode: native
    sni: {host}
    alpn: [h3]
    skip-cert-verify: false''')
        elif proto == "trojan-ws":
            proxies_yaml.append(f'''  - name: "{name}"
    type: trojan
    server: {server}
    port: {link.get("port") or 443}
    password: "{uid}"
    udp: true
    sni: {host}
    client-fingerprint: {fp}
    network: ws
    ws-opts:
      path: "/xray/trojan/{uid}"
      headers:
        Host: {host}''')
        elif proto == "vmess-ws":
            proxies_yaml.append(f'''  - name: "{name}"
    type: vmess
    server: {server}
    port: {link.get("port") or 443}
    uuid: "{uid}"
    alterId: 0
    cipher: auto
    tls: true
    servername: {host}
    network: ws
    ws-opts:
      path: "/xray/vmess"
      headers:
        Host: {host}''')
        elif proto == "vless-grpc":
            service = os.environ.get("GRPC_SERVICE_NAME", "pompnet-grpc")
            proxies_yaml.append(f'''  - name: "{name}"
    type: vless
    server: {server}
    port: {link.get("port") or 443}
    uuid: "{uid}"
    tls: true
    servername: {host}
    network: grpc
    grpc-opts:
      grpc-service-name: {service}''')
        elif proto == "vless-reality":
            pub = os.environ.get("REALITY_PUBLIC_KEY", "").strip()
            sid = os.environ.get("REALITY_SHORT_ID", "").strip()
            sni = os.environ.get("REALITY_SERVER_NAME", host).strip()
            port = _env_int("REALITY_PUBLIC_PORT", 8443)
            proxies_yaml.append(f'''  - name: "{name}"
    type: vless
    server: {server}
    port: {port}
    uuid: "{uid}"
    network: tcp
    tls: true
    servername: {sni}
    reality-opts:
      public-key: "{pub}"
      short-id: "{sid}"''')
        elif proto in {"xhttp-packet-up", "xhttp-stream-up"}:
            mode = proto.replace("xhttp-", "")
            proxies_yaml.append(f'''  - name: "{name}"
    type: vless
    server: {server}
    port: {link.get("port") or 443}
    uuid: "{uid}"
    udp: true
    tls: true
    sni: {host}
    client-fingerprint: {fp}
    network: xhttp
    xhttp-opts:
      path: "/xhttp-{mode}"''')
        else:
            proxies_yaml.append(f'''  - name: "{name}"
    type: vless
    server: {server}
    port: {link.get("port") or 443}
    uuid: "{uid}"
    udp: true
    tls: true
    sni: {host}
    client-fingerprint: {fp}
    network: ws
    ws-opts:
      path: "/xray/vless/{uid}"
      headers:
        Host: {host}''')
    proxies_str = "\n".join(proxies_yaml) if proxies_yaml else "  []"
    quoted_names = "\n".join(f"      - \"{n}\"" for n in proxy_names)
    return f"""# Generated by POMP NET MOHAMMAD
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
    outbounds, tags = [], []
    for uid, link in links_list:
        proto = link.get("protocol", "vless-ws")
        tag = f"MOHAMMAD POMP NET ✦ {link.get('label', 'Node')} · {proto.upper()}"
        server = (link.get("clean_ip") or "").strip() or host
        tags.append(tag)
        port = link.get("port") or 443
        fp = link.get("fingerprint") or "chrome"
        if proto == "hysteria2":
            outbounds.append({"type":"hysteria2","tag":tag,"server":server,
                "server_port":_env_int("HYSTERIA2_PUBLIC_PORT",443),"password":uid,
                "tls":{"enabled":True,"server_name":host,"alpn":["h3"]}})
            continue
        if proto == "tuic":
            outbounds.append({"type":"tuic","tag":tag,"server":server,
                "server_port":_env_int("TUIC_PUBLIC_PORT",8445),"uuid":uid,"password":uid,
                "congestion_control":"bbr","udp_relay_mode":"native",
                "tls":{"enabled":True,"server_name":host,"alpn":["h3"]}})
            continue
        if proto in {"xhttp-packet-up","xhttp-stream-up"}:
            continue
        tls = {"enabled": True, "server_name": host,
               "utls": {"enabled": True, "fingerprint": fp}}
        if proto == "vless-reality":
            tls["server_name"] = os.environ.get("REALITY_SERVER_NAME", host)
            tls["reality"] = {"enabled": True,
                "public_key": os.environ.get("REALITY_PUBLIC_KEY", ""),
                "short_id": os.environ.get("REALITY_SHORT_ID", "")}
        if proto == "trojan-ws":
            outbounds.append({"type":"trojan","tag":tag,"server":server,"server_port":port,
                "password":uid,"tls":tls,"transport":{"type":"ws","path":f"/xray/trojan/{uid}",
                "headers":{"Host":host}}})
            continue
        if proto == "vmess-ws":
            outbounds.append({"type":"vmess","tag":tag,"server":server,"server_port":port,
                "uuid":uid,"security":"auto","tls":tls,"transport":{"type":"ws",
                "path":"/xray/vmess","headers":{"Host":host}}})
            continue
        if proto == "vless-grpc":
            outbounds.append({"type":"vless","tag":tag,"server":server,"server_port":port,
                "uuid":uid,"tls":tls,"transport":{"type":"grpc",
                "service_name":os.environ.get("GRPC_SERVICE_NAME","pompnet-grpc")}})
            continue
        outbounds.append({"type":"vless","tag":tag,"server":server,"server_port":port,
            "uuid":uid,"tls":tls,"transport":{"type":"ws","path":f"/xray/vless/{uid}",
            "headers":{"Host":host}}})
    if not tags:
        tags = ["direct"]
    return {"version":1,"outbounds":[
        {"type":"selector","tag":"select","outbounds":["auto"]+tags},
        {"type":"urltest","tag":"auto","outbounds":tags,
         "url":"https://www.gstatic.com/generate_204","interval":"3m"},
    ]+outbounds+[{"type":"direct","tag":"direct"}],
    "route":{"rules":[{"geoip":["ir"],"outbound":"direct"},{"geosite":["ir"],"outbound":"direct"}]}}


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


# ── Native runtime and inbound APIs ───────────────────────────────────────────
# سیاست‌های قفل‌شده محصول: بخش اخبار قفل است و شماره کارت قفل است.
LOCKED_NEWS_MESSAGE = "بخش اخبار قفل است"
LOCKED_SUPPORT_CARD_MESSAGE = "شماره کارت قفل است"


async def runtime_capabilities() -> dict:
    """Report only listeners backed by a running native engine."""
    import xray_core
    import singbox_core

    xray_status = xray_core.get_xray_status()
    singbox_status = singbox_core.get_singbox_status()
    xray_inventory = xray_core.build_inbound_inventory(LINKS).get("inbounds", [])
    tags = set(singbox_status.get("inbound_tags") or [])
    singbox_running = bool(singbox_status.get("running"))
    hysteria2_running = singbox_running and "pompnet-hysteria2" in tags
    tuic_running = singbox_running and "pompnet-tuic" in tags
    hysteria2_public_port = _env_int("HYSTERIA2_PUBLIC_PORT", 443)
    tuic_public_port = _env_int("TUIC_PUBLIC_PORT", _env_int("TUIC_LISTEN_PORT", 8445))
    return {
        # Handler support means this app can generate/configure the protocol;
        # live availability remains separately derived from the running engine inventory.
        "supported_protocol_handlers": {
            "vless": True, "vmess": True, "trojan": True,
            "xhttp": True, "grpc": True, "reality": True,
            "hysteria2": bool(hysteria2_running), "tuic": bool(tuic_running),
        },
        "protocols": {
            "vless": any(x.get("protocol") == "vless" for x in xray_inventory),
            "vmess": any(x.get("protocol") == "vmess" for x in xray_inventory),
            "trojan": any(x.get("protocol") == "trojan" for x in xray_inventory),
            "xhttp": any(x.get("transport") == "xhttp" for x in xray_inventory),
            "grpc": any(x.get("transport") == "grpc" for x in xray_inventory),
            "reality": any(x.get("security") == "reality" for x in xray_inventory),
            "hysteria2": bool(hysteria2_running),
            "tuic": bool(tuic_running),
        },
        "udp_443": bool(hysteria2_running and hysteria2_public_port == 443),
        "udp_hysteria2_tuic": bool(singbox_running and (hysteria2_running or tuic_running)),
        "hysteria2_public_port": hysteria2_public_port,
        "tuic_public_port": tuic_public_port,
        "udp_engine_installed": bool(singbox_status.get("installed")),
        "external_connectivity_verified": False,
        "handlers": {"vless-ws": True, "vmess": True, "trojan-ws": True, "xhttp": True},
        "xray_core": bool(xray_status.get("running")),
        "extended_protocols": False,
        "xray": xray_status,
        "singbox": singbox_status,
        "vless-ws": any(x.get("tag") == "pompnet-vless-ws" for x in xray_inventory),
        "vmess-ws": any(x.get("tag") == "pompnet-vmess-ws" for x in xray_inventory),
        "trojan-ws": any(x.get("tag") == "pompnet-trojan-ws" for x in xray_inventory),
        "xhttp-packet-up": any(x.get("tag") == "pompnet-xhttp-packet-up" for x in xray_inventory),
        "xhttp-stream-up": any(x.get("tag") == "pompnet-xhttp-stream-up" for x in xray_inventory),
        "vmess": any(x.get("protocol") == "vmess" for x in xray_inventory),
        "vless-reality": any(x.get("tag") == "pompnet-vless-reality" for x in xray_inventory),
        "hysteria2": bool(hysteria2_running),
        "tuic": bool(tuic_running),
        "xray_inbounds": xray_inventory,
        "singbox_inbounds": [
            {"tag": tag, "managed_by": "sing-box", "enabled": True}
            for tag in sorted(tags)
        ] if singbox_running else [],
    }


@app.get("/api/runtime/capabilities")
async def api_runtime_capabilities(_=Depends(require_auth)):
    return await runtime_capabilities()


@app.get("/api/inbounds")
async def api_inbounds(_=Depends(require_auth)):
    import xray_core
    import singbox_core
    xray_rows = xray_core.build_inbound_inventory(LINKS).get("inbounds", [])
    sb_status = singbox_core.get_singbox_status()
    sb_rows = [
        {"tag": tag, "managed_by": "sing-box", "enabled": True}
        for tag in (sb_status.get("inbound_tags") or [])
    ] if sb_status.get("running") else []
    return {"inbounds": xray_rows + sb_rows, "xray": xray_core.get_xray_status(), "singbox": sb_status}


@app.post("/api/inbounds/sync")
async def api_inbounds_sync(_=Depends(require_auth)):
    import xray_core
    import singbox_core
    xray_result = xray_core.sync_xray(LINKS)
    singbox_result = singbox_core.sync_singbox(LINKS)
    return {
        "ok": bool(xray_result.get("running") or not xray_result.get("error")),
        "xray": xray_result,
        "singbox": singbox_result,
        "inbounds": xray_core.build_inbound_inventory(LINKS).get("inbounds", []),
    }


@app.get("/api/xray/status")
async def api_xray_status(_=Depends(require_auth)):
    import xray_core
    return xray_core.get_xray_status()


# ── Backup / Restore ──────────────────────────────────────────────────────────
@app.get("/api/backup")
async def download_backup(_=Depends(require_auth)):
    async with LINKS_LOCK, SUBS_LOCK:
        data = {
            "version": APP_VERSION,
            "exported_at": datetime.now().isoformat(),
            "links": dict(LINKS),
            "subs": dict(SUBS),
            "telegram": {k: v for k, v in BOT_SETTINGS.items() if k != "token"},
            "representatives": dict(REPRESENTATIVES),
            "news": dict(NEWS),
            "support_info": {**dict(SUPPORT_INFO), "card_number": ""},
            "author": "POMP NET MOHAMMAD",
        }
    content = json.dumps(data, ensure_ascii=False, indent=2)
    filename = f"POMP NET MOHAMMAD_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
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
    new_representatives = body.get("representatives", {})
    new_news = body.get("news", {})
    if not isinstance(new_links, dict):
        raise HTTPException(status_code=400, detail="فرمت فایل بکاپ نامعتبر است")

    async with LINKS_LOCK, SUBS_LOCK:
        LINKS.clear()
        LINKS.update(new_links)
        SUBS.clear()
        SUBS.update(new_subs)
        if "representatives" in body:
            if not isinstance(new_representatives, dict):
                raise HTTPException(status_code=400, detail="فرمت نمایندگان در بکاپ نامعتبر است")
            REPRESENTATIVES.clear()
            REPRESENTATIVES.update(new_representatives)
        # The official news archive is read-only and cannot be overwritten by restore.
        if "telegram" in body and isinstance(body["telegram"], dict):
            imported_telegram = dict(body["telegram"])
            imported_telegram.pop("token", None)
            BOT_SETTINGS.update(imported_telegram)

    await save_state()
    sync_native_engines()
    log_activity("restore", f"بکاپ بازیابی شد: {len(LINKS)} کانفیگ و {len(SUBS)} گروه", "ok")
    return {"ok": True, "links_restored": len(LINKS), "subs_restored": len(SUBS), "representatives_restored": len(REPRESENTATIVES), "news_restored": False, "support_card_restored": False}


# ── Subscriptions ─────────────────────────────────────────────────────────────
@app.get("/sub/{uuid}")
@app.get("/sub/{uuid}/clash")
@app.get("/sub/{uuid}/singbox")
async def subscription_single(uuid: str, request: Request):
    if "text/html" in request.headers.get("accept", "").lower() and not request.url.path.endswith(("/clash", "/singbox")):
        async with LINKS_LOCK:
            exists = uuid in LINKS
        if not exists:
            raise HTTPException(status_code=404, detail="Config not found")
        return RedirectResponse(url=f"/portal/{uuid}", status_code=307)
    async with LINKS_LOCK:
        link = LINKS.get(uuid)
    if not link or not is_link_allowed(link):
        raise HTTPException(status_code=404, detail="Config not found or inactive")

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
        "support-url": "https://t.me/NovaTunneli",
        "profile-update-interval": "12",
        "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
        "profile-web-page-url": f"https://{host}/portal/{uuid}",
        "Subscription-UserInfo": f"upload={used}; download=0; total={total}; expire={exp_ts}",
    }
    headers.update({"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0", "Pragma": "no-cache", "Expires": "0"})
    return Response(content=b64, media_type="text/plain", headers=headers)


@app.get("/sub-group/{uuid_key}")
@app.get("/sub-group/{uuid_key}/clash")
@app.get("/sub-group/{uuid_key}/singbox")
async def sub_group_subscription(uuid_key: str, request: Request):
    if "text/html" in request.headers.get("accept", "").lower() and not request.url.path.endswith(("/clash", "/singbox")):
        return RedirectResponse(url=f"/p/{uuid_key}", status_code=307)
    async with SUBS_LOCK:
        sub = next((s for s in SUBS.values() if s.get("uuid_key") == uuid_key), None)
    if not sub:
        raise HTTPException(status_code=404, detail="Group not found")

    if sub.get("password_hash"):
        pw = request.query_params.get("pw", "")
        if not verify_password(pw, sub["password_hash"]):
            raise HTTPException(status_code=403, detail="Password required or incorrect")

    host = get_host(request)
    link_ids = sub.get("link_ids", [])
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
        "support-url": "https://t.me/NovaTunneli",
        "profile-update-interval": "12",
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

    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="180" height="58" viewBox="0 0 180 58">'
        '<rect width="180" height="58" rx="10" fill="#171020"/>'
        '<path d="M5 45L175 12M0 20L160 55" stroke="#8b35ff" stroke-width="2" opacity=".35"/>'
        f'<text x="90" y="39" text-anchor="middle" font-family="monospace" font-size="27" font-weight="bold" letter-spacing="5" fill="#e9d8ff">{code}</text>'
        '</svg>'
    )
    image = "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return {"captcha_id": cid, "captcha_image": image}


@app.post("/api/login")
async def api_login(request: Request):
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
        "username": AUTH["username"] if await is_valid_session(request.cookies.get(SESSION_COOKIE)) else None,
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
    if new_password and len(new_password) < 6:
        raise HTTPException(status_code=400, detail="رمز جدید باید حداقل ۶ کاراکتر باشد")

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
    if token:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        TELEGRAM_TOKEN_FILE.write_text(token, encoding="utf-8")
        os.chmod(TELEGRAM_TOKEN_FILE, 0o600)
        BOT_SETTINGS["token"] = token
    else:
        token = TELEGRAM_TOKEN_FILE.read_text(encoding="utf-8").strip() if TELEGRAM_TOKEN_FILE.exists() else BOT_SETTINGS.get("token", "")
        if token and not TELEGRAM_TOKEN_FILE.exists():
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            TELEGRAM_TOKEN_FILE.write_text(token, encoding="utf-8")
            os.chmod(TELEGRAM_TOKEN_FILE, 0o600)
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

    protocol_counts = {}
    async with LINKS_LOCK:
        for item in LINKS.values():
            protocol = str(item.get("protocol", "unknown"))
            protocol_counts[protocol] = protocol_counts.get(protocol, 0) + 1

    return {
        "protocol_counts": protocol_counts,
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
    if protocol not in PROTOCOLS:
        raise HTTPException(status_code=400, detail="پروتکل پیاده‌سازی نشده است")
    if port is not None:
        try:
            if not (MIN_PORT <= int(port) <= MAX_PORT):
                raise HTTPException(status_code=400, detail="پورت باید بین 1 و 65535 باشد")
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="پورت نامعتبر است")
    if sub_id:
        sub_check = SUBS.get(sub_id)
        if not sub_check:
            raise HTTPException(status_code=404, detail="گروه اشتراک یافت نشد")
        if len(sub_check.get("link_ids", [])) >= MAX_SUB_LINKS:
            raise HTTPException(status_code=400, detail=f"هر گروه حداکثر {MAX_SUB_LINKS} کانفیگ می‌پذیرد")
    label = str(label or "").strip() or generate_config_label()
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

    if protocol in {"hysteria2", "tuic"} and (
        final_limit_bytes > 0 or int(ip_limit or 0) > 0 or final_speed_bytes > 0
    ):
        raise HTTPException(
            status_code=400,
            detail="برای Hysteria2/TUIC فعلاً محدودیت حجم، IP و سرعت قابل اعمال نیست؛ برای جلوگیری از اشتراک غیرواقعی، این کنترل‌ها را صفر بگذارید یا از VLESS/VMess/Trojan استفاده کنید.",
        )

    if protocol not in PROTOCOLS:
        raise HTTPException(status_code=400, detail="پروتکل پیاده‌سازی نشده است")
    proto = protocol
    if port is not None and not (MIN_PORT <= int(port) <= MAX_PORT):
        raise HTTPException(status_code=400, detail="پورت باید بین 1 و 65535 باشد")
    fp = (fingerprint or DEFAULT_FINGERPRINT).strip()
    if fp not in FINGERPRINTS:
        fp = DEFAULT_FINGERPRINT

    link_data = {
        "label": label or "MOHAMMAD POMP NET ✦ VIOLET PHANTOM",
        "active": True,
        "created_at": datetime.now().isoformat(),
        "used_bytes": 0,
        "limit_bytes": final_limit_bytes,
        "expires_at": final_expires_at,
        "note": note,
        "sub_id": sub_id,
        "owner_rep_id": (SUBS.get(sub_id, {}).get("owner_rep_id") if sub_id else None),
        "protocol": proto,
        "fingerprint": fp,
        "alpn": (alpn or "").strip(),
        "port": port or DEFAULT_PORT,
        "ip_limit": max(0, int(ip_limit or 0)),
        "speed_limit_bytes": final_speed_bytes,
        "clean_ip": (clean_ip or "").strip(),
    }

    async with LINKS_LOCK:
        LINKS[uid] = link_data

    if sub_id:
        async with SUBS_LOCK:
            sub = SUBS.get(sub_id)
            if sub:
                group_link_ids = sub.setdefault("link_ids", [])
                if len(group_link_ids) >= MAX_SUB_LINKS:
                    async with LINKS_LOCK:
                        LINKS.pop(uid, None)
                    raise HTTPException(status_code=400, detail=f"گروه حداکثر {MAX_SUB_LINKS} کانفیگ می‌پذیرد")
                if uid not in group_link_ids:
                    group_link_ids.append(uid)
                if sub.get("owner_rep_id"):
                    link_data["owner_rep_id"] = sub["owner_rep_id"]

    await save_state()
    sync_native_engines()
    log_activity("create", f"کانفیگ «{label}» ({proto}) ساخته شد", "ok")
    return uid, link_data


async def reset_link_usage_helper(uid: str):
    async with LINKS_LOCK:
        link = LINKS.get(uid)
        if not link:
            return None
        link["used_bytes"] = 0
    await save_state()
    sync_native_engines()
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
    sync_native_engines()
    log_activity("renew", f"کانفیگ «{link.get('label', uid[:8])}» برای {int(days)} روز تمدید شد", "ok")
    return link


@app.post("/api/links")
async def create_link(request: Request, _=Depends(require_auth)):
    body = await request.json()
    uid, link_data = await make_link(
        label=str(body.get("label", "")).strip(),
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

        next_protocol = str(body.get("protocol", link.get("protocol", "")))
        control_fields_changed = any(
            key in body for key in ("protocol", "limit_value", "ip_limit", "speed_limit_value")
        )
        if next_protocol in {"hysteria2", "tuic"} and control_fields_changed:
            next_limit = (
                parse_size_to_bytes(float(body.get("limit_value") or 0), body.get("limit_unit", "GB"))
                if "limit_value" in body else int(link.get("limit_bytes") or 0)
            )
            next_ip_limit = int(body.get("ip_limit") or 0) if "ip_limit" in body else int(link.get("ip_limit") or 0)
            next_speed_limit = (
                parse_speed_to_bytes(float(body.get("speed_limit_value") or 0), body.get("speed_limit_unit", "Mbps"))
                if "speed_limit_value" in body else int(link.get("speed_limit_bytes") or 0)
            )
            if next_limit > 0 or next_ip_limit > 0 or next_speed_limit > 0:
                raise HTTPException(
                    status_code=400,
                    detail="برای Hysteria2/TUIC فعلاً محدودیت حجم، IP و سرعت قابل اعمال نیست؛ برای جلوگیری از اشتراک غیرواقعی، این کنترل‌ها را صفر بگذارید یا از VLESS/VMess/Trojan استفاده کنید.",
                )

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
            proto = str(body["protocol"])
            if proto not in PROTOCOLS:
                raise HTTPException(status_code=400, detail="پروتکل پیاده‌سازی نشده است")
            link["protocol"] = proto
        if "fingerprint" in body:
            fp = str(body["fingerprint"]).strip()
            if fp in FINGERPRINTS:
                link["fingerprint"] = fp
        if "alpn" in body:
            link["alpn"] = str(body["alpn"]).strip()
        if "port" in body:
            new_port = int(body["port"] or DEFAULT_PORT)
            if not (MIN_PORT <= new_port <= MAX_PORT):
                raise HTTPException(status_code=400, detail="پورت نامعتبر است")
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
    sync_native_engines()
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
            link_ids = list(sub.get("link_ids", []))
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
                raise HTTPException(status_code=400, detail=f"هر گروه حداکثر {MAX_SUB_LINKS} کانفیگ می‌پذیرد")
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

    async with SUBS_LOCK:
        sub = SUBS.get(sub_id)
        if not sub:
            raise HTTPException(status_code=404, detail="گروه یافت نشد")
        if not isinstance(link_id, str):
            raise HTTPException(status_code=400, detail="شناسه کانفیگ نامعتبر است")
        async with LINKS_LOCK:
            if link_id not in LINKS:
                raise HTTPException(status_code=404, detail="کانفیگ یافت نشد")
        lids = sub.setdefault("link_ids", [])
        if action == "add" and link_id not in lids:
            if len(lids) >= MAX_SUB_LINKS:
                raise HTTPException(status_code=400, detail=f"هر گروه حداکثر {MAX_SUB_LINKS} کانفیگ می‌پذیرد")
            lids.append(link_id)
        elif action == "remove" and link_id in lids:
            lids.remove(link_id)

    await save_state()
    return {"ok": True}


# ── Subscriber Public Page (/p/{uuid_key}) ────────────────────────────────────
@app.get("/portal/{uuid}", response_class=HTMLResponse)
async def single_public_portal(uuid: str):
    async with LINKS_LOCK:
        if uuid not in LINKS:
            raise HTTPException(status_code=404, detail="اشتراک یافت نشد")
    from pages import get_public_page_html
    return HTMLResponse(content=get_public_page_html(uuid))


@app.get("/p/{uuid_key}", response_class=HTMLResponse)
async def public_sub_page(uuid_key: str, request: Request):
    from pages import get_public_page_html
    return HTMLResponse(content=get_public_page_html(uuid_key))


@app.get("/api/public/sub/{uuid_key}")
async def public_sub_data(uuid_key: str, request: Request):
    pw = request.query_params.get("p", request.query_params.get("pw", ""))
    async with LINKS_LOCK:
        single_link = LINKS.get(uuid_key)
    if single_link:
        host = get_host(request)
        used = int(single_link.get("used_bytes", 0) or 0)
        limit = int(single_link.get("limit_bytes", 0) or 0)
        expired = is_link_expired(single_link)
        active = bool(single_link.get("active", True)) and not expired
        item = {
            "label": single_link.get("label", "POMP NET MOHAMMAD"),
            "protocol": single_link.get("protocol", DEFAULT_PROTOCOL),
            "vless_link": vless_link_for_link(single_link, uuid_key, host) if active else "",
            "sub_url": f"https://{host}:443/sub/{uuid_key}",
            "active": active, "expired": expired, "used_bytes": used,
            "limit_bytes": limit, "used_fmt": fmt_bytes(used),
            "connections": sum(1 for x in connections.values() if x.get("uuid") == uuid_key),
        }
        return {
            "locked": False, "is_single": True, "name": item["label"],
            "desc": "", "links": [item], "total_used": used, "total_limit": limit,
            "total_used_fmt": fmt_bytes(used), "active_connections": item["connections"],
            "sub_url": item["sub_url"],
        }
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
        for lid in sub.get("link_ids", []):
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



# ── First-run setup, read-only archive, support and representative accounts ────
async def require_rep_auth(request: Request):
    token = request.cookies.get(REP_SESSION_COOKIE)
    session = REP_SESSIONS.get(token or "")
    if not session or session[1] < time.time():
        if token:
            REP_SESSIONS.pop(token, None)
        raise HTTPException(status_code=401, detail="نماینده وارد نشده است")
    rep = REPRESENTATIVES.get(session[0])
    if not rep or rep.get("status") != "active":
        raise HTTPException(status_code=401, detail="حساب نماینده غیرفعال است")
    return rep


def _get_support_card_number() -> str:
    return ""


def _rep_safe(rep: dict) -> dict:
    return {k: v for k, v in rep.items() if k != "password_hash"}


def _rep_can(rep: dict, permission: str):
    if permission not in (rep.get("permissions") or []):
        raise HTTPException(status_code=403, detail="دسترسی لازم برای این عملیات وجود ندارد")


@app.get("/api/auth/status")
async def auth_setup_status():
    return {"setup_completed": bool(ADMIN_SETUP_COMPLETED), "username_required": True}


@app.post("/api/auth/initialize")
async def initialize_admin(request: Request):
    global ADMIN_SETUP_COMPLETED
    if ADMIN_SETUP_COMPLETED:
        raise HTTPException(status_code=409, detail="راه‌اندازی اولیه قبلاً انجام شده است")
    body = await request.json()
    bootstrap = str(body.get("bootstrap_password", ""))
    if not verify_password(bootstrap, AUTH.get("password_hash", "")):
        raise HTTPException(status_code=401, detail="رمز راه‌اندازی اولیه نادرست است")
    username = str(body.get("username", "")).strip()
    password = str(body.get("new_password", ""))
    if len(username) < 3 or len(username) > 64 or len(password) < 12:
        raise HTTPException(status_code=400, detail="نام کاربری نامعتبر یا رمز جدید کوتاه است")
    AUTH["username"] = username
    AUTH["password_hash"] = hash_password(password)
    ADMIN_SETUP_COMPLETED = True
    try:
        INITIAL_CREDENTIALS_FILE.unlink(missing_ok=True)
    except Exception:
        pass
    await save_state()
    return {"ok": True, "username": username, "admin_setup_completed": True}


@app.get("/api/support-info")
async def support_info():
    return {"cardholder": SUPPORT_INFO.get("cardholder", "آقای محمدی"), "card_number": "", "read_only": True}


@app.post("/api/admin/support-card")
async def locked_support_card(request: Request, _=Depends(require_auth)):
    raise HTTPException(status_code=403, detail="بخش شماره کارت قفل است و فقط از درگاه پرداخت امن پشتیبانی می‌کند")


@app.get("/api/admin/news")
async def list_official_news(_=Depends(require_auth)):
    return {"news": list(NEWS.values()), "read_only": True}


@app.post("/api/admin/news")
async def create_official_news(request: Request, _=Depends(require_auth)):
    raise HTTPException(status_code=403, detail="بخش اخبار قفل است؛ آرشیو رسمی فقط‌خواندنی است")


@app.patch("/api/admin/news/{news_id}")
async def edit_official_news(news_id: str, request: Request, _=Depends(require_auth)):
    raise HTTPException(status_code=403, detail="آرشیو رسمی فقط‌خواندنی است")


@app.delete("/api/admin/news/{news_id}")
async def delete_official_news(news_id: str, _=Depends(require_auth)):
    raise HTTPException(status_code=403, detail="آرشیو رسمی فقط‌خواندنی است")


@app.post("/api/representatives")
async def create_representative(request: Request, _=Depends(require_auth)):
    body = await request.json()
    rep_id = secrets.token_urlsafe(12)
    rep = {
        "id": rep_id, "name": str(body.get("name", "")).strip()[:80],
        "phone": str(body.get("phone", "")).strip()[:32],
        "city": str(body.get("city", "")).strip()[:80],
        "commission": max(0.0, min(100.0, float(body.get("commission", 0) or 0))),
        "note": str(body.get("note", "")).strip()[:500],
        "status": "pending", "permissions": ["profile"],
        "created_at": datetime.now().isoformat(),
    }
    if not rep["name"]:
        raise HTTPException(status_code=400, detail="نام نماینده الزامی است")
    REPRESENTATIVES[rep_id] = rep
    await save_state()
    return {"ok": True, "representative": _rep_safe(rep)}


@app.get("/api/representatives")
async def list_representatives(_=Depends(require_auth)):
    return {"representatives": [_rep_safe(x) for x in REPRESENTATIVES.values()]}


@app.patch("/api/representatives/{rep_id}")
async def update_representative(rep_id: str, request: Request, _=Depends(require_auth)):
    body = await request.json()
    rep = REPRESENTATIVES.get(rep_id)
    if not rep:
        raise HTTPException(status_code=404, detail="نماینده پیدا نشد")
    for key in ("name", "phone", "city", "note", "status", "permissions"):
        if key in body:
            rep[key] = body[key]
    if "commission" in body:
        rep["commission"] = max(0.0, min(100.0, float(body["commission"])))
    await save_state()
    return {"ok": True, "representative": _rep_safe(rep)}


@app.delete("/api/representatives/{rep_id}")
async def delete_representative(rep_id: str, _=Depends(require_auth)):
    if REPRESENTATIVES.pop(rep_id, None) is None:
        raise HTTPException(status_code=404, detail="نماینده پیدا نشد")
    for token, value in list(REP_SESSIONS.items()):
        if value[0] == rep_id:
            REP_SESSIONS.pop(token, None)
    for link in LINKS.values():
        if link.get("owner_rep_id") == rep_id:
            link["owner_rep_id"] = None
    for sub in SUBS.values():
        if sub.get("owner_rep_id") == rep_id:
            sub["owner_rep_id"] = None
    await save_state()
    return {"ok": True}


@app.post("/api/representatives/{rep_id}/credentials")
async def provision_representative_credentials(rep_id: str, request: Request, _=Depends(require_auth)):
    body = await request.json()
    rep = REPRESENTATIVES.get(rep_id)
    if not rep:
        raise HTTPException(status_code=404, detail="نماینده پیدا نشد")
    username = str(body.get("username", "")).strip()
    if len(username) < 3:
        raise HTTPException(status_code=400, detail="نام کاربری حداقل سه حرف باشد")
    temporary_password = secrets.token_urlsafe(15)
    rep.update({"username": username, "password_hash": hash_password(temporary_password),
                "status": "active", "must_change_password": True})
    rep.setdefault("permissions", ["profile", "configs", "subscriptions", "reports"])
    await save_state()
    return {"ok": True, "username": username, "temporary_password": temporary_password}


@app.post("/api/representative/login")
async def representative_login(request: Request):
    body = await request.json()
    username, password = str(body.get("username", "")).strip(), str(body.get("password", ""))
    rep = next((r for r in REPRESENTATIVES.values() if r.get("username") == username), None)
    if not rep or rep.get("status") != "active" or not verify_password(password, rep.get("password_hash", "")):
        raise HTTPException(status_code=401, detail="نام کاربری یا رمز نماینده نادرست است")
    token = secrets.token_urlsafe(32)
    REP_SESSIONS[token] = (rep["id"], time.time() + SESSION_TTL)
    response = JSONResponse({"ok": True, "representative": _rep_safe(rep)})
    response.set_cookie(REP_SESSION_COOKIE, token, max_age=SESSION_TTL, httponly=True,
                        secure=request.url.scheme == "https", samesite="lax", path="/")
    return response


@app.get("/api/representative/me")
async def representative_me(rep=Depends(require_rep_auth)):
    return {"representative": _rep_safe(rep)}


@app.post("/api/representative/change-password")
async def representative_change_password(request: Request, rep=Depends(require_rep_auth)):
    body = await request.json()
    if not verify_password(str(body.get("current_password", "")), rep.get("password_hash", "")):
        raise HTTPException(status_code=400, detail="رمز فعلی نادرست است")
    password = str(body.get("new_password", ""))
    if len(password) < 12:
        raise HTTPException(status_code=400, detail="رمز جدید باید حداقل ۱۲ کاراکتر باشد")
    stored_rep = REPRESENTATIVES.get(rep.get("id"), rep)
    stored_rep["password_hash"] = hash_password(password)
    stored_rep["must_change_password"] = False
    current = request.cookies.get(REP_SESSION_COOKIE)
    for token, value in list(REP_SESSIONS.items()):
        if value[0] == rep["id"] and token != current:
            REP_SESSIONS.pop(token, None)
    await save_state()
    return {"ok": True}


@app.post("/api/representative/links")
async def representative_create_link(request: Request, rep=Depends(require_rep_auth)):
    _rep_can(rep, "configs")
    body = await request.json()
    uid, item = await make_link(
        label=str(body.get("label", "")).strip() or generate_config_label(),
        limit_value=float(body.get("limit_value", 0) or 0),
        limit_unit=str(body.get("limit_unit", "GB")),
        expires_days=float(body.get("expires_days", 0) or 0),
        protocol=str(body.get("protocol", DEFAULT_PROTOCOL)),
        port=int(body.get("port", DEFAULT_PORT) or DEFAULT_PORT),
    )
    item["owner_rep_id"] = rep["id"]
    await save_state()
    return {"ok": True, "uuid": uid, "link": item}


@app.get("/api/representative/links")
async def representative_list_links(rep=Depends(require_rep_auth)):
    _rep_can(rep, "configs")
    items = [{"uuid": uid, **item} for uid, item in LINKS.items() if item.get("owner_rep_id") == rep["id"]]
    return {"count": len(items), "links": items}


@app.patch("/api/representative/links/{uid}")
async def representative_update_link(uid: str, request: Request, rep=Depends(require_rep_auth)):
    _rep_can(rep, "configs")
    item = LINKS.get(uid)
    if not item or item.get("owner_rep_id") != rep["id"]:
        raise HTTPException(status_code=404, detail="کانفیگ پیدا نشد")
    body = await request.json()
    if "active" in body:
        item["active"] = bool(body["active"])
    if "label" in body:
        item["label"] = str(body["label"])[:100]
    await save_state()
    return {"ok": True, "link": item}


@app.post("/api/representative/subs")
async def representative_create_sub(request: Request, rep=Depends(require_rep_auth)):
    _rep_can(rep, "subscriptions")
    body = await request.json()
    sid, sub = await create_sub_group(str(body.get("name", "گروه نماینده")), str(body.get("desc", "")))
    sub["owner_rep_id"] = rep["id"]
    await save_state()
    return {"ok": True, "sub_id": sid}


@app.get("/api/representative/subs")
async def representative_list_subs(rep=Depends(require_rep_auth)):
    _rep_can(rep, "subscriptions")
    return {"count": sum(1 for x in SUBS.values() if x.get("owner_rep_id") == rep["id"]),
            "subs": [{"sub_id": sid, **x} for sid, x in SUBS.items() if x.get("owner_rep_id") == rep["id"]]}


@app.post("/api/representative/subs/{sub_id}/links")
async def representative_assign_sub_link(sub_id: str, request: Request, rep=Depends(require_rep_auth)):
    _rep_can(rep, "subscriptions")
    sub = SUBS.get(sub_id)
    if not sub or sub.get("owner_rep_id") != rep["id"]:
        raise HTTPException(status_code=404, detail="گروه پیدا نشد")
    body = await request.json()
    uid = str(body.get("link_id", ""))
    link = LINKS.get(uid)
    if not link or link.get("owner_rep_id") != rep["id"]:
        raise HTTPException(status_code=404, detail="کانفیگ پیدا نشد")
    changed = await set_link_sub(uid, sub_id if body.get("action", "add") == "add" else None)
    if not changed:
        raise HTTPException(status_code=400, detail="ظرفیت گروه به ۵۰۰ کانفیگ رسیده است")
    return {"ok": True}


@app.get("/api/representative/reports")
async def representative_reports(rep=Depends(require_rep_auth)):
    _rep_can(rep, "reports")
    owned = [x for x in LINKS.values() if x.get("owner_rep_id") == rep["id"]]
    return {"links": len(owned), "active": sum(1 for x in owned if is_link_allowed(x)),
            "traffic_bytes": sum(int(x.get("used_bytes", 0) or 0) for x in owned)}


@app.get("/representative/login", response_class=HTMLResponse)
async def representative_login_page():
    return HTMLResponse("<!doctype html><html lang='fa' dir='rtl'><meta charset='utf-8'><title>ورود نماینده</title><form id='rep-login-form'><input id='rep-username'><input id='rep-password' type='password'><button>ورود</button></form></html>")


@app.get("/representative", response_class=HTMLResponse)
async def representative_portal(request: Request):
    token = request.cookies.get(REP_SESSION_COOKIE)
    session = REP_SESSIONS.get(token or "")
    if not session or session[1] < time.time():
        return RedirectResponse("/representative/login", status_code=307)
    return HTMLResponse('<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8"><main><h1>POMP NET MOHAMMAD · پنل نماینده</h1><section><form id="rep-config-form"><input name="label"><button>ساخت کانفیگ</button></form></section><section><form id="rep-sub-form"><input name="name"><button>ساخت اشتراک</button></form></section><section id="rep-reports"></section></main><script>fetch("/api/representative/links");fetch("/api/representative/reports");</script></html>')


@app.get("/assets/pompnet-login.svg")
async def pompnet_login_asset():
    return Response(content='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128"><rect width="128" height="128" rx="28" fill="#08050f"/><path d="M32 96V30h36c20 0 30 12 30 29S88 88 68 88H52v8z" fill="#9b5cff"/></svg>', media_type="image/svg+xml")


# ── HTML Views ────────────────────────────────────────────────────────────────
@app.get("/demo")
async def demo_entry():
    if os.environ.get("POMP_DEMO_MODE", "").strip().lower() in {"1", "true", "yes"}:
        return RedirectResponse(url="/login", status_code=307)
    raise HTTPException(status_code=404, detail="Demo mode is disabled")


@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    if await is_valid_session(request.cookies.get(SESSION_COOKIE)):
        return RedirectResponse(url="/dashboard")

    from pages import LOGIN_HTML, POMP_LOGIN_LOGO_URI
    captcha = await get_captcha()
    cid = captcha["captcha_id"]
    image = captcha["captcha_image"]
    html = LOGIN_HTML.replace("__CAPTCHA_ID__", cid).replace("__CAPTCHA_IMAGE__", image).replace("__CAPTCHA_CODE__", "").replace("__WELCOME_HIDDEN__", " hidden" if ADMIN_SETUP_COMPLETED else "") .replace("__LOGIN_HIDDEN__", " hidden" if not ADMIN_SETUP_COMPLETED else "").replace("__POMP_LOGO_URI__", POMP_LOGIN_LOGO_URI)
    return HTMLResponse(content=html)


@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request):
    if not await is_valid_session(request.cookies.get(SESSION_COOKIE)):
        return RedirectResponse(url="/login")
    from pages import DASHBOARD_HTML, POMP_SIDEBAR_LOGO_URI, POMP_MOBILE_LOGO_URI
    x_url = os.environ.get("POMP_X_URL", "").strip()
    x_host = (urlsplit(x_url).hostname or "").lower() if x_url else ""
    if x_host not in {"x.com", "www.x.com", "twitter.com", "www.twitter.com"}:
        x_url = ""
    x_label = ("@" + (urlsplit(x_url).path.strip("/").split("/")[0])) if x_url else "هنوز تنظیم نشده"
    domain = get_host(request)
    html = (DASHBOARD_HTML
            .replace("__POMP_LOGO_URI__", POMP_SIDEBAR_LOGO_URI)
            .replace("__POMP_MOBILE_MARK_URI__", POMP_MOBILE_LOGO_URI)
            .replace("__POMP_PUBLIC_DOMAIN__", domain)
            .replace("__POMP_X_URL__", x_url or "#")
            .replace("__POMP_X_LABEL__", x_label))
    return HTMLResponse(content=html)


# ── WebSocket & XHTTP Route Mounting ──────────────────────────────────────────
from relay_vless import websocket_tunnel
app.add_api_websocket_route("/ws/{uuid}", websocket_tunnel)
app.add_api_websocket_route("/trojan/{uuid}", websocket_tunnel)


async def _xray_vless_bridge(ws: WebSocket, uid: str):
    return await websocket_tunnel(ws, uid)


async def _xray_trojan_bridge(ws: WebSocket, uid: str):
    return await websocket_tunnel(ws, uid)


app.add_api_websocket_route("/xray/vless/{uid}", _xray_vless_bridge)
app.add_api_websocket_route("/xray/trojan/{uid}", _xray_trojan_bridge)

from xhttp_siz10 import router as xhttp_router
app.include_router(xhttp_router)
