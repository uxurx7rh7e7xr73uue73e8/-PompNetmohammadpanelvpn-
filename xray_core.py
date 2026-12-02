"""Managed Xray Core lifecycle and truthful inbound inventory for POMP NET MOHAMMAD."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DATA_DIR = Path(os.environ.get("DATA_DIR", "/data"))
XRAY_BINARY = os.environ.get("XRAY_BINARY", "xray")
XRAY_CONFIG = Path(os.environ.get("XRAY_CONFIG", str(DATA_DIR / "xray-config.json")))
XRAY_ENABLED = os.environ.get("XRAY_ENABLED", "true").strip().lower() not in {"0", "false", "no", "off"}
XRAY_TEST_ALLOW_LOOPBACK = os.environ.get("XRAY_TEST_ALLOW_LOOPBACK", "false").strip().lower() in {"1", "true", "yes"}
REALITY_PRIVATE_KEY = os.environ.get("REALITY_PRIVATE_KEY", "").strip()
REALITY_SERVER_NAME = os.environ.get("REALITY_SERVER_NAME", "").strip()
REALITY_SHORT_ID = os.environ.get("REALITY_SHORT_ID", "").strip()
REALITY_LISTEN_PORT = int(os.environ.get("REALITY_LISTEN_PORT", "8443"))
GRPC_SERVICE_NAME = os.environ.get("GRPC_SERVICE_NAME", "pompnet-grpc").strip() or "pompnet-grpc"
NATIVE_USAGE_PROTOCOLS = frozenset({"vmess-ws", "xhttp-packet-up", "xhttp-stream-up", "vless-grpc", "vless-reality"})
UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
_lock = threading.RLock()
_process: subprocess.Popen | None = None
_last_error = ""
_last_user_count = 0


def _link_is_eligible(link: dict[str, Any]) -> bool:
    """Only active, unexpired, non-exhausted users are written into Xray."""
    if not link or not link.get("active", True):
        return False
    try:
        limit = int(link.get("limit_bytes") or 0)
        used = int(link.get("used_bytes") or 0)
        if limit > 0 and used >= limit:
            return False
    except (TypeError, ValueError):
        return False
    expires_at = link.get("expires_at")
    if expires_at:
        try:
            expiry = datetime.fromisoformat(str(expires_at).replace("Z", "+00:00"))
            now = datetime.now(timezone.utc)
            if expiry.tzinfo is None:
                now = now.replace(tzinfo=None)
            if expiry <= now:
                return False
        except (TypeError, ValueError):
            # Invalid expiry must fail closed rather than create a permanent user.
            return False
    return True


def _valid_uuid(uid: Any) -> bool:
    return isinstance(uid, str) and bool(UUID_RE.fullmatch(uid))


def build_xray_config(links: dict[str, dict[str, Any]]) -> dict[str, Any]:
    groups = {
        "vless-ws": [],
        "vmess-ws": [],
        "trojan-ws": [],
        "xhttp-packet-up": [],
        "xhttp-stream-up": [],
        "vless-grpc": [],
        "vless-reality": [],
    }
    for uid, link in links.items():
        if not isinstance(link, dict) or not _link_is_eligible(link) or not _valid_uuid(uid):
            continue
        proto = link.get("protocol")
        if proto in groups:
            if proto == "trojan-ws":
                groups[proto].append({"password": uid, "email": "pompnet-" + uid, "level": 0})
            elif proto == "vmess-ws":
                groups[proto].append({"id": uid, "alterId": 0, "email": "pompnet-" + uid, "level": 0})
            else:
                client = {"id": uid, "email": "pompnet-" + uid, "level": 0}
                if proto == "vless-reality":
                    client["flow"] = "xtls-rprx-vision"
                groups[proto].append(client)

    inbounds = []
    if groups["vless-ws"]:
        inbounds.append({
            "tag": "pompnet-vless-ws", "listen": "127.0.0.1", "port": 10000,
            "protocol": "vless",
            "settings": {"clients": groups["vless-ws"], "decryption": "none"},
            "streamSettings": {
                "network": "ws", "security": "none",
                "wsSettings": {"path": "/vless"},
            },
        })
    if groups["vmess-ws"]:
        inbounds.append({
            "tag": "pompnet-vmess-ws", "listen": "0.0.0.0", "port": 10004,
            "protocol": "vmess", "settings": {"clients": groups["vmess-ws"]},
            "streamSettings": {"network": "ws", "security": "none", "wsSettings": {"path": "/xray/vmess"}},
        })
    if groups["trojan-ws"]:
        inbounds.append({
            "tag": "pompnet-trojan-ws", "listen": "127.0.0.1", "port": 10001,
            "protocol": "trojan",
            "settings": {"clients": groups["trojan-ws"]},
            "streamSettings": {
                "network": "ws", "security": "none",
                "wsSettings": {"path": "/trojan"},
            },
        })
    if groups["vless-grpc"]:
        inbounds.append({
            "tag": "pompnet-vless-grpc", "listen": "0.0.0.0", "port": 10005,
            "protocol": "vless",
            "settings": {"clients": groups["vless-grpc"], "decryption": "none"},
            "streamSettings": {
                "network": "grpc", "security": "none",
                "grpcSettings": {"serviceName": GRPC_SERVICE_NAME, "multiMode": False},
            },
        })

    if groups["vless-reality"] and REALITY_PRIVATE_KEY and REALITY_SERVER_NAME and REALITY_SHORT_ID:
        inbounds.append({
            "tag": "pompnet-vless-reality", "listen": "0.0.0.0", "port": REALITY_LISTEN_PORT,
            "protocol": "vless",
            "settings": {"clients": groups["vless-reality"], "decryption": "none"},
            "streamSettings": {
                "network": "raw", "security": "reality",
                "realitySettings": {
                    "show": False, "dest": os.environ.get("REALITY_DEST", REALITY_SERVER_NAME + ":443"),
                    "xver": 0, "serverNames": [REALITY_SERVER_NAME],
                    "privateKey": REALITY_PRIVATE_KEY, "shortIds": [REALITY_SHORT_ID],
                },
            },
        })

    for mode, port in (("packet-up", 10002), ("stream-up", 10003)):
        proto = "xhttp-" + mode
        clients = groups[proto]
        if clients:
            inbounds.append({
                "tag": "pompnet-xhttp-" + mode, "listen": "0.0.0.0", "port": port,
                "protocol": "vless",
                "settings": {"clients": clients, "decryption": "none"},
                "streamSettings": {
                    "network": "xhttp", "security": "none",
                    "xhttpSettings": {"path": "/xhttp-" + mode, "mode": mode},
                },
            })

    if inbounds:
        # Private StatsService endpoint; never published outside the container.
        inbounds.append({
            "tag": "api", "listen": "127.0.0.1", "port": 10085,
            "protocol": "dokodemo-door",
            "settings": {"address": "127.0.0.1"},
        })

    routing_rules = []
    if inbounds:
        routing_rules.append({
            "type": "field", "inboundTag": ["api"], "outboundTag": "api",
        })
    if XRAY_TEST_ALLOW_LOOPBACK:
        # CI-only exception for the local TCP echo test; disabled in production by default.
        routing_rules.append({
            "type": "field", "ip": ["127.0.0.1/32"],
            "port": "19090", "outboundTag": "direct",
        })
    return {
        "log": {
            "loglevel": "info",
            "access": str(DATA_DIR / "xray-access.log"),
            "error": str(DATA_DIR / "xray-error.log"),
        },
        "api": {"tag": "api", "services": ["StatsService"]},
        "stats": {},
        "policy": {"levels": {"0": {"statsUserUplink": True, "statsUserDownlink": True}}},
        "inbounds": inbounds,
        "outbounds": [{"tag": "direct", "protocol": "freedom", "settings": {}}],
        "routing": {"domainStrategy": "AsIs", "rules": routing_rules},
    }


def build_inbound_inventory(links: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Describe each actual Xray listener generated from eligible persisted users."""
    config = build_xray_config(links)
    inventory = []
    for inbound in config["inbounds"]:
        if inbound.get("tag") == "api":
            continue
        clients = inbound["settings"].get("clients", [])
        stream = inbound["streamSettings"]
        network = stream["network"]
        if network == "ws":
            path = stream["wsSettings"]["path"]
        elif network == "grpc":
            path = "/" + stream["grpcSettings"]["serviceName"]
        elif network == "raw":
            path = ""
        else:
            path = stream["xhttpSettings"]["path"]
        inventory.append({
            "tag": inbound["tag"],
            "protocol": inbound["protocol"],
            "transport": network,
            "listen": inbound["listen"],
            "port": inbound["port"],
            "path": path,
            "mode": stream.get("xhttpSettings", {}).get("mode"),
            "security": stream.get("security", "none"),
            "active_users": len(clients),
            "enabled": bool(clients),
            "managed_by": "xray-core",
        })
    return {"inbounds": inventory, "application_transports": []}


