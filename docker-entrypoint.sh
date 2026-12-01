#!/bin/sh
set -eu

# The panel's internal HTTP listener is deliberately fixed to TCP 8080.
# Railway's public HTTPS edge (TCP 443) forwards web requests to this port.
# Never pass a literal "$PORT" placeholder to uvicorn.
PORT_VALUE=8080
if [ "${PORT:-8080}" != "8080" ]; then
  echo "[POMP NET MOHAMMAD] Ignoring PORT override; panel listener is fixed at 8080." >&2
fi

echo "[POMP NET MOHAMMAD] Starting web application on 0.0.0.0:8080"
exec python -m uvicorn main:app --host 0.0.0.0 --port 8080
