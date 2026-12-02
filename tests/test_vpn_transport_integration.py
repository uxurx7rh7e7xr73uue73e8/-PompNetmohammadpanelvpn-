import asyncio
import socket
import socketserver
import threading
import unittest
import uuid as uuidlib
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

import main
import xhttp_siz10


class _EchoHandler(socketserver.BaseRequestHandler):
    def handle(self):
        data = self.request.recv(4096)
        if data:
            self.request.sendall(data)


class _ThreadedEchoServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


class _FakeTransport:
    def get_extra_info(self, name):
        return None


class _FakeWriter:
    def __init__(self):
        self.transport = _FakeTransport()
        self.written = []

    def write(self, data):
        self.written.append(data)

    async def drain(self):
        return None


class VPNTransportIntegrationTests(unittest.TestCase):
    def test_vless_websocket_tunnel_reaches_real_tcp_echo_server(self):
        echo = _ThreadedEchoServer(("127.0.0.1", 0), _EchoHandler)
        thread = threading.Thread(target=echo.serve_forever, daemon=True)
        thread.start()
        uid = str(uuidlib.uuid4())
        link = {
            "label": "CI VLESS WS E2E",
            "active": True,
            "used_bytes": 0,
            "limit_bytes": 0,
            "expires_at": None,
            "protocol": "vless-ws",
            "ip_limit": 0,
            "speed_limit_bytes": 0,
        }
        try:
            with TestClient(main.app) as client:
                main.LINKS[uid] = link
                host, port = echo.server_address
                header = (
                    b"\x00"
                    + bytes.fromhex(uid.replace("-", ""))
                    + b"\x00\x01"
                    + int(port).to_bytes(2, "big")
                    + b"\x01"
                    + socket.inet_aton(host)
                    + b"pompnet-e2e"
                )
                with client.websocket_connect(f"/ws/{uid}") as ws:
                    ws.send_bytes(header)
                    reply = ws.receive_bytes()
                self.assertEqual(reply, b"\x00\x00pompnet-e2e")
                self.assertGreater(link["used_bytes"], 0)
        finally:
            main.LINKS.pop(uid, None)
            echo.shutdown()
            echo.server_close()
            thread.join(timeout=2)

    def test_xhttp_passes_uuid_to_vless_header_parser(self):
        uid = "11111111-2222-4333-8444-555555555555"
        reader = object()
        writer = _FakeWriter()

        async def run():
            with patch.object(
                xhttp_siz10,
                "parse_vless_header",
                new=AsyncMock(return_value=(1, "127.0.0.1", 443, b"")),
            ) as parse_header, patch.object(
                xhttp_siz10.asyncio,
                "open_connection",
                new=AsyncMock(return_value=(reader, writer)),
            ) as open_connection:
                result = await xhttp_siz10._open_tcp_from_header(uid, b"vless-header")
                parse_header.assert_awaited_once_with(b"vless-header", uid)
                open_connection.assert_awaited_once_with("127.0.0.1", 443)
                self.assertEqual(result, (reader, writer, "127.0.0.1", 443))

        asyncio.run(run())

    def test_vless_header_rejects_uuid_that_does_not_match_the_selected_account(self):
        import relay_vless
        expected_uuid = "11111111-2222-4333-8444-555555555555"
        attacker_uuid = "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"
        header = b"\\x00" + bytes.fromhex(attacker_uuid.replace("-", "")) + b"\\x00\\x01\\x01\\xbb\\x01\\x7f\\x00\\x00\\x01"

        async def run():
            with self.assertRaisesRegex(ValueError, "VLESS UUID mismatch"):
                await relay_vless.parse_vless_header(header, expected_uuid)

        asyncio.run(run())

    def test_vless_header_rejects_invalid_configured_uuid(self):
        import relay_vless
        header = b"\\x00" + (b"\\x11" * 16) + b"\\x00\\x01\\x01\\xbb\\x01\\x7f\\x00\\x00\\x01"

        async def run():
            with self.assertRaisesRegex(ValueError, "invalid configured VLESS UUID"):
                await relay_vless.parse_vless_header(header, "not-a-uuid")

        asyncio.run(run())


if __name__ == "__main__":
    unittest.main()
