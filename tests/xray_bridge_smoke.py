"""Container smoke test for Xray VLESS parsing and the FastAPI WebSocket bridge.

Xray deliberately blocks private destinations for VLESS users. Therefore this CI
check verifies authenticated VLESS request parsing at both inbounds; it does
not claim a private-loopback payload round-trip or a real V2RayNG Internet test.
"""
import asyncio
import json
import os
import socket
import time
from pathlib import Path

import websockets

DATA_DIR = Path(os.environ.get("DATA_DIR", "/data"))
STATE_FILE = next(
    (path for path in (
        DATA_DIR / "pompnet_mohammad_state.json",
        DATA_DIR / "technamooz_state.json",
    ) if path.exists()),
    DATA_DIR / "pompnet_mohammad_state.json",
)
BRIDGE_URL = "ws://127.0.0.1:8080/xray/vless/{uid}"
DIRECT_URL = "ws://127.0.0.1:10000/vless"
TARGET_PORT = 19090


async def echo_client(reader, writer):
    try:
        while data := await reader.read(65536):
            writer.write(data)
            await writer.drain()
    finally:
        writer.close()
        await writer.wait_closed()


async def wait_for_log(log_file: Path, marker: str, timeout: float = 5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if log_file.exists() and marker in log_file.read_text(encoding="utf-8", errors="replace"):
            return
        await asyncio.sleep(0.1)
    contents = log_file.read_text(encoding="utf-8", errors="replace") if log_file.exists() else "<missing>"
    raise AssertionError(f"Xray did not log expected VLESS request: {marker!r}\\n{contents[-4000:]}")


async def verify_vless_request(url: str, uid: str, label: str, log_file: Path):
    header = (
        b"\x00"
        + bytes.fromhex(uid.replace("-", ""))
        + b"\x00\x01"
        + TARGET_PORT.to_bytes(2, "big")
        + b"\x01"
        + socket.inet_aton("127.0.0.1")
    )
    marker = f"received request for tcp:127.0.0.1:{TARGET_PORT}"
    async with websockets.connect(
        url, max_size=None, open_timeout=5, close_timeout=2, origin=None, compression=None
    ) as ws:
        await ws.send(header)
        await wait_for_log(log_file, marker)
    print(label + ": authenticated VLESS request parsed by Xray")


async def run():
    state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    links = state.get("links", {})
    uid = next(
        (key for key, link in links.items()
         if link.get("protocol") == "vless-ws" and link.get("active", True)),
        None,
    )
    if not uid:
        raise AssertionError("No active VLESS link found in persisted panel state")

    server = await asyncio.start_server(echo_client, "127.0.0.1", TARGET_PORT)
    try:
        reader, writer = await asyncio.open_connection("127.0.0.1", TARGET_PORT)
        writer.write(b"POMP-NET-LOCAL-ECHO-SELF-TEST")
        await writer.drain()
        received = await asyncio.wait_for(reader.readexactly(len(b"POMP-NET-LOCAL-ECHO-SELF-TEST")), timeout=3)
        assert received == b"POMP-NET-LOCAL-ECHO-SELF-TEST"
        writer.close()
        await writer.wait_closed()
        print("Local TCP echo server self-test: PASS")

        log_file = DATA_DIR / "xray-error.log"
        await verify_vless_request(DIRECT_URL, uid, "Direct Xray inbound", log_file)
        await verify_vless_request(BRIDGE_URL.format(uid=uid), uid, "FastAPI bridge", log_file)
    finally:
        server.close()
        await server.wait_closed()


if __name__ == "__main__":
    asyncio.run(run())
