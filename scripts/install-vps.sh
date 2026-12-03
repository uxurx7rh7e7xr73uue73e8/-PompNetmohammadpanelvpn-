#!/usr/bin/env bash
set -Eeuo pipefail

REPO_URL="https://github.com/uxurx7rh7e7xr73uue73e8/-PompNetmohammadpanelvpn-.git"
INSTALL_DIR="${POMP_NET_INSTALL_DIR:-/opt/pompnet-mohammad}"
LOG_PREFIX="[POMP NET VPS]"
trap 'echo "$LOG_PREFIX نصب متوقف شد؛ خطای بالا را بررسی کن." >&2' ERR

if [[ "${EUID}" -ne 0 ]]; then
  echo "این اسکریپت باید با root اجرا شود: sudo bash scripts/install-vps.sh" >&2
  exit 1
fi

if [[ ! -r /etc/os-release ]]; then
  echo "سیستم‌عامل قابل شناسایی نیست؛ این نصب‌کننده برای Ubuntu 22.04/24.04 طراحی شده است." >&2
  exit 1
fi
. /etc/os-release
if [[ "${ID:-}" != "ubuntu" ]]; then
  echo "سیستم‌عامل پشتیبانی‌شده: Ubuntu 22.04 یا 24.04؛ سیستم فعلی: ${PRETTY_NAME:-unknown}" >&2
  exit 1
fi
case "${VERSION_ID:-}" in
  22.04|24.04) ;;
  *) echo "نسخه پشتیبانی‌شده Ubuntu 22.04 یا 24.04 است؛ نسخه فعلی: ${VERSION_ID:-unknown}" >&2; exit 1 ;;
esac

if ! command -v systemctl >/dev/null 2>&1; then
  echo "systemd در دسترس نیست؛ نصب متوقف شد." >&2
  exit 1
fi

read -r -p "دامنه‌ای که رکورد A آن به IP همین VPS اشاره می‌کند: " PANEL_DOMAIN
PANEL_DOMAIN="${PANEL_DOMAIN,,}"
if [[ ! "$PANEL_DOMAIN" =~ ^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,}$ ]]; then
  echo "دامنه معتبر وارد نشده است." >&2
  exit 1
fi
read -r -p "ایمیل دریافت اعلان گواهی TLS (اختیاری): " ACME_EMAIL
if [[ -n "$ACME_EMAIL" && ! "$ACME_EMAIL" =~ ^[^[:space:]@]+@[^[:space:]@]+\.[^[:space:]@]+$ ]]; then
  echo "قالب ایمیل معتبر نیست." >&2
  exit 1
fi

echo "$LOG_PREFIX نصب پیش‌نیازها..."
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y ca-certificates curl git openssl python3
systemctl enable --now docker 2>/dev/null || true

if ! command -v docker >/dev/null 2>&1 || ! docker compose version >/dev/null 2>&1; then
  echo "$LOG_PREFIX نصب Docker Engine و Compose..."
  curl -fsSL https://get.docker.com | sh
  systemctl enable --now docker
fi

if [[ -d "$INSTALL_DIR/.git" ]]; then
  origin="$(git -C "$INSTALL_DIR" remote get-url origin)"
  if [[ "$origin" != "$REPO_URL" ]]; then
    echo "مسیر $INSTALL_DIR متعلق به مخزن دیگری است؛ برای جلوگیری از بازنویسی متوقف شد." >&2
    exit 1
  fi
  git -C "$INSTALL_DIR" fetch origin main
  git -C "$INSTALL_DIR" checkout main
  git -C "$INSTALL_DIR" pull --ff-only origin main
else
  if [[ -e "$INSTALL_DIR" ]]; then
    echo "مسیر $INSTALL_DIR از قبل وجود دارد اما مخزن Git نیست؛ آن را حذف یا بازنویسی نمی‌کنم." >&2
    exit 1
  fi
  mkdir -p "$(dirname "$INSTALL_DIR")"
  git clone --branch main --depth 1 "$REPO_URL" "$INSTALL_DIR"
fi

cd "$INSTALL_DIR"
if [[ ! -f .env ]]; then
  cp .env.example .env
  chmod 600 .env
fi

