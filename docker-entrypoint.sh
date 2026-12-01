#!/bin/sh
set -eu

# Railway normally injects a numeric PORT. Some dashboard Start Command
# configurations accidentally pass the literal "$PORT"; do not crash the
# entire web service in that case. Use the documented internal web fallback.
PORT_VALUE="${PORT:-8080}"

case "$PORT_VALUE" in
  ''|*[!0-9]*)
    echo "[POMP NET MOHAMMAD] Invalid PORT value '$PORT_VALUE'; falling back to 8080." >&2
    PORT_VALUE=8080
    ;;
esac

# Normalize leading zeroes before the numeric range check (POSIX shell).
while [ "${PORT_VALUE#0}" != "$PORT_VALUE" ]; do
  PORT_VALUE=${PORT_VALUE#0}
done
[ -n "$PORT_VALUE" ] || PORT_VALUE=0

# Reject overly long values before shell integer comparison.
if [ "${#PORT_VALUE}" -gt 5 ] || [ "$PORT_VALUE" -lt 1 ] || [ "$PORT_VALUE" -gt 65535 ]; then
  echo "[POMP NET MOHAMMAD] PORT '$PORT_VALUE' is outside 1..65535; falling back to 8080." >&2
  PORT_VALUE=8080
fi

echo "[POMP NET MOHAMMAD] Starting web application on 0.0.0.0:$PORT_VALUE"
exec python -m uvicorn main:app --host 0.0.0.0 --port "$PORT_VALUE"
