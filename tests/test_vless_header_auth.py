import asyncio
import unittest
import uuid

# Import the FastAPI application first; the relay module references main's shared state.
import main  # noqa: F401
from relay_vless import parse_vless_header


class VlessHeaderAuthenticationTests(unittest.TestCase):
    def setUp(self):
        self.user_id = str(uuid.uuid4())
        self.user_bytes = bytes.fromhex(self.user_id.replace("-", ""))

    def make_header(self, user_bytes=None):
        user_bytes = user_bytes or self.user_bytes
        # VLESS v0, UUID, no addons, TCP command, port 443, domain address.
        return (
            b"\x00"
            + user_bytes
            + b"\x00"
            + b"\x01"
            + (443).to_bytes(2, "big")
            + b"\x02"
            + bytes([11])
            + b"example.com"
            + b"payload"
        )

    def test_valid_uuid_is_accepted(self):
        result = asyncio.run(parse_vless_header(self.make_header(), self.user_id))
        self.assertEqual(result[:3], (1, "example.com", 443))
        self.assertEqual(result[3], b"payload")

    def test_wrong_uuid_is_rejected(self):
        other = bytes.fromhex(str(uuid.uuid4()).replace("-", ""))
        with self.assertRaisesRegex(ValueError, "UUID mismatch"):
            asyncio.run(parse_vless_header(self.make_header(other), self.user_id))

    def test_truncated_domain_is_rejected(self):
        header = self.make_header()[:-10]
        with self.assertRaisesRegex(ValueError, "truncated domain"):
            asyncio.run(parse_vless_header(header, self.user_id))


if __name__ == "__main__":
    unittest.main()
