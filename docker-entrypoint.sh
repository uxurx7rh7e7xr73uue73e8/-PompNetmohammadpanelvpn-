#!/bin/sh
set -eu

# Use the port injected by Railway/Render/other container hosts when valid.
# Docker Compose and local runs default to 8080; public HTTPS 443 is terminated
# by the platform edge or by Caddy in the bundled VPS deployment.
PORT_VALUE="${PORT:-8080}"
case "$PORT_VALUE" in
  ''|*[!0-9]*)
    echo "[POMP NET MOHAMMAD] Invalid PORT='$PORT_VALUE'; falling back to 8080." >&2
    PORT_VALUE=8080
    ;;
  *)
    if [ "$PORT_VALUE" -lt 1 ] || [ "$PORT_VALUE" -gt 65535 ]; then
      echo "[POMP NET MOHAMMAD] PORT='$PORT_VALUE' is out of range; falling back to 8080." >&2
      PORT_VALUE=8080
    fi
    ;;
esac

echo "[POMP NET MOHAMMAD] Starting web application on 0.0.0.0:$PORT_VALUE"
exec python -m uvicorn main:app --host 0.0.0.0 --port "$PORT_VALUE"