def read_xray_user_traffic() -> dict[str, dict[str, int]]:
    """Read cumulative per-user counters from the private Xray StatsService API."""
    binary = shutil.which(XRAY_BINARY) if os.path.sep not in XRAY_BINARY else XRAY_BINARY
    if not binary or not Path(binary).exists():
        return {}
    result = subprocess.run(
        [
            binary, "api", "statsquery", "--server=127.0.0.1:10085",
            "-pattern", "user>>>pompnet-", "-timeout", "3",
        ],
        capture_output=True, text=True, timeout=6,
    )
    if result.returncode:
        raise RuntimeError((result.stderr or result.stdout or "Xray StatsService query failed")[-800:])
    payload = json.loads(result.stdout or "{}")
    totals: dict[str, dict[str, int]] = {}
    for item in payload.get("stat", []):
        name = str(item.get("name", ""))
        parts = name.split(">>>")
        if len(parts) != 4 or parts[0] != "user" or not parts[1].startswith("pompnet-"):
            continue
        uid = parts[1][len("pompnet-"):]
        if not _valid_uuid(uid) or parts[2] != "traffic" or parts[3] not in {"uplink", "downlink"}:
            continue
        try:
            value = max(0, int(item.get("value", 0)))
        except (TypeError, ValueError):
            continue
        row = totals.setdefault(uid, {"uplink": 0, "downlink": 0})
        row[parts[3]] = value
    return totals

