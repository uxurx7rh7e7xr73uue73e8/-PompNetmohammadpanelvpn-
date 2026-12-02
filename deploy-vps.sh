#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

fail() { echo "ERROR: $*" >&2; exit 1; }
for cmd in docker python3 curl; do
  command -v "$cmd" >/dev/null 2>&1 || fail "Required command not found: $cmd"
done
docker compose version >/dev/null 2>&1 || fail "Docker Compose plugin is required."

if [[ ! -f .env ]]; then
  [[ -f .env.example ]] || fail ".env.example is missing."
  cp .env.example .env
  echo "First-time setup: enter the public domain pointing to this VPS."
  read -r -p "Panel domain (e.g. panel.example.com): " PANEL_DOMAIN_INPUT
  [[ -n "$PANEL_DOMAIN_INPUT" ]] || fail "A real panel domain is required."
  read -r -p "ACME email (optional, for certificate notices): " ACME_EMAIL_INPUT
  export PANEL_DOMAIN_INPUT ACME_EMAIL_INPUT
  python3 - <<'PY'
import os, re, secrets
from pathlib import Path

domain = os.environ["PANEL_DOMAIN_INPUT"].strip().lower().rstrip(".")
email = os.environ["ACME_EMAIL_INPUT"].strip()
if len(domain) > 253 or not re.fullmatch(r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", domain):
    raise SystemExit("Invalid domain. Enter a public DNS hostname, not an IP address.")
p = Path(".env")
lines = p.read_text(encoding="utf-8").splitlines()
updates = {
    "PANEL_DOMAIN": domain,
    "ACME_EMAIL": email,
    "POMP_SETUP_PASSWORD": secrets.token_urlsafe(24),
    "SECRET_KEY": secrets.token_urlsafe(48),
    "DATA_DIR": "/data",
    "PORT": "8080",
    "ADMIN_PASSWORD": "",
}
seen = set()
out = []
for line in lines:
    if "=" in line and not line.lstrip().startswith("#"):
        key = line.split("=", 1)[0].strip()
        if key in updates:
            out.append(f"{key}={updates[key]}")
            seen.add(key)
            continue
    out.append(line)
for key, value in updates.items():
    if key not in seen:
        out.append(f"{key}={value}")
p.write_text("\n".join(out) + "\n", encoding="utf-8")
p.chmod(0o600)
print("\nFIRST-RUN SETUP PASSWORD (save it now; do not share it):")
print(updates["POMP_SETUP_PASSWORD"])
print("\nA unique SECRET_KEY was generated and saved in the private .env file.")
PY
else
  chmod 600 .env
fi

if grep -Eq 'CHANGE_THIS|CHANGE_ME|your-real-domain\.example|example\.com' .env; then
  fail "Placeholder values remain in .env. Replace them before deployment."
fi
PANEL_DOMAIN="$(python3 - <<'PY'
from pathlib import Path
values = {}
for line in Path(".env").read_text(encoding="utf-8").splitlines():
    if "=" in line and not line.lstrip().startswith("#"):
        k, v = line.split("=", 1)
        values[k.strip()] = v.strip()
print(values.get("PANEL_DOMAIN", ""))
PY
)"
[[ -n "$PANEL_DOMAIN" ]] || fail "PANEL_DOMAIN is missing from .env."

mkdir -p data
chmod 700 data
echo "Validating Docker Compose configuration..."
docker compose --env-file .env config -q
echo "Building and starting the existing POMP NET application + Caddy..."
docker compose --env-file .env up -d --build

echo "Waiting for HTTPS health endpoint: https://$PANEL_DOMAIN/health"
for attempt in $(seq 1 45); do
  if curl --fail --silent --show-error "https://$PANEL_DOMAIN/health" >/dev/null 2>&1; then
    echo "SUCCESS: HTTPS health endpoint returned HTTP 200."
    docker compose --env-file .env ps
    echo "Panel URL: https://$PANEL_DOMAIN"
    echo "Persistent application data: Docker volume pompnet_data mounted at /data."
    echo "Reminder: HTTPS TCP/443 is the web panel endpoint; this does NOT prove a separate VPN listener or V2RayNG connectivity."
    exit 0
  fi
  sleep 2
done

echo "The containers were started, but public HTTPS health was not confirmed." >&2
echo "Check DNS A/AAAA records, inbound TCP 80/443, and Caddy certificate logs." >&2
docker compose --env-file .env ps >&2 || true
docker compose --env-file .env logs --tail=80 app caddy >&2 || true
exit 1
