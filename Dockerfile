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

COPY requirements.txt /app/requirements.txt
RUN python -m pip install --no-cache-dir --upgrade pip \
    && python -m pip install --no-cache-dir -r /app/requirements.txt
COPY . /app
RUN chmod +x /app/docker-entrypoint.sh
EXPOSE 8080
ENTRYPOINT ["/app/docker-entrypoint.sh"]
CMD []
