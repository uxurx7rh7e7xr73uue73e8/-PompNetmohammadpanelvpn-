FROM python:3.11-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV XRAY_BINARY=/usr/local/bin/xray
ENV XRAY_ENABLED=true\nENV SINGBOX_BINARY=/usr/local/bin/sing-box

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl unzip \
    && arch="$(dpkg --print-architecture)" \
    && if [ "$arch" = "amd64" ]; then asset="Xray-linux-64.zip"; \
       elif [ "$arch" = "arm64" ]; then asset="Xray-linux-arm64-v8a.zip"; \
       else echo "Unsupported Xray architecture: $arch" >&2; exit 1; fi \
    && curl -fsSL "https://github.com/XTLS/Xray-core/releases/latest/download/$asset" -o /tmp/xray.zip \
    && unzip -q /tmp/xray.zip xray -d /usr/local/bin \
    && chmod 0755 /usr/local/bin/xray \
    && /usr/local/bin/xray version \
    && rm -f /tmp/xray.zip \
    && apt-get purge -y --auto-remove curl unzip \
    && rm -rf /var/lib/apt/lists/*

RUN cat > /tmp/pompnet-xray-transport-smoke.json <<'JSON'
{
  "log": {"loglevel": "warning"},
  "api": {"tag": "api", "services": ["StatsService"]},
  "stats": {},
  "policy": {"levels": {"0": {"statsUserUplink": true, "statsUserDownlink": true}}},
  "inbounds": [
    {
      "tag": "api",
      "listen": "127.0.0.1",
      "port": 10085,
      "protocol": "dokodemo-door",
      "settings": {"address": "127.0.0.1"}
    },
    {
      "listen": "127.0.0.1",
      "port": 10000,
      "protocol": "vless",
      "settings": {
        "clients": [{"id": "00000000-0000-4000-8000-000000000001"}],
        "decryption": "none"
      },
      "streamSettings": {
        "network": "ws",
        "security": "none",
        "wsSettings": {"path": "/vless"}
      }
    },
    {
      "listen": "0.0.0.0",
      "port": 10002,
      "protocol": "vless",
      "settings": {
        "clients": [{"id": "00000000-0000-4000-8000-000000000002"}],
        "decryption": "none"
      },
      "streamSettings": {
        "network": "xhttp",
        "security": "none",
        "xhttpSettings": {"path": "/xhttp-packet-up", "mode": "packet-up"}
      }
    },
    {
      "listen": "0.0.0.0",
      "port": 10003,
      "protocol": "vless",
      "settings": {
        "clients": [{"id": "00000000-0000-4000-8000-000000000003"}],
        "decryption": "none"
      },
      "streamSettings": {
        "network": "xhttp",
        "security": "none",
        "xhttpSettings": {"path": "/xhttp-stream-up", "mode": "stream-up"}
      }
    }
  ],
  "outbounds": [{"tag": "direct", "protocol": "freedom", "settings": {}}],
  "routing": {"rules": [{"type": "field", "inboundTag": ["api"], "outboundTag": "api"}]}
}
JSON
RUN /usr/local/bin/xray run -test -config /tmp/pompnet-xray-transport-smoke.json \
    && rm -f /tmp/pompnet-xray-transport-smoke.json

RUN python - <<'PY'
import json
import re
import subprocess

binary = "/usr/local/bin/xray"
key_output = subprocess.check_output([binary, "x25519"], text=True)
private_match = re.search(r"^PrivateKey:\s*(\S+)", key_output, re.MULTILINE)
if not private_match:
    raise SystemExit("Could not parse Xray REALITY private key from xray x25519 output")
private_key = private_match.group(1)
config = {
    "log": {"loglevel": "warning"},
    "inbounds": [
        {
            "listen": "127.0.0.1", "port": 10005, "protocol": "vless",
            "settings": {"clients": [{"id": "00000000-0000-4000-8000-000000000005"}], "decryption": "none"},
            "streamSettings": {
                "network": "grpc", "security": "none",
                "grpcSettings": {"serviceName": "pompnet-grpc", "multiMode": False},
            },
        },
        {
            "listen": "127.0.0.1", "port": 18443, "protocol": "vless",
            "settings": {"clients": [{"id": "00000000-0000-4000-8000-000000000006", "flow": "xtls-rprx-vision"}], "decryption": "none"},
            "streamSettings": {
                "network": "raw", "security": "reality",
                "realitySettings": {
                    "show": False, "dest": "www.microsoft.com:443", "xver": 0,
                    "serverNames": ["www.microsoft.com"], "privateKey": private_key,
                    "shortIds": ["a1b2c3d4"],
                },
            },
        },
    ],
    "outbounds": [{"tag": "direct", "protocol": "freedom", "settings": {}}],
}
path = "/tmp/pompnet-xray-reality-grpc-smoke.json"
with open(path, "w", encoding="utf-8") as handle:
    json.dump(config, handle)
subprocess.run([binary, "run", "-test", "-config", path], check=True)
PY
\n# Install the pinned sing-box release used for native UDP Hysteria2/TUIC listeners.\nRUN apt-get update && apt-get install -y --no-install-recommends curl tar \\\n    && arch="$(dpkg --print-architecture)" \\\n    && if [ "$arch" = "amd64" ]; then asset="sing-box-1.12.0-linux-amd64.tar.gz"; \\\n       elif [ "$arch" = "arm64" ]; then asset="sing-box-1.12.0-linux-arm64.tar.gz"; \\\n       else echo "Unsupported sing-box architecture: $arch" >&2; exit 1; fi \\\n    && curl -fsSL "https://github.com/SagerNet/sing-box/releases/download/v1.12.0/$asset" -o /tmp/sing-box.tar.gz \\\n    && tar -xzf /tmp/sing-box.tar.gz -C /tmp \\\n    && install -m 0755 "/tmp/${asset%.tar.gz}/sing-box" /usr/local/bin/sing-box \\\n    && /usr/local/bin/sing-box version \\\n    && rm -rf /tmp/sing-box* /var/lib/apt/lists/*\n\nCOPY requirements.txt /app/requirements.txt
RUN python -m pip install --no-cache-dir --upgrade pip \
    && python -m pip install --no-cache-dir -r /app/requirements.txt
COPY . /app
RUN chmod +x /app/docker-entrypoint.sh
EXPOSE 8080
ENTRYPOINT ["/app/docker-entrypoint.sh"]
CMD []
