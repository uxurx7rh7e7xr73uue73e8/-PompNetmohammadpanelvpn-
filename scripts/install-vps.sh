#!/usr/bin/env bash
set -Eeuo pipefail

# Install the actual upstream Technamooz application; do not clone the POMP NET fork.
REPO_URL="https://github.com/technamooz/Panel_Technamooz_VPN.git"
INSTALL_DIR="${TECHNAMOOZ_INSTALL_DIR:-/opt/pompnet-technamooz}"
ENV_DIR="/etc/pompnet-technamooz"
ENV_FILE="$ENV_DIR/panel.env"
DATA_DIR="/var/lib/pompnet-technamooz"
SERVICE="pompnet-technamooz"
CREDENTIALS_FILE="/root/POMP_NET_TECHNAMOOZ_ADMIN.txt"
NEW_CREDENTIALS=false
trap 'echo "[POMP NET] نصب متوقف شد؛ خطای بالا را بررسی کن." >&2' ERR

[[ "$EUID" -eq 0 ]] || { echo "با root اجرا کن." >&2; exit 1; }
[[ -r /etc/os-release ]] || { echo "سیستم‌عامل قابل شناسایی نیست." >&2; exit 1; }
. /etc/os-release
[[ "${ID:-}" == ubuntu && "${VERSION_ID:-}" =~ ^(22\.04|24\.04)$ ]] || {
  echo "فقط Ubuntu 22.04 یا 24.04 پشتیبانی می‌شود؛ سیستم فعلی: ${PRETTY_NAME:-unknown}" >&2; exit 1;
}
command -v systemctl >/dev/null || { echo "systemd لازم است." >&2; exit 1; }
if command -v ss >/dev/null 2>&1; then
  LISTENERS="$(ss -H -ltnp '( sport = :80 or sport = :443 )' 2>/dev/null || true)"
  OTHER_LISTENERS="$(grep -Eiv 'caddy' <<<"$LISTENERS" || true)"
  if [[ -n "$OTHER_LISTENERS" ]]; then
    echo "پورت 80 یا 443 هم‌اکنون توسط سرویس دیگری اشغال است:" >&2
    echo "$OTHER_LISTENERS" >&2
    echo "برای جلوگیری از قطع Nginx/سرویس فعلی، نصب‌کننده متوقف شد. ابتدا باید Reverse Proxy موجود با این دامنه یکپارچه شود." >&2
    exit 1
  fi
fi

read -r -p "دامنه‌ای که رکورد A آن به IP همین VPS اشاره می‌کند: " PANEL_DOMAIN
PANEL_DOMAIN="${PANEL_DOMAIN,,}"
[[ "$PANEL_DOMAIN" =~ ^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,}$ ]] || {
  echo "دامنه معتبر نیست." >&2; exit 1;
}
read -r -p "نام کاربری مدیر [pompnet]: " ADMIN_USERNAME
ADMIN_USERNAME="${ADMIN_USERNAME:-pompnet}"
[[ "$ADMIN_USERNAME" =~ ^[A-Za-z0-9_.-]{3,64}$ ]] || { echo "نام کاربری نامعتبر است." >&2; exit 1; }

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y ca-certificates curl git openssl python3 python3-venv python3-pip gnupg debian-keyring debian-archive-keyring apt-transport-https

# Install Caddy from its official Debian repository for automatic HTTPS and WebSocket proxying.
if ! command -v caddy >/dev/null 2>&1; then
  install -d -m 0755 /usr/share/keyrings
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  chmod o+r /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' > /etc/apt/sources.list.d/caddy-stable.list
  apt-get update
  apt-get install -y caddy
fi

if [[ -d "$INSTALL_DIR/.git" ]]; then
  origin="$(git -C "$INSTALL_DIR" remote get-url origin)"
  case "$origin" in
    "$REPO_URL"|"https://github.com/technamooz/Panel_Technamooz_VPN") ;;
    *) echo "مسیر $INSTALL_DIR به مخزن دیگری تعلق دارد؛ برای جلوگیری از آسیب متوقف شد." >&2; exit 1 ;;
  esac
  git -C "$INSTALL_DIR" fetch origin main
  git -C "$INSTALL_DIR" checkout main
  git -C "$INSTALL_DIR" pull --ff-only origin main
