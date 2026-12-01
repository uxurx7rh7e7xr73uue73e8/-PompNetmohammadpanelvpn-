import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from xray_core import build_xray_config

uid1 = "12345678-1234-5678-1234-567812345678"
uid2 = "22345678-1234-5678-1234-567812345678"
uid3 = "32345678-1234-5678-1234-567812345678"
links = {
    uid1: {"protocol": "vless-ws", "active": True},
    uid2: {"protocol": "trojan-ws", "active": True},
    uid3: {"protocol": "xhttp-packet-up", "active": True},
}
config, _ = build_xray_config(links)
target = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/pompnet-xray-ci.json")
target.write_text(json.dumps(config, indent=2), encoding="utf-8")
print(f"Generated {len(config['inbounds'])} inbounds for upstream Xray validation: {target}")
