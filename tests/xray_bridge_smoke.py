"""Container-level end-to-end test: VLESS client -> FastAPI WS bridge -> Xray -> TCP echo."""
import asyncio
import json
import os
import socket
from pathlib import Path

import websockets

DATA_DIR = Path(os.environ.get("DATA_DIR", "/data"))
STATE_FILE = DATA_DIR / "technamooz_state.json"
BRIDGE_URL = "ws://127.0.0.1:8080/xray/vless/{uid}"
ECHO_HOST = "127.0.0.1"
ECHO_PORT = 19090


async def echo_client(reader, writer):
    print("TCP echo accepted connection")
    try:
        while data := await reader.read(65536):
            print("TCP echo received:", data[:80])
            writer.write(data)
            await writer.drain()
    finally:
        writer.close()
        await writer.wait_closed()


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

    server = await asyncio.start_server(echo_client, ECHO_HOST, ECHO_PORT)
    payload = b"POMP-NET-XRAY-E2E-OK"
    try:
        reader, writer = await asyncio.open_connection(ECHO_HOST, ECHO_PORT)
        writer.write(b"LOCAL-ECHO-SELF-TEST")
        await writer.drain()
        local_echo = await asyncio.wait_for(reader.readexactly(len(b"LOCAL-ECHO-SELF-TEST")), timeout=3)
        assert local_echo == b"LOCAL-ECHO-SELF-TEST"
        writer.close()
        await writer.wait_closed()
        print("Local TCP echo server self-test: PASS")
        header = (
            b"\x00"
            + bytes.fromhex(uid.replace("-", ""))
            + b"\x00\x01"
            + ECHO_PORT.to_bytes(2, "big")
            + b"\x01"
            + socket.inet_aton(ECHO_HOST)
        )

        async def verify_roundtrip(url, label):
            async with websockets.connect(
                url, max_size=None, open_timeout=5, close_timeout=3, origin=None, compression=None
            ) as ws:
                await ws.send(header)
                await ws.send(payload)
                received = bytearray()
                async with asyncio.timeout(8):
                    while payload not in received:
                        part = await ws.recv()
                        if isinstance(part, str):
                            part = part.encode()
                        received.extend(part)
            if payload not in received:
                raise AssertionError(f"{label}: VLESS payload did not return from TCP echo")
            print(label + ": PASS")

        # First prove the Xray inbound itself, then prove the public FastAPI bridge.
        await verify_roundtrip("ws://127.0.0.1:10000/vless", "Direct Xray VLESS -> TCP echo")
        await verify_roundtrip(BRIDGE_URL.format(uid=uid), "VLESS -> FastAPI bridge -> Xray -> TCP echo")
    except Exception:
        for log_name in ("xray-error.log", "xray-access.log"):
            log_file = DATA_DIR / log_name
            if log_file.exists():
                print(f"{log_name}:\\n" + log_file.read_text(encoding="utf-8", errors="replace")[-8000:])
        raise
    finally:
        server.close()
        await server.wait_closed()


if __name__ == "__main__":
    asyncio.run(run())