elif [[ -e "$INSTALL_DIR" ]]; then
  echo "مسیر $INSTALL_DIR از قبل وجود دارد و مخزن upstream نیست؛ چیزی حذف نمی‌شود." >&2
  exit 1
else
  mkdir -p "$(dirname "$INSTALL_DIR")"
  git clone --branch main --depth 1 "$REPO_URL" "$INSTALL_DIR"
fi

[[ -f "$INSTALL_DIR/main.py" && -f "$INSTALL_DIR/requirements.txt" && -f "$INSTALL_DIR/relay_vless.py" ]] || {
  echo "فایل‌های اصلی upstream پیدا نشدند؛ نصب متوقف شد." >&2; exit 1;
}

# Upstream currently registers a dedicated /trojan/{uuid} WebSocket route,
# while its Trojan URI builder points at /ws/{uuid}. Patch only that route path.
python3 - "$INSTALL_DIR/main.py" <<'PY'
from pathlib import Path
import sys

path = Path(sys.argv[1])
source = path.read_text(encoding="utf-8")
wrong = 'if protocol == "trojan-ws":\n        path = f"/ws/{uuid}"'
correct = 'if protocol == "trojan-ws":\n        path = f"/trojan/{uuid}"'
if wrong in source:
    source = source.replace(wrong, correct, 1)
elif correct not in source:
    raise SystemExit("Trojan route pattern changed upstream; refusing an unsafe automatic patch.")
path.write_text(source, encoding="utf-8")
PY

id pompnet >/dev/null 2>&1 || useradd --system --home-dir "$INSTALL_DIR" --shell /usr/sbin/nologin pompnet
install -d -o pompnet -g pompnet -m 0750 "$DATA_DIR"
install -d -m 0750 "$ENV_DIR"

if [[ ! -f "$ENV_FILE" ]]; then
  ADMIN_PASSWORD="$(openssl rand -hex 24)"
  NEW_CREDENTIALS=true
  cat > "$ENV_FILE" <<EOF
ADMIN_USERNAME=$ADMIN_USERNAME
ADMIN_PASSWORD=$ADMIN_PASSWORD
DATA_DIR=$DATA_DIR
PORT=8000
TRUST_PROXY_HEADERS=true
EOF
  chmod 600 "$ENV_FILE"
  printf "Panel URL: https://%s/login\\nUsername: %s\\nPassword: %s\\n" "$PANEL_DOMAIN" "$ADMIN_USERNAME" "$ADMIN_PASSWORD" > "$CREDENTIALS_FILE"
  chmod 600 "$CREDENTIALS_FILE"
else
  chmod 600 "$ENV_FILE"
  echo "فایل تنظیمات موجود حفظ شد؛ مقادیر ورود/رمز موجود بازنویسی نمی‌شوند."
  if ! grep -q '^ADMIN_PASSWORD=.' "$ENV_FILE"; then
    echo "ADMIN_PASSWORD در $ENV_FILE تنظیم نشده؛ برای امنیت نصب متوقف شد." >&2
    exit 1
  fi
fi

python3 -m venv "$INSTALL_DIR/venv"
"$INSTALL_DIR/venv/bin/pip" install --upgrade pip
"$INSTALL_DIR/venv/bin/pip" install -r "$INSTALL_DIR/requirements.txt"
chown -R root:pompnet "$INSTALL_DIR"
chmod -R u=rwX,g=rX,o= "$INSTALL_DIR"
chown -R pompnet:pompnet "$DATA_DIR"