# Update only deployment keys; keep all existing secrets and user data intact.
PANEL_DOMAIN="$PANEL_DOMAIN" ACME_EMAIL="$ACME_EMAIL" python3 - <<'PY'
import os
from pathlib import Path
p = Path(".env")
lines = p.read_text(encoding="utf-8").splitlines()
updates = {
    "PANEL_DOMAIN": os.environ["PANEL_DOMAIN"],
    "ACME_EMAIL": os.environ.get("ACME_EMAIL", ""),
    "DATA_DIR": "/data",
    "PORT": "8080",
    "PANEL_HTTP_PORT": "8080",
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
PY

if ! grep -Eq '^ADMIN_PASSWORD=.{12,}$' .env; then
  ADMIN_PASSWORD="$(openssl rand -hex 24)"
  if grep -q '^ADMIN_PASSWORD=' .env; then
    sed -i "s|^ADMIN_PASSWORD=.*|ADMIN_PASSWORD=$ADMIN_PASSWORD|" .env
  else
    printf '\nADMIN_PASSWORD=%s\n' "$ADMIN_PASSWORD" >> .env
  fi
  chmod 600 .env
  echo "$LOG_PREFIX رمز مدیر جدید در فایل خصوصی .env ذخیره شد."
else
  echo "$LOG_PREFIX رمز مدیر موجود حفظ شد."
fi

ADMIN_USERNAME_VALUE="$(grep -m1 '^ADMIN_USERNAME=' .env | cut -d= -f2-)"
ADMIN_PASSWORD_VALUE="$(grep -m1 '^ADMIN_PASSWORD=' .env | cut -d= -f2-)"
CREDENTIALS_FILE="/root/POMP_NET_MOHAMMAD_ADMIN.txt"
umask 077
{
  printf 'POMP NET MOHAMMAD admin credentials\\n'
  printf 'Username: %s\\n' "${ADMIN_USERNAME_VALUE:-ADMIN_tanel9990}"
  printf 'Password: %s\\n' "$ADMIN_PASSWORD_VALUE"
  printf 'Panel: https://%s/login\\n' "$PANEL_DOMAIN"
} > "$CREDENTIALS_FILE"
chmod 600 "$CREDENTIALS_FILE"

# If UFW is already enabled, open only the ports used by this Compose stack.
if command -v ufw >/dev/null 2>&1 && ufw status 2>/dev/null | grep -q "Status: active"; then
  SSH_PORT="$(sshd -T 2>/dev/null | awk '$1=="port"{print $2; exit}')"
  SSH_PORT="${SSH_PORT:-22}"
  ufw allow "$SSH_PORT/tcp"
  ufw allow 80/tcp
  ufw allow 443/tcp
  ufw allow 8080/tcp
  ufw allow 8443/tcp
  ufw allow 443/udp
  ufw allow 8445/udp
fi

echo "$LOG_PREFIX بررسی تنظیمات Docker Compose..."
docker compose --env-file .env config --quiet

echo "$LOG_PREFIX ساخت و اجرای سرویس‌ها؛ این مرحله ممکن است چند دقیقه طول بکشد..."
docker compose --env-file .env up -d --build

echo "$LOG_PREFIX انتظار برای سلامت برنامه..."
healthy=false
for attempt in $(seq 1 60); do
  if curl --fail --silent --show-error --connect-timeout 3 http://127.0.0.1:8080/health >/tmp/pompnet-health.json 2>/dev/null; then
    healthy=true
    break
  fi
  sleep 5
done
if [[ "$healthy" != true ]]; then
  docker compose ps
  docker compose logs --tail=100 app caddy
  echo "برنامه روی پورت محلی 8080 هنوز سالم نشده است." >&2
  exit 1
fi

echo "$LOG_PREFIX بررسی HTTPS عمومی..."
https_ok=false
for attempt in $(seq 1 90); do
  if curl --fail --silent --show-error --connect-timeout 5 "https://$PANEL_DOMAIN/health" >/tmp/pompnet-https-health.json 2>/dev/null; then
    https_ok=true
    break
  fi
  sleep 5
done

echo
echo "================ POMP NET MOHAMMAD ================"
echo "نصب کانتینرها و Health محلی: موفق"
echo "پنل: https://$PANEL_DOMAIN/login"
echo "Health محلی: http://127.0.0.1:8080/health"
echo "مسیر داده دائمی: Docker volume pompnet_data"
echo "فایل محرمانه تنظیمات: $INSTALL_DIR/.env"\necho "مشخصات ورود مدیر (فقط root): $CREDENTIALS_FILE"
if [[ "$https_ok" == true ]]; then
  echo "Health عمومی HTTPS: موفق"
else
  echo "Health عمومی HTTPS: هنوز تأیید نشد."
  echo "DNS دامنه، ورودی TCP پورت‌های 80 و 443 و لاگ Caddy را بررسی کن."
fi
echo "برای مشاهده وضعیت: cd $INSTALL_DIR && docker compose ps"
echo "برای لاگ: cd $INSTALL_DIR && docker compose logs -f app caddy"
echo "===================================================="
