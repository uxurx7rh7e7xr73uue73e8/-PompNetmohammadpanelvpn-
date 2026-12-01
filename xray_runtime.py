"""Real Xray Core runtime diagnostics.

This module never reports a simulated/assumed success. It checks the configured
Xray executable, validates the on-disk Xray configuration with Xray itself,
checks the systemd unit (when available), and verifies the requested TCP port.
It does not replace the upstream panel's existing subscription/API behavior.
"""
from __future__ import annotations

import asyncio
import os
import shutil
import socket
from pathlib import Path
from typing import Any

XRAY_BINARY = os.environ.get("XRAY_BINARY", "xray")
XRAY_CONFIG = Path(os.environ.get("XRAY_CONFIG", "/etc/xray/config.json"))
XRAY_SERVICE = os.environ.get("XRAY_SERVICE", "xray")
XRAY_PUBLIC_PORT = int(os.environ.get("XRAY_PUBLIC_PORT", "443"))
CHECK_TIMEOUT = float(os.environ.get("XRAY_CHECK_TIMEOUT", "8"))


async def _run(*args: str) -> dict[str, Any]:
    try:
        proc = await asyncio.create_subprocess_exec(
            *args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=CHECK_TIMEOUT)
        return {
            "ok": proc.returncode == 0,
            "returncode": proc.returncode,
            "output": out.decode("utf-8", "replace")[-4000:],
        }
    except FileNotFoundError:
        return {"ok": False, "error": f"Executable not found: {args[0]}"}
    except asyncio.TimeoutError:
        return {"ok": False, "error": "Command timed out"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def _tcp_listener(port: int) -> bool:
    if not 1 <= port <= 65535:
        return False
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(1.0)
            return sock.connect_ex(("127.0.0.1", port)) == 0
    except OSError:
        return False


async def inspect_xray() -> dict[str, Any]:
    """Return evidence-based runtime state; no binary/config means unavailable."""
    binary = shutil.which(XRAY_BINARY) if not Path(XRAY_BINARY).is_absolute() else XRAY_BINARY
    if not binary or not Path(binary).is_file():
        return {
            "available": False,
            "running": False,
            "ready": False,
            "reason": "Xray Core binary is not installed or XRAY_BINARY is invalid.",
            "binary": XRAY_BINARY,
            "config": str(XRAY_CONFIG),
            "port": XRAY_PUBLIC_PORT,
        }

    version = await _run(binary, "version")
    config_exists = XRAY_CONFIG.is_file()
    config_test = (
        await _run(binary, "run", "-test", "-config", str(XRAY_CONFIG))
        if config_exists
        else {"ok": False, "error": "Xray config file does not exist"}
    )
    service = await _run("systemctl", "is-active", XRAY_SERVICE)
    listener = _tcp_listener(XRAY_PUBLIC_PORT)

    running = service.get("ok", False) and service.get("output", "").strip() == "active"
    ready = bool(version.get("ok") and config_test.get("ok") and running and listener)
    return {
        "available": True,
        "running": running,
        "ready": ready,
        "binary": binary,
        "version": version.get("output", "").strip(),
        "config": str(XRAY_CONFIG),
        "config_exists": config_exists,
        "config_valid": bool(config_test.get("ok")),
        "config_test": config_test,
        "service": XRAY_SERVICE,
        "service_state": service.get("output", "").strip() or service.get("error"),
        "port": XRAY_PUBLIC_PORT,
        "port_listening": listener,
        "reason": None if ready else "One or more real Xray runtime checks failed.",
    }
