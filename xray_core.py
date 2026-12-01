"""Managed Xray Core integration for POMP NET MOHAMMAD.

Xray terminates the VPN protocols on loopback-only ports. A TLS-terminating
Nginx server on public :443 routes the panel's UUID-specific WS/XHTTP paths to
those local listeners. Nothing is reported as active unless the real binary,
config validation, service and listeners pass.
"""
from __future__ import annotations

import asyncio
import hashlib
try:
    import grp
except ImportError:  # Windows development environments
    grp = None
import json
import os
import re
import shutil
import tempfile
import time
from pathlib import Path
from typing import Any

XRAY_BINARY = os.environ.get("XRAY_BINARY", "xray")
XRAY_CONFIG = Path(os.environ.get("XRAY_CONFIG", "/var/lib/pompnet-xray/config.json"))
NGINX_MAP = Path(os.environ.get("XRAY_NGINX_MAP", "/var/lib/pompnet-xray/nginx-map.conf"))
XRAY_SERVICE = os.environ.get("XRAY_SERVICE", "pompnet-xray")
XRAY_API_SERVER = os.environ.get("XRAY_API_SERVER", "127.0.0.1:10085")
XRAY_API_PORT = int(os.environ.get("XRAY_API_PORT", "10085"))
XRAY_USAGE_STATE = Path(os.environ.get("XRAY_USAGE_STATE", str(Path(os.environ.get("DATA_DIR", "/data")) / "xray-usage.json")) )
NGINX_SERVICE = os.environ.get("NGINX_SERVICE", "nginx")
LOCAL_HOST = os.environ.get("XRAY_LOCAL_HOST", "127.0.0.1")
PORT_START = int(os.environ.get("XRAY_LOCAL_PORT_START", "21000"))
PUBLIC_PORT = int(os.environ.get("XRAY_PUBLIC_PORT", "443"))
AUTO_APPLY = os.environ.get("XRAY_AUTO_APPLY", "0").lower() in {"1", "true", "yes"}
NGINX_ROUTING_READY = os.environ.get("XRAY_NGINX_ROUTING_READY", "0").lower() in {"1", "true", "yes"}
RECONCILE_INTERVAL = max(10, int(os.environ.get("XRAY_RECONCILE_INTERVAL", "30")))
TIMEOUT = 15
MANAGED_MARKER = ".pompnet-managed-by-pompnet"
DEFAULT_MANAGED_CONFIG = Path("/var/lib/pompnet-xray/config.json")


def _active(link: dict) -> bool:
    if not link or not link.get("active", True):
        return False
    if link.get("limit_bytes", 0) and link.get("used_bytes", 0) >= link.get("limit_bytes", 0):
        return False
    expires = link.get("expires_at")
    if expires:
        from datetime import datetime, timezone
        from zoneinfo import ZoneInfo
        try:
            expiry = datetime.fromisoformat(str(expires))
            if expiry.tzinfo is None:
                expiry = expiry.replace(tzinfo=ZoneInfo("Asia/Tehran"))
            if datetime.now(timezone.utc) >= expiry.astimezone(timezone.utc):
                return False
        except (ValueError, TypeError):
            return False
    return True


