#!/bin/sh
set -eu

PORT_VALUE="${PORT:-8080}"

case "$PORT_VALUE" in
  ''|*[!0-9]*)
    echo "Invalid PORT value: '$PORT_VALUE' (expected an integer)." >&2
    exit 1
    ;;
esac

if [ "$PORT_VALUE" -lt 1 ] || [ "$PORT_VALUE" -gt 65535 ]; then
  echo "PORT is outside the valid TCP port range: $PORT_VALUE" >&2
  exit 1
fi

echo "[POMP NET MOHAMMAD] Starting web application on 0.0.0.0:$PORT_VALUE"
exec python -m uvicorn main:app --host 0.0.0.0 --port "$PORT_VALUE"
