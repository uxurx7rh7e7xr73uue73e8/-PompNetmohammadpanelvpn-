FROM python:3.11-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV XRAY_BINARY=/usr/local/bin/xray
ENV XRAY_ENABLED=true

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

COPY requirements.txt /app/requirements.txt
RUN python -m pip install --no-cache-dir --upgrade pip \
    && python -m pip install --no-cache-dir -r /app/requirements.txt
COPY . /app
RUN chmod +x /app/docker-entrypoint.sh
EXPOSE 8080
ENTRYPOINT ["/app/docker-entrypoint.sh"]
CMD []