def build_xray_config(links: dict[str, dict], port_start: int = PORT_START) -> tuple[dict, dict[str, int]]:
    """Build real Xray inbounds and URI->loopback-port routing map."""
    inbounds: list[dict] = []
    route_map: dict[str, int] = {}
    next_port = int(port_start)
    for uid, link in sorted(links.items()):
        if not re.fullmatch(r"[0-9a-fA-F-]{32,36}", str(uid)):
            continue
        if not _active(link):
            continue
        protocol = str(link.get("protocol", "vless-ws"))
        if protocol not in {"vless-ws", "trojan-ws", "xhttp-packet-up", "xhttp-stream-up"}:
            continue
        port = next_port
        next_port += 1
        if next_port > 65000:
            raise ValueError("Too many active links for the configured Xray local port range")
        if protocol == "trojan-ws":
            proto = "trojan"
            settings = {"clients": [{"password": uid, "email": f"pompnet-{uid}"}]}
        else:
            proto = "vless"
            settings = {"clients": [{"id": uid, "email": f"pompnet-{uid}", "level": 0}], "decryption": "none"}

        if protocol in {"vless-ws", "trojan-ws"}:
            path = f"/ws/{uid}"
            stream = {"network": "ws", "security": "none", "wsSettings": {"path": path, "headers": {"Host": "localhost"}}}
            route_map[path] = port
        else:
            mode = "packet-up" if protocol == "xhttp-packet-up" else "stream-up"
            path = f"/xhttp-siz10/{mode}/{uid}"
            stream = {"network": "xhttp", "security": "none", "xhttpSettings": {"path": path, "mode": mode}}
            route_map[path] = port
            route_map[path + "/"] = port

        inbounds.append({
            "tag": f"pompnet-{uid}",
            "listen": LOCAL_HOST,
            "port": port,
            "protocol": proto,
            "settings": settings,
            "streamSettings": stream,
            "sniffing": {"enabled": False},
        })

    # Local-only Xray API is used for real per-user traffic counters.
    inbounds.append({
        "tag": "api-in",
        "listen": "127.0.0.1",
        "port": XRAY_API_PORT,
        "protocol": "dokodemo-door",
        "settings": {"address": "127.0.0.1", "network": "tcp"},
    })
    config = {
        "log": {"loglevel": os.environ.get("XRAY_LOG_LEVEL", "warning")},
        "api": {"tag": "api", "services": ["HandlerService", "StatsService"]},
        "stats": {},
        "policy": {"levels": {"0": {"statsUserUplink": True, "statsUserDownlink": True}}, "system": {"statsInboundUplink": True, "statsInboundDownlink": True}},
        "inbounds": inbounds,
        "outbounds": [{"tag": "direct", "protocol": "freedom"}, {"tag": "blocked", "protocol": "blackhole"}],
        "routing": {"rules": [
            {"type": "field", "inboundTag": ["api-in"], "outboundTag": "api"},
            {"type": "field", "outboundTag": "direct", "network": "tcp,udp"},
        ]},
    }
    return config, route_map


def build_nginx_map(route_map: dict[str, int]) -> str:
    lines = [
        "# Generated by POMP NET MOHAMMAD. Include inside nginx http {} context.",
        "map $uri $pompnet_xray_backend {",
        "    default 127.0.0.1:9;",
    ]
    for path, port in sorted(route_map.items()):
        escaped = re.escape(path)
        # Exact paths for WS; XHTTP permits trailing session/sequence path segments.
        if path.startswith("/xhttp-siz10/"):
            lines.append(f'    ~^{escaped}(?:/|$) 127.0.0.1:{port};')
        else:
            lines.append(f'    "{path}" 127.0.0.1:{port};')
    lines.extend(["}", ""])
    return "\n".join(lines)