cat > "/etc/systemd/system/$SERVICE.service" <<EOF
[Unit]
Description=POMP NET - upstream Technamooz Panel
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=pompnet
Group=pompnet
WorkingDirectory=$INSTALL_DIR
EnvironmentFile=$ENV_FILE
ExecStart=$INSTALL_DIR/venv/bin/uvicorn main:app --host 127.0.0.1 --port 8000
Restart=always
RestartSec=3
NoNewPrivileges=true
PrivateTmp=true
ProtectHome=true
ReadWritePaths=$DATA_DIR

[Install]
WantedBy=multi-user.target
EOF

CADDYFILE="/etc/caddy/Caddyfile"
CADDY_BACKUP=""
if [[ -s "$CADDYFILE" ]]; then
  if grep -Fq "$PANEL_DOMAIN" "$CADDYFILE"; then
    echo "دامنه $PANEL_DOMAIN از قبل در Caddyfile تعریف شده؛ برای جلوگیری از تداخل، نصب متوقف شد." >&2
    exit 1
  fi
  CADDY_BACKUP="$CADDYFILE.pompnet-backup.$(date +%Y%m%d%H%M%S)"
  cp -a "$CADDYFILE" "$CADDY_BACKUP"
  cat >> "$CADDYFILE" <<EOF

# POMP NET upstream Technamooz panel
$PANEL_DOMAIN {
  encode zstd gzip
  reverse_proxy 127.0.0.1:8000
}
EOF
else
  cat > "$CADDYFILE" <<EOF
$PANEL_DOMAIN {
  encode zstd gzip
  reverse_proxy 127.0.0.1:8000
}
EOF
fi

if ! caddy validate --config "$CADDYFILE"; then
  [[ -n "$CADDY_BACKUP" ]] && cp -a "$CADDY_BACKUP" "$CADDYFILE"
  echo "اعتبارسنجی Caddy ناموفق بود؛ پیکربندی قبلی حفظ/بازیابی شد." >&2
  exit 1
fi

systemctl daemon-reload
systemctl enable --now "$SERVICE"
systemctl enable --now caddy
systemctl restart "$SERVICE"
systemctl reload caddy

if command -v ufw >/dev/null 2>&1 && ufw status 2>/dev/null | grep -q "Status: active"; then
  SSH_PORT="$(sshd -T 2>/dev/null | awk '$1=="port"{print $2; exit}')"
  ufw allow "${SSH_PORT:-22}/tcp"
  ufw allow 80/tcp
  ufw allow 443/tcp
fi

healthy=false
for attempt in $(seq 1 30); do
  if curl --fail --silent http://127.0.0.1:8000/health >/dev/null; then healthy=true; break; fi
  sleep 2
done
[[ "$healthy" == true ]] || {
  systemctl --no-pager --full status "$SERVICE" || true
  journalctl -u "$SERVICE" -n 80 --no-pager || true
  echo "Health محلی ناموفق است." >&2; exit 1;
}

echo
echo "برنامه اجرا شده از سورس upstream: $REPO_URL"
echo "مسیر نصب: $INSTALL_DIR"
echo "پنل: https://$PANEL_DOMAIN/login"
echo "Health محلی: http://127.0.0.1:8000/health"
echo "داده‌های ماندگار: $DATA_DIR"
echo "تنظیمات و رمز مدیر: $ENV_FILE (فقط root)"
if [[ "$NEW_CREDENTIALS" == true ]]; then
  echo "اطلاعات ورود اولیه در $CREDENTIALS_FILE ذخیره شد (فقط root؛ آن را امن نگه دار)."
else
  echo "اطلاعات ورود قبلی حفظ شده؛ رمز جدید ساخته نشده است."
fi
echo "وضعیت HTTPS عمومی را پس از صدور گواهی با این دستور بررسی کن:"
echo "curl -fsS https://$PANEL_DOMAIN/health"
echo "وضعیت سرویس: systemctl status $SERVICE caddy"
echo "نکته: نصب و Health محلی تأیید می‌شود؛ اتصال واقعی کلاینت VPN تا تست از اینترنت و V2RayNG تأییدشده محسوب نمی‌شود."
