from __future__ import annotations

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = ROOT / "upstream" / "technamooz-panel"

EXPECTED_BLOBS = {
    "CHANGELOG_FIXES_FA.md": "ba92dfa781275c7c72e4ae671e0b3e5b7d445762",
    "DEBUG_REPORT_FA.md": "d8bdce5c0d4a2592d247cfe6faec288e392334fc",
    "LICENSE": "06d43cdf87af018cc672147fabd9ad8d054af8a8",
    "Procfile": "0e048402efc57428aef1b5f377f70c39a287ee39",
    "README.md": "750542c94f6dd8dc24faa0320e109fca5bde31fd",
    "SECURITY.md": "8d86a62c70c56e7ace039faf8c4f31032f8eb6b2",
    "SECURITY_AUDIT_FA.md": "91f5c21a7e08842373516c117559f8af418daa82",
    "SHA256SUMS": "83166c653d1dc3782b59820039725e007cbd0d9e",
    "TECHNAMOOZ_CHANGELOG.md": "97c80794ec91fce3fd2552ee1ba9d616f8d1b0f2",
    "main.py": "42e9d2cffb2c96ffb70ff60c40d17f7b1d84a348",
    "pages.py": "5cf93860ddeb45057515d2e7ec634019d1162d36",
    "railway.json": "6504db7963e7fad312517696036dfa2a601fc63d",
    "relay_vless.py": "a55ea185718bc6e9ad7cd2a7e6dba8af1c2527c5",
    "requirements.txt": "ba0f48ef4e933ed9a180d48aff9422cb994fded2",
    "speed_limit.py": "726860647b5587e0999efc2dbe5a1e7a146b00df",
    "telegram_bot.py": "b64e91ddcf04297a8330d4613389f7a13038713d",
    "xhttp_siz10.py": "c0fc4635e647e34e1e0ebcb530d4a8add39dcff7",
}


def git_blob_sha(data: bytes) -> str:
    header = b"blob " + str(len(data)).encode("ascii") + b"\0"
    return hashlib.sha1(header + data).hexdigest()


def test_every_upstream_file_is_preserved_byte_for_byte() -> None:
    assert len(EXPECTED_BLOBS) == 17
    missing = [name for name in EXPECTED_BLOBS if not (SNAPSHOT / name).is_file()]
    assert not missing, f"Missing upstream snapshot files: {missing}"
    mismatched = {
        name: (EXPECTED_BLOBS[name], git_blob_sha((SNAPSHOT / name).read_bytes()))
        for name in EXPECTED_BLOBS
        if git_blob_sha((SNAPSHOT / name).read_bytes()) != EXPECTED_BLOBS[name]
    }
    assert not mismatched, f"Upstream snapshot content changed: {mismatched}"


def test_pompnet_runtime_overlay_is_active() -> None:
    main = (ROOT / "main.py").read_text(encoding="utf-8")
    pages = (ROOT / "pages.py").read_text(encoding="utf-8")
    assert 'APP_NAME = "POMP NET MOHAMMAD"' in main
    assert 'id="pomp-cosmos"' in pages
