FROM python:3.11-slim

# Pin the exact upstream panel revision, then overlay the POMP NET customizations
# from this repository. This mirrors the build-time base+overlay integration
# used by the user's earlier Mohammad Amir project.
ARG TECHNAMOOZ_BASE_COMMIT=ea66728bc6192579188a1d49993b990f444be2c9

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV XRAY_BINARY=/usr/local/bin/xray
ENV XRAY_ENABLED=true
ENV SINGBOX_BINARY=/usr/local/bin/sing-box

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl unzip git \
    && rm -rf /var/lib/apt/lists/*

# Fetch the pinned Technamooz application as the build base.
# The tracked POMP NET source files copied later are the intentional overlay.
RUN git clone https://github.com/technamooz/Panel_Technamooz_VPN.git /tmp/technamooz-base \
    && cd /tmp/technamooz-base \
    && git checkout --detach "${TECHNAMOOZ_BASE_COMMIT}" \
    && test "$(git rev-parse HEAD)" = "${TECHNAMOOZ_BASE_COMMIT}" \
    && mkdir -p /usr/share/pompnet \
    && cp LICENSE /usr/share/pompnet/UPSTREAM_LICENSE \
    && printf '%s\\n' "${TECHNAMOOZ_BASE_COMMIT}" > /usr/share/pompnet/UPSTREAM_BASE_COMMIT \
    && cp -a . /app/ \
    && rm -rf /app/.git /tmp/technamooz-base \
    && test -f /app/main.py \
    && test -f /app/pages.py \
    && test -f /app/relay_vless.py \
    && test -f /app/speed_limit.py \
    && test -f /app/telegram_bot.py \
    && test -f /app/xhttp_siz10.py

# Install the Xray executable used by the POMP NET overlay.
RUN arch="$(dpkg --print-architecture)" \
    && if [ "$arch" = "amd64" ]; then asset="Xray-linux-64.zip"; \
       elif [ "$arch" = "arm64" ]; then asset="Xray-linux-arm64-v8a.zip"; \
       else echo "Unsupported Xray architecture: $arch" >&2; exit 1; fi \
    && curl -fsSL "https://github.com/XTLS/Xray-core/releases/latest/download/$asset" -o /tmp/xray.zip \
    && unzip -q /tmp/xray.zip xray -d /usr/local/bin \
    && chmod 0755 /usr/local/bin/xray \
    && /usr/local/bin/xray version \
    && rm -f /tmp/xray.zip \
    && apt-get purge -y --auto-remove curl unzip git \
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

# Install the pinned sing-box release used for native UDP Hysteria2/TUIC listeners.
RUN apt-get update && apt-get install -y --no-install-recommends curl tar openssl \
    && arch="$(dpkg --print-architecture)" \
    && if [ "$arch" = "amd64" ]; then asset="sing-box-1.14.7-linux-amd64.tar.gz"; \
       elif [ "$arch" = "arm64" ]; then asset="sing-box-1.14.7-linux-arm64.tar.gz"; \
       else echo "Unsupported sing-box architecture: $arch" >&2; exit 1; fi \
    && curl -fsSL "https://github.com/SagerNet/sing-box/releases/download/v1.14.7/$asset" -o /tmp/sing-box.tar.gz \
    && tar -xzf /tmp/sing-box.tar.gz -C /tmp \
    && install -m 0755 "/tmp/${asset%.tar.gz}/sing-box" /usr/local/bin/sing-box \
    && /usr/local/bin/sing-box version \
    && rm -rf /tmp/sing-box* /var/lib/apt/lists/*

COPY requirements.txt /app/requirements.txt
RUN python -m pip install --no-cache-dir --upgrade pip \
    && python -m pip install --no-cache-dir -r /app/requirements.txt
COPY . /app

# Validate real Hysteria2/TUIC server configuration against the installed sing-box binary.
RUN mkdir -p /tmp/pompnet-singbox-smoke \
    && openssl req -x509 -newkey rsa:2048 -nodes -keyout /tmp/pompnet-singbox-smoke/key.pem -out /tmp/pompnet-singbox-smoke/cert.pem -subj "/CN=ci.example.test" -days 1 \
    && DATA_DIR=/tmp/pompnet-singbox-smoke SINGBOX_CERT_FILE=/tmp/pompnet-singbox-smoke/cert.pem SINGBOX_KEY_FILE=/tmp/pompnet-singbox-smoke/key.pem PYTHONPATH=/app python - <<'PY'
import json
import subprocess
from singbox_core import build_singbox_config

users = {
    "11111111-2222-4333-8444-555555555555": {"active": True, "protocol": "hysteria2"},
    "22222222-2222-4333-8444-555555555555": {"active": True, "protocol": "tuic"},
}
path = "/tmp/pompnet-singbox-smoke/config.json"
with open(path, "w", encoding="utf-8") as handle:
    json.dump(build_singbox_config(users), handle)
subprocess.run(["/usr/local/bin/sing-box", "check", "-c", path], check=True)
PY
RUN cat > /app/docker-entrypoint.sh <<'SH'
#!/bin/sh
set -eu

# Honor a valid platform-injected PORT; use 8080 for empty/literal/invalid values.
case "${PORT:-}" in
  ''|*[!0-9]*) PORT=8080 ;;
esac
if [ "$PORT" -lt 1 ] || [ "$PORT" -gt 65535 ]; then
  PORT=8080
fi
export PORT

echo "Starting POMP NET MOHAMMAD on 0.0.0.0:$PORT"
exec python -m uvicorn main:app --host 0.0.0.0 --port "$PORT"
SH
RUN chmod 0755 /app/docker-entrypoint.sh
EXPOSE 8080
ENTRYPOINT ["/app/docker-entrypoint.sh"]
CMD []
