"""Native sing-box Hysteria2/TUIC server lifecycle for POMP NET MOHAMMAD.

UDP listeners are enabled only when a valid TLS certificate/key pair exists.
User credentials are derived from each persisted panel UUID; no demo users.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DATA_DIR = Path(os.environ.get("DATA_DIR", "/data"))
SINGBOX_BINARY = os.environ.get("SINGBOX_BINARY", "/usr/local/bin/sing-box")
SINGBOX_CONFIG = Path(os.environ.get("SINGBOX_CONFIG", str(DATA_DIR / "sing-box-config.json")))
CERT_FILE = Path(os.environ.get("SINGBOX_CERT_FILE", str(DATA_DIR / "tls" / "fullchain.pem")))
KEY_FILE = Path(os.environ.get("SINGBOX_KEY_FILE", str(DATA_DIR / "tls" / "privkey.pem")))
HY2_PORT = int(os.environ.get("HYSTERIA2_LISTEN_PORT", "8444"))
TUIC_PORT = int(os.environ.get("TUIC_LISTEN_PORT", "8445"))
HY2_PUBLIC_PORT = int(os.environ.get("HYSTERIA2_PUBLIC_PORT", "443"))
TUIC_PUBLIC_PORT = int(os.environ.get("TUIC_PUBLIC_PORT", str(TUIC_PORT)))
_enabled = os.environ.get("SINGBOX_ENABLED", "true").strip().lower() not in {"0", "false", "no", "off"}
_lock = threading.RLock()
_process: subprocess.Popen | None = None
_last_error = ""
_last_count = 0
_last_tags: list[str] = []
_last_config_hash = ""


def _eligible(link: dict[str, Any]) -> bool:
    if not isinstance(link, dict) or not link.get("active", True):
        return False
    try:
        limit = int(link.get("limit_bytes") or 0)
        ip_limit = int(link.get("ip_limit") or 0)
        speed_limit = int(link.get("speed_limit_bytes") or 0)
        # Per-user volume, concurrent-IP and speed accounting are not yet wired
        # to sing-box. Never activate a profile whose requested controls would
        # silently be ignored; unlimited users with expiry remain supported.
        if limit > 0 or ip_limit > 0 or speed_limit > 0:
            return False
    except (TypeError, ValueError):
        return False
    expiry = link.get("expires_at")
    if expiry:
        try:
            dt = datetime.fromisoformat(str(expiry).replace("Z", "+00:00"))
            now = datetime.now(timezone.utc)
            if dt.tzinfo is None:
                now = now.replace(tzinfo=None)
            if dt <= now:
                return False
        except (TypeError, ValueError):
            return False
    return True


def build_singbox_config(links: dict[str, dict[str, Any]]) -> dict[str, Any]:
    hy2, tuic = [], []
    for uid, link in links.items():
        if not _eligible(link):
            continue
        proto = str(link.get("protocol", ""))
        if proto == "hysteria2":
            hy2.append({"name": "pompnet-" + uid, "password": uid})
        elif proto == "tuic":
            tuic.append({"name": "pompnet-" + uid, "uuid": uid, "password": uid})
    inbounds = []
    tls = {"enabled": True, "certificate_path": str(CERT_FILE), "key_path": str(KEY_FILE), "alpn": ["h3"]}
    if hy2:
        inbounds.append({
            "type": "hysteria2", "tag": "pompnet-hysteria2",
            "listen": "::", "listen_port": HY2_PORT, "users": hy2,
            "tls": tls,
            "masquerade": {"type": "proxy", "url": os.environ.get("HYSTERIA2_MASQUERADE_URL", "https://www.cloudflare.com/")},
        })
    if tuic:
        inbounds.append({
            "type": "tuic", "tag": "pompnet-tuic",
            "listen": "::", "listen_port": TUIC_PORT, "users": tuic,
            "tls": tls, "congestion_control": os.environ.get("TUIC_CONGESTION_CONTROL", "bbr"),
            "zero_rtt_handshake": False, "heartbeat": "10s"
        })
    return {
        "log": {"level": "info", "timestamp": True},
        "inbounds": inbounds,
        "outbounds": [{"type": "direct", "tag": "direct"}],
        "route": {"final": "direct"},
    }


def _stop() -> None:
    global _process
    if _process is not None and _process.poll() is None:
        _process.terminate()
        try:
            _process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            _process.kill()
            _process.wait(timeout=3)
    _process = None


def sync_singbox(links: dict[str, dict[str, Any]]) -> dict[str, Any]:
    global _last_error, _last_count, _last_tags, _last_config_hash, _process
    with _lock:
        cfg = build_singbox_config(links)
        _last_count = sum(len(x.get("users", [])) for x in cfg["inbounds"])
        _last_tags = [x["tag"] for x in cfg["inbounds"]]
        binary = shutil.which(SINGBOX_BINARY) if os.path.sep not in SINGBOX_BINARY else SINGBOX_BINARY
        if not _enabled:
            _stop()
            _last_error = "disabled by SINGBOX_ENABLED"
            return get_singbox_status()
        if not binary or not Path(binary).exists():
            _stop()
            _last_error = "sing-box binary not found: " + SINGBOX_BINARY
            return get_singbox_status()
        if not CERT_FILE.is_file() or not KEY_FILE.is_file():
            _stop()
            _last_config_hash = ""
            _last_error = f"TLS certificate/key missing; expected {CERT_FILE} and {KEY_FILE}"
            return get_singbox_status()
        if not cfg["inbounds"]:
            _stop()
            _last_config_hash = ""
            _last_error = ""
            return get_singbox_status()
        config_hash = hashlib.sha256(
            json.dumps(cfg, sort_keys=True, separators=(",", ":")).encode()
            + CERT_FILE.read_bytes() + KEY_FILE.read_bytes()
        ).hexdigest()
        if _process is not None and _process.poll() is None and config_hash == _last_config_hash:
            return get_singbox_status()
        SINGBOX_CONFIG.parent.mkdir(parents=True, exist_ok=True)
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix="sing-box-", suffix=".json", dir=str(SINGBOX_CONFIG.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(cfg, f, separators=(",", ":"))
                f.flush()
                os.fsync(f.fileno())
            os.chmod(tmp, 0o600)
            os.replace(tmp, SINGBOX_CONFIG)
        finally:
            try:
                os.unlink(tmp)
            except FileNotFoundError:
                pass
        check = subprocess.run([binary, "check", "-c", str(SINGBOX_CONFIG)], capture_output=True, text=True, timeout=15)
        if check.returncode:
            _stop()
            _last_error = (check.stderr or check.stdout or "sing-box config validation failed")[-1500:]
            return get_singbox_status()
        _stop()
        _process = subprocess.Popen([binary, "run", "-c", str(SINGBOX_CONFIG)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        _last_config_hash = config_hash
        _last_error = ""
        return get_singbox_status()


def get_singbox_status() -> dict[str, Any]:
    binary = shutil.which(SINGBOX_BINARY) if os.path.sep not in SINGBOX_BINARY else SINGBOX_BINARY
    running = _process is not None and _process.poll() is None
    return {
        "installed": bool(binary and Path(binary).exists()),
        "running": running,
        "managed_users": _last_count,
        "inbound_tags": list(_last_tags),
        "error": _last_error,
        "tls_ready": CERT_FILE.is_file() and KEY_FILE.is_file(),
        "hysteria2_port": HY2_PORT,
        "tuic_port": TUIC_PORT,
        "hysteria2_public_port": HY2_PUBLIC_PORT,
        "tuic_public_port": TUIC_PUBLIC_PORT,
    }


def stop_singbox() -> None:
    with _lock:
        _stop()