def _write_config(config: dict[str, Any]) -> None:
    XRAY_CONFIG.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix="xray-", suffix=".json", dir=str(XRAY_CONFIG.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(config, f, separators=(",", ":"))
            f.flush()
            os.fsync(f.fileno())
        os.chmod(name, 0o600)
        os.replace(name, XRAY_CONFIG)
    finally:
        try:
            os.unlink(name)
        except FileNotFoundError:
            pass


def _stop_process() -> None:
    global _process
    if _process is not None and _process.poll() is None:
        _process.terminate()
        try:
            _process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            _process.kill()
            _process.wait(timeout=3)
    _process = None


def sync_xray(links: dict[str, dict[str, Any]]) -> dict[str, Any]:
    global _process, _last_error, _last_user_count
    with _lock:
        config = build_xray_config(links)
        _last_user_count = sum(len(x.get("settings", {}).get("clients", [])) for x in config["inbounds"])
        if not XRAY_ENABLED:
            _stop_process()
            _last_error = "disabled by XRAY_ENABLED"
            return get_xray_status()
        binary = shutil.which(XRAY_BINARY) if os.path.sep not in XRAY_BINARY else XRAY_BINARY
        if not binary or not Path(binary).exists():
            _last_error = "Xray binary not found: " + XRAY_BINARY
            return get_xray_status()
        _write_config(config)
        if not config["inbounds"]:
            _stop_process()
            _last_error = ""
            return get_xray_status()
        check = subprocess.run(
            [binary, "run", "-test", "-config", str(XRAY_CONFIG)],
            capture_output=True, text=True, timeout=15,
        )
        if check.returncode:
            _last_error = (check.stderr or check.stdout or "Xray config validation failed")[-1500:]
            _stop_process()
            return get_xray_status()
        _stop_process()
        _process = subprocess.Popen(
            [binary, "run", "-config", str(XRAY_CONFIG)],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, close_fds=True,
        )
        try:
            _process.wait(timeout=0.15)
            if _process.returncode is not None:
                _last_error = "Xray exited immediately with code " + str(_process.returncode)
                _process = None
                return get_xray_status()
        except subprocess.TimeoutExpired:
            pass
        _last_error = ""
        return get_xray_status()


def get_xray_status() -> dict[str, Any]:
    with _lock:
        binary = shutil.which(XRAY_BINARY) if os.path.sep not in XRAY_BINARY else XRAY_BINARY
        return {
            "enabled": XRAY_ENABLED,
            "installed": bool(binary and Path(binary).exists()),
            "running": _process is not None and _process.poll() is None,
            "managed_users": _last_user_count,
            "config_path": str(XRAY_CONFIG),
            "error": _last_error,
            "note": "Native Xray listeners include WebSocket, XHTTP, gRPC and (when REALITY keys are configured) VLESS REALITY. Public routing and client connectivity must be verified on the deployed host.",
        }


def stop_xray() -> None:
    with _lock:
        _stop_process()