async def _run(*args: str) -> dict[str, Any]:
    try:
        proc = await asyncio.create_subprocess_exec(*args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        output, _ = await asyncio.wait_for(proc.communicate(), timeout=TIMEOUT)
        return {"ok": proc.returncode == 0, "returncode": proc.returncode, "output": output.decode("utf-8", "replace")[-5000:]}
    except FileNotFoundError:
        return {"ok": False, "error": f"Executable not found: {args[0]}"}
    except asyncio.TimeoutError:
        return {"ok": False, "error": "Command timed out"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def _atomic_write(path: Path, data: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if path == NGINX_MAP:
            file_mode = int(os.environ.get("XRAY_NGINX_MAP_MODE", "0640"), 8)
            group_name = os.environ.get("XRAY_NGINX_MAP_GROUP", "www-data").strip()
        else:
            file_mode = int(os.environ.get("XRAY_CONFIG_MODE", "0640"), 8)
            group_name = os.environ.get("XRAY_CONFIG_GROUP", "pompnet-xray").strip()
        os.chmod(temp_name, file_mode)
        if group_name and grp is not None:
            try:
                os.chown(temp_name, -1, grp.getgrnam(group_name).gr_gid)
            except (KeyError, PermissionError, OSError):
                # Deployment permissions must allow the corresponding service to read the file.
                pass
        os.replace(temp_name, path)
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def _fingerprint(config: dict, nginx_map: str) -> str:
    raw = json.dumps(config, sort_keys=True, separators=(",", ":")) + nginx_map
    return hashlib.sha256(raw.encode()).hexdigest()


async def apply_xray_config(links: dict[str, dict]) -> dict[str, Any]:
    """Validate with real Xray, atomically write config/map, then reload services."""
    binary = shutil.which(XRAY_BINARY) if not Path(XRAY_BINARY).is_absolute() else XRAY_BINARY
    if not binary or not Path(binary).is_file():
        return {"ok": False, "state": "unavailable", "reason": "Xray Core binary is not installed."}
    config, route_map = build_xray_config(links)
    if not config["inbounds"]:
        return {"ok": False, "state": "no_active_users", "reason": "No active supported links to provision."}
    map_text = build_nginx_map(route_map)

    # Never overwrite a pre-existing Xray/PasarGuard config owned by another service.
    # A dedicated POMP NET config is the default. Custom paths require an explicit opt-in,
    # and an existing file must carry our ownership marker before it can be replaced.
    allow_custom = os.environ.get("XRAY_ALLOW_UNMANAGED_CONFIG", "0").lower() in {"1", "true", "yes"}
    marker = XRAY_CONFIG.parent / MANAGED_MARKER
    if XRAY_CONFIG != DEFAULT_MANAGED_CONFIG and not allow_custom:
        return {"ok": False, "state": "unsafe_config_path",
                "reason": "Custom XRAY_CONFIG is blocked. Use /etc/pompnet-xray/config.json or explicitly review and enable XRAY_ALLOW_UNMANAGED_CONFIG=1."}
    if XRAY_CONFIG.exists() and not marker.is_file():
        return {"ok": False, "state": "unowned_config",
                "reason": "Existing Xray config has no POMP NET ownership marker; it was not modified."}

    # Validate a temporary config before touching the configured live file.
    XRAY_CONFIG.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".json", delete=False, dir=str(XRAY_CONFIG.parent)) as handle:
        json.dump(config, handle, ensure_ascii=False, indent=2)
        temp_config = Path(handle.name)
    try:
        validation = await _run(binary, "run", "-test", "-config", str(temp_config))
    finally:
        temp_config.unlink(missing_ok=True)
    if not validation.get("ok"):
        return {"ok": False, "state": "invalid_config", "validation": validation}

    # Nginx map is installed first; nginx must already have an include and proxy location.
    previous_config = XRAY_CONFIG.read_text(encoding="utf-8") if XRAY_CONFIG.exists() else None
    previous_map = NGINX_MAP.read_text(encoding="utf-8") if NGINX_MAP.exists() else None
    try:
        _atomic_write(NGINX_MAP, map_text)
        nginx_test = await _run("sudo", "-n", "nginx", "-t")
        if not nginx_test.get("ok"):
            if previous_map is None:
                NGINX_MAP.unlink(missing_ok=True)
            else:
                _atomic_write(NGINX_MAP, previous_map)
            return {"ok": False, "state": "nginx_config_error", "nginx": nginx_test,
                    "note": "Add the generated map include and proxy location to the existing TLS server before applying."}
        _atomic_write(XRAY_CONFIG, json.dumps(config, ensure_ascii=False, indent=2))
        xray_restart = await _run("sudo", "-n", "systemctl", "restart", XRAY_SERVICE)
        if not xray_restart.get("ok"):
            if previous_config is None:
                XRAY_CONFIG.unlink(missing_ok=True)
            else:
                _atomic_write(XRAY_CONFIG, previous_config)
            if previous_map is None:
                NGINX_MAP.unlink(missing_ok=True)
            else:
                _atomic_write(NGINX_MAP, previous_map)
            return {"ok": False, "state": "xray_restart_failed", "service": xray_restart}
        marker.write_text("Managed by POMP NET MOHAMMAD. Do not edit as a shared Xray config.\\n", encoding="utf-8")
        nginx_reload = await _run("sudo", "-n", "systemctl", "reload", NGINX_SERVICE)
        if not nginx_reload.get("ok"):
            return {"ok": False, "state": "nginx_reload_failed", "nginx": nginx_reload,
                    "note": "Xray was restarted; check nginx include and reload manually."}
        return {"ok": True, "state": "applied", "users": max(0, len(config["inbounds"]) - 1), "ports": sorted(set(route_map.values())),
                "fingerprint": _fingerprint(config, map_text), "xray_validation": validation}
    except Exception as exc:
        return {"ok": False, "state": "apply_error", "error": str(exc)}


async def query_user_traffic() -> dict[str, dict[str, int]]:
    """Read cumulative per-user counters from Xray's loopback-only StatsService."""
    binary = shutil.which(XRAY_BINARY) if not Path(XRAY_BINARY).is_absolute() else XRAY_BINARY
    if not binary or not Path(binary).is_file():
        return {}
    result = await _run(binary, "api", "statsquery", "--server", XRAY_API_SERVER, "-pattern", "user>>>pompnet-", "-reset=false")
    if not result.get("ok"):
        return {}
    try:
        payload = json.loads(result.get("output", ""))
    except json.JSONDecodeError:
        return {}
    totals: dict[str, dict[str, int]] = {}
    for item in payload.get("stat", []):
        name = str(item.get("name", ""))
        match = re.match(r"user>>>pompnet-([0-9a-fA-F-]{32,36})>>>traffic>>>(uplink|downlink)$", name)
        if not match:
            continue
        uid, direction = match.groups()
        totals.setdefault(uid, {"uplink": 0, "downlink": 0})[direction] = int(item.get("value", 0) or 0)
    return totals


def apply_usage_deltas(links: dict[str, dict], current: dict[str, dict[str, int]]) -> bool:
    """Persist monotonic Xray traffic deltas; handles counter resets after Xray restart."""
    try:
        XRAY_USAGE_STATE.parent.mkdir(parents=True, exist_ok=True)
        previous = json.loads(XRAY_USAGE_STATE.read_text(encoding="utf-8")) if XRAY_USAGE_STATE.exists() else {}
    except Exception:
        previous = {}
    changed = False
    next_state = {}
    for uid, values in current.items():
        total = int(values.get("uplink", 0)) + int(values.get("downlink", 0))
        old = int(previous.get(uid, 0) or 0)
        delta = total - old if total >= old else total
        next_state[uid] = total
        if uid in links and delta > 0:
            links[uid]["used_bytes"] = int(links[uid].get("used_bytes", 0) or 0) + delta
            changed = True
    temp = XRAY_USAGE_STATE.with_suffix(".tmp")
    temp.write_text(json.dumps(next_state), encoding="utf-8")
    os.replace(temp, XRAY_USAGE_STATE)
    return changed


def _tcp_listener(port: int) -> bool:
    import socket
    try:
        with socket.create_connection(("127.0.0.1", int(port)), timeout=1.0):
            return True
    except OSError:
        return False


async def xray_status() -> dict[str, Any]:
    binary = shutil.which(XRAY_BINARY) if not Path(XRAY_BINARY).is_absolute() else XRAY_BINARY
    if not binary or not Path(binary).is_file():
        return {"available": False, "ready": False, "state": "unavailable", "reason": "Xray Core binary is not installed."}
    version = await _run(binary, "version")
    service = await _run("systemctl", "is-active", XRAY_SERVICE)
    nginx = await _run("systemctl", "is-active", NGINX_SERVICE)
    config_exists = XRAY_CONFIG.is_file()
    config_test = await _run(binary, "run", "-test", "-config", str(XRAY_CONFIG)) if config_exists else {"ok": False}
    public_listener = _tcp_listener(PUBLIC_PORT)
    api_listener = _tcp_listener(XRAY_API_PORT)
    ready = bool(version.get("ok") and service.get("output", "").strip() == "active" and nginx.get("output", "").strip() == "active" and config_test.get("ok") and public_listener and api_listener and NGINX_ROUTING_READY)
    return {
        "available": True,
        "ready": ready,
        "state": "ready" if ready else "not_ready",
        "version": version.get("output", "").strip(),
        "xray_service": service.get("output", "").strip() or service.get("error"),
        "nginx_service": nginx.get("output", "").strip() or nginx.get("error"),
        "config": str(XRAY_CONFIG),
        "config_valid": bool(config_test.get("ok")),
        "public_port": PUBLIC_PORT,
        "public_port_listening": public_listener,
        "xray_api_listening": api_listener,
        "nginx_routing_configured": NGINX_ROUTING_READY,
        "nginx_map": str(NGINX_MAP),
        "auto_apply": AUTO_APPLY,
    }


async def reconcile_loop(get_links, logger=None, save_state_callback=None) -> None:
    """Opt-in reconciler: keeps Xray config aligned with panel users."""
    if not AUTO_APPLY:
        return
    last_fingerprint = None
    while True:
        try:
            live_links = get_links()
            traffic = await query_user_traffic()
            if traffic:
                if apply_usage_deltas(live_links, traffic):
                    if save_state_callback:
                        await save_state_callback()
            links = {key: dict(value) for key, value in live_links.items()}
            config, routes = build_xray_config(links)
            digest = _fingerprint(config, build_nginx_map(routes))
            if digest != last_fingerprint:
                result = await apply_xray_config(links)
                if result.get("ok"):
                    last_fingerprint = digest
                    if logger:
                        logger.info("Xray config reconciled: %s active user(s)", result.get("users"))
                elif logger:
                    logger.error("Xray reconciliation not applied: %s", result)
        except Exception as exc:
            if logger:
                logger.exception("Xray reconciliation error: %s", exc)
        await asyncio.sleep(RECONCILE_INTERVAL)
